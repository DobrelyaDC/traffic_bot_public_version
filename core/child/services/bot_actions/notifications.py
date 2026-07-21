import asyncio
import datetime
import typing
from zoneinfo import ZoneInfo

from aiogram import Bot

from application.services.query.bots.get_all_bots import GetAllBotsQuery
from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.bots.get_subscriptions import GetSubscriptionsService
from application.services.query.cleaning.get_cleaning import GetAllCleaningByBotIdQuery
from core.child.message_bank import BaseMessages
from core.child.notifications import notify_on_action
from core.child.tools import build_sql_all_sessions, get_user_locale, build_bot_settings_represent_date
from core.main.callback_buttons import close_button
from core.main.utils import async_get_bot_from_token
from domain.cleaning import BaseCleaning
from domain.settings import NotificationEnums
from shared_globals import i18n


async def _notify_admin(admin, bot_setting, bot, bot_from_db, me, target_days, day_prefix):
    user_locale = await get_user_locale(admin.user_id)
    valid_until_subscription, _ = await build_bot_settings_represent_date(
        bot_setting.subscribe_until,
        bot_setting.timezone,
        user_locale,
        format='EEEE, d MMMM Y, HH:mm'
    )
    with i18n.context(), i18n.use_locale(user_locale or 'uk'):
        await notify_on_action(
            bot=bot,
            chat_id=bot_from_db.user_id,
            message=BaseMessages.subscribe_expire_text.format(
                bot_name=me.username,
                days=target_days,
                represent_date=valid_until_subscription,
                day_prefix=day_prefix
            ),
            reply_markup=close_button()
        )


async def _process_notify(shared_session, target_data, target_days):
    bots = await GetAllBotsQuery().get_all_ids_full_load(
        ids_=list(set(target_data.keys())),
        session=shared_session
    )
    bots_bank = {str(bot.id): bot for bot in bots}
    for bot_setting in target_data.values():
        if bot_setting.notification.get(NotificationEnums.subscription, True) is False:
            return

        bot_from_db = bots_bank.get(str(bot_setting.bot_id))

        if bot_from_db:
            bot = await async_get_bot_from_token(bot_from_db.token)
            try:
                me = await bot.get_me()
            except:  # noqa
                continue
            try:
                user_locale = await get_user_locale(bot_from_db.user_id)
                valid_until_subscription, _ = await build_bot_settings_represent_date(
                    bot_setting.subscribe_until,
                    bot_setting.timezone,
                    user_locale,
                    format='EEEE, d MMMM Y, HH:mm'
                )
                day_prefix = {
                    1: BaseMessages.subscribe_expire_day_prefix_text,
                    3: BaseMessages.subscribe_expire_end_days_prefix_text,
                    5: BaseMessages.subscribe_expire_days_prefix_text
                }[target_days]
                with i18n.context(), i18n.use_locale(user_locale or 'uk'):
                    await notify_on_action(
                        bot=bot,
                        chat_id=bot_from_db.user_id,
                        message=BaseMessages.subscribe_expire_text.format(
                            bot_name=me.username,
                            days=target_days,
                            represent_date=valid_until_subscription,
                            day_prefix=day_prefix
                        ),
                        reply_markup=close_button()
                    )
                for admin in bot_from_db.admins:
                    await _notify_admin(admin, bot_setting, bot, bot_from_db, me, target_days, day_prefix)
                    await asyncio.sleep(0.5)
            except Exception as e:
                print(f"Send notification subscription for {bot.id} failed with {e}")


async def notify_on_subscription_expire():
    sessionmaker, shared_sessionmaker = build_sql_all_sessions()
    async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
        today = datetime.datetime.now(tz=ZoneInfo('UTC')).replace(
            second=0, microsecond=0
        )
        collect_subs = today + datetime.timedelta(days=7)
        five_days_from_now = today + datetime.timedelta(days=5)
        three_days_from_now = today + datetime.timedelta(days=3)
        one_day_from_now = today + datetime.timedelta(days=1)
        collect_expired = await GetSubscriptionsService().collect_subscriptions(
            session=session,
            now=today,
            target_date=collect_subs
        )
        five_days_notify = {}
        three_days_notify = {}
        one_day_notify = {}
        for bot_settings_to_check in collect_expired:
            if bot_settings_to_check.subscribe_until.date() == five_days_from_now.date():
                five_days_notify[str(bot_settings_to_check.bot_id)] = bot_settings_to_check
            elif bot_settings_to_check.subscribe_until.date() == three_days_from_now.date():
                three_days_notify[str(bot_settings_to_check.bot_id)] = bot_settings_to_check
            elif bot_settings_to_check.subscribe_until.date() == one_day_from_now.date():
                one_day_notify[str(bot_settings_to_check.bot_id)] = bot_settings_to_check

        if five_days_notify:
            await _process_notify(shared_session, five_days_notify, 5)

        if three_days_notify:
            await _process_notify(shared_session, three_days_notify, 3)

        if one_day_notify:
            await _process_notify(shared_session, one_day_notify, 1)


