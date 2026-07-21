import functools

from aiogram import Bot
from aiogram.enums import ParseMode

from core.child.retry_handlers import retry_bot_action
from core.main.utils import async_get_bot_from_token
from core_settings import settings


async def notify_user_from_main_bot(bot: Bot, chat_id: str | int, message: str, reply_markup):
    return await bot.send_message(
        chat_id=chat_id,
        text=message,
        parse_mode=ParseMode.HTML.value,
        reply_markup=reply_markup
    )


async def notify_user_from_target_bot(bot: Bot, chat_id: str | int, message: str, reply_markup):
    return await bot.send_message(
        chat_id=chat_id,
        text=message,
        parse_mode=ParseMode.HTML.value,
        reply_markup=reply_markup
    )


async def notify_on_analyze(bot: Bot, chat_id: str | int, message: str, reply_markup=None):
    main_bot = await async_get_bot_from_token(settings.API_KEY)
    try:
        await retry_bot_action(
            functools.partial(notify_user_from_main_bot, bot=main_bot, chat_id=chat_id, message=message,
                              reply_markup=reply_markup)
        )
    except Exception as e_target:  # noqa
        try:
            await retry_bot_action(
                functools.partial(notify_user_from_target_bot, bot=bot, chat_id=chat_id, message=message,
                                  reply_markup=reply_markup))
        except Exception as e_main:  # noqa
            pass


async def notify_on_action(bot: Bot, chat_id: str | int, message: str, reply_markup=None):
    main_bot = await async_get_bot_from_token(settings.API_KEY)
    try:
        await retry_bot_action(
            functools.partial(notify_user_from_main_bot, bot=main_bot, chat_id=chat_id, message=message,
                              reply_markup=reply_markup)
        )
    except Exception as e_target:  # noqa
        try:
            await retry_bot_action(
                functools.partial(notify_user_from_target_bot, bot=bot, chat_id=chat_id, message=message,
                                  reply_markup=reply_markup)
            )
        except Exception as e_main:  # noqa
            pass


async def notify_from_main(chat_id: str | int, message: str, reply_markup=None):
    main_bot = await async_get_bot_from_token(settings.API_KEY)
    try:
        await retry_bot_action(
            functools.partial(notify_user_from_main_bot, bot=main_bot, chat_id=chat_id, message=message,
                              reply_markup=reply_markup)
        )
    except Exception as e_target:  # noqa
        pass
