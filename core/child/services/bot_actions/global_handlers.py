import asyncio
import gc
import json
import time
from contextlib import suppress
from dataclasses import asdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter, TelegramUnauthorizedError, \
    TelegramForbiddenError, TelegramConflictError, TelegramNotFound
from aiohttp import ClientOSError
from babel import Locale
from babel.dates import format_datetime
from telegram.error import RetryAfter
from tenacity import stop_after_attempt, AsyncRetrying, RetryError

from application.services.command.bots.update_bot_settings import UpdateSettingService
from core.child.enums import ActionsEnum
from core.child.message_bank import BaseMessages
from core.child.notifications import notify_on_analyze
from core.child.services.bot_actions.helpers import get_stats_from_results, get_documents_from_cursor, get_runtime_info, \
    waiter, calculate_sleep_duration
from core.child.tools import get_bot_settings_with_connections, update_bot_settings_in_cache, get_user_locale, \
    build_bot_settings_represent_date
from core.child.tools.base import (
    build_sql_session,
    get_redis_connection_storage,
    set_bot_active_global_task_state,
    update_bot_active_global_task_state,
    clear_bot_active_global_task_state
)
from core.main.actions_messages import analyze_error_message
from core.main.callback_buttons import close_button
from core.main.utils import async_get_bot_from_token
from core_settings import settings
from domain.users_state.enums import UsersStateCollection, UsersStateActions
from domain.users_state.models import UsersState
from domain.users_state.repositories import SyncUsersStateRepository, UsersStateRepository
from infrastructure.services.redis_cache import RedisCacheKeys
from shared_globals import i18n


async def _update_bot_settings_and_notify(
        task_id,
        skip_update_settings,
        user_id,
        bot_id,
        bot,
        bot_name,
        start_at,
        success_number,
        failed_number
):
    user_locale = await get_user_locale(str(user_id))
    bot_settings = await get_bot_settings_with_connections(bot_id)
    if bot_settings:
        start_at_represent_date_str, start_at_represent_date = await build_bot_settings_represent_date(
            start_at,
            bot_settings.timezone,
            user_locale,
            format='EEEE, d MMMM Y, HH:mm'
        )
        end_at_represent_date_str, end_at_represent_date = await build_bot_settings_represent_date(
            None,
            bot_settings.timezone,
            user_locale,
            format='EEEE, d MMMM Y, HH:mm'
        )
        time_diff = get_runtime_info(
            start_at_represent_date,
            end_at_represent_date,
            user_locale
        )
        if not skip_update_settings:
            new_data = bot_settings.set_bot_task_analyze_action_finished()
            sessionmaker = build_sql_session()
            async with sessionmaker() as session:
                updated = await UpdateSettingService().update_specific_fields(
                    bot_id_=str(bot_settings.bot_id),
                    data=new_data,
                    session=session
                )
                if updated:
                    base_storage, redis_storage = get_redis_connection_storage()
                    await update_bot_settings_in_cache(
                        bot_id=str(bot_id),
                        bot_settings=bot_settings.to_dict(),
                        redis_storage=redis_storage
                    )

        with suppress(Exception):
            with i18n.context(), i18n.use_locale(user_locale or 'uk'):
                message = (
                    BaseMessages.analyze_finished_text
                    if not skip_update_settings
                    else BaseMessages.analyze_stop_text
                )
                await notify_on_analyze(
                    bot=bot,
                    chat_id=user_id,
                    message=message.format(
                        bot_name=bot_name,
                        analyze_id=task_id,
                        start_date=start_at_represent_date_str,
                        finish_date=end_at_represent_date_str,
                        total_run_diff=time_diff,
                        success_number=success_number,
                        failed_number=failed_number
                    ),
                    reply_markup=close_button()
                )


