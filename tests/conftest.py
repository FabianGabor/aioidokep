"""Shared helpers of the tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Time the fixtures were captured (Europe/Budapest is UTC+1 in December).
FROZEN_TIME = "2026-12-18T16:30:00+00:00"


def load_fixture(name: str) -> str:
    """Return the content of a fixture file."""
    return (Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8")


def change(content: str, **changes: Any) -> str:
    """Return a JSON response with other top-level values."""
    return json.dumps({**json.loads(content), **changes})
