import traceback
import typing
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.types import Chat, TelegramObject, User
from aiogram.fsm.context import FSMContext
from aiogram.utils.i18n.core import I18n
from aiogram.utils.i18n.middleware import (
    SimpleI18nMiddleware
)

from core.child.tools import get_user_locale
from core.child.validators import ValidationMessage
from infrastructure.services.redis_cache import (
    RedisCacheKeys,
    RedisCacheRepository
)
from motor.motor_asyncio import AsyncIOMotorClient
from sqlalchemy.ext.asyncio import async_sessionmaker


class DbSessionMiddleware(BaseMiddleware):
    def __init__(self, session_pool: async_sessionmaker, shared_session_pool: async_sessionmaker,
                 mongo_engine: AsyncIOMotorClient, store_session_pool: async_sessionmaker):
        super().__init__()
        self.session_pool = session_pool
        self.shared_session_pool = shared_session_pool
        self.store_session_pool = store_session_pool
        self.mongo_engine = mongo_engine

    async def __call__(
            self,
            handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
            event: TelegramObject,
            data: Dict[str, Any],
    ) -> Any:
        async with (
            self.session_pool() as session,
            self.shared_session_pool() as shared_session,
            self.store_session_pool() as store_session
        ):
            data["session"] = session
            data["shared_session"] = shared_session
            data["store_session"] = store_session
            async with await self.mongo_engine.start_session() as session:
                data["mongo_session"] = session
                return await handler(event, data)


class AppSessionMiddleware(BaseMiddleware):
    def __init__(self, app_session: AiohttpSession, redis_storage: RedisCacheRepository,
                 posting_redis_storage: RedisCacheRepository,
                 store_redis_storage: RedisCacheRepository):
        super().__init__()
        self.app_session = app_session
        self.redis_storage = redis_storage
        self.posting_redis_storage = posting_redis_storage
        self.store_redis_storage = store_redis_storage

    async def __call__(
            self,
            handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
            event: TelegramObject,
            data: Dict[str, Any],
    ) -> Any:
        data["app_session"] = self.app_session
        data["redis_storage"] = self.redis_storage
        data["posting_redis_storage"] = self.posting_redis_storage
        data["store_redis_storage"] = self.store_redis_storage
        return await handler(event, data)


class ErrorMiddleware(BaseMiddleware):
    def __init__(self):
        super().__init__()

    async def __call__(
            self,
            handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
            event: TelegramObject,
            data: Dict[str, Any],
    ) -> Any:
        event_chat = data.get("event_chat")
        if event_chat and event_chat.type in [ChatType.SUPERGROUP, ChatType.GROUP, ChatType.SENDER]:
            # Ignore messages from supergroups
            return
        try:
            return await handler(event, data)
        except Exception as e:
            if isinstance(e, SkipHandler):
                return
            if isinstance(e, TelegramUnauthorizedError):
                bot = data.get("bot")
                if bot:
                    try:
                        await bot.delete_webhook(drop_pending_updates=True)
                    except TelegramUnauthorizedError:
                        pass
                return
            if "Bad Request: message can't be edited" in str(e) or 'message is not modified' in str(e):
                return
            message = None
            print(f"Global error failed with {traceback.format_exc()} for {event.__dict__}")
            if event.event_type == 'chat_join_request':
                message = None
            if hasattr(event, 'message') and event.message and event.event_type == 'message':
                message = event.message
            elif hasattr(event, 'event') and event.event and event.event_type == 'callback_query':
                message = event.event
            if message:
                user_locale = await get_user_locale(str(message.from_user.id))
                from shared_globals import i18n
                with i18n.context(), i18n.use_locale(user_locale or 'uk'):
                    await message.answer(
                        ValidationMessage.something_went_wrong_oops.value,
                        show_alert=True
                    )
            raise e


class FSMI18nMiddlewareExtended(SimpleI18nMiddleware):
    def __init__(
        self,
        i18n: I18n,
        redis_storage: RedisCacheRepository,
        key: str = "locale",
        i18n_key: typing.Optional[str] = "i18n",
        middleware_key: str = "i18n_middleware",
    ) -> None:
        super().__init__(i18n=i18n, i18n_key=i18n_key, middleware_key=middleware_key)
        self.key = key
        self.redis_storage = redis_storage

    async def get_locale(self, event: TelegramObject, data: Dict[str, Any]) -> str:
        if data and isinstance(data, dict):
            if data.get('event_chat'):
                event_chat = data.get('event_chat')
                event_chat_type = event_chat.type if isinstance(event_chat, Chat) else ''
            else:
                event_chat_type = ''
            if event_chat_type == 'channel' or event_chat_type == 'supergroup':
                locale = await super().get_locale(event=event, data=data)
                return locale

        event_from_user: typing.Optional[User] = data.get("event_from_user", None)
        if event_from_user is None:
            return self.i18n.default_locale

        cache_key = RedisCacheKeys.user_locale.format(user_id=event_from_user.id)
        data = await self.redis_storage.get(cache_key)
        locale = None
        if data:
            locale = data.get(self.key, None)
        if not locale:
            locale = await super().get_locale(event=event, data=data)
            await self.redis_storage.set(
                cache_key,
                {self.key: locale},
                expiration=60 * 60 * 24 * 2
            )
        return locale

    async def set_locale(self, state: FSMContext, locale: str) -> None:
        """
        Write new locale to the storage

        :param state: instance of FSMContext
        :param locale: new locale
        """
        await state.update_data(data={self.key: locale})
        self.i18n.current_locale = locale
