"""Tests of the HTTP client against a local server."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from unittest.mock import Mock

import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from freezegun import freeze_time

from aioidokep import (
    IdokepClient,
    IdokepConnectionError,
    IdokepError,
    IdokepLocationNotFoundError,
    IdokepParseError,
    IdokepRateLimitError,
    IdokepStationNotFoundError,
    request,
)
from aioidokep import client as client_module

from .conftest import FROZEN_TIME, load_fixture


class Api:
    """A stand-in for the server of Időkép."""

    def __init__(self) -> None:
        """Answer with an empty object."""
        self.response: dict[str, object] = {"text": "{}"}
        self.delay = 0.0
        self.paths: list[str] = []

    async def handle(self, request: web.Request) -> web.Response:
        """Serve the response that the test set."""
        self.paths.append(request.raw_path)
        await asyncio.sleep(self.delay)
        return web.Response(**self.response)


@pytest.fixture
async def api(monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[Api]:
    """Serve the API locally."""
    api = Api()
    app = web.Application()
    app.router.add_get("/{path:.*}", api.handle)
    async with TestServer(app) as server:
        monkeypatch.setattr(client_module, "API_URL", str(server.make_url("/api")))
        yield api


@pytest.fixture
async def client() -> AsyncGenerator[IdokepClient]:
    """Return a client with its own session."""
    async with aiohttp.ClientSession() as session:
        yield IdokepClient(session)


async def test_get_current(api: Api, client: IdokepClient) -> None:
    """The location is a single, percent-encoded path segment."""
    api.response = {"text": load_fixture("current_budapest.json")}
    assert (await client.get_current(" Pécs "))["alerts"] is not None
    await client.get_current("a/../b?c&d")
    await client.get_current("Budapest XI. kerület")
    assert api.paths == [
        "/api/current_weather/P%C3%A9cs/",
        "/api/current_weather/a%2F..%2Fb%3Fc%26d/",
        "/api/current_weather/Budapest%20XI.%20ker/",
    ]


async def test_get_forecast(api: Api, client: IdokepClient) -> None:
    """The hours and the days come from one response."""
    api.response = {"text": load_fixture("forecast_budapest.json")}
    forecast = await client.get_forecast("Budapest")
    assert (len(forecast["hourly_forecast"]), len(forecast["daily_forecast"])) == (
        37,
        21,
    )
    assert api.paths == ["/api/weather/Budapest/"]


async def test_get_station(api: Api, client: IdokepClient) -> None:
    """The user name can't add parameters or leave the path."""
    api.response = {"text": '{"id": "1", "helyseg": "Pécs", "data": []}'}
    assert (await client.get_station("a/b&c=é"))["place"] == "Pécs"
    [path] = api.paths
    assert path == (
        "/api/station_measurements/&user=a%2Fb%26c%3D%C3%A9"
        "&fields=hom,p,szelirany,szelero,szellokes,rh,csap1,csap24"
    )


async def test_not_found(api: Api, client: IdokepClient) -> None:
    """Unknown names are errors of their own."""
    api.response = {"text": '{"error": {"message": "Nincs ilyen város!"}}'}
    with pytest.raises(IdokepLocationNotFoundError):
        await client.get_forecast("Nincsilyen")
    api.response = {"text": '{"id": "", "data": []}'}
    with pytest.raises(IdokepStationNotFoundError):
        await client.get_station("nincsilyen")


@pytest.mark.parametrize("location", ["", "  ", ".", ".."])
async def test_empty_location(api: Api, client: IdokepClient, location: str) -> None:
    """Such a name must not lead to another address."""
    with pytest.raises(IdokepLocationNotFoundError):
        await client.get_current(location)
    assert api.paths == []


async def test_request_headers(api: Api) -> None:
    """Other files of Időkép can be downloaded with the same errors."""
    async with aiohttp.ClientSession() as session:
        async with request(
            session, f"{client_module.API_URL}/x", {"User-Agent": "teszt"}
        ) as response:
            assert response.request_info.headers["User-Agent"] == "teszt"
        api.response = {"status": 403}
        with pytest.raises(IdokepConnectionError):
            async with request(session, f"{client_module.API_URL}/x"):
                pass


async def test_unforeseen_parser_failure(
    api: Api, client: IdokepClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Callers only have to handle the errors of the library."""
    monkeypatch.setattr(client_module, "parse_current", Mock(side_effect=TypeError))
    with pytest.raises(IdokepParseError, match="TypeError"):
        await client.get_current("Budapest")


@pytest.mark.parametrize(
    ("headers", "retry_after"),
    [
        ({"Retry-After": "120"}, 120.0),
        ({"Retry-After": "-5"}, 0.0),
        ({"Retry-After": "Fri, 18 Dec 2026 17:00:00 GMT"}, 1800.0),
        ({"Retry-After": "Fri, 18 Dec 2026 16:00:00 GMT"}, 0.0),
        ({"Retry-After": "Fri, 18 Dec 2026 17:00:00 -0000"}, 1800.0),
        ({"Retry-After": "soon"}, None),
        ({"Retry-After": "nan"}, None),
        ({"Retry-After": "inf"}, None),
        ({}, None),
    ],
)
async def test_rate_limited(
    api: Api,
    client: IdokepClient,
    headers: dict[str, str],
    retry_after: float | None,
) -> None:
    """HTTP 429 carries the time to wait."""
    api.response = {"status": 429, "headers": headers}
    with (
        freeze_time(FROZEN_TIME, real_asyncio=True),
        pytest.raises(IdokepRateLimitError) as error,
    ):
        await client.get_current("Budapest")
    assert error.value.retry_after == retry_after


@pytest.mark.parametrize(
    "response",
    [
        {"status": 500},
        {"status": 404},
        {"body": b"\xff", "headers": {"Content-Type": "text/html; charset=utf-8"}},
    ],
)
async def test_bad_responses(
    api: Api, client: IdokepClient, response: dict[str, object]
) -> None:
    """HTTP errors and undecodable texts are connection errors."""
    api.response = response
    with pytest.raises(IdokepConnectionError):
        await client.get_current("Budapest")


async def test_unreachable(
    api: Api, client: IdokepClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A slow server and a refused connection are connection errors."""
    api.delay = 1
    monkeypatch.setattr(
        client_module, "_REQUEST_TIMEOUT", aiohttp.ClientTimeout(total=0.05)
    )
    with pytest.raises(IdokepConnectionError, match="Timeout"):
        await client.get_current("Budapest")
    monkeypatch.setattr(client_module, "API_URL", "http://127.0.0.1:1/api")
    with pytest.raises(IdokepError, match="Error fetching"):
        await client.get_current("Budapest")
