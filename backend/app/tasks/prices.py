import asyncio

import aiohttp

from app.clients.exchanges.deribit import DeribitClient
from app.core.config import get_settings
from app.core.enums import Ticker
from app.core.exceptions import ExchangeUnavailableError
from app.db.session import WorkerSessionLocal
from app.repositories.price import PriceRepository
from app.services.price_fetch import PriceFetchService
from app.tasks.celery_app import celery_app


@celery_app.task(
    name="prices.fetch_index_price",
    autoretry_for=(ExchangeUnavailableError,),  # includes RateLimitedError
    retry_backoff=True,
    retry_backoff_max=20,
    retry_jitter=True,
    max_retries=3,
    soft_time_limit=45,
    ignore_result=True,
)
def fetch_index_price(ticker: str) -> None:
    asyncio.run(_fetch_and_store(Ticker(ticker)))


async def _fetch_and_store(ticker: Ticker) -> None:
    settings = get_settings()
    timeout = aiohttp.ClientTimeout(total=settings.deribit_timeout_seconds)
    async with (
        aiohttp.ClientSession(timeout=timeout) as http,
        WorkerSessionLocal() as session,
    ):
        service = PriceFetchService(
            client=DeribitClient(http, str(settings.deribit_base_url)),
            repository=PriceRepository(session),
            session=session,
        )
        await service.fetch_and_store(ticker)
