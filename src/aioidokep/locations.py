"""Names of the places as Időkép knows them."""

from __future__ import annotations

import re

from .values import fold

_BUDAPEST_DISTRICTS: tuple[str, ...] = (
    *("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"),
    *("XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI", "XXII"),
    "XXIII",
)
_BUDAPEST_DISTRICT_RE = re.compile(
    r"(?:budapest,? )?(\d{1,2}|[ivx]+)(?:\. ?| )ker(?:\.|ulet)?"
)


def canonical_location(text: str) -> str:
    """
    Return the place name in the form Időkép resolves.

    Budapest districts have their own data, but only under "Budapest XI. ker"; any
    other spelling (e.g. "Budapest XI. kerület") is unknown.
    """
    if match := _BUDAPEST_DISTRICT_RE.fullmatch(fold(text)):
        number = match.group(1).upper()
        if number.isdecimal() and 1 <= int(number) <= len(_BUDAPEST_DISTRICTS):
            number = _BUDAPEST_DISTRICTS[int(number) - 1]
        if number in _BUDAPEST_DISTRICTS:
            return f"Budapest {number}. ker"
    return text.strip()


def normalize_location(text: str) -> str:
    """Normalize a place name for comparison."""
    return fold(canonical_location(text))


def location_matches(requested: str, resolved: str | None) -> bool:
    """Return True if both names mean the same place."""
    req = normalize_location(requested)
    return bool(req and resolved and req == normalize_location(resolved))


def resolved_location(requested: str, city: str) -> str:
    """
    Return the name of the place the API served for the request.

    For a district the API returns the district's own data, but "Budapest" as its
    name. That is not a fallback: an unknown place is an error in the API.
    """
    canonical = canonical_location(requested)
    districts = {f"Budapest {number}. ker" for number in _BUDAPEST_DISTRICTS}
    if canonical in districts and fold(city) == "budapest":
        return canonical
    return city
