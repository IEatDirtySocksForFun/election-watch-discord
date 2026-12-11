"""Kansas — Secretary of State certified precinct-level workbooks (XLSX).

After the count is canvassed the SOS publishes one "Official Vote Totals" PDF and a set of
precinct-level Excel workbooks:

    https://sos.ks.gov/elections/election-results.html
    https://sos.ks.gov/elections/26elec/2026-General-Election-Governor-Precinct-Level-Results.xlsx

with one workbook per office: Senate, House, Governor, Secretary of State, Attorney General,
State Treasurer, Commissioner of Insurance.

The workbooks are not a flat export. Sheet 1 holds the precincts of 101 counties in one table
(County, Precinct, Race, Candidate, Party, Votes, VTD). Johnson, Sedgwick, Shawnee and
Wyandotte - the four largest counties - sit on separate sheets, one column per candidate, with a
"COUNTY TOTALS" row at the bottom. The Johnson sheet answers REDACTED for some precinct cells,
so only the totals row is complete for that county. Statewide figures are therefore sheet 1 plus
each county sheet's totals row.

Layout differences that the parser tolerates:

- the race label is written "Governor / Lieutenant Governor", "Governor and Lt. Governor",
  "For Governor and Lieutenant Governor" or "For United States Senator";
- candidate labels appear as "Cindy Holscher / KC Ohaebosim", "DEM Cindy Holscher" or
  "Graham, David C"; totals are matched to labels by surname, never by column position, because
  the county sheets do not use sheet 1's candidate order (Senate: sheet 1 Hamilton/Marshall/
  Graham, county sheets Graham/Hamilton/Marshall);
- Sedgwick keeps candidate labels in columns A-B and Shawnee in C-D; the Wyandotte Secretary of
  State sheet drops the Precinct Name column and shifts the labels one column left of the vote
  columns, so the totals row is read in label order;
- the Wyandotte House sheet carries the 2nd and 3rd district columns side by side.

The certified PDF is authoritative where a rare one-vote difference appears (Governor Holscher
562,368 in the workbooks vs 562,367 in the PDF; Mann, Coover, Day, Luengo and Sykes show the
same +1). The workbook figures are what this adapter reports.

The archive is published after certification rather than on election night, so the adapter is
opt-in (``EW_ENABLED_SOURCES=ks_official``). Kansas live results remain the job of ``ks_sos``.
"""

from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime, timezone
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

import httpx

from electionwatch.models import CandidateResult, Level, RaceKey, RaceResult
from electionwatch.sources.base import ResultsSource, SourceUnavailable, register

from . import _common as c

PAGE = "https://sos.ks.gov/elections/election-results.html"

_LINK = re.compile(
    r"href=[\"']([^\"']*/(\d{4})-General-Election-([A-Za-z0-9-]+)-Precinct-Level-Results\.xlsx)[\"']",
    re.I,
)

_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

_STATEWIDE = (
    ("GOVERNOR", "GOV"),
    ("SECRETARY OF STATE", "SOS"),
    ("ATTORNEY GENERAL", "AG"),
    ("STATE TREASURER", "TREAS"),
    ("COMMISSIONER OF INSURANCE", "INSCOM"),
)

_ORDINALS = {"FIRST": 1, "SECOND": 2, "THIRD": 3, "FOURTH": 4, "FIFTH": 5, "SIXTH": 6}

#: The workbook writes the party out in full; the rest of the bot uses the SOS codes.
_PARTY = {"UNITEDKANSAS": "UK"}


def _text(value) -> str:
    return re.sub(r"\s+", " ", str(value).replace("\u00a0", " ")).strip()


def _is_number(value) -> bool:
    return value is not None and bool(re.fullmatch(r"\d+(?:\.0+)?", str(value).strip()))


def _number(value) -> int:
    return int(float(str(value).strip()))