async def retry_collect_user_status_action(bot, user_state: UsersState):
    try:
        async for attempt in AsyncRetrying(stop=stop_after_attempt(20)):
            with attempt:
                try:
                    await bot.send_chat_action(
                        chat_id=int(user_state.user_id),
                        action="typing"
                    )
                    return True, user_state.user_id
                except Exception as e:
                    if isinstance(e, ClientOSError):
                        await asyncio.sleep(0.1)
                        continue
                    if hasattr(e, "retry_after") and isinstance(e, (TelegramRetryAfter, RetryAfter)):
                        print(
                            f"{user_state.chat_id} {user_state.bot_id} {user_state.user_id} "
                            f"failed with {e} retry after {e.retry_after}")
                        await asyncio.sleep(e.retry_after + 0.1)
                        continue
                    elif isinstance(e, (
                            TelegramBadRequest,
                            TelegramNotFound
                    )):
                        if 'PEER_ID_INVALID' in str(e):
                            if (
                                    datetime.now(ZoneInfo('UTC'))
                                    < user_state.processed_at.replace(tzinfo=ZoneInfo('UTC')) + timedelta(minutes=5)
                            ) or user_state.is_captcha_passed:
                                return True, user_state.user_id
                            else:
                                print(
                                    f"{user_state.chat_id} {user_state.bot_id} {user_state.user_id}"
                                    f" failed with expired 5 mins"
                                )
                                return False, user_state.user_id
                    elif isinstance(e, (
                            TelegramUnauthorizedError,
                            TelegramForbiddenError,
                            TelegramConflictError
                    )):
                        if "bot was blocked" in str(e):
                            print(f"{user_state.chat_id} {user_state.bot_id} {user_state.user_id} failed with {e}")
                            return False, user_state.user_id
                        else:
                            print(f"{user_state.chat_id} {user_state.user_id} failed with {e}")
                        break
    except RetryError:
        return False, user_state.user_id
    return False, user_state.user_id


async def analyze_user(
        bot_id,
        bot_token,
        bot,
        user_state: UsersState,
        **kwargs
):
    base_storage, redis_storage = get_redis_connection_storage()
    task_id = kwargs.get("task_id")
    try:
        result = await retry_collect_user_status_action(
            bot=bot,
            user_state=user_state
        )
        if task_id:
            await redis_storage.lpush(
                RedisCacheKeys.bot_messages_results.format(task_id=task_id),
                json.dumps(list(result)),
                expiration=60 * 60 * 24
            )
        return result
    finally:
        if task_id:
            await redis_storage.incr(
                RedisCacheKeys.bot_messages_state.format(task_id=task_id),
                1,
                expiration=60 * 60 * 24
            )


async def handle_results(bot_id, redis_storage, results_key, mongo_repo, collection, success_number, failed_number):
    task_results = await redis_storage.get_list(results_key)
    if task_results:
        success_users, failed_users = get_stats_from_results(task_results)
        if success_users:
            success_number += len(success_users)
            await mongo_repo.do_update_many(
                collection=collection,
                id_data={
                    'user_id': {'$in': list(set(success_users))},
                    'bot_id': str(bot_id)
                },
                data_to_replace={
                    "is_active": True
                }
            )
        if failed_users:
            failed_number += len(failed_users)
            await mongo_repo.do_update_many(
                collection=collection,
                id_data={
                    'user_id': {'$in': list(set(failed_users))},
                    'bot_id': str(bot_id)
                },
                data_to_replace={
                    "is_active": False
                }
            )
        await redis_storage.clear_list(results_key, len(task_results))
    return success_number, failed_number


