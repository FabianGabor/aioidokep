"""Tests for the files of Időkép's website."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from aioidokep import (
    IdokepParseError,
    location_page_url,
    station_page_url,
    website,
)
from aioidokep.website import parse_observations

from .conftest import load_fixture


def test_page_urls() -> None:
    """Names are a single, percent-encoded path segment."""
    assert location_page_url("a/b") == "https://www.idokep.hu/idojaras/a%2Fb"
    assert station_page_url("a/b") == "https://www.idokep.hu/automata/a%2Fb"
    assert location_page_url("Budapest 11. kerület").endswith("/Budapest%20XI.%20ker")


def test_file_addresses() -> None:
    """The tests of the client replace the addresses, so check them here."""
    assert website.OBSERVATIONS_URL == (
        "https://www.idokep.hu/terkep/hu/idokep_data.json"
    )
    assert website.RADAR_IMAGE_URL == "https://www.idokep.hu/radar/radar0.jpg"
    assert website.RADAR_VIDEO_URL == "https://cdn.idokep.hu/radar/radar.mp4"


def test_parse_observations() -> None:
    """Observations keep the place and the weather, not the photo."""
    budapest, szolnok, szeged = parse_observations(
        load_fixture("observations.json").encode()
    )
    assert budapest["place"] == "Budapest XII.ker - Krisztinaváros"
    assert budapest["description"] == "gyengén felhős"
    assert budapest["temperature"] is None
    assert budapest["observed_at"] == dt.datetime.fromtimestamp(1797610000, dt.UTC)
    assert budapest["icon_url"].endswith("/assets/forecastIcons/321.svg")
    assert szolnok["description"] == "borult"
    assert szolnok["temperature"] == 4.8
    # The clear night icon only exists as a map icon.
    assert szeged["icon_url"].endswith("/images/idokep/ikon58/002.png")


def test_parse_observations_skips_unreadable_items() -> None:
    """One bad item does not hide the others."""
    items = json.loads(load_fixture("observations.json"))
    items[0]["tip"] = "borult"
    del items[1]["eszaki"]
    items[2]["ikon"] = "../x"
    items.append({**items[2], "eszaki": 200})
    result = parse_observations(json.dumps(items).encode())
    assert [item["place"] for item in result] == ["Szeged"]
    assert result[0]["icon_url"] is None


@pytest.mark.parametrize("content", [b"<html>", b"{}", b'[{"tip": "x"}]'])
def test_parse_observations_invalid(content: bytes) -> None:
    """Unusable data is an error, not an empty map."""
    with pytest.raises(IdokepParseError):
        parse_observations(content)


def _observation(**changes: object) -> dict:
    item = json.loads(load_fixture("observations.json"))[1]
    [observation] = parse_observations(json.dumps([{**item, **changes}]).encode())
    return observation


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("-4.8&deg;C", -4.8),
        ("4,8 °C", 4.8),
        ("0°C", 0),
        ("999°C", None),
        ("-61°C", None),
    ],
)
def test_observation_temperature(text: str, expected: float | None) -> None:
    """An implausible temperature is unknown, the observation stays."""
    observation = _observation(tip=f"borult, {text}<br>Szolnok, 17:10 (x)")
    assert observation["temperature"] == expected
    assert observation["description"] == "borult"


@pytest.mark.parametrize(
    ("code", "path"),
    [
        ("043", "/assets/forecastIcons/043.svg"),
        ("044", "/assets/forecastIcons/043.svg"),
        ("364", "/assets/forecastIcons/064.svg"),
        ("300", "/images/idokep/ikon58/300.png"),
    ],
)
def test_observation_icon(code: str, path: str) -> None:
    """Codes without a forecast icon use a similar one or that of the map."""
    assert _observation(ikon=code)["icon_url"] == f"https://www.idokep.hu{path}"


@pytest.mark.parametrize(
    "changes", [{"eszaki": 90.1}, {"keleti": 180.1}, {"keleti": -180.1}]
)
def test_observation_outside_of_the_world(changes: dict) -> None:
    """Impossible coordinates are not shown anywhere."""
    with pytest.raises(IdokepParseError):
        _observation(**changes)
