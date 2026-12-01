from typing import ClassVar


class AppError(Exception):
    """Base for domain errors. `code` is the machine-readable code returned by the API."""

    code: ClassVar[str] = "app_error"


class NotFoundError(AppError):
    code = "not_found"


class ConflictError(AppError):
    code = "conflict"


class UnsupportedExchangeError(AppError):
    code = "unsupported_exchange"


class ExternalServiceError(AppError):
    """The exchange returned an error or a bad payload. Not retried."""

    code = "external_service_error"


class ExchangeUnavailableError(ExternalServiceError):
    """Timeout, network error or 5xx from the exchange. Retried."""

    code = "exchange_unavailable"


class RateLimitedError(ExchangeUnavailableError):
    """The exchange rate-limited the request. Retried."""

    code = "rate_limited"
