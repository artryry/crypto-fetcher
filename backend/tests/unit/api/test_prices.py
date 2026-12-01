from collections.abc import AsyncIterator
from typing import TYPE_CHECKING

import httpx
import pytest

from app.api.deps import get_price_service
from app.core.enums import Ticker
from app.main import app
from app.models.price import Price
from app.services.price import PriceService

if TYPE_CHECKING:
    from conftest import FakePriceReader

pytestmark = pytest.mark.anyio

_SAMPLE_JSON = {"ticker": "btc_usd", "price": "60500.75", "timestamp": 1796155380}


@pytest.fixture
async def client(price_reader: FakePriceReader) -> AsyncIterator[httpx.AsyncClient]:
    """A client for the app, with the real `PriceService` over the fake reader."""
    app.dependency_overrides[get_price_service] = lambda: PriceService(price_reader)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as http_client:
            yield http_client
    finally:
        app.dependency_overrides.pop(get_price_service, None)


async def test_list_prices_with_data_returns_page(
    client: httpx.AsyncClient, price_reader: FakePriceReader, sample_price: Price
) -> None:
    price_reader.rows = [sample_price]
    price_reader.total = 1

    response = await client.get("/api/v1/prices", params={"ticker": "btc_usd"})

    assert response.status_code == 200
    assert response.json() == {"items": [_SAMPLE_JSON], "total": 1, "limit": 50, "offset": 0}


async def test_get_latest_with_data_returns_price(
    client: httpx.AsyncClient, price_reader: FakePriceReader, sample_price: Price
) -> None:
    price_reader.latest = sample_price

    response = await client.get("/api/v1/prices/latest", params={"ticker": "btc_usd"})

    assert response.status_code == 200
    assert response.json() == _SAMPLE_JSON


async def test_list_prices_by_date_with_bounds_returns_page(
    client: httpx.AsyncClient, price_reader: FakePriceReader, sample_price: Price
) -> None:
    price_reader.rows = [sample_price]
    price_reader.total = 1
    params = {"ticker": "btc_usd", "from": "1796155380", "to": "2026-12-01T20:10:00Z"}

    response = await client.get("/api/v1/prices/by-date", params=params)

    assert response.status_code == 200
    assert response.json() == {"items": [_SAMPLE_JSON], "total": 1, "limit": 50, "offset": 0}
    assert price_reader.calls[0] == (
        "list_prices",
        {
            "ticker": Ticker.BTC_USD,
            "from_ts": 1796155380,
            "to_ts": 1796155800,
            "limit": 50,
            "offset": 0,
        },
    )


async def test_get_latest_no_data_returns_404(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/prices/latest", params={"ticker": "eth_usd"})

    assert response.status_code == 404
    assert response.json() == {"detail": "No prices for eth_usd"}


@pytest.mark.parametrize(
    ("path", "params", "expected_loc"),
    [
        ("/api/v1/prices", {"ticker": "xxx"}, ["query", "ticker"]),
        ("/api/v1/prices/latest", {"ticker": "xxx"}, ["query", "ticker"]),
        (
            "/api/v1/prices/by-date",
            {"ticker": "xxx", "from": "1796155380"},
            ["query", "ticker"],
        ),
        ("/api/v1/prices", {"ticker": "btc_usd", "limit": "501"}, ["query", "limit"]),
        (
            "/api/v1/prices/by-date",
            {"ticker": "btc_usd", "from": "1796155440", "to": "1796155380"},
            ["query"],
        ),
        ("/api/v1/prices/by-date", {"ticker": "btc_usd"}, ["query"]),
        (
            "/api/v1/prices/by-date",
            {"ticker": "btc_usd", "from": "2026-12-01T20:03:00"},
            ["query", "from"],
        ),
    ],
    ids=[
        "unknown-ticker-list",
        "unknown-ticker-latest",
        "unknown-ticker-by-date",
        "limit-over-max",
        "from-after-to",
        "no-bound",
        "naive-from",
    ],
)
async def test_invalid_query_returns_422_with_error_location(
    client: httpx.AsyncClient, path: str, params: dict[str, str], expected_loc: list[str]
) -> None:
    response = await client.get(path, params=params)

    assert response.status_code == 422
    assert [error["loc"] for error in response.json()["detail"]] == [expected_loc]
