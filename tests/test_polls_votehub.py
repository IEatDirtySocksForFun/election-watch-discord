"""VoteHub polling-API adapter, tested against trimmed real responses."""

import asyncio
import json
from datetime import date
from pathlib import Path

import httpx
import pytest

from electionwatch.models import Level
from electionwatch.racekeys import parse
from electionwatch.sources.base import SourceUnavailable
from electionwatch.sources.polls import votehub

FIX = Path(__file__).parent / "fixtures" / "votehub_polls"
TYPES = ("us-senator", "governor", "us-representative")


def _response(poll_type):
    return json.loads((FIX / f"{poll_type}.json").read_text())


def _payload():
    records = []
    for poll_type in TYPES:
        records.extend(_response(poll_type)["items"])
    return records


def _polls(*keys):
    return votehub.parse_votehub_polls(_payload(), [parse(race_key) for race_key in keys])


def test_maps_a_partisan_poll_to_the_race():
    polls = _polls("ID SEN")
    assert len(polls) == 1
    poll = polls[0]
    assert str(poll.key) == "ID SEN"
    assert poll.source == "votehub"
    assert poll.pollster == "VoteNexus"
    assert poll.end_date == date(2026, 10, 22)
    assert poll.start_date == date(2026, 10, 21)
    assert poll.sample_size == 700
    assert poll.population == "LV"
    assert poll.partisan == "DEM" and poll.internal is True
    assert poll.sponsor == "Knock Every Door"
    assert poll.url.startswith("https://drive.google.com/")
    assert [(poll_result.name, poll_result.party, poll_result.pct) for poll_result in poll.results] == [
        ("Jim Risch", None, 49.0),
        ("Tod Achilles", None, 43.0),
    ]


def test_four_way_poll_keeps_every_candidate():
    poll = _polls("OH SEN")[0]
    assert poll.partisan is None and poll.internal is False
    assert poll.pollster == "VoteHub/Verasight"
    assert poll.sponsor == "VoteHub"
    assert [poll_result.name for poll_result in poll.results] == [
        "Sherrod Brown",
        "Jon Husted",
        "Bill Redpath",
        "Greg Levy",
    ]
    assert [poll_result.pct for poll_result in poll.results] == [47.5, 43.6, 1.1, 1.0]


def test_house_district_key():
    poll = _polls("CA-01")[0]
    assert poll.key == parse("CA-01")
    assert poll.key.level is Level.HOUSE and poll.key.district == "01"
    assert poll.sponsor == "University of Southern California Center for the Political Future"
    assert poll.pollster.startswith("University of Southern California Democracy")
    assert [(poll_result.name, poll_result.pct) for poll_result in poll.results] == [
        ("Mike McGuire", 54.0),
        ("James Gallagher", 40.0),
    ]


def test_governor_key():
    poll = _polls("IA GOV")[0]
    assert str(poll.key) == "IA GOV"
    assert (poll.start_date, poll.end_date) == (date(2026, 10, 6), date(2026, 10, 12))
    assert poll.sample_size == 2245
    assert [poll_result.name for poll_result in poll.results] == ["Rob Sand", "Zach Lahn"]


def test_only_requested_races_are_returned():
    assert {str(poll.key) for poll in _polls("TX SEN")} == {"TX SEN"}
    assert {str(poll.key) for poll in _polls("TX SEN", "NC SEN")} == {"TX SEN", "NC SEN"}


def test_parse_accepts_the_paginated_response_shape():
    payload = _response("us-senator")
    assert isinstance(payload, dict) and isinstance(payload["items"], list)
    polls = votehub.parse_votehub_polls(payload, [parse("MI SEN")])
    assert [str(poll.key) for poll in polls] == ["MI SEN"]
    poll = polls[0]
    assert poll.pollster == "Z to A Research"
    assert poll.partisan == "DEM" and poll.sponsor == "Rust Belt Rising"
    assert [(poll_result.name, poll_result.pct) for poll_result in poll.results] == [
        ("Abdul El-Sayed", 49.0),
        ("Mike Rogers", 42.0),
        ("Lydia Christensen", 3.0),
    ]


def test_primary_and_other_non_race_polls_are_ignored():
    """A primary poll ("2026 Texas Democratic") is not a general-election race."""
    polls = _polls("TX SEN")
    assert all(poll.key.state == "TX" for poll in polls)
    assert len(polls) == 1
    assert votehub.parse_subject("2026 Texas Democratic") is None


