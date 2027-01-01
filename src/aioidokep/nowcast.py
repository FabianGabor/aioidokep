"""Parser of the rain expected in the next hour (/nowcast/)."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from .exceptions import IdokepParseError
from .values import read_int_between, read_object, read_time

if TYPE_CHECKING:
    from .models import RainMinute

# Plausible limit of the unitless scale; values up to 127 were seen.
_MAX_INTENSITY = 1000


def parse_nowcast(content: str) -> list[RainMinute]:
    """Parse an object of Unix times and intensities, in the order of time."""
    minutes: list[RainMinute] = []
    for key, value in read_object(content).items():
        time = read_time(key)
        intensity = read_int_between(value, 0, _MAX_INTENSITY)
        # A minute that can't be read is left out, never counted as dry.
        if time is not None and intensity is not None:
            minutes.append(
                {"datetime": time.astimezone(dt.UTC), "intensity": intensity}
            )
    if not minutes:
        msg = "No rain forecast found in the API response"
        raise IdokepParseError(msg)
    return sorted(minutes, key=lambda minute: minute["datetime"])
