"""Async client for the API of Időkép's Android app and the files of its website."""

from __future__ import annotations

import asyncio
import datetime as dt
import math
from contextlib import asynccontextmanager
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING
from urllib.parse import quote

import aiohttp
from yarl import URL

from .exceptions import (
    IdokepConnectionError,
    IdokepError,
    IdokepLocationNotFoundError,
    IdokepParseError,
    IdokepRateLimitError,
)
from .locations import canonical_location
from .nowcast import parse_nowcast
from .station import STATION_FIELDS, parse_station
from .weather import parse_current, parse_forecast
from .website import (
    OBSERVATIONS_URL,
    RADAR_IMAGE_URL,
    RADAR_VIDEO_URL,
    WEBSITE_HEADERS,
    parse_observations,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Mapping

    from .models import (
        CurrentWeather,
        Forecast,
        Observation,
        RainMinute,
        Station,
    )

API_URL = "https://androidapi.idokep.hu/api"
_REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=20, connect=10)
_HTTP_TOO_MANY_REQUESTS = 429
_MAX_LATITUDE = 90
_MAX_LONGITUDE = 180


def _retry_after(headers: Mapping[str, str]) -> float | None:
    """Return the seconds to wait; the header is a number or a date."""
    value = headers.get("Retry-After", "")
    try:
        delay = float(value)
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
        except TypeError, ValueError, OverflowError:
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=dt.UTC)
        delay = (retry_at - dt.datetime.now(dt.UTC)).total_seconds()
    return max(delay, 0.0) if math.isfinite(delay) else None


@asynccontextmanager
async def _request(
    session: aiohttp.ClientSession,
    url: str | URL,
    headers: Mapping[str, str] | None = None,
) -> AsyncGenerator[aiohttp.ClientResponse]:
    """
    Download something from Időkép with the errors of this library.

    Reading the response inside of the context is covered as well.
    """
    try:
        async with session.get(
            url, headers=headers, timeout=_REQUEST_TIMEOUT
        ) as response:
            if response.status == _HTTP_TOO_MANY_REQUESTS:
                raise IdokepRateLimitError(_retry_after(response.headers))
            response.raise_for_status()
            yield response
    except TimeoutError as err:
        msg = f"Timeout fetching {url}"
        raise IdokepConnectionError(msg) from err
    except UnicodeDecodeError as err:
        msg = f"Invalid text encoding in the response of {url}"
        raise IdokepConnectionError(msg) from err
    except aiohttp.ClientError as err:
        msg = f"Error fetching {url}: {err}"
        raise IdokepConnectionError(msg) from err


async def _parse[C, T](url: str, content: C, parse: Callable[[C], T]) -> T:
    """Parse a response outside of the event loop."""
    try:
        return await asyncio.to_thread(parse, content)
    except IdokepError:
        raise
    except Exception as err:
        # Unexpected content can make the parser fail in unforeseen ways.
        msg = f"Unexpected content of {url}: {err!r}"
        raise IdokepParseError(msg) from err


class IdokepClient:
    """
    Fetch the weather of any location in Hungary.

    Timeouts, HTTP and encoding errors are IdokepConnectionErrors, unusable content
    is an IdokepParseError; both are IdokepErrors. The responses may be cached for 5
    minutes, so there is no use in asking more often.
    """

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Initialize with a session, which the caller has to close."""
        self._session = session

    async def get_current(self, location: str) -> CurrentWeather:
        """Return the current weather and the alerts."""
        return await self._get(self._url("current_weather", location), parse_current)

    async def get_forecast(self, location: str) -> Forecast:
        """Return the hourly and the daily forecast."""
        return await self._get(self._url("weather", location), parse_forecast)

    async def get_nowcast(self, latitude: float, longitude: float) -> list[RainMinute]:
        """
        Return the rain expected in the next hour, minute by minute.

        The API takes coordinates only, e.g. those of a forecast. Outside of the
        covered area it answers with zeros too.
        """
        # Also false for NaN and the infinities.
        # A boolean is an integer to Python, but no coordinate.
        if (
            isinstance(latitude, bool)
            or isinstance(longitude, bool)
            or not (abs(latitude) <= _MAX_LATITUDE and abs(longitude) <= _MAX_LONGITUDE)
        ):
            msg = f"Not coordinates: {latitude!r}, {longitude!r}"
            raise IdokepLocationNotFoundError(msg)
        url = f"{API_URL}/nowcast/?latitude={latitude:.4f}&longitude={longitude:.4f}"
        return await self._get(url, parse_nowcast)

    async def get_station(self, user: str) -> Station:
        """Return the measurements of a user's weather station in the last day."""
        # The API really expects the parameters without a question mark.
        url = (
            f"{API_URL}/station_measurements/"
            f"&user={quote(user, safe='')}&fields={','.join(STATION_FIELDS)}"
        )
        return await self._get(url, parse_station)

    async def get_observations(self) -> list[Observation]:
        """Return the observations of the last hour or so on the map of Hungary."""
        content = await self._get_file(OBSERVATIONS_URL)
        return await _parse(OBSERVATIONS_URL, content, parse_observations)

    async def get_radar_image(self) -> bytes:
        """Return the latest radar image of Hungary (JPEG)."""
        return await self._get_file(RADAR_IMAGE_URL)

    async def get_radar_video(self) -> bytes:
        """Return the radar video of the last hours (MP4)."""
        return await self._get_file(RADAR_VIDEO_URL)

    @staticmethod
    def _url(module: str, location: str) -> str:
        name = canonical_location(location)
        # These would be another address, not a name.
        if name in {"", ".", ".."}:
            msg = f"Not a location: {location!r}"
            raise IdokepLocationNotFoundError(msg)
        return f"{API_URL}/{module}/{quote(name, safe='')}/"

    async def _get[T](self, url: str, parse: Callable[[str], T]) -> T:
        # Already encoded: yarl would turn an escaped "&" into a separator.
        async with _request(self._session, URL(url, encoded=True)) as response:
            content = await response.text()
        return await _parse(url, content, parse)

    async def _get_file(self, url: str) -> bytes:
        async with _request(self._session, url, headers=WEBSITE_HEADERS) as response:
            return await response.read()