def _surname(name: str) -> str:
    """'Graham, David C', 'David C. Graham' and 'Cindy Holscher / KC Ohaebosim' -> a surname."""
    first = _text(name).split(" / ")[0]
    if "," in first:
        first = first.split(",")[0]
    tokens = re.findall(r"[A-Za-z][A-Za-z.'-]*", first)
    return tokens[-1].lower() if tokens else ""


def _party(value: str | None) -> str | None:
    letters = re.sub(r"[^A-Za-z]", "", value or "").upper()
    return _PARTY.get(letters) or c.norm_party(value)


def _row_values(row: dict[int, str]) -> list[str]:
    return [row[column] for column in sorted(row)]


def _read_sheet(payload: bytes, shared: list[str]) -> list[dict[int, str]]:
    root = ET.fromstring(payload)
    rows: list[dict[int, str]] = []
    for row in root.iter(_NS + "row"):
        values: dict[int, str] = {}
        for cell in row.findall(_NS + "c"):
            ref = cell.get("r") or ""
            letters = "".join(ch for ch in ref if ch.isalpha())
            if not letters:
                continue
            column = 0
            for ch in letters:
                column = column * 26 + (ord(ch.upper()) - 64)
            kind = cell.get("t")
            if kind == "inlineStr":
                value = "".join(node.text or "" for node in cell.iter(_NS + "t"))
            else:
                node = cell.find(_NS + "v")
                if node is None or node.text is None:
                    continue
                value = shared[int(node.text)] if kind == "s" else node.text
            if value is not None:
                values[column - 1] = value
        rows.append(values)
    return rows


def _modified(archive: zipfile.ZipFile) -> datetime | None:
    if "docProps/core.xml" not in archive.namelist():
        return None
    match = re.search(r"<dcterms:modified[^>]*>([^<]+)<", archive.read("docProps/core.xml").decode("utf-8", "replace"))
    if not match:
        return None
    try:
        return datetime.fromisoformat(match.group(1).replace("Z", "+00:00"))
    except ValueError:
        return None


def _workbook(data: bytes) -> tuple[list[list[dict[int, str]]], datetime | None]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ValueError("not an xlsx workbook") from exc
    with archive:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            shared = ["".join(node.text or "" for node in item.iter(_NS + "t")) for item in root]
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {rel.get("Id"): rel.get("Target") for rel in rels}
        sheets = []
        for sheet in workbook.find(_NS + "sheets"):
            target = targets.get(sheet.get(_REL + "id"), "")
            if target.startswith("/"):
                path = target.lstrip("/")
            elif target.startswith("xl/"):
                path = target
            else:
                path = "xl/" + target
            sheets.append(_read_sheet(archive.read(path), shared))
        return sheets, _modified(archive)


def _race_key(title: str) -> RaceKey:
    text = re.sub(r"[^A-Z0-9]+", " ", title.upper()).strip()
    if text.startswith("FOR "):
        text = text[4:]
    if text.startswith("UNITED STATES SENAT") or text.startswith("US SENAT"):
        return RaceKey("KS", Level.SENATE, "SEN", None, c.is_special(title))
    if "HOUSE OF REPRESENTATIVES" in text or "US REPRESENTATIVE" in text or text.startswith("US REP"):
        if "AT LARGE" in text:
            return RaceKey("KS", Level.HOUSE, "HOUSE", "AL", c.is_special(title))
        match = re.search(r"\b(\d{1,2})(?:ST|ND|RD|TH)?\b", text)
        district = int(match.group(1)) if match else None
        if district is None:
            for word, number in _ORDINALS.items():
                if re.search(rf"\b{word}\b", text):
                    district = number
                    break
        if district is None:
            return c.local_key("KS", text)  # no district in the title: do not invent one
        return RaceKey("KS", Level.HOUSE, "HOUSE", f"{district:02d}", c.is_special(title))
    for prefix, office in _STATEWIDE:
        if text.startswith(prefix):
            return RaceKey("KS", Level.GOVERNOR, office, None, c.is_special(title))
    return c.local_key("KS", text)


