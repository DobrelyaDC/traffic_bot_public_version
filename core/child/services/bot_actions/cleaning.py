import asyncio
import gc
import time
import typing
from contextlib import suppress
from dataclasses import asdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot
from babel import Locale
from babel.dates import format_datetime

from application.services.command.bots.update_bot_settings import UpdateSettingService
from application.services.query.cleaning.get_cleaning import GetCleaningByIdQuery
from core.child.enums import ActionsEnum
from core.child.message_bank import BaseMessages
from core.child.notifications import notify_on_action
from core.child.services.bot_actions.exceptions_handler import exception_handler_decorator
from core.child.services.bot_actions.helpers import get_documents_from_cursor, get_runtime_info, \
    cleaning_started_notify, waiter, calculate_sleep_duration
from core.child.tools import get_bot_settings_with_connections, update_bot_settings_in_cache, get_user_locale, \
    build_bot_settings_represent_date, set_bot_active_global_task_state, update_bot_active_global_task_state, \
    get_bot_subscription_status
from core.child.tools.base import build_sql_session, get_redis_connection_storage, build_sql_all_sessions, \
    clear_bot_active_global_task_state, get_users_to_notify
from core.main.actions_messages import cleaning_error_message
from core.main.callback_buttons import close_button
from core.main.services import update_task, update_bot_global_actions_settings, \
    update_cleaning_state, create_cleaning_copies
from core.main.tools import BotActionTypeMapper, Cleaning
from core.main.utils import human_format, async_get_bot_from_token
from core_settings import settings
from domain.cleaning import CleaningStatusChoices, CleaningEnums, BaseCleaning
from domain.settings import SubscriptionType
from domain.users_state.enums import UsersStateCollection, UsersStateActions
from domain.users_state.models import UsersState
from domain.users_state.repositories import UsersStateRepository
from infrastructure.services.redis_cache import RedisCacheKeys
from shared_globals import i18n


async def _update_bot_settings_and_notify(
    user_locale,
    bot_settings,
    cleaning_id,
    cleaning_type,
    is_regular,
    skip_update_settings,
    user_id,
    bot_id,
    bot,
    bot_name,
    total_messages_deleted,
    start_at,
    admins_ids
):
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

    sessionmaker = build_sql_session()
    async with sessionmaker() as session:
        await update_cleaning_state(
            cleaning_id=cleaning_id,
            status=CleaningStatusChoices.SUCCESS if not skip_update_settings else CleaningStatusChoices.STOPPED,
            session=session,
            finished_at=datetime.now(ZoneInfo('UTC'))
        )
        if not skip_update_settings:
            new_data = bot_settings.set_bot_task_action_finished()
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
    users = get_users_to_notify(user_id, admins_ids)
    for user_id in users:
        with suppress(Exception):
            with i18n.context(), i18n.use_locale(user_locale or 'uk'):
                message = (
                    BaseMessages.global_action_success_cleaning
                    if not skip_update_settings
                    else BaseMessages.global_action_stopped_cleaning
                )
                await notify_on_action(
                    bot=bot,
                    chat_id=user_id,
                    message=message.format(
                        cleaning_id=cleaning_id,
                        cleaning_type=(
                            BotActionTypeMapper.cleaning_names[cleaning_type].value
                            if cleaning_type in BotActionTypeMapper.cleaning_names
                            else ""
                        ),
                        regular_name=(
                            BotActionTypeMapper.regular_cleaning_names.get(
                                is_regular,
                                BotActionTypeMapper.regular_cleaning_names[False]
                            ).value
                        ),
                        bot_name=bot_name,
                        start_date=start_at_represent_date_str,
                        finish_date=end_at_represent_date_str,
                        total_run_diff=time_diff,
                        total_deleted=human_format(total_messages_deleted),
                    ),
                    reply_markup=close_button()
                )


async def _prepare_database(sessionmaker, shared_sessionmaker, cleaning_id: str, task_id: str,
                            bot_id: int, user_id: str) -> tuple[BaseCleaning | None, int]:
    rate = 21
    async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
        cleaning_from_db = await GetCleaningByIdQuery().handle(
            id_=str(cleaning_id),
            session=session
        )
        await update_cleaning_state(
            cleaning_id=str(cleaning_from_db.id),
            status=CleaningStatusChoices.RUNNING,
            session=session,
            finished_at=None
        )
        await update_task(
            task_id=task_id,
            session=session,
        )
        if cleaning_from_db:
            base_storage, redis_storage = get_redis_connection_storage()
            await update_bot_global_actions_settings(
                cleaning_from_db.schedule_task_id,
                UsersStateActions.CLEANING,
                bot_id,
                session,
                shared_session,
                redis_storage
            )
            await create_cleaning_copies(
                cleaning=Cleaning(**cleaning_from_db.to_post()),
                session=session,
                shared_session=shared_session,
                user_id=user_id
            )
    return cleaning_from_db, rate


