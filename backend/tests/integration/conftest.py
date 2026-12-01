import asyncio
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import URL, make_url, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401  # registers every model on Base.metadata
from app.core.config import get_settings
from app.db.base import Base

# Exists in every Postgres cluster. Used only to create the test database.
_MAINTENANCE_DATABASE = "postgres"


def _test_database_url() -> URL:
    """The dev URL with `_test` appended to the database name, so tests never touch dev data."""
    url = make_url(str(get_settings().database_url))
    return url.set(database=f"{url.database}_test")


async def _create_database_if_missing(url: URL) -> None:
    # CREATE DATABASE can't run inside a transaction, hence AUTOCOMMIT.
    engine = create_async_engine(
        url.set(database=_MAINTENANCE_DATABASE), poolclass=NullPool, isolation_level="AUTOCOMMIT"
    )
    try:
        async with engine.connect() as connection:
            exists = await connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
            )
            if not exists:
                name = connection.dialect.identifier_preparer.quote(url.database)
                await connection.execute(text(f"CREATE DATABASE {name}"))
    finally:
        await engine.dispose()


async def _reset_schema(url: URL) -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
            await connection.run_sync(Base.metadata.create_all)
    finally:
        await engine.dispose()


async def _prepare_database(url: URL) -> None:
    await _create_database_if_missing(url)
    await _reset_schema(url)


@pytest.fixture(scope="session")
def test_database_url() -> URL:
    """Create the test database if needed and rebuild its schema, once per run.

    A sync fixture around `asyncio.run`, so no asyncpg connection outlives its event loop.
    """
    url = _test_database_url()
    asyncio.run(_prepare_database(url))
    return url


@pytest.fixture
async def db_session(test_database_url: URL) -> AsyncIterator[AsyncSession]:
    """A session inside a transaction that is rolled back after the test."""
    engine = create_async_engine(test_database_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            session = AsyncSession(bind=connection, join_transaction_mode="create_savepoint")
            try:
                yield session
            finally:
                await session.close()
                await transaction.rollback()
    finally:
        await engine.dispose()
