import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from decimal import Decimal

import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from app.clients.exchanges.deribit import DeribitClient
from app.clients.exchanges.dto import IndexPrice
from app.core.enums import Ticker
from app.core.exceptions import (
    ExchangeUnavailableError,
    ExternalServiceError,
    RateLimitedError,
)

pytestmark = pytest.mark.anyio

type Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]
type FixtureLoader = Callable[[str], str]

_RPC_INTERNAL_ERROR = (
    '{"jsonrpc":"2.0","error":{"code":-32603,"message":"Internal error"},"testnet":false}'
)


@asynccontextmanager
async def _serve(handler: Handler, *, timeout: float = 5.0) -> AsyncIterator[DeribitClient]:
    """Serve `handler` on a local server and yield a client pointed at it."""
    app = web.Application()
    app.router.add_get("/public/get_index_price", handler)
    async with (
        TestServer(app) as server,
        aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session,
    ):
        yield DeribitClient(session, base_url=str(server.make_url("")))


def _respond(status: int, body: str) -> Handler:
    async def handler(request: web.Request) -> web.Response:
        return web.Response(status=status, text=body)

    return handler


async def test_fetch_index_price_success_returns_index_price(
    load_fixture_text: FixtureLoader,
) -> None:
    body = load_fixture_text("deribit/index_price_btc_usd.json")
    seen_queries: list[dict[str, str]] = []

    async def handler(request: web.Request) -> web.Response:
        seen_queries.append(dict(request.query))
        return web.Response(text=body, content_type="application/json")

    async with _serve(handler) as client:
        result = await client.fetch_index_price(Ticker.BTC_USD)

    assert result == IndexPrice(
        ticker=Ticker.BTC_USD, price=Decimal("60660.3"), timestamp=1796144594
    )
    assert seen_queries == [{"index_name": "btc_usd"}]


async def test_fetch_index_price_too_many_requests_payload_raises_rate_limited(
    load_fixture_text: FixtureLoader,
) -> None:
    handler = _respond(200, load_fixture_text("deribit/error_too_many_requests.json"))

    async with _serve(handler) as client:
        with pytest.raises(RateLimitedError) as exc_info:
            await client.fetch_index_price(Ticker.BTC_USD)

    assert exc_info.type is RateLimitedError


async def test_fetch_index_price_rpc_error_with_http_400_raises_external_service_error(
    load_fixture_text: FixtureLoader,
) -> None:
    # This is what Deribit actually returns for an unknown index_name.
    handler = _respond(400, load_fixture_text("deribit/error_invalid_params.json"))

    async with _serve(handler) as client:
        with pytest.raises(ExternalServiceError) as exc_info:
            await client.fetch_index_price(Ticker.BTC_USD)

    assert exc_info.type is ExternalServiceError


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        pytest.param(429, "", RateLimitedError, id="429"),
        pytest.param(500, "", ExchangeUnavailableError, id="500"),
        pytest.param(
            502,
            "<html><body><h1>502 Bad Gateway</h1></body></html>",
            ExchangeUnavailableError,
            id="502-html-body",
        ),
        pytest.param(200, "not json", ExternalServiceError, id="200-non-json-body"),
        # A JSON-RPC error wins over the status, so this 5xx is not retried.
        pytest.param(503, _RPC_INTERNAL_ERROR, ExternalServiceError, id="503-rpc-error-body"),
    ],
)
async def test_fetch_index_price_error_response_raises_mapped_error(
    status: int, body: str, expected: type[ExternalServiceError]
) -> None:
    async with _serve(_respond(status, body)) as client:
        with pytest.raises(expected) as exc_info:
            await client.fetch_index_price(Ticker.BTC_USD)

    assert exc_info.type is expected


async def test_fetch_index_price_timeout_raises_exchange_unavailable() -> None:
    async def slow_handler(request: web.Request) -> web.Response:
        await asyncio.sleep(1)
        return web.Response(text="{}")

    async with _serve(slow_handler, timeout=0.1) as client:
        with pytest.raises(ExchangeUnavailableError) as exc_info:
            await client.fetch_index_price(Ticker.BTC_USD)

    assert exc_info.type is ExchangeUnavailableError
