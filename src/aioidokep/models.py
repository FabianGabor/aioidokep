"""Typed responses of the API."""

from __future__ import annotations

from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    import datetime as dt


class HourlyForecast(TypedDict):
    """Forecast of one hour, with its beginning in UTC."""

    datetime: dt.datetime
    temperature: float | None
    condition: str | None
    precipitation_probability: int | None
    wind_speed: int | None
    wind_bearing: int | None


class DailyForecast(TypedDict):
    """Forecast of one day; the datetime is the date in Hungary (ISO)."""

    datetime: str
    temperature: float | None
    templow: float | None
    condition: str | None


class DailyWarning(TypedDict):
    """A phenomenon expected on a day, e.g. fog or a cold front."""

    date: str
    type: str
    description: str


class SunTimes(TypedDict):
    """Sunrise and sunset of a day."""

    sunrise: dt.datetime | None
    sunset: dt.datetime | None


class AlertLevels(TypedDict):
    """Levels of an alert type; None is unknown, "none" is no alert."""

    level: str | None
    now: str | None
    today: str | None


class Alert(TypedDict):
    """An active alert."""

    level: str
    type: str
    description: str


class Alerts(TypedDict):
    """Everything the API tells about the alerts."""

    alert_levels: dict[str, AlertLevels]
    alerts: list[Alert]
    # The sentence of Időkép about all alerts together.
    alert_text: str | None
    # False if a level is missing or unreadable, so "no alert" can't be claimed.
    alerts_complete: bool


class CurrentWeather(TypedDict):
    """Response of /current_weather/."""

    temperature: float
    condition: str | None
    condition_hu: str | None
    alerts: Alerts | None


class DayForecast(TypedDict):
    """Written forecast of the current day, every text as Időkép words it."""

    title: str | None
    text: str | None
    author: str | None
    # Relative wording, e.g. "ma 08:20".
    updated: str | None
    # What to wear, and the address of the picture that goes with it.
    dress_title: str | None
    dress_image: str | None


class RainMinute(TypedDict):
    """Rain expected in one minute, beginning at the time in UTC."""

    datetime: dt.datetime
    # Időkép's own scale without a unit; 0 is no rain.
    intensity: int


class Forecast(TypedDict):
    """Response of /weather/; an empty list means that the part is missing."""

    location_name: str
    short_forecast: str | None
    hourly_forecast: list[HourlyForecast]
    daily_forecast: list[DailyForecast]
    daily_warnings: list[DailyWarning]
    # By date (ISO).
    sun_times: dict[str, SunTimes]
    # None if there is neither a title nor a text.
    day_forecast: DayForecast | None
    # Of the location; both are None unless both are usable.
    latitude: float | None
    longitude: float | None


class StationIdentity(TypedDict):
    """Identity of a weather station."""

    station_id: str
    place: str


class StationData(TypedDict):
    """Measurements of a weather station."""

    measured_at: dt.datetime | None
    measurements: dict[str, float]
    times: dict[str, dt.datetime]


class Station(StationIdentity, StationData):
    """Response of /station_measurements/."""


class Observation(TypedDict):
    """An observation on the map of Időkép."""

    # Only for recognizing the next observation of the same observer.
    observer: str
    latitude: float
    longitude: float
    observed_at: dt.datetime
    place: str
    description: str
    temperature: float | None
    icon_url: str | None
