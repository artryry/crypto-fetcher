from decimal import Decimal

from app.core.enums import Ticker
from app.schemas.price import PriceRead


def test_price_read_json_padded_price_strips_trailing_zeros() -> None:
    price = PriceRead(ticker=Ticker.BTC_USD, price=Decimal("60500.7500000000"), timestamp=1)

    assert price.model_dump(mode="json")["price"] == "60500.75"


def test_price_read_json_whole_price_has_no_exponent() -> None:
    price = PriceRead(ticker=Ticker.BTC_USD, price=Decimal("60500.0000000000"), timestamp=1)

    assert price.model_dump(mode="json")["price"] == "60500"
