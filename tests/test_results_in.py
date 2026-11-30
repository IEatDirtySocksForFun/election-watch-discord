import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from electionwatch.models import Level
from electionwatch.racekeys import format_key
from electionwatch.sources.base import SourceUnavailable
from electionwatch.sources.results.in_sos import _load, categories, parse_category, race_key

FIX = Path(__file__).parent / "fixtures" / "in_sos"
AT = datetime(2026, 10, 27, 14, 30, tzinfo=timezone.utc)


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def parse(name):
    url = f"https://enr.indianavoters.in.gov/archive/2024General/data/{name}"
    return parse_category(load(name), fetched_at=AT, url=url)


def parse_2026(name):
    url = f"https://enr.indianavoters.in.gov/site/data/{name.removeprefix('2026_general_')}"
    return parse_category(load(name), fetched_at=AT, url=url)


def by_key(name="OffCatC_1005_A.json"):
    return {format_key(race_result.key): race_result for race_result in parse(name)}


def test_us_senate_and_house_districts():
    senate = {format_key(race_result.key): race_result for race_result in parse("OffCatC_1006_A.json")}["IN SEN"]
    assert senate.key.level is Level.SENATE
    assert senate.candidates[0].name == "Jim Banks"
    assert senate.candidates[0].party == "REP"
    assert senate.candidates[0].winner is True
    assert senate.title == "United States Senator From Indiana, Class 1"

    house = by_key()
    assert house["IN-01"].candidates[0].name == "Frank J. Mrvan"
    assert house["IN-01"].candidates[0].winner is True
    assert house["IN-02"].key.level is Level.HOUSE
    assert house["IN-02"].total_votes == sum(candidate.votes for candidate in house["IN-02"].candidates)


def test_state_legislature_districts_are_zero_padded():
    sd = by_key("OffCatC_1018_A.json")
    hd = by_key("OffCatC_1039_A.json")
    assert "IN SD-02" in sd and sd["IN SD-02"].key.level is Level.STATE
    assert "IN HD-01" in hd and hd["IN HD-01"].title == "State Representative, District 001"


def test_governor_ticket_and_percentages():
    gov = {format_key(race_result.key): race_result for race_result in parse("OffCatC_1007_A.json")}["IN GOV"]
    assert gov.candidates[0].name.startswith("Mike Braun")
    assert gov.candidates[0].winner is True
    assert gov.candidates[0].pct == round(100.0 * gov.candidates[0].votes / gov.total_votes, 2)
    # WriteTime is the file's own stamp (certified build, not a live update clock).
    assert gov.source_updated_at == datetime(2025, 4, 17, 18, 31, 53, tzinfo=timezone.utc)


def test_category_index_selects_federal_and_state_only():
    cats = categories(load("statewideElectionsC_A.json"))
    assert ("1006", "US Senator") in cats
    assert ("1039", "State Representative") in cats
    assert len(cats) == 5


def test_race_key_mapping():
    assert format_key(race_key("United States Representative, Ninth District")) == "IN-09"
    assert format_key(race_key("State Senator, District 02")) == "IN SD-02"
    assert format_key(race_key("State Representative, District 100")) == "IN HD-100"
    assert format_key(race_key("Judge, Superior Court")) == "IN LOCAL judge-superior-court"


def test_empty_payload_is_not_an_error():
    assert parse_category({}, fetched_at=AT) == []
    assert parse_category({"Root": {"StatewideSummary": {"Race": []}}}, fetched_at=AT) == []


def test_2026_general_index_covers_every_statewide_office():
    cats = categories(load("2026_general_statewideElectionsC_B.json"))
    assert ("1040", "State Representative") in cats
    assert ("1041", "Secretary of State") in cats
    assert ("1037", "Treasurer of State") in cats
    assert ("1047", "State Comptroller (Auditor of State)") in cats
    assert len(cats) == 6
    # Indiana's Class 3 Senate seat is not on the 2026 ballot.
    assert all(name != "US Senator" for _, name in cats)


def test_2026_general_statewide_offices_parse():
    treas = {format_key(race_result.key): race_result for race_result in parse_2026("2026_general_OffCatC_1037_B.json")}
    assert treas["IN TREAS"].title == "Treasurer Of State"
    assert treas["IN TREAS"].candidates[0].name == "Daniel Elliott"
    assert treas["IN TREAS"].candidates[0].votes == 980239
    assert treas["IN TREAS"].candidates[0].winner is True

    comp = {format_key(race_result.key): race_result for race_result in parse_2026("2026_general_OffCatC_1047_B.json")}
    assert comp["IN COMP"].title == "State Comptroller (Auditor Of State)"
    assert comp["IN COMP"].candidates[0].name == "Jessica Bailey"
    assert comp["IN COMP"].candidates[0].votes == 959833

    sos = {format_key(race_result.key): race_result for race_result in parse_2026("2026_general_OffCatC_1041_B.json")}
    assert sos["IN SOS"].candidates[0].name == "Beau Bayh"
    assert sos["IN SOS"].candidates[0].winner is True


def test_2026_general_house_districts_parse():
    hd = {format_key(race_result.key): race_result for race_result in parse_2026("2026_general_OffCatC_1040_B.json")}
    assert hd["IN HD-01"].title == "State Representative, District 001"
    assert hd["IN HD-01"].key.level is Level.STATE
    assert hd["IN HD-02"].key.district == "02"
    house = {format_key(race_result.key): race_result for race_result in parse_2026("2026_general_OffCatC_1005_B.json")}
    assert house["IN-01"].candidates[0].party == "DEM"


async def test_current_election_is_read_from_the_site_folder():
    # The 2026 general answered from /site/data while /archive/2026General/ was still empty.
    import httpx

    seen = []

    def handler(request):
        seen.append(request.url.path)
        if request.url.path == "/site/data/settings.json":
            return httpx.Response(200, json=load("2026_general_settings.json"))
        if request.url.path == "/site/data/statewideElectionsC_B.json":
            return httpx.Response(200, json=load("2026_general_statewideElectionsC_B.json"))
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        data_base, settings, index = await _load(client, "2026-11-03")

    assert data_base == "https://enr.indianavoters.in.gov/site/data"
    assert settings["Root"]["VersionType"] == "B"
    assert isinstance(index, dict)
    assert seen[:2] == ["/archive/2026General/data/settings.json", "/2026General/data/settings.json"]


async def test_site_folder_is_ignored_for_another_election():
    # /site/data only ever holds the election being counted; an older date must not read it.
    import httpx

    settings = load("2026_general_settings.json")
    settings["Root"]["CurrentElection"] = "11/05/2024"

    def handler(request):
        if request.url.path == "/site/data/settings.json":
            return httpx.Response(200, json=settings)
        if request.url.path == "/site/data/statewideElectionsC_B.json":
            return httpx.Response(200, json=load("2026_general_statewideElectionsC_B.json"))
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SourceUnavailable, match="serves 2024-11-05"):
            await _load(client, "2026-11-03")
