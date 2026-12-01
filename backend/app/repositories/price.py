from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.exchanges.dto import IndexPrice
from app.models.price import Price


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
