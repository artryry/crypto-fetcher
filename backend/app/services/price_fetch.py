import logging
from typing import Protocol

from app.clients.exchanges.base import IndexPriceClient
from app.clients.exchanges.dto import IndexPrice
from app.core.enums import Ticker

logger = logging.getLogger(__name__)


class PriceWriter(Protocol):
    async def add(self, price: IndexPrice) -> None: ...


class UnitOfWork(Protocol):
    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...


class PriceFetchService:
    """Fetches the index price for one ticker and stores it."""

    def __init__(
        self, client: IndexPriceClient, repository: PriceWriter, session: UnitOfWork
    ) -> None:
        self._client = client
        self._repository = repository
        self._session = session

    async def fetch_and_store(self, ticker: Ticker) -> None:
        price = await self._client.fetch_index_price(ticker)

        try:
            await self._repository.add(price)
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise

        logger.info(
            "Fetched index price %s %s at %d",
            ticker,
            price.price,
            price.timestamp,
            extra={
                "ticker": ticker.value,
                "price": str(price.price),
                "timestamp": price.timestamp,
            },
        )
