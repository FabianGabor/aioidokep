"""Parser of the alerts, which come with the current weather."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .unknown import report_unknown
from .values import read_int_between, read_text

if TYPE_CHECKING:
    from .models import Alert, AlertLevels, Alerts

ALERT_LEVELS: tuple[str, ...] = ("yellow", "orange", "red")
# Alert types of the API and their English names (the levels are 0-3).
API_ALERT_TYPES: dict[str, str] = {
    "zivatar": "thunderstorm",
    "szel": "wind",
    "eso": "rain",
    "onoseso": "freezing_rain",
    "hofuvas": "blowing_snow",
    "ho": "snow",
    "kod": "fog",
    "fagy": "frost",
    "meleg": "heat",
}
# Időkép lists the other types only for the day.
_CURRENT_ALERT_TYPES = frozenset(
    {"thunderstorm", "wind", "rain", "freezing_rain", "blowing_snow"}
)
API_ALERT_LEVELS: tuple[str, ...] = ("none", *ALERT_LEVELS)
# For describing one of several alerts, because Időkép has one sentence for all.
_ALERT_LEVEL_NAMES = ("", "Sárga", "Narancs", "Piros")
_ALERT_NAMES: dict[str, str] = {
    "thunderstorm": "zivatar",
    "wind": "szél",
    "rain": "eső",
    "freezing_rain": "ónos eső",
    "blowing_snow": "hófúvás",
    "snow": "havazás",
    "fog": "köd",
    "frost": "fagy",
    "heat": "hőség",
}


def _alert_code(entry: Any) -> str | None:
    """Return the type of an alert as the API calls it, None if unreadable."""
    code = entry.get("type") if isinstance(entry, dict) else None
    if not isinstance(code, str):
        return None
    if code not in API_ALERT_TYPES:
        report_unknown("alert type", code)
    return code


def _expected_periods(alert_type: str) -> set[str]:
    """Return the periods for which Időkép gives the level of a type."""
    return {"now", "today"} if alert_type in _CURRENT_ALERT_TYPES else {"today"}


def _combined_alert_level(alert_type: str, periods: dict[str, int]) -> AlertLevels:
    names = {period: API_ALERT_LEVELS[level] for period, level in periods.items()}
    highest = max(periods.values())
    return {
        "level": API_ALERT_LEVELS[highest]
        if highest or _expected_periods(alert_type) <= set(names)
        else None,
        "now": names.get("now"),
        "today": names.get("today"),
    }


def _active_alerts(levels: dict[str, int], text: str | None) -> list[Alert]:
    """Return the alerts by the level of each type code, the most severe first."""
    active = sorted(
        ((code, level) for code, level in levels.items() if level),
        key=lambda item: -item[1],
    )
    alerts: list[Alert] = []
    for code, level in active:
        alert_type = API_ALERT_TYPES.get(code, "general")
        description = f"{_ALERT_LEVEL_NAMES[level]} figyelmeztetés"
        if name := _ALERT_NAMES.get(alert_type):
            description += f": {name}"
        if text and len(active) == 1:
            description = text
        alerts.append(
            {
                "level": API_ALERT_LEVELS[level],
                "type": alert_type,
                "description": description,
            }
        )
    return alerts


def parse_alerts(alert: Any) -> Alerts | None:
    """
    Return the alerts of the API, None if there is nothing usable.

    Every type has a "now" and a "today" level. Időkép lists some types only for
    today; a level that is missing or unreadable is None, never "none". The overall
    level is the higher one, and only "none" if every expected level is known.
    """
    if not isinstance(alert, dict):
        return None
    periods: dict[str, dict[str, int]] = {}
    complete = True
    for period in ("now", "today"):
        entries = alert.get(period)
        for entry in entries if isinstance(entries, list) else []:
            code = _alert_code(entry)
            level = read_int_between(entry.get("level"), 0, 3) if code else None
            if code is None or level is None:
                complete = False
                continue
            known = periods.setdefault(code, {})
            known[period] = max(level, known.get(period, 0))
    levels = {
        alert_type: _combined_alert_level(alert_type, periods[code])
        for code, alert_type in API_ALERT_TYPES.items()
        if code in periods
    }
    if not periods:
        return None
    text = read_text(alert.get("text"))
    return {
        "alert_levels": levels,
        "alerts": _active_alerts(
            {code: max(known.values()) for code, known in periods.items()}, text
        ),
        "alert_text": text,
        "alerts_complete": complete
        and all(
            _expected_periods(alert_type) <= set(periods.get(code, ()))
            for code, alert_type in API_ALERT_TYPES.items()
        ),
    }
