"""Parsers of the current weather and the forecast."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

from .alerts import parse_alerts
from .conditions import map_condition, sky_title
from .exceptions import IdokepParseError
from .values import (
    read_int_between,
    read_object,
    read_objects,
    read_temperature,
    read_text,
    read_time,
)

if TYPE_CHECKING:
    from .models import (
        CurrentWeather,
        DailyForecast,
        DailyWarning,
        Forecast,
        HourlyForecast,
        SunTimes,
    )

# The first one that a text contains counts, so "jégeső" comes before "eső".
ALERT_TYPE_MAP: dict[str, str] = {
    "ónos eső": "freezing_rain",
    "ónosesőre": "freezing_rain",
    "vihar": "storm",
    "zivatar": "thunderstorm",
    "szél": "wind",
    "hófúvás": "blowing_snow",
    "hó": "snow",
    "havazás": "snow",
    "jégeső": "hail",
    "fagyott eső": "freezing_rain",
    "eső": "rain",
    "köd": "fog",
    "hőség": "heat",
    "hideg": "cold",
    "fagy": "frost",
}
# Checked before ALERT_TYPE_MAP: "Hidegfront erős széllel" is a front, not wind.
_DAILY_WARNING_TYPES: tuple[tuple[str, str], ...] = (
    ("hidegfront", "cold_front"),
    ("melegfront", "warm_front"),
    ("szeles", "wind"),
    ("havazás", "snow"),
)
# Plausible limit of the hourly forecast in km/h.
_MAX_WIND_SPEED = 300
_MAX_BEARING = 360
_MAX_PERCENT = 100


def _alert_type(description: str) -> str:
    lowered = description.lower()
    for hungarian, english in ALERT_TYPE_MAP.items():
        if hungarian in lowered:
            return english
    return "general"


def _warning_type(description: str) -> str:
    lowered = description.lower()
    for hungarian, english in _DAILY_WARNING_TYPES:
        if hungarian in lowered:
            return english
    return _alert_type(description)


def parse_current(content: str) -> CurrentWeather:
    """Parse the current weather and the alerts (/current_weather/<location>/)."""
    payload = read_object(content)
    if (temperature := read_temperature(payload.get("temp"))) is None:
        msg = "No current temperature found in the API response"
        raise IdokepParseError(msg)
    title = sky_title(payload)
    return {
        "temperature": temperature,
        "condition": map_condition(title),
        # Written like on the website.
        "condition_hu": title[:1].upper() + title[1:] if title else None,
        "alerts": parse_alerts(payload.get("alert")),
    }


def _parse_hour(item: dict[str, Any]) -> HourlyForecast | None:
    if (time := read_time(item.get("time"))) is None:
        return None
    bearing = read_int_between(item.get("wind_direction"), 0, _MAX_BEARING)
    return {
        # In UTC, because Python can't tell the hour apart that repeats in October.
        "datetime": time.astimezone(dt.UTC),
        "temperature": read_temperature(item.get("temp")),
        "condition": map_condition(sky_title(item)),
        "precipitation_probability": read_int_between(
            item.get("rain_percentage"), 0, _MAX_PERCENT
        ),
        # The API names no unit; it is km/h, see the project memory of ha-idokep-hu.
        # Its "rain" is not used, because it contradicts the weather of the same hour.
        "wind_speed": read_int_between(item.get("wind_speed"), 0, _MAX_WIND_SPEED),
        "wind_bearing": None if bearing is None else bearing % _MAX_BEARING,
    }


def parse_forecast(content: str) -> Forecast:
    """Parse the hourly and the daily forecast (/weather/<location>/)."""
    payload = read_object(content)
    today = payload.get("today")
    location = read_text(today.get("city")) if isinstance(today, dict) else None
    if location is None:
        msg = "No location found in the API response"
        raise IdokepParseError(msg)
    hourly = [
        hour
        for item in read_objects(payload.get("next_hours"))
        if (hour := _parse_hour(item)) is not None
    ]
    daily: list[DailyForecast] = []
    warnings: list[DailyWarning] = []
    sun_times: dict[str, SunTimes] = {}
    for item in read_objects(payload.get("next_days")):
        if (time := read_time(item.get("time"))) is None:
            continue
        day = time.date().isoformat()
        daily.append(
            {
                "datetime": day,
                "temperature": read_temperature(item.get("temp_max")),
                "templow": read_temperature(item.get("temp_min")),
                "condition": map_condition(sky_title(item)),
            }
        )
        sun_times[day] = {
            "sunrise": read_time(item.get("sunrise")),
            "sunset": read_time(item.get("sunset")),
        }
        if text := read_text(item.get("warn_text")):
            warnings.append(
                {"date": day, "type": _warning_type(text), "description": text}
            )
    if not hourly and not daily:
        msg = "No forecast found in the API response"
        raise IdokepParseError(msg)
    text = payload.get("forecast_text")
    return {
        "location_name": location,
        "short_forecast": read_text(text.get("front"))
        if isinstance(text, dict)
        else None,
        "hourly_forecast": hourly,
        "daily_forecast": daily,
        "daily_warnings": warnings,
        "sun_times": sun_times,
    }
