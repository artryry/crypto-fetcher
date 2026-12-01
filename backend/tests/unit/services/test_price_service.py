from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from app.core.enums import Ticker
from app.models.price import Price
from app.schemas.price import PricePage, PriceRead
from app.services.price import PriceService

if TYPE_CHECKING:
    from conftest import FakePriceReader

pytestmark = pytest.mark.anyio


async def test_get_latest_with_data_returns_price_read(
    price_reader: FakePriceReader, sample_price: Price
) -> None:
    price_reader.latest = sample_price

    result = await PriceService(price_reader).get_latest(Ticker.BTC_USD)

    assert result == PriceRead(
        ticker=Ticker.BTC_USD, price=Decimal("60500.75"), timestamp=1796155380
    )
    assert price_reader.calls == [("get_latest", {"ticker": Ticker.BTC_USD})]


async def test_get_latest_no_data_returns_none(price_reader: FakePriceReader) -> None:
    assert await PriceService(price_reader).get_latest(Ticker.ETH_USD) is None


async def test_list_prices_without_bounds_passes_arguments_and_returns_page(
    price_reader: FakePriceReader, sample_price: Price
) -> None:
    price_reader.rows = [sample_price]
    price_reader.total = 7

    page = await PriceService(price_reader).list_prices(Ticker.BTC_USD, limit=1, offset=3)

    assert page == PricePage(
        items=[PriceRead.model_validate(sample_price)], total=7, limit=1, offset=3
    )
    unbounded = {"ticker": Ticker.BTC_USD, "from_ts": None, "to_ts": None}
    assert price_reader.calls == [
        ("list_prices", {**unbounded, "limit": 1, "offset": 3}),
        ("count", unbounded),
    ]


async def test_list_prices_fractional_bounds_round_inward(price_reader: FakePriceReader) -> None:
    from_ = datetime(2026, 12, 1, 20, 3, 0, 500_000, tzinfo=UTC)  # 1796155380.5
    to = datetime(2026, 12, 1, 20, 4, 59, 500_000, tzinfo=UTC)  # 1796155499.5

    await PriceService(price_reader).list_prices(
        Ticker.BTC_USD, limit=50, offset=0, from_=from_, to=to
    )

    bounds = {"ticker": Ticker.BTC_USD, "from_ts": 1796155381, "to_ts": 1796155499}
    assert price_reader.calls == [
        ("list_prices", {**bounds, "limit": 50, "offset": 0}),
        ("count", bounds),
    ]
