from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import PriceServiceDep
from app.core.enums import Ticker
from app.schemas.price import PriceDateQuery, PriceListQuery, PricePage, PriceRead

router = APIRouter(prefix="/prices", tags=["prices"])


@router.get("", status_code=200, response_model=PricePage)
async def list_prices(
    query: Annotated[PriceListQuery, Query()], service: PriceServiceDep
) -> PricePage:
    """All stored prices for the ticker, newest first."""
    return await service.list_prices(query.ticker, limit=query.limit, offset=query.offset)


@router.get("/latest", status_code=200, response_model=PriceRead)
async def get_latest_price(ticker: Ticker, service: PriceServiceDep) -> PriceRead:
    """The newest stored price for the ticker. 404 if there is none yet."""
    price = await service.get_latest(ticker)
    if price is None:
        raise HTTPException(status_code=404, detail=f"No prices for {ticker}")
    return price


@router.get("/by-date", status_code=200, response_model=PricePage)
async def list_prices_by_date(
    query: Annotated[PriceDateQuery, Query()], service: PriceServiceDep
) -> PricePage:
    """Prices with `from <= timestamp <= to`, newest first. At least one bound is required."""
    return await service.list_prices(
        query.ticker,
        limit=query.limit,
        offset=query.offset,
        from_=query.from_,
        to=query.to,
    )
