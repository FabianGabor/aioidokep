"""Tests for the pure parsers."""

from __future__ import annotations

import datetime as dt
import json
import logging

import pytest

from aioidokep import (
    IdokepLocationNotFoundError,
    IdokepParseError,
    IdokepStationNotFoundError,
    unknown,
)
from aioidokep.alerts import API_ALERT_TYPES
from aioidokep.conditions import SKY_TITLES, map_condition
from aioidokep.locations import canonical_location, location_matches, resolved_location
from aioidokep.station import STATION_FIELDS, parse_station
from aioidokep.weather import parse_current, parse_forecast

from .conftest import FROZEN_TIME, change, load_fixture


def _forecast(**changes: object) -> str:
    return change(load_fixture("forecast_budapest.json"), **changes)


def test_parse_current_fixture() -> None:
    """The code of the sky becomes the text of Időkép and a condition."""
    current = parse_current(load_fixture("current_budapest.json"))
    assert current["temperature"] == 7
    assert current["condition"] == "cloudy"
    assert current["condition_hu"] == "Erősen felhős"


@pytest.mark.parametrize(
    ("sky", "condition", "text"),
    [
        ("010", "sunny", "Derült"),
        ("310", "sunny", "Derült"),
        ("002", "sunny", "Derült"),
        ("300", "fog", "Köd"),
        ("390", "lightning-rainy", "Zivatar"),
        ("052", "snowy-rainy", "Ónos eső"),
        ("777", None, None),
        ("", None, None),
        (None, None, None),
        (10, None, None),
    ],
)
def test_sky_codes(sky: object, condition: str | None, text: str | None) -> None:
    """Night codes mean the same as by day; other codes are not guessed."""
    current = parse_current(json.dumps({"sky": sky, "temp": "-3"}))
    assert current["temperature"] == -3
    assert (current["condition"], current["condition_hu"]) == (condition, text)


