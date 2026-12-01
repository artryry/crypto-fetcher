from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1 import prices
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import api_engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    yield
    await api_engine.dispose()


app = FastAPI(title="Crypto Fetcher", lifespan=lifespan)
app.include_router(prices.router, prefix="/api/v1")