async def _handle_sub_status(task_id, cleaning_id, sessionmaker):
    async with sessionmaker() as session:
        await update_cleaning_state(
            cleaning_id=cleaning_id,
            status=CleaningStatusChoices.SUCCESS,
            session=session,
            finished_at=datetime.now(ZoneInfo('UTC'))
        )
        await update_task(
            task_id=task_id,
            session=session,
            command='set_success'
        )


async def handle_results(redis_storage, results_key, total_messages_deleted):
    task_results = await redis_storage.get(results_key)
    if task_results:
        if isinstance(task_results, int):
            await redis_storage.decrby(results_key, task_results)
        total_messages_deleted += task_results
    return total_messages_deleted


@exception_handler_decorator(source=UsersStateActions.CLEANING)
async def process_cleaning(
    task_id,
    user_id,
    bot_token,
    bot_id,
    bot_name,
    cleaning_id: str,
    admins_ids: typing.Optional[typing.List] = None,
    **kwargs
):
    from shared_globals import mongo_engine
    stop = False
    bot = await async_get_bot_from_token(bot_token)

    total_messages_deleted = 0
    start_at = datetime.now(ZoneInfo('UTC'))
    sessionmaker, shared_sessionmaker = build_sql_all_sessions()
    user_locale = await get_user_locale(str(user_id))
    bot_settings = await get_bot_settings_with_connections(bot_id)
    sub_allowance: SubscriptionType = get_bot_subscription_status(bot_settings)

    if not sub_allowance.cleaning:
        return await _handle_sub_status(task_id, cleaning_id, sessionmaker)

    cleaning_from_db, rate = await _prepare_database(
        sessionmaker,
        shared_sessionmaker,
        cleaning_id,
        task_id,
        bot_id,
        user_id
    )

    start_at_represent_date_str, start_at_represent_date = await build_bot_settings_represent_date(
        start_at,
        bot_settings.timezone,
        user_locale,
        format='EEEE, d MMMM Y, HH:mm'
    )
    base_storage, redis_storage = get_redis_connection_storage()
    cleaning_type = cleaning_from_db.cleaning_type if cleaning_from_db else ""
    is_regular = cleaning_from_db.is_regular if cleaning_from_db else False
    results_key = RedisCacheKeys.bot_messages_results.format(task_id=task_id)
    state_key = RedisCacheKeys.bot_messages_state.format(task_id=task_id)
    await redis_storage.delete(results_key)
    await redis_storage.simple_set(state_key, 0)

    await cleaning_started_notify(
        bot=bot,
        bot_name=bot_name,
        user_id=user_id,
        user_locale=user_locale,
        cleaning_id=cleaning_id,
        cleaning_type=cleaning_type,
        represent_date=start_at_represent_date_str,
        is_regular=is_regular,
        admins_ids=admins_ids
    )

    try:
        if cleaning_from_db:
            try:
                await bot.get_me()
            except:
                await _update_bot_settings_and_notify(
                    user_locale,
                    bot_settings,
                    cleaning_id,
                    cleaning_type,
                    is_regular,
                    True,
                    user_id,
                    bot_id,
                    bot,
                    bot_name,
                    total_messages_deleted,
                    start_at,
                    admins_ids
                )
                return
            async with await mongo_engine.start_session() as session:
                mongo_repo = UsersStateRepository(client=session.client, session=session)
                db = mongo_repo.get_db()
                collection = await mongo_repo.get_collection(
                    db=db,
                    collection_name=str(UsersStateCollection.BOT_REQUESTS.value)
                )
                pipeline = mongo_repo.cleaning_pipeline(bot_id)
                count_result = await collection.aggregate(pipeline).to_list(length=None)
                total_documents = next(iter(count_result), {}).get('distinct_user_ids', 0)

                await set_bot_active_global_task_state(
                    bot_id=bot_id,
                    task_id=task_id,
                    total_expected=total_documents
                )

                pipeline_without_count = pipeline[:-1]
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
                    if not settings_from_cache or settings_from_cache.is_not_active_global_action(
                        cleaning_from_db.schedule_task_id
                    ):
                        stop = True
                        break

                    total_submitted = 0
                    t = time.time()
                    for user in documents:
                        user_state = UsersState.from_dict(user)
                        greetings_allowed = user_state.greetings_msg_ids and cleaning_from_db.clear_greetings_allowed()
                        mailing_allowed = user_state.mailing_msg_ids and cleaning_from_db.clear_mailing_allowed()

                        if greetings_allowed:
                            r = await redis_storage.publish(
                                settings.MESSAGES_CHANNEL,
                                {
                                    "bot_id": bot.id,
                                    "bot_token": bot_token,
                                    "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                                    "handler": ActionsEnum.DELETE_MESSAGE.value,
                                    "message_ids": user_state.greetings_msg_ids,
                                    "column": 'greetings_msg_ids',
                                    "from_bulk": True,
                                    "task_id": str(task_id)
                                }
                            )
                            if r:
                                total_submitted += 1
                                if mailing_allowed:
                                    await asyncio.sleep(0.03)

                        if mailing_allowed:
                            r = await redis_storage.publish(
                                settings.MESSAGES_CHANNEL,
                                {
                                    "bot_id": bot.id,
                                    "bot_token": bot_token,
                                    "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                                    "handler": ActionsEnum.DELETE_MESSAGE.value,
                                    "message_ids": user_state.mailing_msg_ids,
                                    "column": 'mailing_msg_ids',
                                    "from_bulk": True,
                                    "task_id": str(task_id)
                                }
                            )
                            if r:
                                total_submitted += 1
                        del user_state

                    await waiter(time.time() - t, task_id, redis_storage, state_key, total_submitted)
                    total_messages_deleted = await handle_results(redis_storage, results_key, total_messages_deleted)
                    documents = await cursor.to_list(length=rate)

            del documents
            if not stop:
                await asyncio.sleep(calculate_sleep_duration(total_documents))
                total_messages_deleted = await handle_results(redis_storage, results_key, total_messages_deleted)

            await _update_bot_settings_and_notify(
                user_locale,
                bot_settings,
                cleaning_id,
                cleaning_type,
                is_regular,
                stop,
                user_id,
                bot_id,
                bot,
                bot_name,
                total_messages_deleted,
                start_at,
                admins_ids
            )
    finally:
        await redis_storage.delete(results_key)
        await redis_storage.delete(state_key)
        await clear_bot_active_global_task_state(
            bot_id=bot_id,
            task_id=task_id
        )
        async with sessionmaker() as session:
            await update_task(
                task_id=task_id,
                session=session,
                command='set_success'
            )


