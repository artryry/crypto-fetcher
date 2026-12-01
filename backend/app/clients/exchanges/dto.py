from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.core.enums import Ticker


class IndexPrice(BaseModel):
    """An index price for one ticker, as returned by an exchange adapter.

    Strict mode rejects values of the wrong type instead of coercing them, so a
    price can never arrive as a float or a string.
    """

    model_config = ConfigDict(frozen=True, strict=True)

    ticker: Ticker
    price: Decimal
    timestamp: int  # UNIX seconds, UTC
