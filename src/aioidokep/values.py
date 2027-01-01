"""Readers of the values in the JSON responses; anything unusable is None."""

from __future__ import annotations

import datetime as dt
import json
import unicodedata
from typing import Any
from zoneinfo import ZoneInfo

from .exceptions import IdokepLocationNotFoundError, IdokepParseError

BUDAPEST_TZ = ZoneInfo("Europe/Budapest")
# Plausible limit of a temperature in °C, in both directions.
_MAX_TEMPERATURE = 60
# Anything earlier is not a time but a missing value, usually 0.
_EARLIEST_TIME = dt.datetime(2020, 1, 1, tzinfo=dt.UTC)


def fold(text: str) -> str:
    """Return the text without accents, case and repeated whitespace."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(stripped.casefold().split())


def read_object(content: str) -> dict[str, Any]:
    """Return the JSON object of an API response; errors come with HTTP 200."""
    try:
        payload = json.loads(content)
    except ValueError as err:
        msg = "The API response is not valid JSON"
        raise IdokepParseError(msg) from err
    if not isinstance(payload, dict):
        msg = "The API response is not an object"
        raise IdokepParseError(msg)
    if (error := payload.get("error")) is not None:
        message = error.get("message") if isinstance(error, dict) else error
        msg = f"The API returned an error: {message}"
        # "Nincs ilyen város!", also without accents.
        if fold(str(message)).startswith("nincs ilyen varos"):
            raise IdokepLocationNotFoundError(msg)
        raise IdokepParseError(msg)
    return payload


def read_int(value: Any) -> int | None:
    """Return an integer the API sent as a number or as a string."""
    if isinstance(value, bool) or not isinstance(value, int | str):
        return None
    try:
        return int(value)
    except ValueError:
        return None


def read_int_between(value: Any, low: int, high: int) -> int | None:
    """Return an integer in the plausible range."""
    number = read_int(value)
    return number if number is not None and low <= number <= high else None


def read_temperature(value: Any) -> float | None:
    """Return a temperature; they are whole numbers, but nothing guarantees that."""
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        number = float(value)
    except ValueError, OverflowError:
        return None
    # NaN and the infinities are never in the range.
    if not -_MAX_TEMPERATURE <= number <= _MAX_TEMPERATURE:
        return None
    return int(number) if number.is_integer() else number


def read_coordinate(value: Any, limit: float) -> float | None:
    """Return a latitude or longitude, None unless it is within the limit."""
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        number = float(value)
    except ValueError, OverflowError:
        return None
    # NaN and the infinities are never in the range.
    return number if -limit <= number <= limit else None


def read_text(value: Any) -> str | None:
    """Return a text with single spaces, None if there is none."""
    return (" ".join(value.split()) or None) if isinstance(value, str) else None


def read_time(value: Any) -> dt.datetime | None:
    """Return a Unix time of the API in Hungarian time, None if it can't be one."""
    if (timestamp := read_int(value)) is None:
        return None
    try:
        time = dt.datetime.fromtimestamp(timestamp, BUDAPEST_TZ)
    except OverflowError, OSError, ValueError:
        return None
    return time if time >= _EARLIEST_TIME else None


def read_objects(value: Any) -> list[dict[str, Any]]:
    """Return the objects of a list; anything else is left out."""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]
