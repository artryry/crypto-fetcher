from sqlalchemy import ColumnElement, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.exchanges.dto import IndexPrice
from app.core.enums import Ticker
from app.models.price import Price


def _filters(ticker: Ticker, from_ts: int | None, to_ts: int | None) -> list[ColumnElement[bool]]:
    """Build the `WHERE` conditions shared by `list_prices` and `count`. Bounds are inclusive."""
    conditions = [Price.ticker == ticker.value]
    if from_ts is not None:
        conditions.append(Price.timestamp >= from_ts)
    if to_ts is not None:
        conditions.append(Price.timestamp <= to_ts)
    return conditions


class PriceRepository:
    """Database access for `prices`. The caller owns the transaction."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, price: IndexPrice) -> None:
        """Insert a price. A row with the same ticker and timestamp is left as it is."""
        statement = (
            insert(Price)
            .values(ticker=price.ticker.value, price=price.price, timestamp=price.timestamp)
            .on_conflict_do_nothing(index_elements=[Price.ticker, Price.timestamp])
        )
        await self._session.execute(statement)

    async def get_latest(self, ticker: Ticker) -> Price | None:
        """Return the newest price for the ticker, or `None` if there is none."""
        statement = (
            select(Price)
            .where(Price.ticker == ticker.value)
            .order_by(Price.timestamp.desc())
            .limit(1)
        )
        return await self._session.scalar(statement)

    async def list_prices(
        self,
        ticker: Ticker,
        *,
        from_ts: int | None,
        to_ts: int | None,
        limit: int,
        offset: int,
    ) -> list[Price]:
        """Return the ticker's prices, newest first. A `None` bound is unbounded."""
        statement = (
            select(Price)
            .where(*_filters(ticker, from_ts, to_ts))
            .order_by(Price.timestamp.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.scalars(statement)
        return list(result.all())

    async def count(self, ticker: Ticker, *, from_ts: int | None, to_ts: int | None) -> int:
        """Count the rows `list_prices` would return without `limit` and `offset`."""
        statement = select(func.count()).select_from(Price).where(*_filters(ticker, from_ts, to_ts))
        result = await self._session.execute(statement)
        return result.scalar_one()
