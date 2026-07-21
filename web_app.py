import functools
import logging
import os
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.fsm.storage.redis import DefaultKeyBuilder, RedisStorage
from aiogram.types import BotCommandScopeAllPrivateChats
from aiogram.webhook.aiohttp_server import (
    SimpleRequestHandler,
    TokenBasedRequestHandler,
    setup_application
)
from aiohttp import web
from aiohttp.web_log import AccessLogger
from core.child.handlers import router as child_router
# from core.child.public_callbacks import router as child_callback_router
from core.child.startup import on_startup_child
from core.main.commands import get_pull_bot_commands
from core.main.handlers import router as main_router
from core_settings import settings
from infrastructure.services.redis_cache import RedisCacheRepository
from middlewares.base import (
    AppSessionMiddleware,
    DbSessionMiddleware,
    ErrorMiddleware,
    FSMI18nMiddlewareExtended
)
from shared_globals import i18n, mongo_engine, sessionmaker, shared_sessionmaker, store_sessionmaker
from application.api import cryptomus, liqpay


class AccessLoggerExtended(AccessLogger):
    def log(self, request, response, time):
        try:
            fmt_info = self._format_line(request, response, time)

            values = list()
            extra = dict()
            for key, value in fmt_info:
                values.append(value)

                if key.__class__ is str:
                    extra[key] = value
                else:
                    k1, k2 = key  # type: ignore[misc]
                    dct = extra.get(k1, {})  # type: ignore[var-annotated,has-type]
                    dct[k2] = value  # type: ignore[index,has-type]
                    extra[k1] = dct  # type: ignore[has-type,assignment]

            log_info = self._log_format % tuple(values)
            if 'GoogleHC' not in log_info:
                self.logger.info(log_info, extra=extra)
        except Exception:
            self.logger.exception("Error in logging")


if not int(settings.IS_PROD):
    import ngrok
    tunnel = ngrok.connect(8081, authtoken_from_env=True)
    url = tunnel.url()
    print(f"Setup tunnel to {url}")
    settings.BASE_URL = url
    settings.OTHER_BOTS_URL = f"{url}{settings.OTHER_BOTS_PATH}"
    settings.CRYPTOMUS_URL_WEBHOOK = f"{url}/payments/cryptomus"
    settings.LIQPAY_URL_WEBHOOK = f"{url}/payments/liqpay"
    print(settings.OTHER_BOTS_URL)
    print(settings.CRYPTOMUS_URL_WEBHOOK)
    print(settings.LIQPAY_URL_WEBHOOK)


async def on_startup(dispatcher: Dispatcher, bot: Bot, i18n):
    await bot.delete_webhook(drop_pending_updates=True)
    await bot.set_webhook(f"{settings.BASE_URL}{settings.MAIN_BOT_PATH}", drop_pending_updates=True,
                          allowed_updates=[], secret_token=settings.SECRET_TOKEN)
    await bot.set_my_commands(get_pull_bot_commands(i18n), scope=BotCommandScopeAllPrivateChats())


async def ping(request):
    return web.Response(text="Pong!")


def main():
    root_path = os.path.join(os.path.abspath('.'))
    if root_path not in sys.path:
        sys.path.append(root_path)

    session = AiohttpSession()
    default = DefaultBotProperties(parse_mode='HTML')
    bot_settings = {"session": session, "default": default}
    bot = Bot(token=settings.API_KEY, **bot_settings)
    storage = RedisStorage.from_url(settings.REDIS_DSN, key_builder=DefaultKeyBuilder(with_bot_id=True),
                                    connection_kwargs={"decode_responses": True})
    posting_storage = RedisStorage.from_url(settings.POSTING_REDIS_DSN, key_builder=DefaultKeyBuilder(with_bot_id=True),
                                            connection_kwargs={"decode_responses": True})
    store_storage = RedisStorage.from_url(settings.STORE_REDIS_DSN, key_builder=DefaultKeyBuilder(with_bot_id=True),
                                            connection_kwargs={"decode_responses": True})
    redis_storage = RedisCacheRepository(redis=storage.redis)
    posting_redis_storage = RedisCacheRepository(redis=posting_storage.redis)
    store_redis_storage = RedisCacheRepository(redis=store_storage.redis)

    i18n_middleware = FSMI18nMiddlewareExtended(i18n, redis_storage=redis_storage)

    main_dispatcher = Dispatcher(storage=storage)
    main_dispatcher.include_router(main_router)
    main_dispatcher.update.middleware(i18n_middleware)
    main_dispatcher.startup.register(functools.partial(on_startup, i18n=i18n))
    main_dispatcher.update.middleware(ErrorMiddleware())
    main_dispatcher.update.middleware(DbSessionMiddleware(session_pool=sessionmaker,
                                                          shared_session_pool=shared_sessionmaker,
                                                          mongo_engine=mongo_engine,
                                                          store_session_pool=store_sessionmaker))
    main_dispatcher.update.middleware(AppSessionMiddleware(
        app_session=session,
        redis_storage=redis_storage,
        posting_redis_storage=posting_redis_storage,
        store_redis_storage=store_redis_storage
    ))

    multibot_dispatcher = Dispatcher(storage=storage)
    multibot_dispatcher.include_router(child_router)
    # multibot_dispatcher.include_router(child_callback_router)
    multibot_dispatcher.update.middleware(ErrorMiddleware())
    multibot_dispatcher.update.middleware(DbSessionMiddleware(session_pool=sessionmaker,
                                                              shared_session_pool=shared_sessionmaker,
                                                              mongo_engine=mongo_engine,
                                                          store_session_pool=store_sessionmaker))
    multibot_dispatcher.update.middleware(i18n_middleware)

    multibot_dispatcher.update.middleware(AppSessionMiddleware(
        app_session=session,
        redis_storage=redis_storage,
        posting_redis_storage=posting_redis_storage,
        store_redis_storage=store_redis_storage
    ))
    if not int(settings.SKIP_INIT):
        multibot_dispatcher.startup.register(
            functools.partial(on_startup_child, session_pool=shared_sessionmaker, app_session=session, i18n=i18n)
        )

    app = web.Application()
    SimpleRequestHandler(dispatcher=main_dispatcher, bot=bot).register(app, path=settings.MAIN_BOT_PATH)
    TokenBasedRequestHandler(
        dispatcher=multibot_dispatcher,
        bot_settings=bot_settings,
    ).register(
        app,
        path=settings.OTHER_BOTS_PATH
    )

    setup_application(app, main_dispatcher, bot=bot)
    setup_application(app, multibot_dispatcher)
    app.add_routes([
        web.get('/', ping),
        web.post('/payments/cryptomus', cryptomus),
        web.post('/payments/liqpay', liqpay)
    ])
    # logging.basicConfig(level=logging.INFO)
    web.run_app(app, host=settings.WEB_SERVER_HOST, port=settings.WEB_SERVER_PORT,
                access_log=None)


if __name__ == "__main__":
    main()
