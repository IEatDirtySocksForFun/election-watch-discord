import io
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from electionwatch.models import Level, RaceKey
from electionwatch.racekeys import format_key
from electionwatch.sources.base import SourceUnavailable
from electionwatch.sources.results.ks_official import PAGE, KsOfficial, _workbook_links, parse_ks_official

FIX = Path(__file__).parent / "fixtures" / "ks_official"
AT = datetime(2026, 12, 11, 21, 0, tzinfo=timezone.utc)

# The fixtures are the real 2026 workbooks with rows trimmed: sheet 1 keeps the first precinct row
# of every (race, candidate) pair, the four county sheets keep two precinct rows plus the redacted
# Johnson row and the untouched COUNTY TOTALS row. Every vote number is the published one, so the
# statewide totals below are "county totals rows + the sheet-1 rows that survived trimming".


def workbook(name):
    return (FIX / name).read_bytes()


def parsed(name):
    return {format_key(result.key): result for result in parse_ks_official(workbook(name), fetched_at=AT)}


def test_governor_uses_the_county_totals_rows():
    gov = parsed("Governor.xlsx")["KS GOV"]
    assert gov.title == "Governor / Lt. Governor"
    # county totals: Johnson 184726 + Sedgwick 97674 + Shawnee 40331 + Wyandotte 32084 = 354815,
    # plus the 29 votes on the single sheet-1 precinct kept for this candidate.
    assert [(candidate.party, candidate.name, candidate.votes) for candidate in gov.candidates] == [
        ("DEM", "Cindy Holscher / KC Ohaebosim", 354844),
        ("REP", "Ty Masterson / Jeffrey Klemp", 246277),
    ]
    assert gov.total_votes == 601121
    assert sum(candidate.votes for candidate in gov.candidates) == gov.total_votes
    assert gov.precincts_reporting == 10  # 1 sheet-1 precinct + 3 Johnson + 2 + 2 + 2 county rows
    assert gov.source_updated_at == datetime(2026, 12, 11, 17, 45, 10, tzinfo=timezone.utc)
    assert gov.url == PAGE


def test_johnson_redacted_precincts_do_not_reduce_the_county_total():
    """Johnson stores REDACTED instead of some precinct cells; the county totals row is complete."""
    gov = parsed("Governor.xlsx")["KS GOV"]
    assert gov.candidates[0].votes == 354844  # includes the full 184726 Johnson total


def test_candidate_names_come_from_the_surname_first_column():
    senate = parsed("United-States-Senate.xlsx")["KS SEN"]
    assert [(candidate.name, candidate.party, candidate.votes) for candidate in senate.candidates] == [
        ("Adam Hamilton", "DEM", 362767),
        ("Roger Marshall", "REP", 227350),
        ("David C Graham", "LIB", 14389),
    ]
    assert senate.total_votes == 604506


def test_united_kansas_party_code():
    sos = parsed("Secretary-of-State.xlsx")["KS SOS"]
    assert [(candidate.name, candidate.party) for candidate in sos.candidates] == [
        ("Jennifer Day", "DEM"),
        ("Pat Proctor", "REP"),
        ("Scott E. Morgan", "UK"),
    ]


def test_the_other_statewide_offices():
    assert parsed("Attorney-General.xlsx")["KS AG"].total_votes == 598941
    assert parsed("State-Treasurer.xlsx")["KS TREAS"].total_votes == 594000
    insurance = parsed("Commissioner-of-Insurance.xlsx")["KS INSCOM"]
    assert insurance.key.level is Level.GOVERNOR
    assert insurance.total_votes == 593762
    assert [(candidate.party, candidate.votes) for candidate in insurance.candidates] == [
        ("DEM", 334592),
        ("REP", 242399),
        ("LIB", 16771),
    ]


def test_house_workbook_splits_the_four_districts():
    got = parsed("United-States-House-of-Representatives.xlsx")
    assert set(got) == {"KS-01", "KS-02", "KS-03", "KS-04"}
    assert got["KS-02"].total_votes == 99037
    assert [(candidate.name, candidate.votes) for candidate in got["KS-02"].candidates] == [
        ("Don Coover", 57560),
        ("Derek Schmidt", 37141),
        ("John Hauer", 4336),
    ]
    # Johnson (3rd) and the 2nd/3rd district columns of the Wyandotte sheet feed different races.
    assert got["KS-03"].total_votes == 316214
    assert got["KS-04"].total_votes == 186446
    assert got["KS-04"].candidates[0].name == "Katy Tyndell"
    assert got["KS-01"].total_votes == 17


def test_ambiguous_or_unknown_layout_is_rejected():
    with pytest.raises(ValueError):
        parse_ks_official(b"not a workbook", fetched_at=AT)
    with pytest.raises(ValueError, match="County/Precinct/Race"):
        parse_ks_official(_renamed_header(workbook("Governor.xlsx")), fetched_at=AT)