async def analyze_bot_stats(
        task_id,
        user_id,
        bot_token,
        bot_id,
        bot_name,
        **kwargs
):
    from shared_globals import mongo_engine

    rate = 21
    stop = False
    bot = await async_get_bot_from_token(bot_token)
    start_at = datetime.now(ZoneInfo('UTC'))
    base_storage, redis_storage = get_redis_connection_storage()
    results_key = RedisCacheKeys.bot_messages_results.format(task_id=task_id)
    state_key = RedisCacheKeys.bot_messages_state.format(task_id=task_id)
    success_number = 0
    failed_number = 0
    await redis_storage.delete(results_key)
    await redis_storage.simple_set(state_key, 0)

    try:
        try:
            await bot.get_me()
        except:
            await _update_bot_settings_and_notify(
                task_id,
                stop,
                user_id,
                bot_id,
                bot,
                bot_name,
                start_at,
                success_number,
                failed_number
            )
        async with await mongo_engine.start_session() as session:
            mongo_repo = UsersStateRepository(client=session.client, session=session)
            db = mongo_repo.get_db()
            collection = await mongo_repo.get_collection(
                db=db,
                collection_name=str(UsersStateCollection.BOT_REQUESTS.value)
            )
            pipeline = mongo_repo.analyze_pipeline(bot_id)
            count_result = await collection.aggregate(pipeline).to_list(length=None)
            total_documents = next(iter(count_result), {}).get('distinct_user_ids', 0)
            pipeline_without_count = pipeline[:-1]
            await set_bot_active_global_task_state(
                bot_id=bot_id,
                task_id=task_id,
                total_expected=total_documents
            )
            cursor = collection.aggregate(pipeline_without_count)
            cursor.batch_size(rate)
            documents = await cursor.to_list(length=rate)
            while documents:
                await redis_storage.simple_set(state_key, 0)
                await update_bot_active_global_task_state(
                    bot_id=bot_id,
                    task_id=task_id,
                    total_processed=len(documents)
                )
                settings_from_cache = await get_bot_settings_with_connections(bot_id)
                if not settings_from_cache or settings_from_cache.is_not_active_global_action(task_id):
                    stop = True
                    break
                total_submitted = 0
                t = time.time()
                for user in documents:
                    r = await redis_storage.publish(
                        settings.MESSAGES_CHANNEL,
                        {
                            "bot_id": bot.id,
                            "bot_token": bot_token,
                            "user_state": asdict(UsersState.from_dict(user)),
                            "handler": ActionsEnum.ANALYZE_USER.value,
                            "task_id": str(task_id)
                        }
                    )
                    if r:
                        total_submitted += 1
                await waiter(time.time() - t, task_id, redis_storage, state_key, total_submitted)
                success_number, failed_number = await handle_results(
                    bot_id, redis_storage, results_key, mongo_repo,
                    collection, success_number, failed_number
                )
                documents = await cursor.to_list(length=rate)
            del documents
            if not stop:
                await asyncio.sleep(calculate_sleep_duration(total_documents))
                success_number, failed_number = await handle_results(
                    bot_id, redis_storage, results_key, mongo_repo,
                    collection, success_number, failed_number
                )
            await _update_bot_settings_and_notify(
                task_id,
                stop,
                user_id,
                bot_id,
                bot,
                bot_name,
                start_at,
                success_number,
                failed_number
            )
    finally:
        await redis_storage.delete(results_key)
        await redis_storage.delete(state_key)
        await clear_bot_active_global_task_state(
            bot_id=bot_id,
            task_id=task_id
        )


async def analyze_bot_stats_unique_notify(
        task_id,
        user_id,
        bot_token,
        bot_id,
        bot_name,
        **kwargs
):
    bot = await async_get_bot_from_token(bot_token)
    user_locale = await get_user_locale(user_id)
    settings_from_cache = await get_bot_settings_with_connections(bot_id)
    represent_date = format_datetime(
        datetime.now(ZoneInfo(settings_from_cache.timezone)),
        format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale)
    )
    with suppress(Exception):
        with i18n.context(), i18n.use_locale(user_locale or 'uk'):
            await notify_on_analyze(
                bot=bot,
                chat_id=user_id,
                message=analyze_error_message(
                    id_=task_id,
                    bot_name=bot_name,
                    bot_task_action_type=settings_from_cache.bot_task_action_type,
                    represent_date=represent_date
                ),
                reply_markup=close_button()
            )