def test_unknown_sky_is_logged_once(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The code is needed for extending the table."""
    monkeypatch.setattr(unknown, "_reported", set())
    for _ in range(2):
        parse_current('{"sky": "888", "temp": 1}')
    assert caplog.text.count("Unknown Időkép sky code '888'") == 1


def test_every_sky_has_a_condition() -> None:
    """The table only contains texts that map to a condition."""
    assert all(map_condition(title) for title in SKY_TITLES.values())


@pytest.mark.parametrize(
    ("temp", "expected"), [(9.0, 9), ("9.0", 9), (-0.5, -0.5), ("0", 0)]
)
def test_parse_decimal_temperature(temp: object, expected: float) -> None:
    """A decimal number must not make everything unavailable."""
    assert parse_current(json.dumps({"temp": temp}))["temperature"] == expected


@pytest.mark.parametrize("temp", [None, "", "x", True, 99, "-61", "nan", 10**400])
def test_parse_current_without_temperature(temp: object) -> None:
    """A missing or implausible temperature is an error."""
    with pytest.raises(IdokepParseError, match="temperature"):
        parse_current(json.dumps({"sky": "010", "temp": temp}))


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("<html>", "not valid JSON"),
        ("", "not valid JSON"),
        ("[]", "not an object"),
        ('{"error": "karbantartás"}', "karbantartás"),
    ],
)
def test_parse_invalid_response(content: str, message: str) -> None:
    """Errors come with HTTP 200."""
    for parse in (parse_current, parse_forecast):
        with pytest.raises(IdokepParseError, match=message) as error:
            parse(content)
        assert not isinstance(error.value, IdokepLocationNotFoundError)


@pytest.mark.parametrize("message", ["Nincs ilyen város!", "Nincs ilyen varos!"])
def test_unknown_location(message: str) -> None:
    """The two endpoints spell the error differently."""
    with pytest.raises(IdokepLocationNotFoundError):
        parse_current(json.dumps({"error": {"message": message}}))


def test_parse_forecast_fixture() -> None:
    """Hours, days, phenomena and sun times are read from one response."""
    forecast = parse_forecast(load_fixture("forecast_budapest.json"))
    assert forecast["location_name"] == "Budapest"
    assert forecast["short_forecast"] == "Melegfronti tünetek jelentkezhetnek"
    assert forecast["hourly_forecast"][1] == {
        "datetime": dt.datetime(2026, 12, 18, 17, tzinfo=dt.UTC),
        "temperature": 7,
        "condition": "cloudy",
        "precipitation_probability": 0,
        "wind_speed": 13,
        "wind_bearing": 190,
    }
    days = [day["datetime"] for day in forecast["daily_forecast"]]
    assert (days[0], days[-1], len(days)) == ("2026-12-18", "2027-01-07", 21)
    assert forecast["daily_forecast"][3] == {
        "datetime": "2026-12-21",
        "temperature": 11,
        "templow": 10,
        "condition": "rainy",
    }
    assert forecast["daily_warnings"][3] == {
        "date": "2026-12-21",
        "type": "cold_front",
        "description": "Hidegfront",
    }
    sun = forecast["sun_times"]["2026-12-18"]
    assert sun["sunset"].isoformat() == "2026-12-18T15:53:00+01:00"


def test_parse_forecast_skips_bad_values() -> None:
    """A bad value is left out, an item without a time as well."""
    hours = [
        "x",
        {"temp": "5"},
        {"time": "9" * 30, "temp": "5"},
        {
            "time": 1797609600,
            "temp": "ötven",
            "sky": "888",
            "rain_percentage": "101",
            "wind_speed": "301",
            "wind_direction": "361",
        },
        {
            "time": "1797613200",
            "sky": "030",
            "rain_percentage": 0,
            "wind_speed": "0",
            "wind_direction": "360",
        },
    ]
    forecast = parse_forecast(
        _forecast(next_hours=hours, next_days=None, forecast_text=None)
    )
    bad, calm = forecast["hourly_forecast"]
    assert set(bad.values()) == {
        dt.datetime(2026, 12, 18, 16, tzinfo=dt.UTC),
        None,
    }
    assert calm == {
        "datetime": dt.datetime(2026, 12, 18, 17, tzinfo=dt.UTC),
        "temperature": None,
        "condition": "cloudy",
        "precipitation_probability": 0,
        "wind_speed": 0,
        "wind_bearing": 0,
    }
    assert forecast["daily_forecast"] == []
    assert forecast["short_forecast"] is None


@pytest.mark.parametrize("time", [0, "0", -1, 1577836799])
def test_parse_forecast_ignores_impossible_times(time: object) -> None:
    """A missing time sent as 0 must not become a day or an hour of 1970."""
    payload = json.loads(load_fixture("forecast_budapest.json"))
    broken = {
        part: [{**payload[part][0], "time": time}, *payload[part][1:]]
        for part in ("next_hours", "next_days")
    }
    forecast = parse_forecast(_forecast(**broken))
    days = [day["datetime"] for day in forecast["daily_forecast"]]
    assert days[0] == "2026-12-19"
    assert len(days) == len(payload["next_days"]) - 1
    assert set(forecast["sun_times"]) == set(days)
    assert min(w["date"] for w in forecast["daily_warnings"]) >= days[0]
    assert len(forecast["hourly_forecast"]) == len(payload["next_hours"]) - 1


def test_parse_forecast_unknown_sun_times() -> None:
    """An impossible sunrise is unknown, but its day stays."""
    days = [{"time": "1797548400", "sunrise": "0", "sunset": 1577836800}]
    sun = parse_forecast(_forecast(next_days=days))["sun_times"]["2026-12-18"]
    assert sun["sunrise"] is None
    assert sun["sunset"] == dt.datetime(2020, 1, 1, tzinfo=dt.UTC)


def test_parse_forecast_repeated_hour() -> None:
    """The hour repeated when summer time ends is a different time."""
    hours = [{"time": 1792886400 + 3600 * n, "temp": n} for n in range(2)]
    forecast = parse_forecast(_forecast(next_hours=hours))["hourly_forecast"]
    first, second = (hour["datetime"] for hour in forecast)
    assert second - first == dt.timedelta(hours=1)
    assert [hour["datetime"].isoformat() for hour in forecast] == [
        "2026-10-25T00:00:00+00:00",
        "2026-10-25T01:00:00+00:00",
    ]


@pytest.mark.parametrize(
    "changes",
    [
        {"next_hours": [], "next_days": {}},
        {"next_hours": None, "next_days": [{"day": "1"}]},
        {"today": None},
        {"today": {"city": " "}},
    ],
)
def test_parse_forecast_invalid(changes: dict) -> None:
    """Without a forecast or the name of the place nothing is used."""
    with pytest.raises(IdokepParseError):
        parse_forecast(_forecast(**changes))


ICONS = "https://androidapi.idokep.hu/images/elore3/figyikonok"


def _phenomenon_type(icon: object, text: str) -> str:
    days = [{"time": "1797548400", "warn_icon": icon, "warn_text": f" {text} "}]
    [warning] = parse_forecast(_forecast(next_days=days))["daily_warnings"]
    assert (warning["date"], warning["description"]) == ("2026-12-18", text)
    return warning["type"]


@pytest.mark.parametrize(
    ("icon", "text", "expected"),
    [
        (f"{ICONS}/hidegfront_eros_szel.png", "Hidegfront erős széllel", "cold_front"),
        (f"{ICONS}/hidegfront_fejfajas.png", "Hidegfront", "cold_front"),
        (f"{ICONS}/melegfront_fejfajas.png", "Melegfront", "warm_front"),
        (f"{ICONS}/szeles_nap.png", "Szeles nap", "wind"),
        (f"{ICONS}/viharos_szel.png", "Viharos szél", "wind"),
        (f"{ICONS}/kod.png", "Köd", "fog"),
        (f"{ICONS}/nagymennyisegu_eso.png", "Sok eső", "rain"),
        # Only the name counts, not the wording, the place or the format.
        ("/assets/alertIcons/szeles_nap.svg?v=2", "Jégeső", "wind"),
        ("szeles_nap", "Szeles nap", "wind"),
    ],
)
def test_phenomenon_types(icon: str, text: str, expected: str) -> None:
    """Phenomena are typed by the icon of Időkép."""
    assert _phenomenon_type(icon, text) == expected


def test_phenomenon_without_own_type_is_known(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A cyclone has no type of its own, but users needn't report it."""
    monkeypatch.setattr(unknown, "_reported", set())
    icon = f"{ICONS}/mediterran_ciklon.png"
    assert _phenomenon_type(icon, "Mediterrán ciklon") == "general"
    assert not caplog.records


@pytest.mark.parametrize("icon", [None, "", 5, ["szeles_nap.png"]])
def test_phenomenon_without_icon(
    icon: object, caplog: pytest.LogCaptureFixture
) -> None:
    """The type isn't guessed from the text."""
    assert _phenomenon_type(icon, "Szeles nap") == "general"
    assert not caplog.records


@pytest.mark.parametrize(
    "icon", [f"{ICONS}/jegeso.png", f"{ICONS}/", "https://[x/a.png"]
)
def test_phenomenon_with_unknown_icon(
    icon: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """An unknown icon is reported once, with the text that belongs to it."""
    monkeypatch.setattr(unknown, "_reported", set())
    assert _phenomenon_type(icon, "Jégeső") == "general"
    assert _phenomenon_type(icon, "Szeles nap") == "general"
    [record] = caplog.records
    assert "(Jégeső)" in record.getMessage()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Napos", "sunny"),
        ("  Erősen   felhős ", "cloudy"),
        ("ZÁPOR", "rainy"),
        ("", None),
        (None, None),
    ],
)
def test_map_condition(text: str | None, expected: str | None) -> None:
    """Hungarian texts map case and whitespace insensitively."""
    assert map_condition(text) == expected


