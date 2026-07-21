import dataclasses
import datetime
import json
import typing
from contextlib import suppress

from aiogram import Bot
from aiogram.fsm.storage.redis import RedisStorage
from sqlalchemy import NullPool
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from core.main.tools import chunkify
from core_settings import settings
from infrastructure.services.redis_cache import RedisCacheRepository, RedisCacheKeys


@dataclasses.dataclass
class ToDictMixin:
    def to_dict(self) -> dict:
        current_dict = self.__dict__
        return current_dict


class DateTimeEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, datetime.datetime):
            return str(obj)
        return super().default(obj)


async def clear_messages_from_bot(messages_ids, bot: Bot, chat_id: str):
    with suppress(Exception):
        for messages_ids_ in chunkify(messages_ids, 100):
            if messages_ids_:
                await bot.delete_messages(
                    chat_id=chat_id,
                    message_ids=messages_ids_
                )


def get_redis_connection_storage(is_async: bool = True,
                                 is_raw: bool = False) -> tuple[RedisStorage, RedisCacheRepository]:
    # auto decode disabled
    if is_raw:
        from shared_globals import raw_base_storage
        return raw_base_storage, RedisCacheRepository(redis=raw_base_storage)
    if is_async:
        from shared_globals import base_storage
        return base_storage, RedisCacheRepository(redis=base_storage)
    else:
        from shared_globals import base_sync_storage
        return base_sync_storage, RedisCacheRepository(redis=base_sync_storage)


def build_sql_session() -> async_sessionmaker[AsyncSession]:
    engine = create_async_engine(url=settings.BOUNCER_DB_URL, poolclass=NullPool)
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    return sessionmaker


def build_sql_all_sessions() -> tuple[async_sessionmaker[AsyncSession], async_sessionmaker[AsyncSession]]:
    shared_engine = create_async_engine(url=settings.POSTING_BOUNCER_DB_URL, poolclass=NullPool)
    sessionmaker = build_sql_session()
    shared_sessionmaker = async_sessionmaker(shared_engine, expire_on_commit=False)
    return sessionmaker, shared_sessionmaker


async def set_bot_active_global_task_state(bot_id: int | str, task_id: str, total_expected: int):
    base_storage, redis_storage = get_redis_connection_storage()
    await redis_storage.hset(
        RedisCacheKeys.bot_active_global_task_state.format(
            bot_id=bot_id,
            task_id=task_id
        ),
        items={
            "total_expected": total_expected,
            "total_processed": 0
        },
        expiration=60 * 60 * 24 * 7  # 7 days
    )


async def del_bot_active_global_task_state(bot_id: int | str):
    base_storage, redis_storage = get_redis_connection_storage()
    await redis_storage.delete_for_pattern(
        RedisCacheKeys.bot_active_global_task_state.format(
            bot_id=bot_id,
            task_id='*'
        )
    )


async def update_bot_active_global_task_state(bot_id: int | str, task_id: str, total_processed: int):
    base_storage, redis_storage = get_redis_connection_storage()
    await redis_storage.hincrby(
        RedisCacheKeys.bot_active_global_task_state.format(
            bot_id=bot_id,
            task_id=task_id
        ),
        "total_processed",
        total_processed
    )


async def clear_bot_active_global_task_state(bot_id: int | str, task_id: str, is_async: bool = True):
    base_storage, redis_storage = get_redis_connection_storage(is_async=is_async)
    await redis_storage.delete(
        RedisCacheKeys.bot_active_global_task_state.format(
            bot_id=bot_id,
            task_id=task_id
        )
    )


def get_users_to_notify(user_id: str | int, admins_ids: typing.Optional[typing.List] = None) -> typing.List:
    to_notify = set()
    to_notify.add(str(user_id))
    if admins_ids:
        for admins_id in admins_ids:
            to_notify.add(str(admins_id))
    return list(to_notify)