def _renamed_header(data):
    """The same workbook with the 'Votes' column title changed, to exercise the layout check."""
    source = zipfile.ZipFile(io.BytesIO(data))
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        for item in source.infolist():
            body = source.read(item.filename)
            if item.filename == "xl/sharedStrings.xml":
                body = body.replace(b">Votes<", b">Votex<")
            out.writestr(item, body)
    return target.getvalue()


def test_links_are_filtered_to_the_tracked_year():
    html = (
        '<a href="26elec/2026-General-Election-Governor-Precinct-Level-Results.xlsx">x</a>'
        '<a href="24elec/2024-General-Election-President-Precinct-Level-Results.xlsx">y</a>'
        '<a href="26elec/2026-General-Election-Governor-Precinct-Level-Results.xlsx">dup</a>'
    )
    assert _workbook_links(html, "2026") == [
        "https://sos.ks.gov/elections/26elec/2026-General-Election-Governor-Precinct-Level-Results.xlsx"
    ]


# --- fetching ---------------------------------------------------------------------------------

FILES = [
    "Governor.xlsx",
    "United-States-Senate.xlsx",
    "United-States-House-of-Representatives.xlsx",
    "Secretary-of-State.xlsx",
    "Attorney-General.xlsx",
    "State-Treasurer.xlsx",
    "Commissioner-of-Insurance.xlsx",
]


def page_html(*names):
    links = "".join(
        f'<a href="26elec/2026-General-Election-{name.removesuffix(".xlsx")}-Precinct-Level-Results.xlsx">x</a>'
        for name in names
    )
    return f"<html><body>{links}</body></html>"


def client_for(html, *, fail=None):
    published = {
        f"2026-General-Election-{name.removesuffix('.xlsx')}-Precinct-Level-Results.xlsx": name for name in FILES
    }

    def handler(request):
        url = str(request.url)
        if url == PAGE:
            return httpx.Response(200, text=html)
        name = published.get(url.rsplit("/", 1)[-1])
        if name and fail and fail in name:
            return httpx.Response(500)
        if name:
            return httpx.Response(
                200,
                content=(FIX / name).read_bytes(),
                headers={"content-type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
            )
        return httpx.Response(404)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_fetch_downloads_the_workbooks_and_selects_the_requested_keys(monkeypatch):
    monkeypatch.delenv("ELECTION_DATE", raising=False)  # tracks 2026-11-03
    keys = [RaceKey("KS", Level.GOVERNOR, "GOV"), RaceKey("KS", Level.HOUSE, "HOUSE", "04")]
    async with client_for(page_html(*FILES)) as client:
        results = await KsOfficial().fetch(keys, client)
    got = {format_key(result.key): result for result in results}
    assert set(got) == {"KS GOV", "KS-04"}
    assert got["KS GOV"].candidates[0].votes == 354844
    assert got["KS-04"].candidates[0].name == "Katy Tyndell"


async def test_fetch_asks_the_page_once_for_other_states(monkeypatch):
    monkeypatch.delenv("ELECTION_DATE", raising=False)
    async with client_for(page_html(*FILES)) as client:
        assert await KsOfficial().fetch([RaceKey("TX", Level.SENATE, "SEN")], client) == []


async def test_list_races_returns_the_ten_workbook_races(monkeypatch):
    monkeypatch.delenv("ELECTION_DATE", raising=False)
    async with client_for(page_html(*FILES)) as client:
        listed = await KsOfficial().list_races("KS", client)
        assert await KsOfficial().list_races("TX", client) == []
    assert {format_key(key) for key, _ in listed} == {
        "KS GOV",
        "KS SEN",
        "KS SOS",
        "KS AG",
        "KS TREAS",
        "KS INSCOM",
        "KS-01",
        "KS-02",
        "KS-03",
        "KS-04",
    }


async def test_no_archive_for_the_tracked_year_is_not_an_error(monkeypatch):
    monkeypatch.setenv("ELECTION_DATE", "2028-11-07")
    async with client_for(page_html(*FILES)) as client:
        assert await KsOfficial().fetch([RaceKey("KS", Level.GOVERNOR, "GOV")], client) == []
        assert await KsOfficial().list_races("KS", client) == []


async def test_one_broken_workbook_aborts_the_archive(monkeypatch):
    monkeypatch.delenv("ELECTION_DATE", raising=False)
    async with client_for(page_html(*FILES), fail="Governor") as client:
        with pytest.raises(SourceUnavailable):
            await KsOfficial().fetch([RaceKey("KS", Level.GOVERNOR, "GOV")], client)


def test_the_archive_is_opt_in():
    assert KsOfficial.enabled_by_default is False
    assert KsOfficial.scrape is False
    assert KsOfficial.states == frozenset({"KS"})