def test_map_condition_unknown_warns_once(caplog: pytest.LogCaptureFixture) -> None:
    """Unknown conditions return None and are only logged once."""
    unknown._reported.discard(("weather condition", "ufo"))
    with caplog.at_level(logging.WARNING):
        assert map_condition("UFO") is None
        assert map_condition("ufo") is None
    assert caplog.text.count("Unknown Időkép weather condition") == 1


@pytest.mark.parametrize(
    ("requested", "resolved", "expected"),
    [
        ("Budapest", "Budapest", True),
        ("pecs", "Pécs", True),
        ("Budapest XI. kerület", "Budapest XI. ker", True),
        ("Budapest XI. ker", "Budapest XII. ker", False),
        ("Budapest XI. kerület", "Budapest", False),
        ("Budapest", "Budapest XI. ker", False),
        ("Budapest 24. kerület", "Budapest", False),
        ("Budapest Nemletezo", "Budapest", False),
        ("Budapest", None, False),
        ("Bud", "Budapest", False),
        ("Gyor", "Budapest", False),
        ("   ", "Budapest", False),
    ],
)
def test_location_matches(
    requested: str, resolved: str | None, *, expected: bool
) -> None:
    """Different spellings match, different places don't."""
    assert location_matches(requested, resolved) is expected


