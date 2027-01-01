"""The weather in the words of Időkép and its conditions."""

from __future__ import annotations

from typing import Any

from .unknown import report_unknown
from .values import read_text

CONDITION_MAP: dict[str, str] = {
    "napos": "sunny",
    "derült": "sunny",
    "borult": "cloudy",
    "erősen felhős": "cloudy",
    "közepesen felhős": "partlycloudy",
    "gyengén felhős": "partlycloudy",
    "száraz zivatar": "lightning",
    "villámlás": "lightning",
    "zivatar": "lightning-rainy",
    "zápor": "rainy",
    "szitálás": "rainy",
    "gyenge eső": "rainy",
    "eső": "rainy",
    "eső viharos széllel": "rainy",
    "köd": "fog",
    "ködös": "fog",
    "ködszitálás": "fog",
    "párás": "fog",
    "pára": "fog",
    "porvihar": "exceptional",
    "erős eső": "pouring",
    "intenzív eső": "pouring",
    "jégeső": "hail",
    "havazás": "snowy",
    "intenzív havazás": "snowy",
    "hószállingózás": "snowy",
    "hófúvás": "snowy",
    "hófúvás havazással": "snowy",
    "hózápor": "snowy",
    "hózivatar": "snowy",
    "havas eső": "snowy-rainy",
    "fagyott eső": "snowy-rainy",
    "ónos eső": "snowy-rainy",
    "szeles": "windy",
}
# The weather of the icon codes, copied from the script of Időkép's own map
# (idokepterkep.min.js, 2026-12-29). The current weather of the API is only a code.
# Nothing here is a guess: a code that Időkép doesn't list stays unknown.
SKY_TITLES: dict[str, str] = {
    "010": "derült",
    "011": "pára",
    "021": "gyengén felhős",
    "022": "közepesen felhős",
    "023": "erősen felhős",
    "030": "borult",
    "040": "ködszitálás",
    "041": "szitálás",
    "042": "gyenge eső",
    "043": "eső",
    "044": "intenzív eső",
    "050": "havas eső",
    "051": "havas eső",
    "052": "ónos eső",
    "053": "fagyott eső",
    "061": "hószállingózás",
    "062": "havazás",
    "063": "intenzív havazás",
    "064": "hófúvás",
    "065": "hófúvás",
    "080": "zápor",
    "081": "zápor",
    "082": "hózápor",
    "083": "hózápor",
    "088": "jégeső",
    "090": "zivatar",
    "091": "zivatar",
    "092": "száraz zivatar",
    "093": "jégeső",
    "095": "hózivatar",
    "099": "jégeső",
    "100": "köd",
    "101": "porvihar",
}
# Night icons and their daytime pairs, from the same script. It has no pair for 002,
# which the map's observations call "derült".
_NIGHT_SKIES: dict[str, str] = {
    "002": "010",
    "300": "100",
    "310": "010",
    "311": "011",
    "321": "021",
    "322": "022",
    "323": "023",
    "330": "030",
    "340": "040",
    "341": "041",
    "342": "042",
    "343": "043",
    "351": "051",
    "352": "052",
    "361": "061",
    "362": "062",
    "363": "063",
    "364": "064",
    "365": "065",
    "381": "081",
    "383": "083",
    "388": "088",
    "390": "090",
    "392": "092",
    "395": "095",
    "399": "099",
}
SKY_TITLES |= {night: SKY_TITLES[day] for night, day in _NIGHT_SKIES.items()}
CONDITIONS: tuple[str, ...] = tuple(sorted(set(CONDITION_MAP.values())))


def map_condition(text: str | None) -> str | None:
    """Map an Időkép (Hungarian) condition text to a Home Assistant condition."""
    if not text:
        return None
    key = " ".join(text.split()).lower()
    if (condition := CONDITION_MAP.get(key)) is not None:
        return condition
    report_unknown("weather condition", key)
    return None


def sky_title(item: dict[str, Any]) -> str | None:
    """Return the weather in the words of Időkép, None for an unknown code."""
    if title := read_text(item.get("sky_title")):
        return title
    if not (code := str(item.get("sky") or "").strip()):
        return None
    if (title := SKY_TITLES.get(code)) is None:
        report_unknown("sky code", code)
    return title
