import asyncio
import datetime
from dataclasses import dataclass

from aiogram import Bot
from numerize import numerize

from core.child.tools import get_user_locale
from core.main.message_bank import BaseMessages
from domain.bots import BotType, BaseBot
from aiogram.utils.i18n import lazy_gettext as _, gettext

from domain.users import BaseUser


def parser_bot_token_from_text(*, text: str) -> str:
    return text.split("\n\n")[1] if len(text.split("\n\n")) > 1 else text


def human_format(num):
    return numerize.numerize(num)


async def async_get_bot_from_token(token, force_set: bool = False) -> Bot:
    from shared_globals import BOTS_POOL, POOL_LOCK, shared_aiohttp_session
    if token not in BOTS_POOL or force_set:
        async with POOL_LOCK:
            bot = Bot(token, session=shared_aiohttp_session)
            BOTS_POOL[token] = bot
            return bot
    return BOTS_POOL[token]


async def send_news_to_users(users: tuple[BaseUser, ...], text: str, bot: Bot):
    from core.main.callback_buttons import close_button
    from shared_globals import i18n

    for user in users:
        locale = await get_user_locale(str(user.user_id))
        try:
            with i18n.context(), i18n.use_locale(locale):
                await bot.send_message(
                    chat_id=user.user_id,
                    text=text,
                    reply_markup=close_button(),
                    parse_mode="HTML"
                )
        except Exception as e:
            pass
        await asyncio.sleep(0.3)


async def send_admin_message_to_users(db_bots: tuple[BaseBot, ...], time: datetime.datetime, bot: Bot):
    from core.main.callback_buttons import close_button
    from babel.dates import format_datetime
    from babel.core import Locale
    from shared_globals import i18n

    for db_bot in db_bots:
        locale = await get_user_locale(str(db_bot.user_id))
        try:
            with i18n.context(), i18n.use_locale(locale):
                await bot.send_message(
                    chat_id=db_bot.user_id,
                    text=BaseMessages.admin_message.format(
                        time=format_datetime(time, format='EEEE, d MMMM Y, HH:mm', locale=Locale(locale)),
                        bots_text=db_bot.name
                    ),
                    reply_markup=close_button(),
                    parse_mode="HTML"
                )
        except Exception as e:
            pass
        await asyncio.sleep(0.3)


@dataclass
class IndexBotTypeMapper:
    index_from_db_names = {
        BotType.POSTING: _("Nova Постинг"),
        BotType.TRAFFIC: _("Nova Трафик"),
        BotType.STORE: _("Nova Магазин")
    }
