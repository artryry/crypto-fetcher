import logging
from decimal import Decimal

import pytest

from app.clients.exchanges.base import IndexPriceClient
from app.clients.exchanges.dto import IndexPrice
from app.core.enums import Ticker
from app.core.exceptions import ExchangeUnavailableError
from app.services.price_fetch import PriceFetchService

pytestmark = pytest.mark.anyio


class FakeClient(IndexPriceClient):
    def __init__(self, result: IndexPrice | Exception) -> None:
        self._result = result

    async def fetch_index_price(self, ticker: Ticker) -> IndexPrice:
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


class FakeRepository:
    def __init__(self, error: Exception | None = None) -> None:
        self._error = error
        self.added: list[IndexPrice] = []

    async def add(self, price: IndexPrice) -> None:
        if self._error is not None:
            raise self._error
        self.added.append(price)


class FakeUnitOfWork:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1


@pytest.fixture
def price() -> IndexPrice:
    return IndexPrice(ticker=Ticker.BTC_USD, price=Decimal("60660.3"), timestamp=1796144594)


async def test_fetch_and_store_success_adds_commits_and_logs(
    price: IndexPrice, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="app.services.price_fetch")
    repository, unit_of_work = FakeRepository(), FakeUnitOfWork()
    service = PriceFetchService(FakeClient(price), repository, unit_of_work)

    await service.fetch_and_store(Ticker.BTC_USD)

    assert repository.added == [price]
    assert (unit_of_work.commits, unit_of_work.rollbacks) == (1, 0)
    assert any(
        record.levelno == logging.INFO and record.getMessage().startswith("Fetched index price")
        for record in caplog.records
    )


async def test_fetch_and_store_client_unavailable_propagates_without_writing() -> None:
    repository, unit_of_work = FakeRepository(), FakeUnitOfWork()
    client = FakeClient(ExchangeUnavailableError("Deribit request failed: TimeoutError"))
    service = PriceFetchService(client, repository, unit_of_work)

    with pytest.raises(ExchangeUnavailableError) as exc_info:
        await service.fetch_and_store(Ticker.BTC_USD)

    assert exc_info.type is ExchangeUnavailableError
    assert repository.added == []
    assert (unit_of_work.commits, unit_of_work.rollbacks) == (0, 0)


async def test_fetch_and_store_repository_error_rolls_back_and_propagates(
    price: IndexPrice,
) -> None:
    unit_of_work = FakeUnitOfWork()
    repository = FakeRepository(error=RuntimeError("db down"))
    service = PriceFetchService(FakeClient(price), repository, unit_of_work)

    with pytest.raises(RuntimeError) as exc_info:
        await service.fetch_and_store(Ticker.BTC_USD)

    assert exc_info.type is RuntimeError
    assert (unit_of_work.commits, unit_of_work.rollbacks) == (0, 1)
