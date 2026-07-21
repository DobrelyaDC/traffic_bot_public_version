import asyncio
from contextlib import suppress

from aiogram import Bot
from aiogram.exceptions import TelegramUnauthorizedError

from application.services.query.bots.get_all_bots import GetAllBotsQuery
from core_settings import settings
from .tools import get_user_locale


async def on_startup_child(session_pool, app_session, i18n):
    async with session_pool() as session:
        bots = await GetAllBotsQuery().handle(session=session)
        for child_bot in bots:
            bot = Bot(token=child_bot.token, session=app_session)
            try:
                with suppress(Exception):
                    await bot.delete_webhook(drop_pending_updates=True)
                await bot.set_webhook(
                    settings.OTHER_BOTS_URL.format(bot_token=child_bot.token),
                    drop_pending_updates=True,
                    allowed_updates=[
                        "message",
                        "edited_message",
                        "channel_post",
                        "edited_channel_post",
                        "inline_query",
                        "chosen_inline_result",
                        "callback_query",
                        "shipping_query",
                        "pre_checkout_query",
                        "poll",
                        "poll_answer",
                        "my_chat_member",
                        "chat_member",
                        "chat_join_request"
                    ]
                )
                # user_locale = await get_user_locale(str(child_bot.user_id))
                # await bot.get_me()
                # await bot.set_my_commands(
                #     get_pull_bot_commands(i18n, user_locale),
                #     scope=BotCommandScopeAllPrivateChats()
                # )
            except Exception:
                # try:
                #     await bot.delete_webhook(drop_pending_updates=True)
                # except TelegramUnauthorizedError:
                #     pass
                print(f"Broken bot {bot.token}")
