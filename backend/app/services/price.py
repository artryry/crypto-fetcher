import math
from datetime import datetime
from typing import Protocol

from app.core.enums import Ticker
from app.models.price import Price
from app.schemas.price import PricePage, PriceRead


class PriceReader(Protocol):
    async def get_latest(self, ticker: Ticker) -> Price | None: ...

    async def list_prices(
        self,
        ticker: Ticker,
        *,
        from_ts: int | None,
        to_ts: int | None,
        limit: int,
        offset: int,
    ) -> list[Price]: ...

    async def count(self, ticker: Ticker, *, from_ts: int | None, to_ts: int | None) -> int: ...


def _unix_bounds(from_: datetime | None, to_: datetime | None) -> tuple[int | None, int | None]:
    """Convert aware bounds to UNIX seconds, rounding `from_` up and `to_` down."""
    from_ts = None if from_ is None else math.ceil(from_.timestamp())
    to_ts = None if to_ is None else math.floor(to_.timestamp())
    return from_ts, to_ts


class PriceService:
    """Reads stored prices."""

    def __init__(self, reader: PriceReader) -> None:
        self._reader = reader

    async def get_latest(self, ticker: Ticker) -> PriceRead | None:
        """Return the newest price for the ticker, or `None` if there is none yet."""
        price = await self._reader.get_latest(ticker)
        return None if price is None else PriceRead.model_validate(price)

    async def list_prices(
        self,
        ticker: Ticker,
        *,
        limit: int,
        offset: int,
        from_: datetime | None = None,
        to: datetime | None = None,
    ) -> PricePage:
        """Return one page of the ticker's prices, newest first, within the optional bounds."""
        from_ts, to_ts = _unix_bounds(from_, to)
        rows = await self._reader.list_prices(
            ticker, from_ts=from_ts, to_ts=to_ts, limit=limit, offset=offset
        )
        total = await self._reader.count(ticker, from_ts=from_ts, to_ts=to_ts)
        return PricePage(
            items=[PriceRead.model_validate(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
