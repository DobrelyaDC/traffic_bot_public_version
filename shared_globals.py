import asyncio

import certifi
import motor.motor_asyncio
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.utils.i18n.core import I18n
from redis.asyncio import Redis as AsyncRedis, BlockingConnectionPool as AsyncBlockingConnectionPool
from redis import Redis, BlockingConnectionPool

from core_settings import settings
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


__all__ = (
    'shared_engine',
    'engine',
    'sessionmaker',
    'mongo_engine',
    'shared_sessionmaker',
    'i18n',
    'redis_pool',
    'base_storage',
    'redis_sync_pool',
    'base_sync_storage',
    'BOTS_POOL',
    'POOL_LOCK'
)
shared_engine = create_async_engine(url=settings.SHARED_DB_URL, echo=False)
engine = create_async_engine(url=settings.DB_URL, echo=False)
store_engine = create_async_engine(url=settings.STORE_DB_URL, echo=False)
mongo_engine = motor.motor_asyncio.AsyncIOMotorClient(
    settings.MONGO_DB_URL,
    tlsCAFile=certifi.where(),
    serverSelectionTimeoutMS=180000,
    maxPoolSize=300
)
sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
shared_sessionmaker = async_sessionmaker(shared_engine, expire_on_commit=False)
store_sessionmaker = async_sessionmaker(store_engine, expire_on_commit=False)
i18n = I18n(path="translations", default_locale="uk", domain="messages")
redis_pool = AsyncBlockingConnectionPool.from_url(
    settings.REDIS_DSN,
    decode_responses=True,
    max_connections=100
)
base_storage = AsyncRedis.from_pool(
    connection_pool=redis_pool
)
# huey async results handler
raw_redis_pool = AsyncBlockingConnectionPool.from_url(
    settings.REDIS_DSN,
    decode_responses=False,
    max_connections=25
)
raw_base_storage = AsyncRedis.from_pool(
    connection_pool=raw_redis_pool
)
redis_sync_pool = BlockingConnectionPool.from_url(
    settings.REDIS_DSN,
    decode_responses=True,
    max_connections=100
)
base_sync_storage = Redis.from_pool(
    connection_pool=redis_sync_pool
)
shared_aiohttp_session = AiohttpSession()
BOTS_POOL = {}
POOL_LOCK = asyncio.Lock()
