"""Reports of values that Időkép added since the last release."""

from __future__ import annotations

import logging

LOGGER = logging.getLogger(__package__)
_reported: set[tuple[str, str]] = set()


def report_unknown(kind: str, value: str, text: str | None = None) -> None:
    """Log an unknown value once, so that somebody can report it, with its text."""
    if (kind, value) in _reported:
        return
    _reported.add((kind, value))
    LOGGER.warning(
        "Unknown Időkép %s %r%s, please report it at "
        "https://github.com/FabianGabor/aioidokep/issues",
        kind,
        value,
        f" ({text})" if text else "",
    )
