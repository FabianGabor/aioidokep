"""Parser of the private weather stations."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

from .exceptions import IdokepParseError, IdokepStationNotFoundError
from .values import read_object, read_time

if TYPE_CHECKING:
    from .models import Station

# Station fields of the API: our name and the plausible range. The units are °C, hPa,
# degrees, m/s, %, mm/h and mm.
STATION_FIELDS: dict[str, tuple[str, float, float]] = {
    "hom": ("temperature", -60, 60),
    "p": ("pressure", 850, 1100),
    "szelirany": ("wind_bearing", 0, 360),
    "szelero": ("wind_speed", 0, 120),
    "szellokes": ("wind_gust", 0, 120),
    "rh": ("humidity", 0, 100),
    "csap1": ("precipitation_intensity", 0, 1000),
    "csap24": ("precipitation_24h", 0, 1000),
}
# Older measurements are not current any more; stations report every few minutes.
MAX_MEASUREMENT_AGE = dt.timedelta(hours=1)
_MAX_CLOCK_DRIFT = dt.timedelta(minutes=10)


def _measured_at(record: Any, now: dt.datetime) -> dt.datetime | None:
    """Return the time of a station record, None if it has no believable one."""
    time = read_time(record.get("timestamp")) if isinstance(record, dict) else None
    if time is None or time > now + _MAX_CLOCK_DRIFT:
        return None
    return time.astimezone(dt.UTC)


def _measurement(value: Any, low: float, high: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    # NaN and the infinities are never in the range.
    return value if low <= value <= high else None


def parse_station(content: str, now: dt.datetime | None = None) -> Station:
    """
    Parse a user's weather station (/station_measurements/).

    A record may lack some values, so the newest one of each field is returned
    unless it is too old. "measured_at" is the time of the newest record of any age.
    """
    payload = read_object(content)
    station_id = payload.get("id")
    if isinstance(station_id, bool) or not isinstance(station_id, int | str | None):
        msg = "Unreadable station ID in the API response"
        raise IdokepParseError(msg)
    if "id" not in payload:
        msg = "No station found in the API response"
        raise IdokepParseError(msg)
    # Időkép answers an unknown user with an empty ID.
    if station_id is None or not (text := str(station_id).strip()):
        msg = "The user has no weather station"
        raise IdokepStationNotFoundError(msg)
    records = payload.get("data")
    if not isinstance(records, list):
        msg = "No measurements found in the API response"
        raise IdokepParseError(msg)
    current = now or dt.datetime.now(dt.UTC)
    dated = sorted(
        (
            (measured_at, record)
            for record in records
            if (measured_at := _measured_at(record, current)) is not None
        ),
        key=lambda item: item[0],
    )
    measurements: dict[str, float] = {}
    times: dict[str, dt.datetime] = {}
    for measured_at, record in dated:
        if current - measured_at > MAX_MEASUREMENT_AGE:
            continue
        for field, (name, low, high) in STATION_FIELDS.items():
            if (value := _measurement(record.get(field), low, high)) is not None:
                measurements[name] = value
                times[name] = measured_at
    place = payload.get("helyseg")
    return {
        "station_id": text,
        "place": place.strip() if isinstance(place, str) else "",
        "measured_at": dated[-1][0] if dated else None,
        "measurements": measurements,
        "times": times,
    }
