from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.exchanges.dto import IndexPrice
from app.core.enums import Ticker
from app.models.price import Price
from app.repositories.price import PriceRepository

pytestmark = pytest.mark.anyio

_T0 = 1796155380


@pytest.fixture
def repository(db_session: AsyncSession) -> PriceRepository:
    return PriceRepository(db_session)


async def _seed(repository: PriceRepository, ticker: Ticker, timestamps: list[int]) -> None:
    for timestamp in timestamps:
        await repository.add(IndexPrice(ticker=ticker, price=Decimal("100.5"), timestamp=timestamp))


def _timestamps(rows: list[Price]) -> list[int]:
    return [row.timestamp for row in rows]


async def test_add_new_row_inserts_it(
    repository: PriceRepository, db_session: AsyncSession
) -> None:
    await repository.add(
        IndexPrice(ticker=Ticker.BTC_USD, price=Decimal("60500.75"), timestamp=_T0)
    )

    rows = (await db_session.scalars(select(Price))).all()
    assert [(row.ticker, row.price, row.timestamp) for row in rows] == [
        ("btc_usd", Decimal("60500.75"), _T0)
    ]


async def test_add_duplicate_ticker_and_timestamp_keeps_first_price(
    repository: PriceRepository, db_session: AsyncSession
) -> None:
    await repository.add(
        IndexPrice(ticker=Ticker.BTC_USD, price=Decimal("60500.75"), timestamp=_T0)
    )

    await repository.add(IndexPrice(ticker=Ticker.BTC_USD, price=Decimal("1"), timestamp=_T0))

    rows = (await db_session.scalars(select(Price))).all()
    assert [row.price for row in rows] == [Decimal("60500.75")]


async def test_get_latest_with_data_returns_newest_row_for_ticker(
    repository: PriceRepository,
) -> None:
    await _seed(repository, Ticker.BTC_USD, [_T0, _T0 + 60])
    await _seed(repository, Ticker.ETH_USD, [_T0 + 120])

    latest = await repository.get_latest(Ticker.BTC_USD)

    assert latest is not None
    assert (latest.ticker, latest.timestamp) == ("btc_usd", _T0 + 60)


async def test_get_latest_no_data_returns_none(repository: PriceRepository) -> None:
    await _seed(repository, Ticker.ETH_USD, [_T0])

    assert await repository.get_latest(Ticker.BTC_USD) is None


async def test_list_prices_unbounded_returns_ticker_rows_newest_first(
    repository: PriceRepository,
) -> None:
    await _seed(repository, Ticker.BTC_USD, [_T0, _T0 + 120, _T0 + 60])
    await _seed(repository, Ticker.ETH_USD, [_T0 + 30])

    rows = await repository.list_prices(
        Ticker.BTC_USD, from_ts=None, to_ts=None, limit=50, offset=0
    )

    assert _timestamps(rows) == [_T0 + 120, _T0 + 60, _T0]
    assert {row.ticker for row in rows} == {"btc_usd"}


async def test_list_prices_limit_and_offset_return_requested_slice(
    repository: PriceRepository,
) -> None:
    await _seed(repository, Ticker.BTC_USD, [_T0 + 60 * i for i in range(5)])

    rows = await repository.list_prices(
        Ticker.BTC_USD, from_ts=None, to_ts=None, limit=2, offset=1
    )

    assert _timestamps(rows) == [_T0 + 180, _T0 + 120]


async def test_list_prices_bounds_are_inclusive(repository: PriceRepository) -> None:
    await _seed(repository, Ticker.BTC_USD, [_T0, _T0 + 60, _T0 + 120, _T0 + 180])

    rows = await repository.list_prices(
        Ticker.BTC_USD, from_ts=_T0 + 60, to_ts=_T0 + 120, limit=50, offset=0
    )

    assert _timestamps(rows) == [_T0 + 120, _T0 + 60]


async def test_list_prices_single_bound_is_open_on_the_other_side(
    repository: PriceRepository,
) -> None:
    await _seed(repository, Ticker.BTC_USD, [_T0, _T0 + 60, _T0 + 120])

    from_only = await repository.list_prices(
        Ticker.BTC_USD, from_ts=_T0 + 60, to_ts=None, limit=50, offset=0
    )
    to_only = await repository.list_prices(
        Ticker.BTC_USD, from_ts=None, to_ts=_T0 + 60, limit=50, offset=0
    )

    assert _timestamps(from_only) == [_T0 + 120, _T0 + 60]
    assert _timestamps(to_only) == [_T0 + 60, _T0]


async def test_count_applies_ticker_and_bounds(repository: PriceRepository) -> None:
    await _seed(repository, Ticker.BTC_USD, [_T0, _T0 + 60, _T0 + 120, _T0 + 180])
    await _seed(repository, Ticker.ETH_USD, [_T0 + 60])

    assert await repository.count(Ticker.BTC_USD, from_ts=None, to_ts=None) == 4
    assert await repository.count(Ticker.BTC_USD, from_ts=_T0 + 60, to_ts=_T0 + 120) == 2
    assert await repository.count(Ticker.ETH_USD, from_ts=None, to_ts=None) == 1
