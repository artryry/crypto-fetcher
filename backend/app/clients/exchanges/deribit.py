from decimal import Decimal
from typing import Any, Final

import aiohttp
from pydantic import ValidationError

from app.clients.exchanges.base import IndexPriceClient
from app.clients.exchanges.common import decode_json_object, error_for_status
from app.clients.exchanges.dto import IndexPrice
from app.core.enums import Ticker
from app.core.exceptions import (
    ExchangeUnavailableError,
    ExternalServiceError,
    RateLimitedError,
)

_RATE_LIMITED_CODE: Final = 10028  # Deribit's JSON-RPC "too_many_requests"
_MICROSECONDS_PER_SECOND: Final = 1_000_000


def parse_index_price(ticker: Ticker, payload: dict[str, Any]) -> IndexPrice:
    """Build an `IndexPrice` from a decoded `public/get_index_price` response.

    The payload must be decoded with `parse_float=Decimal`. The timestamp comes
    from `usOut` (server response time in microseconds), because `result` has none.
    """
    _raise_for_rpc_error(payload)

    result = payload.get("result")
    if not isinstance(result, dict) or "index_price" not in result:
        raise ExternalServiceError("Deribit payload has no result.index_price")

    us_out = payload.get("usOut")
    if type(us_out) is not int:
        raise ExternalServiceError("Deribit payload has a missing or invalid usOut")

    raw_price = result["index_price"]
    price = Decimal(raw_price) if type(raw_price) is int else raw_price

    try:
        return IndexPrice(
            ticker=ticker,
            price=price,
            timestamp=us_out // _MICROSECONDS_PER_SECOND,
        )
    except ValidationError as err:
        fields = ", ".join(".".join(map(str, error["loc"])) for error in err.errors())
        raise ExternalServiceError(f"Deribit payload has invalid fields: {fields}") from err


class DeribitClient(IndexPriceClient):
    """Fetches index prices from the Deribit public API.

    The caller owns the session, including its timeout. Failures are mapped to
    domain errors.
    """

    _INDEX_PRICE_PATH: Final = "/public/get_index_price"

    def __init__(self, session: aiohttp.ClientSession, base_url: str) -> None:
        self._session = session
        self._base_url = base_url

    async def fetch_index_price(self, ticker: Ticker) -> IndexPrice:
        status, text = await self._get_index_price(ticker)
        payload = decode_json_object(text)

        if not 200 <= status <= 299:
            if payload is not None:
                _raise_for_rpc_error(payload)
            raise error_for_status(status, "Deribit")

        if payload is None:
            raise ExternalServiceError(f"Deribit returned a non-JSON body (HTTP {status})")

        return parse_index_price(ticker, payload)

    async def _get_index_price(self, ticker: Ticker) -> tuple[int, str]:
        url = f"{self._base_url.rstrip('/')}{self._INDEX_PRICE_PATH}"
        try:
            async with self._session.get(url, params={"index_name": ticker.value}) as response:
                # The body read is inside the try: the session's total timeout covers it too.
                # Undecodable bytes become "not JSON" instead of a UnicodeDecodeError.
                return response.status, await response.text(errors="replace")
        except (aiohttp.ClientError, TimeoutError) as err:
            raise ExchangeUnavailableError(
                f"Deribit request failed: {type(err).__name__}"
            ) from err


def _raise_for_rpc_error(payload: dict[str, Any]) -> None:
    error = payload.get("error")
    if error is None:
        return
    if not isinstance(error, dict):
        raise ExternalServiceError("Deribit returned a malformed JSON-RPC error")

    code, message = error.get("code"), error.get("message")
    if code == _RATE_LIMITED_CODE:
        raise RateLimitedError(f"Deribit error {code}: {message}")
    raise ExternalServiceError(f"Deribit error {code}: {message}")
