import asyncio
import datetime
import json
import typing
from contextlib import suppress
from datetime import timedelta

from babel.dates import format_timedelta
from pymongo.command_cursor import CommandCursor
from pymongo.cursor import Cursor

from core.child.notifications import notify_on_action
from core.child.tools import get_users_to_notify
from core.main.actions_messages import mailing_started_message, cleaning_started_message, bulk_request_started_message, \
    admin_mailing_started_message
from core.main.callback_buttons import close_button
from shared_globals import i18n


def get_stats_from_results(task_results):
    task_results = list(json.loads(i) for i in task_results if i is not None)
    success_users = [
        _[1] for _ in task_results if isinstance(_, list) and _[0] is True
    ]
    failed_users = [
        _[1] for _ in task_results if isinstance(_, list) and _[0] is False
    ]
    return success_users, failed_users


def get_user_received_from_results(task_results):
    accepted = sum(1 for _ in task_results if _ is True)
    not_accepted = sum(1 for _ in task_results if _ is False)
    return accepted, not_accepted


def get_documents_from_cursor(cursor: Cursor | CommandCursor, rate: int) -> list:
    chunk = []
    for i, row in enumerate(cursor):
        if i % rate == 0 and i > 0:
            yield chunk
            del chunk[:]
        chunk.append(row)
    yield chunk
    del chunk[:]


def get_runtime_info(start_at_represent_date, end_at_represent_date, user_locale):
    time_diff = (end_at_represent_date - start_at_represent_date)

    total_seconds = time_diff.total_seconds()

    # get days, remainder hours
    days, remainder = divmod(total_seconds, 86400)
    # get hours, remainder minutes
    hours, remainder = divmod(remainder, 3600)
    # get minutes, remainder seconds
    minutes, seconds = divmod(remainder, 60)

    # Initialize empty strings
    time_diff_d = ""
    time_diff_h = ""
    time_diff_m = ""
    time_diff_s = ""

    # Only calculate if days exist
    if days > 0:
        time_diff_d = format_timedelta(
            timedelta(days=days),
            locale=user_locale,
            granularity='day',
            threshold=1,
            format='narrow'
        )

    # Only calculate if hours exist
    if hours > 0:
        time_diff_h = format_timedelta(
            timedelta(hours=hours),
            locale=user_locale,
            granularity='hour',
            threshold=1,
            format='narrow'
        )

    # Only calculate if minutes exist
    if minutes > 0:
        time_diff_m = format_timedelta(
            timedelta(minutes=minutes),
            locale=user_locale,
            granularity='minute',
            threshold=1,
            format='narrow'
        )

    # Only calculate if seconds exist
    if seconds > 0:
        time_diff_s = format_timedelta(
            timedelta(seconds=seconds),
            locale=user_locale,
            granularity='second',
            threshold=1,
            format='narrow'
        )

    to_join = [time_diff_d, time_diff_h, time_diff_m, time_diff_s]
    time_diff = " ".join(_ for _ in to_join if _)
    return time_diff


async def mailing_started_notify(bot, bot_name, user_id, user_locale, mailing_id, represent_date):
    with suppress(Exception):
        with i18n.context(), i18n.use_locale(user_locale or 'uk'):
            await notify_on_action(
                bot=bot,
                chat_id=user_id,
                message=mailing_started_message(
                    id_=mailing_id,
                    bot_name=bot_name,
                    represent_date=represent_date
                ),
                reply_markup=close_button()
            )


async def admin_mailing_started_notify(bot, bot_name, user_id, user_locale, mailing_id, represent_date):
    with suppress(Exception):
        with i18n.context(), i18n.use_locale(user_locale or 'uk'):
            await notify_on_action(
                bot=bot,
                chat_id=user_id,
                message=admin_mailing_started_message(
                    id_=mailing_id,
                    bot_name=bot_name,
                    represent_date=represent_date
                ),
                reply_markup=close_button()
            )


async def cleaning_started_notify(bot, bot_name, user_id, user_locale, cleaning_id, cleaning_type,
                                  represent_date, is_regular: bool = False,
                                  admins_ids: typing.Optional[typing.List] = None):
    users = get_users_to_notify(user_id, admins_ids)
    for user_id in users:
        with suppress(Exception):
            with i18n.context(), i18n.use_locale(user_locale or 'uk'):
                await notify_on_action(
                    bot=bot,
                    chat_id=user_id,
                    message=cleaning_started_message(
                        id_=cleaning_id,
                        bot_name=bot_name,
                        represent_date=represent_date,
                        cleaning_type=cleaning_type,
                        is_regular=is_regular
                    ),
                    reply_markup=close_button()
                )


async def bulk_request_started_notify(bot, bot_name, user_id, user_locale, bulk_request_id, bulk_request_type,
                                      limit_subscription_approve: int, pending_number: int, channel_name: str,
                                      represent_date, is_regular: bool = False,
                                      admins_ids: typing.Optional[typing.List] = None):
    users = get_users_to_notify(user_id, admins_ids)
    for user_id in users:
        with suppress(Exception):
            with i18n.context(), i18n.use_locale(user_locale or 'uk'):
                await notify_on_action(
                    bot=bot,
                    chat_id=user_id,
                    message=bulk_request_started_message(
                        id_=bulk_request_id,
                        bot_name=bot_name,
                        represent_date=represent_date,
                        bulk_request_type=bulk_request_type,
                        limit_subscription_approve=limit_subscription_approve,
                        is_regular=is_regular,
                        pending_number=pending_number,
                        channel_name=channel_name
                    ),
                    reply_markup=close_button()
                )


async def waiter(current_await_time, task_id, redis_storage, state_key, total_submitted):
    start_time = datetime.datetime.now()
    retries = 0
    total_awaited = current_await_time

    async def check_awaited_time(total_awaited_):
        if total_awaited_ < 1:
            await asyncio.sleep(1 - total_awaited_)

    while True:
        try:
            marker = await redis_storage.get(state_key)
            if marker is None or marker == {}:
                await check_awaited_time(total_awaited)
                break
            marker = int(marker)
            if marker == total_submitted:
                await check_awaited_time(total_awaited)
                break
            await asyncio.sleep(0.2)
            total_awaited += 0.2
            elapsed_time = (datetime.datetime.now() - start_time).total_seconds()
            if elapsed_time >= 900:
                print(f"{task_id} in timeout, take a look!")
                break
        except Exception as e:
            retries += 1
            if retries == 5:
                break
            await check_awaited_time(total_awaited)


def calculate_sleep_duration(total_documents):
    records_per_second = 20
    base_duration = 3

    if total_documents < 100:
        return base_duration
    return base_duration + ((total_documents - 100) / 100) / records_per_second * 0.05
