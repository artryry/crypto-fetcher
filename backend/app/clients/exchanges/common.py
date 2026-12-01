import json
from decimal import Decimal
from http import HTTPStatus
from typing import Any

from app.core.exceptions import (
    ExchangeUnavailableError,
    ExternalServiceError,
    RateLimitedError,
)


def decode_json_object(text: str) -> dict[str, Any] | None:
    """Decode a JSON object with Decimal floats, or return None if the body isn't one."""
    try:
        decoded = json.loads(text, parse_float=Decimal)
    except json.JSONDecodeError:
        return None
    return decoded if isinstance(decoded, dict) else None


def error_for_status(status: int, exchange: str) -> ExternalServiceError:
    """Map a non-2xx HTTP status from `exchange` to the matching domain error."""
    message = f"{exchange} returned HTTP {status}"
    if status == HTTPStatus.TOO_MANY_REQUESTS:
        return RateLimitedError(message)
    if 500 <= status <= 599:
        return ExchangeUnavailableError(message)
    return ExternalServiceError(message)