def _match(label: str, index: dict[str, list[tuple[str, str]]]) -> tuple[str, str] | None:
    tokens = [token.lower() for token in re.findall(r"[A-Za-z][A-Za-z.'-]*", _text(label))]
    for token in reversed(tokens):
        hits = index.get(token)
        if hits and len(hits) == 1:
            return hits[0]
    return None


def _county_sheet(
    rows: list[dict[int, str]], index: dict[str, list[tuple[str, str]]]
) -> tuple[list[tuple[str, str, int]], dict[str, int], set[str]]:
    """Read one county sheet: candidate totals from the COUNTY TOTALS row, plus its precinct rows."""
    totals_at: int | None = None
    for position, row in enumerate(rows):
        values = _row_values(row)
        upper = [_text(value).upper() for value in values]
        if "COUNTY TOTALS" in upper or (
            values and _text(values[0]).upper() == "ZZZ" and sum(1 for value in values[1:] if _is_number(value)) >= 2
        ):
            totals_at = position
            break
    if totals_at is None:
        raise ValueError("no COUNTY TOTALS row")
    numbers = [(column, _number(value)) for column, value in sorted(rows[totals_at].items()) if _is_number(value)]
    best: list[tuple[int, tuple[str, str]]] = []
    for row in rows[:totals_at]:
        matched = [(column, hit) for column, value in row.items() if (hit := _match(value, index)) is not None]
        if len(matched) > len(best):
            best = matched
    if not best or len(best) != len(numbers):
        raise ValueError(f"cannot match {len(numbers)} totals to candidate labels")
    if len({hit for _, hit in best}) != len(best):
        raise ValueError("the same candidate appears twice in a county totals row")
    # The i-th candidate label matches the i-th numeric cell of the totals row; that cell's column
    # is the candidate's vote column, even where the label row is offset (Johnson, Sedgwick).
    pairs = [
        (race, candidate, number) for (_label_column, (race, candidate)), (_vote_column, number) in zip(best, numbers)
    ]
    columns: dict[str, list[int]] = {}
    for (_label_column, (race, _candidate)), (vote_column, _number_value) in zip(best, numbers):
        columns.setdefault(race, []).append(vote_column)
    # A precinct row belongs to the race with the larger vote sum across that race's columns; the
    # Wyandotte House sheet carries the 2nd and 3rd district columns side by side.
    precincts: dict[str, int] = {}
    for row in rows[1:totals_at]:
        if not _row_values(row) or not _is_number(_row_values(row)[0]):
            continue
        sums = {
            race: sum(_number(row[column]) for column in cols if _is_number(row.get(column)))
            for race, cols in columns.items()
        }
        winner = max(sums, key=sums.get)
        precincts[winner] = precincts.get(winner, 0) + 1
    return pairs, precincts, set(columns)


