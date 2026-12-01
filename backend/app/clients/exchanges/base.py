from abc import ABC, abstractmethod

from app.clients.exchanges.dto import IndexPrice
from app.core.enums import Ticker


class IndexPriceClient(ABC):
    """Fetches index prices from an exchange. Raises only domain errors."""

    @abstractmethod
    async def fetch_index_price(self, ticker: Ticker) -> IndexPrice: ...
