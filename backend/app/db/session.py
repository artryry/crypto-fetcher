from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

_DATABASE_URL = str(get_settings().database_url)

api_engine = create_async_engine(_DATABASE_URL, pool_pre_ping=True)
ApiSessionLocal = async_sessionmaker(api_engine, expire_on_commit=False)

worker_engine = create_async_engine(_DATABASE_URL, poolclass=NullPool)
WorkerSessionLocal = async_sessionmaker(worker_engine, expire_on_commit=False)
