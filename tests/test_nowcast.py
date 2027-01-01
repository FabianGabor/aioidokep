"""Tests of the rain forecast of the next hour."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from aioidokep import IdokepParseError
from aioidokep.nowcast import parse_nowcast

_START = 1798708680


def test_parse_nowcast() -> None:
    """The minutes come in the order of time, in UTC."""
    content = json.dumps({str(_START + 60): 7, str(_START): 0})
    assert parse_nowcast(content) == [
        {"datetime": dt.datetime.fromtimestamp(_START, dt.UTC), "intensity": 0},
        {"datetime": dt.datetime.fromtimestamp(_START + 60, dt.UTC), "intensity": 7},
    ]


@pytest.mark.parametrize("value", [None, -1, 1001, 1.5, True, "eso"])
def test_unreadable_minute_is_left_out(value: object) -> None:
    """It is not counted as dry."""
    content = json.dumps({str(_START): value, str(_START + 60): "3"})
    assert [minute["intensity"] for minute in parse_nowcast(content)] == [3]


@pytest.mark.parametrize(
    "content",
    [
        "{}",
        '{"0": 5}',
        '{"radar": 5}',
        "[]",
        "",
        '{"error": {"message": "Latitude megadasa kotelezo!"}}',
    ],
)
def test_parse_nowcast_invalid(content: str) -> None:
    """Without a single minute there is no forecast."""
    with pytest.raises(IdokepParseError):
        parse_nowcast(content)
