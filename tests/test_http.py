"""Tests of the size limit of HTTP answers."""

from datetime import date

import aiohttp
import pytest
from aiohttp import web

from elec_tariffs import (
    ContractKind,
    GasProfile,
    OpenMeteoClient,
    PrvgClient,
    PrvgFormatError,
    RteOfficialTempoClient,
    RtePublicTempoClient,
    TempoFormatError,
    TrvClient,
    TrvFormatError,
    WeatherFormatError,
)
from elec_tariffs.sources import _http
from elec_tariffs.sources.tempo import CALENDAR_PATH, TOKEN_PATH

from .conftest import FakeServer

LIMIT = 200
TOO_MUCH = "x" * (LIMIT + 1)


@pytest.fixture(autouse=True)
def small_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_http, "MAX_BODY", LIMIT)


async def test_an_answer_at_the_limit_is_read(
    session: aiohttp.ClientSession, server: FakeServer
) -> None:
    server.text("GET", "/a", "x" * LIMIT)
    async with session.get(f"{server.url}/a") as response:
        assert await _http.read_body(response) == b"x" * LIMIT


async def test_a_longer_answer_is_refused(
    session: aiohttp.ClientSession, server: FakeServer
) -> None:
    server.text("GET", "/a", TOO_MUCH)
    async with session.get(f"{server.url}/a") as response:
        with pytest.raises(_http.BodyTooLargeError):
            await _http.read_body(response)


async def test_an_answer_without_a_length_stops_at_the_limit(
    session: aiohttp.ClientSession, server: FakeServer
) -> None:
    async def stream(request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse()
        response.enable_chunked_encoding()
        await response.prepare(request)
        for _ in range(10):
            await response.write(b"x" * 50)
        await response.write_eof()
        return response

    server.add("GET", "/a", stream)
    async with session.get(f"{server.url}/a") as response:
        assert response.content_length is None
        with pytest.raises(_http.BodyTooLargeError):
            await _http.read_body(response)


async def test_regulated_prices_too_large(
    session: aiohttp.ClientSession, server: FakeServer
) -> None:
    server.text("GET", "/base.csv", TOO_MUCH)
    client = TrvClient(session, urls={ContractKind.BASE: f"{server.url}/base.csv"})
    with pytest.raises(TrvFormatError, match="too large"):
        await client.async_price_periods(ContractKind.BASE, 6)


async def test_gas_prices_too_large(
    session: aiohttp.ClientSession, server: FakeServer
) -> None:
    server.text("GET", "/grdf.xlsx", TOO_MUCH)
    client = PrvgClient(session, url=f"{server.url}/grdf.xlsx")
    with pytest.raises(PrvgFormatError, match="too large"):
        await client.async_price_periods(GasProfile.HEATING)


async def test_public_tempo_too_large(
    session: aiohttp.ClientSession, server: FakeServer
) -> None:
    server.text("GET", "/tempoLight", TOO_MUCH)
    client = RtePublicTempoClient(session, base_url=server.url)
    with pytest.raises(TempoFormatError, match="answered more than"):
        await client.async_today_tomorrow()


async def test_rte_token_too_large(
    session: aiohttp.ClientSession, server: FakeServer
) -> None:
    server.text("POST", TOKEN_PATH, TOO_MUCH)
    client = RteOfficialTempoClient(session, "id", "secret", base_url=server.url)
    with pytest.raises(TempoFormatError, match="answered more than"):
        await client.async_calendar(date(2026, 1, 5), date(2026, 1, 6))


async def test_rte_calendar_too_large(
    session: aiohttp.ClientSession, server: FakeServer
) -> None:
    server.json("POST", TOKEN_PATH, {"access_token": "t", "expires_in": 7200})
    server.text("GET", CALENDAR_PATH, TOO_MUCH)
    client = RteOfficialTempoClient(session, "id", "secret", base_url=server.url)
    with pytest.raises(TempoFormatError, match="answered more than"):
        await client.async_calendar(date(2026, 1, 5), date(2026, 1, 6))


async def test_weather_too_large(
    session: aiohttp.ClientSession, server: FakeServer
) -> None:
    server.text("GET", "/v1/archive", TOO_MUCH)
    client = OpenMeteoClient(session, url=f"{server.url}/v1/archive")
    with pytest.raises(WeatherFormatError, match="answered more than"):
        await client.async_hourly_temperatures(
            48.9, 2.4, date(2026, 1, 4), date(2026, 1, 4)
        )
