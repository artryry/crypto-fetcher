from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import ApiSessionLocal
from app.repositories.price import PriceRepository
from app.services.price import PriceService


async def get_session() -> AsyncIterator[AsyncSession]:
    async with ApiSessionLocal() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_price_service(session: SessionDep) -> PriceService:
    return PriceService(PriceRepository(session))


PriceServiceDep = Annotated[PriceService, Depends(get_price_service)]