@pytest.mark.parametrize(
    ("requested", "city", "expected"),
    [
        ("pecs", "Pécs", "Pécs"),
        ("XI. kerület", "Budapest", "Budapest XI. ker"),
        ("Budapest XI. ker", "Szeged", "Szeged"),
        ("Budapest 24. kerület", "Budapest", "Budapest"),
        ("Budapest", "Budapest", "Budapest"),
        ("Bugac", "Budapest", "Budapest"),
    ],
)
def test_resolved_location(requested: str, city: str, expected: str) -> None:
    """Only the districts are known under another name than the city."""
    assert resolved_location(requested, city) == expected


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("Budapest XI. ker", "Budapest XI. ker"),
        ("budapest xi kerület", "Budapest XI. ker"),
        ("Budapest, XI. Ker.", "Budapest XI. ker"),
        ("Budapest 11.kerulet", "Budapest XI. ker"),
        ("XXIII. kerület", "Budapest XXIII. ker"),
        ("Budapest 1. kerület", "Budapest I. ker"),
        ("Budapest 0. kerület", "Budapest 0. kerület"),
        ("Budapest 24. kerület", "Budapest 24. kerület"),
        ("Budapest IIX. kerület", "Budapest IIX. kerület"),
        ("Budapest", "Budapest"),
        (" Kerkakutas ", "Kerkakutas"),
    ],
)
def test_canonical_location(location: str, expected: str) -> None:
    """Every spelling of a Budapest district maps to the name Időkép resolves."""
    assert canonical_location(location) == expected


def _alerts(now: object, today: object, text: object = "") -> str:
    return json.dumps({"temp": 1, "alert": {"now": now, "today": today, "text": text}})


def _levels(content: str) -> dict:
    return parse_current(content)["alerts"]["alert_levels"]


def test_parse_alert_levels_fixture() -> None:
    """All types are read; those listed only for today have no current level."""
    levels = _levels(load_fixture("current_budapest.json"))
    assert set(levels) == set(API_ALERT_TYPES.values())
    assert levels["fog"] == {"level": "yellow", "now": None, "today": "yellow"}
    assert levels["wind"] == {"level": "none", "now": "none", "today": "none"}


@pytest.mark.parametrize(
    ("now", "today", "expected"),
    [
        (1, 3, {"level": "red", "now": "yellow", "today": "red"}),
        (2, 0, {"level": "orange", "now": "orange", "today": "none"}),
        ("1", "2", {"level": "orange", "now": "yellow", "today": "orange"}),
        # Unreadable levels must not look like "no alert".
        (0, 4, {"level": None, "now": "none", "today": None}),
        (0, None, {"level": None, "now": "none", "today": None}),
        (2, "magas", {"level": "orange", "now": "orange", "today": None}),
        (-1, 0, {"level": None, "now": None, "today": "none"}),
        (4, 0, {"level": None, "now": None, "today": "none"}),
        (True, 1, {"level": "yellow", "now": None, "today": "yellow"}),
        (1.5, 1, {"level": "yellow", "now": None, "today": "yellow"}),
    ],
)
def test_parse_alert_levels_combines_periods(
    now: object, today: object, expected: dict
) -> None:
    """The higher level counts; unreadable levels are unknown."""
    content = _alerts(
        [{"type": "szel", "level": now}], [{"type": "szel", "level": today}]
    )
    assert _levels(content) == {"wind": expected}


@pytest.mark.parametrize("now", [None, [], [{"type": "ho", "level": 0}]])
def test_parse_alert_levels_without_current_level(now: object) -> None:
    """Only types that never have a current level are "none" without it."""
    today = [{"type": "szel", "level": 0}, {"type": "kod", "level": 0}]
    levels = _levels(_alerts(now, today))
    assert levels["wind"]["level"] is None
    assert levels["fog"]["level"] == "none"


