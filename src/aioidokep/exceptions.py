"""Errors of the Időkép API client."""

from __future__ import annotations


class IdokepError(Exception):
    """Base of every error of this library."""


class IdokepConnectionError(IdokepError):
    """Időkép could not be reached or returned an HTTP error."""


class IdokepRateLimitError(IdokepConnectionError):
    """Időkép asked us to slow down (HTTP 429)."""

    def __init__(self, retry_after: float | None) -> None:
        """Initialize with the server provided Retry-After (seconds)."""
        super().__init__(f"Rate limited by Időkép (retry after {retry_after}s)")
        self.retry_after = retry_after


class IdokepParseError(IdokepError):
    """A response does not contain the expected data."""


class IdokepLocationNotFoundError(IdokepParseError):
    """Időkép does not know the location."""


class IdokepStationNotFoundError(IdokepParseError):
    """The user has no weather station."""