def parse_ks_official(payload: bytes, *, fetched_at: datetime) -> list[RaceResult]:
    """Parse one Kansas official precinct workbook into RaceResult objects."""
    try:
        sheets, modified = _workbook(payload)
    except (ET.ParseError, KeyError, IndexError, zipfile.BadZipFile) as exc:
        raise ValueError(f"unreadable workbook: {exc}") from exc
    if not sheets:
        raise ValueError("empty workbook")
    flat = [_row_values(row) for row in sheets[0]]
    header = [_text(value) for value in flat[0]] if flat else []
    try:
        column = {name: header.index(name) for name in ("County", "Precinct", "Race", "Candidate", "Party", "Votes")}
    except ValueError as exc:
        raise ValueError("sheet 1 is not the County/Precinct/Race/Candidate/Party/Votes table") from exc

    order: dict[str, list[str]] = {}
    totals: dict[str, dict[str, int]] = {}
    parties: dict[tuple[str, str], str | None] = {}
    precincts: dict[str, set[tuple[str, str]]] = {}
    for values in flat[1:]:
        if len(values) <= max(column.values()):
            continue
        race = _text(values[column["Race"]])
        candidate = _text(values[column["Candidate"]])
        if not race or not candidate:
            continue
        if race not in order:
            order[race] = []
            totals[race] = {}
            precincts[race] = set()
        if candidate not in order[race]:
            order[race].append(candidate)
            totals[race][candidate] = 0
            parties[(race, candidate)] = _party(values[column["Party"]])
        totals[race][candidate] += c.to_int(values[column["Votes"]])
        precincts[race].add((values[column["County"]], values[column["Precinct"]]))

    index: dict[str, list[tuple[str, str]]] = {}
    for race, candidates in order.items():
        for candidate in candidates:
            index.setdefault(_surname(candidate), []).append((race, candidate))
    for hits in index.values():
        if len(hits) > 1:
            raise ValueError(f"ambiguous candidate surname in workbook: {hits}")

    extra: dict[str, int] = {}
    for sheet in sheets[1:]:
        pairs, counts, _races = _county_sheet(sheet, index)
        for race, candidate, number in pairs:
            if race not in totals or candidate not in totals[race]:
                raise ValueError("county totals name a candidate outside sheet 1")
            totals[race][candidate] += number
        for race, count in counts.items():
            extra[race] = extra.get(race, 0) + count

    results = []
    for race, candidates in order.items():
        total = sum(totals[race].values())
        if not total:
            continue
        results.append(
            c.make_result(
                _race_key(race),
                race,
                [
                    CandidateResult(
                        name=candidate,
                        party=parties[(race, candidate)],
                        votes=totals[race][candidate],
                    )
                    for candidate in candidates
                ],
                fetched_at,
                source=KsOfficial.name,
                url=PAGE,
                total_votes=total,
                precincts_reporting=len(precincts[race]) + extra.get(race, 0),
                source_updated_at=modified,
            )
        )
    return results


async def _get_bytes(client: httpx.AsyncClient, url: str) -> bytes:
    try:
        response = await client.get(
            url,
            headers={
                "Accept": (
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,"
                    "application/octet-stream;q=0.9,*/*;q=0.8"
                )
            },
        )
    except httpx.HTTPError as exc:
        raise SourceUnavailable(f"GET {url} failed: {exc}") from exc
    if response.status_code >= 400:
        raise SourceUnavailable(f"GET {url} -> HTTP {response.status_code}")
    return response.content


def _workbook_links(html: str, year: str) -> list[str]:
    links: list[str] = []
    for path, found, _office in _LINK.findall(html):
        if found != year:
            continue
        url = urljoin(PAGE, path)
        if url not in links:
            links.append(url)
    return links


@register
class KsOfficial(ResultsSource):
    name = "ks_official"
    states = frozenset({"KS"})
    scrape = False  # static XLSX exports; the results page is only read to discover the links
    enabled_by_default = False  # certified archive, published weeks after the count

    async def _all(self, client: httpx.AsyncClient) -> list[RaceResult]:
        year = c.election_date()[:4]
        page = await c.get_text(client, PAGE)
        links = _workbook_links(page, year)
        if not links:
            return []  # the archive for this election is not published yet
        fetched_at = datetime.now(timezone.utc)
        results: list[RaceResult] = []
        for url in links:
            try:
                results.extend(parse_ks_official(await _get_bytes(client, url), fetched_at=fetched_at))
            except ValueError as exc:
                raise SourceUnavailable(f"{url}: {exc}") from exc
        if not results:
            raise SourceUnavailable(f"the {year} general workbooks on {PAGE} held no races")
        return results

    async def fetch(self, keys: list[RaceKey], client: httpx.AsyncClient) -> list[RaceResult]:
        if not any(key.state == "KS" for key in keys):
            return []
        return c.select(await self._all(client), keys)

    async def list_races(self, state: str, client: httpx.AsyncClient) -> list[tuple[RaceKey, str | None]]:
        if state.upper() != "KS":
            return []
        return [(result.key, result.title) for result in await self._all(client)]
