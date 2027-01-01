"""Async client for the weather data of Időkép (idokep.hu)."""

from .alerts import ALERT_LEVELS, API_ALERT_LEVELS, API_ALERT_TYPES
from .client import IdokepClient
from .conditions import CONDITIONS, map_condition
from .exceptions import (
    IdokepConnectionError,
    IdokepError,
    IdokepLocationNotFoundError,
    IdokepParseError,
    IdokepRateLimitError,
    IdokepStationNotFoundError,
)
from .locations import (
    canonical_location,
    location_matches,
    normalize_location,
    resolved_location,
)
from .models import (
    Alert,
    AlertLevels,
    Alerts,
    CurrentWeather,
    DailyForecast,
    DailyWarning,
    DayForecast,
    Forecast,
    HourlyForecast,
    Observation,
    RainMinute,
    Station,
    StationData,
    StationIdentity,
    SunTimes,
)
from .station import MAX_MEASUREMENT_AGE
from .values import BUDAPEST_TZ
from .website import location_page_url, station_page_url

__all__ = [
    "ALERT_LEVELS",
    "API_ALERT_LEVELS",
    "API_ALERT_TYPES",
    "BUDAPEST_TZ",
    "CONDITIONS",
    "MAX_MEASUREMENT_AGE",
    "Alert",
    "AlertLevels",
    "Alerts",
    "CurrentWeather",
    "DailyForecast",
    "DailyWarning",
    "DayForecast",
    "Forecast",
    "HourlyForecast",
    "IdokepClient",
    "IdokepConnectionError",
    "IdokepError",
    "IdokepLocationNotFoundError",
    "IdokepParseError",
    "IdokepRateLimitError",
    "IdokepStationNotFoundError",
    "Observation",
    "RainMinute",
    "Station",
    "StationData",
    "StationIdentity",
    "SunTimes",
    "canonical_location",
    "location_matches",
    "location_page_url",
    "map_condition",
    "normalize_location",
    "resolved_location",
    "station_page_url",
]
