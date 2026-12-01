from decimal import Decimal
from typing import Self

from fastapi import Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_serializer, model_validator

from app.core.enums import Ticker

DEFAULT_LIMIT = 50
MAX_LIMIT = 500


class PriceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ticker: Ticker
    price: Decimal
    timestamp: int

    @field_serializer("price", when_used="json")
    def _serialize_price(self, value: Decimal) -> str:
        return format(value.normalize(), "f")


class PricePage(BaseModel):
    items: list[PriceRead]
    total: int
    limit: int
    offset: int


class PriceListQuery(BaseModel):
    ticker: Ticker
    limit: int = Field(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT)
    offset: int = Field(0, ge=0)


class PriceDateQuery(PriceListQuery):
    from_: AwareDatetime | None = Query(
        None,
        alias="from",
        openapi_examples={
            "iso": {"summary": "ISO 8601, UTC", "value": "2026-12-01T00:00:00Z"}
        },
    )
    to: AwareDatetime | None = Query(
        None,
        openapi_examples={
            "iso": {"summary": "ISO 8601, UTC", "value": "2026-12-01T23:59:59Z"}
        },
    )

    @model_validator(mode="after")
    def _check_bounds(self) -> Self:
        if self.from_ is None and self.to is None:
            raise ValueError("Provide at least one of 'from' and 'to'")
        if self.from_ is not None and self.to is not None and self.from_ > self.to:
            raise ValueError("'from' must not be later than 'to'")
        return self