@exception_handler_decorator(source=UsersStateActions.CLEANING)
async def send_cleaning_duplicate_notify(
    task_id,
    user_id,
    bot_token,
    bot_id,
    bot_name,
    cleaning_id: str,
    admins_ids: typing.Optional[typing.List] = None,
    **kwargs
):
    sessionmaker = build_sql_session()
    user_locale = await get_user_locale(str(user_id))
    settings_from_cache = await get_bot_settings_with_connections(bot_id)
    sub_allowance: SubscriptionType = get_bot_subscription_status(settings_from_cache)
    represent_date = format_datetime(
        datetime.now(ZoneInfo(settings_from_cache.timezone)),
        format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale)
    )

    async with sessionmaker() as session:
        cleaning_from_db = await GetCleaningByIdQuery().handle(
            id_=str(cleaning_id),
            session=session
        )
        await update_task(
            task_id=task_id,
            session=session,
            command='set_success'
        )
        await update_cleaning_state(
            cleaning_id=cleaning_id,
            status=CleaningStatusChoices.FAILED,
            session=session,
            finished_at=datetime.now(ZoneInfo('UTC'))
        )
    if not sub_allowance.cleaning:
        return

    bot = await async_get_bot_from_token(bot_token)
    users = get_users_to_notify(user_id, admins_ids)
    for user_id in users:
        with suppress(Exception):
            with i18n.context(), i18n.use_locale(user_locale or 'uk'):
                await notify_on_action(
                    bot=bot,
                    chat_id=user_id,
                    message=cleaning_error_message(
                        id_=cleaning_id,
                        bot_name=bot_name,
                        bot_task_action_type=settings_from_cache.bot_task_action_type,
                        cleaning_type=cleaning_from_db.cleaning_type if cleaning_from_db else "",
                        represent_date=represent_date,
                        is_regular=cleaning_from_db.is_regular if cleaning_from_db else False,
                    ),
                    reply_markup=close_button()
                )