def test_parse_alert_levels_skips_odd_entries(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Odd entries are skipped, unknown types are logged once, duplicates merged."""
    monkeypatch.setattr(unknown, "_reported", set())
    content = _alerts(
        None,
        [
            "x",
            {"level": 1},
            {"type": ["szel"], "level": 1},
            {"type": "homokvihar", "level": 3},
            {"type": "homokvihar", "level": 3},
            {"type": "eso", "level": 2},
            {"type": "eso", "level": 1},
        ],
    )
    alerts = parse_current(content)["alerts"]
    assert alerts["alert_levels"] == {
        "rain": {"level": "orange", "now": None, "today": "orange"}
    }
    # An alert of an unknown type is still an alert.
    assert [(a["level"], a["type"], a["description"]) for a in alerts["alerts"]] == [
        ("red", "general", "Piros figyelmeztetés"),
        ("orange", "rain", "Narancs figyelmeztetés: eső"),
    ]
    assert not alerts["alerts_complete"]
    assert caplog.text.count("homokvihar") == 1


def test_alert_does_not_make_a_missing_level_known() -> None:
    """The current level may be higher than the known one of the day."""
    today = [{"type": code, "level": 0} for code in API_ALERT_TYPES]
    now = today[:5]
    windy = [*today, {"type": "szel", "level": 1}]
    without_wind = [item for item in now if item["type"] != "szel"]
    assert parse_current(_alerts(now, windy))["alerts"]["alerts_complete"]
    assert not parse_current(_alerts(without_wind, windy))["alerts"]["alerts_complete"]


def test_alert_text_describes_a_single_alert() -> None:
    """The sentence of Időkép is about all alerts, so it is only used for one."""
    today = [{"type": code, "level": 0} for code in API_ALERT_TYPES]
    now = today[:5]
    calm = parse_current(_alerts(now, today, " "))["alerts"]
    assert calm["alerts"] == []
    assert calm["alert_text"] is None
    assert calm["alerts_complete"]

    # The same type now and today is one alert.
    windy = [{"type": "szel", "level": 2}]
    one = parse_current(_alerts(now + windy, today + windy, "Vihar  jön"))["alerts"]
    assert [a["description"] for a in one["alerts"]] == ["Vihar jön"]
    unnamed = parse_current(_alerts(now + windy, today, None))["alerts"]
    assert [a["description"] for a in unnamed["alerts"]] == [
        "Narancs figyelmeztetés: szél"
    ]


@pytest.mark.parametrize(
    "alert",
    [None, [], {}, {"now": [], "today": []}, {"today": [{"type": "szel"}]}],
)
def test_parse_current_without_alerts(alert: object) -> None:
    """Without any usable level the alerts are missing, not calm."""
    assert parse_current(json.dumps({"temp": 1, "alert": alert}))["alerts"] is None


NOW = dt.datetime.fromisoformat(FROZEN_TIME)
RECORD = {
    "hom": 1.46,
    "p": 1032.45,
    "szelirany": 130,
    "szelero": 2.5,
    "szellokes": 5,
    "rh": 90.9,
    "csap1": 0,
    "csap24": 0.45,
}


def _record(minutes_ago: float = 1, **values: object) -> dict[str, object]:
    timestamp = int((NOW - dt.timedelta(minutes=minutes_ago)).timestamp())
    return {"timestamp": timestamp, **values}


def _station(*records: object, **values: object) -> str:
    return json.dumps(
        {"id": "159260", "helyseg": "Csesztreg", "data": list(records), **values}
    )


def test_parse_station() -> None:
    """The newest value of each field is used, whatever the order."""
    station = parse_station(
        _station(
            _record(2, hom=2.0),
            _record(30, **RECORD),
            _record(5, hom=9.0, rh=80),
        ),
        NOW,
    )
    assert station["station_id"] == "159260"
    assert station["place"] == "Csesztreg"
    assert station["measured_at"] == NOW - dt.timedelta(minutes=2)
    assert set(station["measurements"]) == {
        name for name, _, _ in STATION_FIELDS.values()
    }
    assert station["measurements"]["temperature"] == 2.0
    assert station["measurements"]["humidity"] == 80
    assert station["measurements"]["precipitation_intensity"] == 0
    assert station["times"]["temperature"] == NOW - dt.timedelta(minutes=2)
    assert station["times"]["humidity"] == NOW - dt.timedelta(minutes=5)


@pytest.mark.parametrize(("minutes", "fresh"), [(60, True), (61, False)])
def test_parse_station_offline(minutes: int, *, fresh: bool) -> None:
    """Old values are dropped, but the time of the last record is kept."""
    station = parse_station(_station(_record(minutes, hom=1)), NOW)
    assert bool(station["measurements"]) is fresh
    assert station["measured_at"] == NOW - dt.timedelta(minutes=minutes)


@pytest.mark.parametrize(
    "value",
    [None, "1", True, float("nan"), float("inf"), -999, 60.1, 10**400],
)
def test_parse_station_ignores_implausible_values(value: object) -> None:
    """A broken value does not replace the last good one."""
    station = parse_station(_station(_record(5, hom=3), _record(1, hom=value)), NOW)
    assert station["measurements"] == {"temperature": 3}


@pytest.mark.parametrize(
    "record",
    [
        "x",
        None,
        {"hom": 1},
        {"timestamp": None, "hom": 1},
        {"timestamp": "ma", "hom": 1},
        {"timestamp": 10**20, "hom": 1},
        {"timestamp": 0, "hom": 1},
        _record(-11, hom=1),
    ],
)
def test_parse_station_ignores_undated_records(record: object) -> None:
    """Records without a believable time are not used."""
    station = parse_station(_station(record), NOW)
    assert station["measurements"] == {}
    assert station["measured_at"] is None


def test_parse_station_tolerates_a_fast_clock_and_text_timestamps() -> None:
    """The clock of the stations is not always exact."""
    record = _record(-5, hom=1)
    record["timestamp"] = str(record["timestamp"])
    station = parse_station(_station(record, id=7, helyseg=None), NOW)
    assert station["measurements"] == {"temperature": 1}
    assert (station["station_id"], station["place"]) == ("7", "")


@pytest.mark.parametrize(
    ("content", "error"),
    [
        (_station(id=""), IdokepStationNotFoundError),
        (_station(id=None), IdokepStationNotFoundError),
        (_station(data=None), IdokepParseError),
        (_station(id=False), IdokepParseError),
        ('{"data": []}', IdokepParseError),
        ("<html>", IdokepParseError),
    ],
)
def test_parse_station_invalid(content: str, error: type[Exception]) -> None:
    """Unknown users and unreadable responses are errors."""
    with pytest.raises(error) as raised:
        parse_station(content, NOW)
    assert type(raised.value) is error


def test_parse_day_forecast() -> None:
    """The texts are kept as they are, missing ones are None."""
    forecast = parse_forecast(
        _forecast(
            today={
                "city": "Budapest",
                "title": "Esős nap",
                "text": " Eső  várható.\n\nEstig.\n",
                "updated": "ma 08:20",
                "dress_title": "Esernyő",
                "dress_image": "https://androidapi.idokep.hu/a.png",
            }
        )
    )
    assert forecast["day_forecast"] == {
        "title": "Esős nap",
        "text": "Eső  várható.\n\nEstig.",
        "author": None,
        "updated": "ma 08:20",
        "dress_title": "Esernyő",
        "dress_image": "https://androidapi.idokep.hu/a.png",
    }


@pytest.mark.parametrize("image", ["http://x/a.png", "javascript:alert(1)", "", 5])
def test_parse_day_forecast_refuses_odd_picture(image: object) -> None:
    """Only a secure address can be a picture."""
    today = {"city": "Budapest", "title": "Cím", "dress_image": image}
    day = parse_forecast(_forecast(today=today))["day_forecast"]
    assert day is not None
    assert day["dress_image"] is None


def test_parse_day_forecast_missing() -> None:
    """Without a title and a text there is nothing to show."""
    today = {"city": "Budapest", "dress_title": "Esernyő"}
    assert parse_forecast(_forecast(today=today))["day_forecast"] is None


def test_parse_coordinates() -> None:
    """The coordinates of the location come with the forecast."""
    forecast = parse_forecast(_forecast())
    assert (forecast["latitude"], forecast["longitude"]) == (47.4984, 19.0405)


@pytest.mark.parametrize("value", [None, True, "nan", 91, "észak", [47]])
def test_parse_unusable_coordinates(value: object) -> None:
    """Half a pair of coordinates is useless."""
    forecast = parse_forecast(_forecast(latitude=value))
    assert (forecast["latitude"], forecast["longitude"]) == (None, None)
