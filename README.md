# aioidokep

Async Python client for the weather data of [Időkép](https://www.idokep.hu/) in Hungary: current weather, alerts, hourly and daily forecast, and the measurements of private weather stations. It also downloads the observations and the radar of Hungary. It reads the JSON API of Időkép's Android app and ready-made files of the website, and never parses web pages.

It is made for the [Időkép integration of Home Assistant](https://github.com/FabianGabor/ha-idokep-hu), but has no dependency on Home Assistant.

> This is an unofficial project, not affiliated with Időkép. The API is undocumented and can change at any time. The data belongs to Időkép; follow its [terms](https://www.idokep.hu/aszf).

## Usage

Python 3.14 or newer.

```sh
pip install aioidokep
```

```python
import asyncio

import aiohttp

from aioidokep import IdokepClient, IdokepError


async def main() -> None:
    async with aiohttp.ClientSession() as session:
        client = IdokepClient(session)
        try:
            current = await client.get_current("Budapest")
            forecast = await client.get_forecast("Budapest XI. kerület")
        except IdokepError as err:
            print(f"No data: {err}")
            return
        print(current["temperature"], current["condition_hu"])
        for day in forecast["daily_forecast"]:
            print(day["datetime"], day["templow"], day["temperature"])


asyncio.run(main())
```

| Method | Returns |
| --- | --- |
| `get_current(location)` | temperature, weather and alert levels (`CurrentWeather`) |
| `get_forecast(location)` | about 36 hours, 21 days, phenomena, sunrise and sunset, the written forecast of the day with what to wear, and the coordinates (`Forecast`) |
| `get_nowcast(latitude, longitude)` | rain expected in the next hour, minute by minute, on a scale without a unit (`RainMinute`) |
| `get_station(user)` | the newest measurements of a user's station (`Station`) |
| `get_observations()` | observations on the map in the last hour or so (`Observation`) |
| `get_radar_image()` | the latest radar image, as the bytes of a JPEG file |
| `get_radar_video()` | the radar video, as the bytes of an MP4 file |

The results are typed dictionaries. `condition` uses the weather conditions of Home Assistant (`sunny`, `rainy`, …), `condition_hu` the words of Időkép. A clear night is `sunny` too (Időkép calls both „derült”); use the sun times to tell them apart.

Responses may be cached for 5 minutes, so don't ask more often.

`location_page_url()` and `station_page_url()` return links to the website for people to open. The website refuses its files without a browser's user agent, so the last three methods send one; the API gets the user agent of your session.

## Errors

All are subclasses of `IdokepError`:

- `IdokepConnectionError`: no connection, timeout or HTTP error. `IdokepRateLimitError` (HTTP 429) has the seconds to wait in `retry_after`.
- `IdokepParseError`: the response lacks the required data. `IdokepLocationNotFoundError` and `IdokepStationNotFoundError` are for unknown names.

## What is unknown stays unknown

A missing or implausible value is `None`, never an estimate. In particular:

- An unreadable alert level is `None`, not `"none"`, and a type without any readable level is missing from `alert_levels`. If nothing is readable, `alerts` is `None`; `alerts_complete` tells whether "no alert" can be claimed.
- An unknown icon code gives no condition and is logged once.
- The API has no usable amount of precipitation, only its chance per hour. Its hourly `rain` is just 0 or 1 and contradicts the weather of the same hour, so it is left out.
- For an unknown place the API returns an error, but it calls every district "Budapest". `resolved_location()` gives the right name.

## Versions

Versions follow [Semantic Versioning](https://semver.org/). Until 1.0.0 a minor version may contain breaking changes, so pin the version. Betas are published as pre-releases (`0.2.0b1`), which `pip` installs only on request: `pip install --pre aioidokep`.

## Development

Pull requests go to the `dev` branch.

```sh
uv sync --locked
uv run --locked ruff check . && uv run --locked ruff format --check .
uv run --locked mypy --strict src
uv run --locked pytest --cov=aioidokep
```