def test_newest_first():
    polls = _polls("TX SEN", "NC SEN", "MI SEN", "ID SEN", "OH SEN", "IA GOV", "CA-01")
    end_dates = [poll.end_date for poll in polls]
    assert end_dates == sorted(end_dates, reverse=True)
    assert len(polls) == 7


def test_party_word_answers_get_a_normalised_party():
    assert votehub._result("Dem", 54.0).party == "DEM"
    assert votehub._result("Rep", 45.0).party == "REP"
    assert votehub._result("Undecided", 3.0).party is None
    assert votehub._result("Abdul El-Sayed", 44.0).party is None


@pytest.mark.parametrize(
    "subject,expected",
    [
        ("2026 Michigan", ("MI", None)),
        ("2026 North Carolina", ("NC", None)),
        ("2026 IL-04", ("IL", "04")),
        ("2026 CA-01", ("CA", "01")),
        ("2026 AK-01", ("AK", "AL")),  # single-district state -> at-large race key
        ("2026 Texas Democratic", None),
        ("2026-10-27", None),
        ("2026", None),
        ("JD Vance", None),
    ],
)
def test_parse_subject(subject, expected):
    assert votehub.parse_subject(subject) == expected


def test_fetch_asks_each_poll_type_once_and_parses():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        poll_type = request.url.params.get("poll_type")
        calls.append(
            (
                str(request.url).split("?")[0],
                poll_type,
                request.url.params.get("limit"),
                request.url.params.get("offset"),
            )
        )
        return httpx.Response(200, json=_response(poll_type))

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            src = votehub.VoteHubPollSource()
            first = await src.fetch_polls([parse("TX SEN")], client)
            second = await src.fetch_polls([parse("MI SEN")], client)  # cached payload
            return first, second

    first, second = asyncio.run(go())
    assert calls == [("https://polling.votehub.com/polls", poll_type, "500", "0") for poll_type in TYPES]
    assert {str(poll.key) for poll in first} == {"TX SEN"}
    assert {str(poll.key) for poll in second} == {"MI SEN"}


def test_fetch_walks_offset_pages_until_total(monkeypatch):
    calls = []
    records = _response("us-senator")["items"]
    monkeypatch.setattr(votehub, "PAGE_LIMIT", 2)

    def handler(request: httpx.Request) -> httpx.Response:
        poll_type = request.url.params.get("poll_type")
        offset = int(request.url.params.get("offset"))
        limit = int(request.url.params.get("limit"))
        if poll_type == "us-senator":
            calls.append(offset)
            return httpx.Response(200, json={"items": records[offset : offset + limit], "total": len(records)})
        return httpx.Response(200, json={"items": [], "total": 0})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await votehub.VoteHubPollSource()._payload(client)

    payload = asyncio.run(go())
    assert calls == [0, 2, 4]
    assert [record["id"] for record in payload] == [record["id"] for record in records]


def test_fetch_raises_when_the_endpoint_is_dead():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="down")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await votehub.VoteHubPollSource().fetch_polls([parse("TX SEN")], client)

    with pytest.raises(SourceUnavailable):
        asyncio.run(go())


@pytest.mark.parametrize("body", [[{"poll_type": "us-senator"}], {"items": "nope"}, {"total": 1}])
def test_fetch_rejects_unexpected_payload_shapes(body):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=body)

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await votehub.VoteHubPollSource()._payload(client)

    with pytest.raises(SourceUnavailable):
        asyncio.run(go())


def test_fetch_without_keys_does_not_call_the_api():
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        raise AssertionError("no request expected")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await votehub.VoteHubPollSource().fetch_polls([], client)

    assert asyncio.run(go()) == []


async def test_payload_cache_expires_and_html_is_source_unavailable(monkeypatch):
    hits = []
    mode = {"html": False}

    def handler(request: httpx.Request) -> httpx.Response:
        hits.append(request.url.params.get("poll_type"))
        if mode["html"]:
            return httpx.Response(200, text="<html>")
        return httpx.Response(200, json=_response(request.url.params.get("poll_type")))

    clock = [1000.0]
    monkeypatch.setattr(votehub.time, "monotonic", lambda: clock[0])
    source = votehub.VoteHubPollSource()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await source._payload(client)
        await source._payload(client)
        assert len(hits) == len(TYPES)
        clock[0] += source.CACHE_SECONDS
        await source._payload(client)
        assert len(hits) == 2 * len(TYPES)
        clock[0] += source.CACHE_SECONDS
        mode["html"] = True
        with pytest.raises(SourceUnavailable):
            await source._payload(client)
