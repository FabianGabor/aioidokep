"""Parsers of the current weather and the forecast."""

from __future__ import annotations

import datetime as dt
import re
from typing import TYPE_CHECKING, Any

from .alerts import parse_alerts
from .conditions import map_condition, sky_title
from .exceptions import IdokepParseError
from .unknown import report_unknown
from .values import (
    read_coordinate,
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
        DayForecast,
        Forecast,
        HourlyForecast,
        SunTimes,
    )

# The phenomena of the days by the name of Időkép's icon, because the text is free
# wording. Only icons that were seen; "kod" and "nagymennyisegu_eso" ("Sok eső") are
# from the website, which uses the same names. Any other one is "general", never a
# guess from its text. A Mediterranean cyclone is known but fits none of the types: it
# is no front, and it may bring rain, snow or wind.
PHENOMENON_TYPES: dict[str, str] = {
    "hidegfront_eros_szel": "cold_front",
    "hidegfront_fejfajas": "cold_front",
    "kod": "fog",
    "mediterran_ciklon": "general",
    "melegfront_fejfajas": "warm_front",
    "nagymennyisegu_eso": "rain",
    "szeles_nap": "wind",
    "viharos_szel": "wind",
}
# The file name in an address, without the extension and the query.
_ICON_NAME = re.compile(r"^(?:[^?#]*/)?([^/?#.]*).*$", re.DOTALL)
# Plausible limit of the hourly forecast in km/h.
_MAX_WIND_SPEED = 300
_MAX_BEARING = 360
_MAX_PERCENT = 100


def _phenomenon_type(icon: str | None, description: str) -> str:
    """Return the type of a phenomenon by the address of its icon."""
    if icon is None:
        return "general"
    name = _ICON_NAME.sub(r"\1", icon)
    if (phenomenon := PHENOMENON_TYPES.get(name)) is None:
        report_unknown("phenomenon icon", name, description)
        return "general"
    return phenomenon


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


def _parse_day_forecast(today: dict[str, Any]) -> DayForecast | None:
    title = read_text(today.get("title"))
    # The paragraphs of the long text are kept as Időkép wrote them.
    raw = today.get("text")
    text = (raw.strip() or None) if isinstance(raw, str) else None
    if title is None and text is None:
        return None
    image = read_text(today.get("dress_image"))
    return {
        "title": title,
        "text": text,
        "author": read_text(today.get("author")),
        "updated": read_text(today.get("updated")),
        "dress_title": read_text(today.get("dress_title")),
        # It ends up in a picture of a dashboard: nothing but a secure address.
        "dress_image": image if image and image.startswith("https://") else None,
    }


def parse_forecast(content: str) -> Forecast:
    """Parse the hourly and the daily forecast (/weather/<location>/)."""
    payload = read_object(content)
    today = payload.get("today")
    if not isinstance(today, dict):
        today = {}
    location = read_text(today.get("city"))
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
                {
                    "date": day,
                    "type": _phenomenon_type(read_text(item.get("warn_icon")), text),
                    "description": text,
                }
            )
    if not hourly and not daily:
        msg = "No forecast found in the API response"
        raise IdokepParseError(msg)
    text = payload.get("forecast_text")
    latitude = read_coordinate(payload.get("latitude"), 90)
    longitude = read_coordinate(payload.get("longitude"), 180)
    if latitude is None or longitude is None:
        latitude = longitude = None
    return {
        "location_name": location,
        "short_forecast": read_text(text.get("front"))
        if isinstance(text, dict)
        else None,
        "hourly_forecast": hourly,
        "daily_forecast": daily,
        "daily_warnings": warnings,
        "sun_times": sun_times,
        "day_forecast": _parse_day_forecast(today),
        "latitude": latitude,
        "longitude": longitude,
    }