async def _process_notify_cleaning(bots_bank_: dict, bot_settings_bank_: dict,
                                   target_lst: typing.List[BaseCleaning], target_hours: int):
    for target in target_lst:
        bot_from_db = bots_bank_.get(str(target.bot_id))
        if bot_from_db:
            bot_setting = bot_settings_bank_.get(str(target.bot_id))
            if bot_setting and bot_setting.notification.get(NotificationEnums.cleaning, True) is False:
                return
            bot = await async_get_bot_from_token(bot_from_db.token)
            try:
                me = await bot.get_me()
            except:  # noqa
                continue
            try:
                user_locale = await get_user_locale(bot_from_db.user_id)
                message = (
                    BaseMessages.cleaning_suggest_one_day
                    if target_hours == 24
                    else BaseMessages.cleaning_suggest_forty_hours
                )
                with i18n.context(), i18n.use_locale(user_locale or 'uk'):
                    await notify_on_action(
                        bot=bot,
                        chat_id=bot_from_db.user_id,
                        message=message.format(
                            bot_name=me.username,
                        ),
                        reply_markup=close_button()
                    )
                for admin in bot_from_db.admins:
                    user_locale = await get_user_locale(admin.user_id)
                    with i18n.context(), i18n.use_locale(user_locale or 'uk'):
                        await notify_on_action(
                            bot=bot,
                            chat_id=bot_from_db.user_id,
                            message=message.format(
                                bot_name=me.username,
                            ),
                            reply_markup=close_button()
                        )
                    await asyncio.sleep(0.5)
            except Exception as e:
                print(f"Send notification cleaning for {bot.id} failed with {e}")


async def notify_on_cleaning_suggest():
    sessionmaker, shared_sessionmaker = build_sql_all_sessions()
    async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
        today = datetime.datetime.now(tz=ZoneInfo('UTC')).replace(
            second=0, microsecond=0
        )
        one_day = today - datetime.timedelta(hours=24)
        forty_hours = today - datetime.timedelta(hours=40)

        one_day_cleanings_to_process = []
        forty_hours_cleanings_to_process = []
        bot_ids = set()

        one_day_cleanings = await GetAllCleaningByBotIdQuery().get_cleanings_within_time_range(
            session=session,
            time_threshold=one_day
        )
        forty_hours_cleanings = await GetAllCleaningByBotIdQuery().get_cleanings_within_time_range(
            session=session,
            time_threshold=forty_hours
        )

        for one_day_cleaning in one_day_cleanings:
            if str(one_day_cleaning.bot_id) not in bot_ids:
                bot_ids.add(str(one_day_cleaning.bot_id))
                one_day_cleanings_to_process.append(one_day_cleaning)

        for forty_hours_cleaning in forty_hours_cleanings:
            # check if 24 not exists
            if str(forty_hours_cleaning.bot_id) not in bot_ids:
                bot_ids.add(str(forty_hours_cleaning.bot_id))
                forty_hours_cleanings_to_process.append(forty_hours_cleaning)

        if bot_ids:
            bots = await GetAllBotsQuery().get_all_ids_full_load(
                ids_=list(bot_ids),
                session=shared_session
            )
            bot_settings = await GetBotSettingsByIdQuery(None).get_all_by_ids(
                ids_=list(bot_ids),
                session=session
            )
            bots_bank = {str(bot.id): bot for bot in bots}
            bot_settings_bank = {str(bot_setting.bot_id): bot_setting for bot_setting in bot_settings}

            if one_day_cleanings_to_process and bots_bank:
                await _process_notify_cleaning(bots_bank, bot_settings_bank,
                                               one_day_cleanings_to_process, 24)
            if forty_hours_cleanings_to_process and bots_bank:
                await _process_notify_cleaning(bots_bank, bot_settings_bank,
                                               forty_hours_cleanings_to_process, 40)
