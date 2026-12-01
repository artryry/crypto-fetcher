import json
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from app.clients.exchanges.deribit import parse_index_price
from app.clients.exchanges.dto import IndexPrice
from app.core.enums import Ticker
from app.core.exceptions import ExternalServiceError, RateLimitedError

type PayloadLoader = Callable[[str], dict[str, Any]]

# Values from the recorded fixture deribit/index_price_btc_usd.json.
_RECORDED_PRICE = Decimal("60660.3")
_RECORDED_TIMESTAMP = 1796144594342695 // 1_000_000


@pytest.fixture
def load_payload(load_fixture_text: Callable[[str], str]) -> PayloadLoader:
    """Decode a Deribit fixture the way the client does. Each call returns a fresh dict."""

    def _load(name: str) -> dict[str, Any]:
        return json.loads(load_fixture_text(f"deribit/{name}"), parse_float=Decimal)

    return _load


def test_parse_index_price_success_returns_index_price(load_payload: PayloadLoader) -> None:
    payload = load_payload("index_price_btc_usd.json")

    result = parse_index_price(Ticker.BTC_USD, payload)

    assert result == IndexPrice(
        ticker=Ticker.BTC_USD, price=_RECORDED_PRICE, timestamp=_RECORDED_TIMESTAMP
    )
    assert type(result.price) is Decimal


def test_parse_index_price_int_price_returns_decimal(load_payload: PayloadLoader) -> None:
    payload = load_payload("index_price_btc_usd.json")
    payload["result"]["index_price"] = 60660

    result = parse_index_price(Ticker.BTC_USD, payload)

    assert result.price == Decimal("60660")
    assert type(result.price) is Decimal


def test_parse_index_price_rpc_error_raises_external_service_error(
    load_payload: PayloadLoader,
) -> None:
    payload = load_payload("error_invalid_params.json")

    with pytest.raises(ExternalServiceError) as exc_info:
        parse_index_price(Ticker.BTC_USD, payload)

    assert exc_info.type is ExternalServiceError
    assert "-32602" in str(exc_info.value)


def test_parse_index_price_too_many_requests_raises_rate_limited(
    load_payload: PayloadLoader,
) -> None:
    payload = load_payload("error_too_many_requests.json")

    with pytest.raises(RateLimitedError) as exc_info:
        parse_index_price(Ticker.BTC_USD, payload)

    assert exc_info.type is RateLimitedError


def test_parse_index_price_missing_index_price_raises_external_service_error(
    load_payload: PayloadLoader,
) -> None:
    payload = load_payload("missing_index_price.json")

    with pytest.raises(ExternalServiceError) as exc_info:
        parse_index_price(Ticker.BTC_USD, payload)

    assert exc_info.type is ExternalServiceError


def test_parse_index_price_missing_us_out_raises_external_service_error(
    load_payload: PayloadLoader,
) -> None:
    payload = load_payload("index_price_btc_usd.json")
    del payload["usOut"]

    with pytest.raises(ExternalServiceError) as exc_info:
        parse_index_price(Ticker.BTC_USD, payload)

    assert exc_info.type is ExternalServiceError


def test_parse_index_price_bool_price_raises_external_service_error(
    load_payload: PayloadLoader,
) -> None:
    payload = load_payload("index_price_btc_usd.json")
    payload["result"]["index_price"] = True

    with pytest.raises(ExternalServiceError) as exc_info:
        parse_index_price(Ticker.BTC_USD, payload)

    assert exc_info.type is ExternalServiceError


def test_parse_index_price_bool_us_out_raises_external_service_error(
    load_payload: PayloadLoader,
) -> None:
    payload = load_payload("index_price_btc_usd.json")
    payload["usOut"] = True

    with pytest.raises(ExternalServiceError) as exc_info:
        parse_index_price(Ticker.BTC_USD, payload)

    assert exc_info.type is ExternalServiceError
