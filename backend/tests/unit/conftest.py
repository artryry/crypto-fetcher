from decimal import Decimal

import pytest

from app.core.enums import Ticker
from app.models.price import Price


class FakePriceReader:
    """A `PriceReader` that returns preset values and records each call's arguments."""

    def __init__(self) -> None:
        self.latest: Price | None = None
        self.rows: list[Price] = []
        self.total = 0
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def get_latest(self, ticker: Ticker) -> Price | None:
        self.calls.append(("get_latest", {"ticker": ticker}))
        return self.latest

    async def list_prices(
        self,
        ticker: Ticker,
        *,
        from_ts: int | None,
        to_ts: int | None,
        limit: int,
        offset: int,
    ) -> list[Price]:
        self.calls.append(
            (
                "list_prices",
                {
                    "ticker": ticker,
                    "from_ts": from_ts,
                    "to_ts": to_ts,
                    "limit": limit,
                    "offset": offset,
                },
            )
        )
        return self.rows

    async def count(self, ticker: Ticker, *, from_ts: int | None, to_ts: int | None) -> int:
        self.calls.append(("count", {"ticker": ticker, "from_ts": from_ts, "to_ts": to_ts}))
        return self.total


@pytest.fixture
def price_reader() -> FakePriceReader:
    return FakePriceReader()


@pytest.fixture
def sample_price() -> Price:
    """A row as Postgres returns it: `Numeric(28, 10)` pads the price to 10 places."""
    return Price(ticker="btc_usd", price=Decimal("60500.7500000000"), timestamp=1796155380)
