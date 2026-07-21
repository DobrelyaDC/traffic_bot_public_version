import asyncio
import datetime
import functools
import json
import time
import typing
from contextlib import suppress
from dataclasses import asdict
from zoneinfo import ZoneInfo

from asgiref.sync import sync_to_async
from babel import Locale
from babel.dates import format_datetime

from application.services.command.bots.update_bot_settings import UpdateSettingService
from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.bots.get_bots_by_id import GetAllBotsByUserIdQuery
from application.services.query.mailings.get_mailing_ignores import GetIgnoreMailingsByContentTypeQuery
from application.services.query.mailings.get_mailings import GetMailingByIdQuery
from core.child.enums import ActionsEnum
from core.child.message_bank import BaseMessages
from core.child.notifications import notify_on_action
from core.child.retry_handlers import retry_user_request_message_action
from core.child.services.bot_actions.exceptions_handler import exception_handler_decorator
from core.child.services.bot_actions.helpers import get_stats_from_results, get_documents_from_cursor, get_runtime_info, \
    mailing_started_notify, waiter, calculate_sleep_duration, admin_mailing_started_notify
from core.child.services.send_message import send_default_greeting_message
from core.child.tools import get_bot_settings_with_connections, update_bot_settings_in_cache, get_user_locale, \
    build_bot_settings_represent_date, set_bot_active_global_task_state, update_bot_active_global_task_state, \
    get_bot_subscription_status
from core.child.tools.base import build_sql_session, get_redis_connection_storage, build_sql_all_sessions, \
    clear_bot_active_global_task_state, del_bot_active_global_task_state
from core.child.tools.dynamic_attributes import apply_dynamic_attributes
from core.logger_utils import build_logger
from core.main.actions_messages import mailing_error_message, admin_mailing_error_message
from core.main.callback_buttons import close_button
from core.main.services import update_task, update_mailing_state, update_bot_global_actions_settings, \
    create_mailing_copies
from core.main.tools import MailingPost
from core.main.utils import human_format, async_get_bot_from_token
from core_settings import settings
from domain.mailings import MailingStatusChoices, BaseMailing, IgnoreMailingsChoices
from domain.settings import HANDLE_ALL_MAILING_USERS, SubscriptionType
from domain.settings.services import get_bots_ids_from_admin_mailing
from domain.users_state.enums import UsersStateCollection, UsersStateActions
from domain.users_state.models import UsersState
from domain.users_state.repositories import SyncUsersStateRepository, UsersStateRepository
from huey_app import huey_app
from infrastructure.services.redis_cache import RedisCacheKeys
from shared_globals import i18n

logger = build_logger(__name__)


async def _notify_on_finish(
    user_locale,
    is_admin_mailing,
    skip_update_settings,
    bot,
    user_id,
    mailing_id,
    bot_name,
    start_at_represent_date_str,
    end_at_represent_date_str,
    time_diff,
    total_success_users,
    total_failed_users
):
    with suppress(Exception):
        with i18n.context(), i18n.use_locale(user_locale or 'uk'):
            if is_admin_mailing:
                message = (
                    BaseMessages.global_action_success_admin_mailing
                    if not skip_update_settings
                    else BaseMessages.global_action_stopped_admin_mailing
                )
            else:
                message = (
                    BaseMessages.global_action_success_mailing
                    if not skip_update_settings
                    else BaseMessages.global_action_stopped_mailing
                )
            await notify_on_action(
                bot=bot,
                chat_id=user_id,
                message=message.format(
                    mailing_id=mailing_id,
                    bot_name=bot_name,
                    start_date=start_at_represent_date_str,
                    finish_date=end_at_represent_date_str,
                    total_run_diff=time_diff,
                    total_received=human_format(total_success_users),
                    total_failed=human_format(total_failed_users),
                ),
                reply_markup=close_button()
            )


async def _update_bot_settings_and_notify(
    user_locale,
    bot_settings,
    mailing_id,
    skip_update_settings,
    user_id,
    bot_id,
    bot,
    bot_name,
    total_success_users,
    total_failed_users,
    start_at,
    is_admin_mailing: bool = False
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
        await update_mailing_state(
            mailing_id=mailing_id,
            status=MailingStatusChoices.SUCCESS if not skip_update_settings else MailingStatusChoices.STOPPED,
            session=session,
            finished_at=datetime.datetime.now(ZoneInfo('UTC'))
        )
        # if not stop
        if not skip_update_settings:
            new_settings_data = bot_settings.set_bot_task_action_finished()
            updated = await UpdateSettingService().update_specific_fields(
                bot_id_=str(bot_settings.bot_id),
                data=new_settings_data,
                session=session
            )
            if updated:
                base_storage, redis_storage = get_redis_connection_storage()
                await update_bot_settings_in_cache(
                    bot_id=str(bot_id),
                    bot_settings=bot_settings.to_dict(),
                    redis_storage=redis_storage
                )
    await _notify_on_finish(
        user_locale,
        is_admin_mailing,
        skip_update_settings,
        bot,
        user_id,
        mailing_id,
        bot_name,
        start_at_represent_date_str,
        end_at_represent_date_str,
        time_diff,
        total_success_users,
        total_failed_users
    )


async def _update_bot_settings_admin_mailing(
    bot_id
):
    sessionmaker, shared_sessionmaker = build_sql_all_sessions()
    async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
        base_storage, redis_storage = get_redis_connection_storage()
        await update_bot_global_actions_settings(
            None,
            None,
            bot_id,
            session,
            shared_session,
            redis_storage
        )


async def _create_redis_message(user, bot_id, bot_token, mailing_data, task_id):
    return {
        "bot_id": bot_id,
        "bot_token": bot_token,
        "user_state": asdict(UsersState.from_dict(user)),
        "handler": ActionsEnum.SEND_MAILING_MESSAGE.value,
        "mailing_data": mailing_data,
        "task_id": str(task_id)
    }


async def send_mailing_to_user(
    bot_id,
    bot_token,
    bot,
    user_state: UsersState,
    mailing_data: dict,
    **kwargs
):
    task_id = kwargs.get("task_id")
    base_storage, redis_storage = get_redis_connection_storage()
    bot_settings = await get_bot_settings_with_connections(bot_id)
    post = MailingPost(**mailing_data)
    try:
        # mock text to apply dynamic attributes
        apply_dynamic_attributes(
            target=post,
            user_data=user_state.user_data,
            tz=bot_settings.timezone
        )
        msg, msg_ids = await retry_user_request_message_action(
            user_state=user_state,
            func=functools.partial(
                send_default_greeting_message,
                post=post,
                channel_id=user_state.user_id,
                bot=bot
            ),
            with_update=False
        )
        if msg:
            await redis_storage.publish(
                settings.ACTIONS_CHANNEL,
                {
                    "function_name": "async_bot_delete_message_task_prepare",
                    "cleaning": post.cleaning if (hasattr(post, 'cleaning') and post.cleaning > 0) else None,
                    "bot_id": bot.id,
                    "bot_token": bot.token,
                    "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                    "message_ids": msg_ids,
                    "column": 'mailing_msg_ids'
                }
            )
        if task_id:
            await redis_storage.lpush(
                RedisCacheKeys.bot_messages_results.format(task_id=str(task_id)),
                json.dumps([user_state.is_active, user_state.user_id]),
                expiration=60 * 60 * 24
            )
        return
    finally:
        if task_id:
            await redis_storage.incr(
                RedisCacheKeys.bot_messages_state.format(task_id=str(task_id)),
                1,
                expiration=60 * 60 * 24
            )


async def _prepare_database(sessionmaker, shared_sessionmaker, mailing_id: str, task_id: str,
                            bot_id: int, user_id: str, sub_allowance: SubscriptionType) -> typing.Optional[BaseMailing]:
    async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
        mailing_from_db = await GetMailingByIdQuery().handle(
            id_=str(mailing_id),
            session=session
        )
        await update_mailing_state(
            mailing_id=str(mailing_from_db.id),
            status=MailingStatusChoices.RUNNING,
            session=session,
            finished_at=None
        )
        await update_task(
            task_id=task_id,
            session=session,
        )
        if mailing_from_db:
            base_storage, redis_storage = get_redis_connection_storage()
            await update_bot_global_actions_settings(
                mailing_from_db.schedule_task_id,
                UsersStateActions.MAILING,
                bot_id,
                session,
                shared_session,
                redis_storage
            )
            if sub_allowance.copy_mailing:
                await create_mailing_copies(
                    mailing_post=MailingPost(**mailing_from_db.to_post()),
                    session=session,
                    shared_session=shared_session,
                    user_id=user_id
                )
    return mailing_from_db


async def handle_results(bot_id, redis_storage, results_key, mongo_repo, collection,
                         total_success_users, total_failed_users,
                         with_update: bool = True, is_admin_mailing: bool = False):
    task_results = await redis_storage.get_list(results_key)
    if task_results:
        success_users, failed_users = get_stats_from_results(task_results)
        if success_users:
            total_success_users += len(success_users)
        if failed_users:
            total_failed_users += len(failed_users)
            if with_update:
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
            if is_admin_mailing:
                await mongo_repo.do_update_many(
                    collection=collection,
                    id_data={
                        'user_id': {'$in': list(set(failed_users))},
                        'bot_id': str(bot_id)
                    },
                    data_to_replace={
                        "is_mailing_not_active_user": True
                    }
                )

        await redis_storage.clear_list(results_key, len(task_results))
    return total_success_users, total_failed_users


@exception_handler_decorator(source=UsersStateActions.MAILING)
async def send_mailings(
    task_id,
    user_id,
    bot_token,
    bot_id,
    bot_name,
    mailing_id: str,
    **kwargs
):
    from shared_globals import mongo_engine

    rate = 21
    stop = False
    bot = await async_get_bot_from_token(bot_token)
    total_success_users = 0   
    total_failed_users = 0
    start_at = datetime.datetime.now(ZoneInfo('UTC'))
    sessionmaker, shared_sessionmaker = build_sql_all_sessions()
    user_locale = await get_user_locale(str(user_id))
    bot_settings = await get_bot_settings_with_connections(bot_id)

    sub_allowance = get_bot_subscription_status(bot_settings)

    mailing_from_db = await _prepare_database(
        sessionmaker,
        shared_sessionmaker,
        mailing_id,
        task_id,
        bot_id,
        user_id,
        sub_allowance
    )
    start_at_represent_date_str, start_at_represent_date = await build_bot_settings_represent_date(
        start_at,
        bot_settings.timezone,
        user_locale,
        format='EEEE, d MMMM Y, HH:mm'
    )
    await mailing_started_notify(
        bot=bot,
        bot_name=bot_name,
        user_id=user_id,
        user_locale=user_locale,
        mailing_id=mailing_id,
        represent_date=start_at_represent_date_str
    )
    base_storage, redis_storage = get_redis_connection_storage()
    results_key = RedisCacheKeys.bot_messages_results.format(task_id=task_id)
    state_key = RedisCacheKeys.bot_messages_state.format(task_id=task_id)
    await redis_storage.delete(results_key)
    await redis_storage.simple_set(state_key, 0)

    try:
        if mailing_from_db:
            mailing_data = mailing_from_db.to_post()
            try:
                await bot.get_me()
            except:
                await _update_bot_settings_and_notify(
                    user_locale,
                    bot_settings,
                    mailing_id,
                    True,
                    user_id,
                    bot_id,
                    bot,
                    bot_name,
                    total_success_users,
                    total_failed_users,
                    start_at
                )
                return

            async with await mongo_engine.start_session() as session:
                mongo_repo = UsersStateRepository(client=session.client, session=session)
                db = mongo_repo.get_db()
                collection = await mongo_repo.get_collection(
                    db=db,
                    collection_name=str(UsersStateCollection.BOT_REQUESTS.value)
                )
                pipeline = mongo_repo.mailing_pipeline(bot_id)
                if sub_allowance.allowed_mailing_users is not HANDLE_ALL_MAILING_USERS:
                    limits = {"$limit": sub_allowance.allowed_mailing_users}
                    pipeline.insert(-2, limits)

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
                    if not settings_from_cache or settings_from_cache.is_not_active_global_action(
                        mailing_from_db.schedule_task_id
                    ):
                        stop = True
                        break

                    total_submitted = 0
                    t = time.time()
                    for user in documents:
                        r = await redis_storage.publish(
                                settings.MESSAGES_CHANNEL,
                                await _create_redis_message(user, bot.id, bot_token, mailing_data, task_id)
                            )
                        if r:
                            total_submitted += 1

                    await waiter(time.time() - t, task_id, redis_storage, state_key, total_submitted)
                    total_success_users, total_failed_users = await handle_results(
                        bot_id,
                        redis_storage,
                        results_key,
                        mongo_repo,
                        collection,
                        total_success_users,
                        total_failed_users
                    )
                    documents = await cursor.to_list(length=rate)

                if not stop:
                    await asyncio.sleep(calculate_sleep_duration(total_documents))
                    total_success_users, total_failed_users = await handle_results(
                        bot_id,
                        redis_storage,
                        results_key,
                        mongo_repo,
                        collection,
                        total_success_users,
                        total_failed_users
                    )
                await _update_bot_settings_and_notify(
                    user_locale,
                    bot_settings,
                    mailing_id,
                    stop,
                    user_id,
                    bot_id,
                    bot,
                    bot_name,
                    total_success_users,
                    total_failed_users,
                    start_at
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


@exception_handler_decorator(source=UsersStateActions.MAILING)
async def send_mailings_duplicate_notify(
    task_id,
    user_id,
    bot_token,
    bot_id,
    bot_name,
    mailing_id: str,
    **kwargs
):
    bot = await async_get_bot_from_token(bot_token)
    sessionmaker = build_sql_session()
    user_locale = await get_user_locale(str(user_id))
    settings_from_cache = await get_bot_settings_with_connections(bot_id)
    represent_date = format_datetime(
        datetime.datetime.now(ZoneInfo(settings_from_cache.timezone)),
        format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale)
    )
    async with sessionmaker() as session:
        await update_task(
            task_id=task_id,
            session=session,
            command='set_success'
        )
        await update_mailing_state(
            mailing_id=mailing_id,
            status=MailingStatusChoices.FAILED,
            session=session,
            finished_at=datetime.datetime.now(ZoneInfo('UTC'))
        )
    with suppress(Exception):
        with i18n.context(), i18n.use_locale(user_locale or 'uk'):
            await notify_on_action(
                bot=bot,
                chat_id=user_id,
                message=mailing_error_message(
                    id_=mailing_id,
                    bot_name=bot_name,
                    bot_task_action_type=settings_from_cache.bot_task_action_type,
                    represent_date=represent_date
                ),
                reply_markup=close_button()
            )


@exception_handler_decorator(source=UsersStateActions.ADMIN_MAILING)
async def send_admin_mailings_child(
    task_id,
    bot_token,
    bot_id,
    mailing_id: str,
    mailing_data: dict,
    **kwargs
):
    from shared_globals import mongo_engine

    rate = 21
    stop = False
    bot = await async_get_bot_from_token(bot_token)
    total_success_users = 0
    total_failed_users = 0
    base_storage, redis_storage = get_redis_connection_storage()
    # make sure we handle per bot state
    extended_task_id = f'{task_id}-{bot_id}'
    results_key = RedisCacheKeys.bot_messages_results.format(task_id=extended_task_id)
    state_key = RedisCacheKeys.bot_messages_state.format(task_id=extended_task_id)
    await redis_storage.hdel(
        huey_app.storage.result_key,
        f'{huey_app.name}.lock.btsk:{bot_id}'
    )
    await update_bot_global_actions_settings(
        task_id,
        UsersStateActions.ADMIN_MAILING,
        bot_id,
        None,
        None,
        redis_storage
    )
    await redis_storage.delete(results_key)
    await redis_storage.simple_set(state_key, 0)
    await del_bot_active_global_task_state(bot_id)

    try:
        try:
            await bot.get_me()
        except:
            await _update_bot_settings_admin_mailing(
                bot_id
            )
            return total_success_users, total_failed_users

        async with await mongo_engine.start_session() as session:
            mongo_repo = UsersStateRepository(client=session.client, session=session)
            db = mongo_repo.get_db()
            collection = await mongo_repo.get_collection(
                db=db,
                collection_name=str(UsersStateCollection.BOT_REQUESTS.value)
            )
            pipeline = mongo_repo.admin_mailing_pipeline(bot_id, with_count=False)
            cursor = collection.aggregate(pipeline)
            cursor.batch_size(rate)
            documents = await cursor.to_list(length=rate)
            while documents:
                await redis_storage.simple_set(state_key, 0)

                settings_from_cache = await get_bot_settings_with_connections(bot_id)
                if not settings_from_cache or settings_from_cache.is_not_active_global_action(task_id):
                    stop = True
                    break

                total_submitted = 0
                t = time.time()
                for user in documents:
                    r = await redis_storage.publish(
                        settings.MESSAGES_CHANNEL,
                        await _create_redis_message(user, bot_id, bot_token, mailing_data, extended_task_id)
                    )
                    if r:
                        total_submitted += 1
                await waiter(time.time() - t, extended_task_id, redis_storage, state_key, total_submitted)
                total_success_users, total_failed_users = await handle_results(
                    bot_id,
                    redis_storage,
                    results_key,
                    mongo_repo,
                    collection,
                    total_success_users,
                    total_failed_users,
                    False,
                    True
                )
                documents = await cursor.to_list(length=rate)
        if not stop:
            total_success_users, total_failed_users = await handle_results(
                bot_id,
                redis_storage,
                results_key,
                mongo_repo,
                collection,
                total_success_users,
                total_failed_users,
                False,
                True
            )
        await _update_bot_settings_admin_mailing(
            bot_id
        )
        return total_success_users, total_failed_users
    except Exception as e:
        print(f"send_admin_mailings_child failed with {e} for {bot_id}")
        return total_success_users, total_failed_users
    finally:
        await redis_storage.delete(results_key)
        await redis_storage.delete(state_key)


async def _get_bots_for_admin_mailing(sessionmaker, shared_sessionmaker, redis_storage):
    async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
        bots_settings = await GetBotSettingsByIdQuery(redis_storage).get_all(
            session=session
        )
        ignore_mailings_user_ids = await GetIgnoreMailingsByContentTypeQuery().handle(
            source_type=IgnoreMailingsChoices.bot_user_id,
            session=session
        )
        ignore_mailings_user_ids = [str(ignore_mailing.id) for ignore_mailing in ignore_mailings_user_ids]
        ignore_mailings_bot_ids = await GetIgnoreMailingsByContentTypeQuery().handle(
            source_type=IgnoreMailingsChoices.bot_id,
            session=session
        )
        ignore_mailings_bot_ids = [str(ignore_mailing.id) for ignore_mailing in ignore_mailings_bot_ids]
        bots_ids = get_bots_ids_from_admin_mailing(bots_settings)
        bots = await GetAllBotsByUserIdQuery().get_all_by_ids(session=shared_session, ids_=bots_ids)
        bots = [
            bot for bot in bots
            if str(bot.user_id) not in ignore_mailings_user_ids
            and str(bot.id) not in ignore_mailings_bot_ids
        ]
    return bots


@exception_handler_decorator(source=UsersStateActions.ADMIN_MAILING)
async def send_admin_mailings(
    task_id,
    user_id,
    bot_token,
    bot_id,
    bot_name,
    mailing_id: str,
    **kwargs
):
    from shared_globals import mongo_engine
    from core.child.tasks import global_bot_task_admin_action

    bot = await async_get_bot_from_token(bot_token)
    total_success_users = 0
    total_failed_users = 0
    stop = False
    start_at = datetime.datetime.now(ZoneInfo('UTC'))
    sessionmaker, shared_sessionmaker = build_sql_all_sessions()
    user_locale = await get_user_locale(str(user_id))
    bot_settings = await get_bot_settings_with_connections(bot_id)
    sub_allowance = get_bot_subscription_status(bot_settings)
    start_at_represent_date_str, start_at_represent_date = await build_bot_settings_represent_date(
        start_at,
        bot_settings.timezone,
        user_locale,
        format='EEEE, d MMMM Y, HH:mm'
    )

    base_storage, redis_storage = get_redis_connection_storage()
    raw_base_storage, raw_redis_storage = get_redis_connection_storage(is_raw=True)

    mailing_from_db = await _prepare_database(
        sessionmaker,
        shared_sessionmaker,
        mailing_id,
        task_id,
        bot_id,
        user_id,
        sub_allowance
    )
    await admin_mailing_started_notify(
        bot=bot,
        bot_name=bot_name,
        user_id=user_id,
        user_locale=user_locale,
        mailing_id=mailing_id,
        represent_date=start_at_represent_date_str
    )

    try:
        bots = await _get_bots_for_admin_mailing(
            sessionmaker,
            shared_sessionmaker,
            redis_storage
        )
        bots = [bot for bot in bots if str(bot.unique_bot_id) != str(bot_id)]
        if bots:
            async with await mongo_engine.start_session() as session:
                mongo_repo = UsersStateRepository(client=session.client, session=session)
                db = mongo_repo.get_db()
                collection = await mongo_repo.get_collection(
                    db=db,
                    collection_name=str(UsersStateCollection.BOT_REQUESTS.value)
                )
                total_documents = await collection.count_documents(filter={
                    "is_active": True,
                    'is_mailing_not_active_user': {'$ne': True},
                    "bot_id": {"$in": [str(bot.unique_bot_id) for bot in bots]}
                })

            await set_bot_active_global_task_state(
                bot_id=bot_id,
                task_id=task_id,
                total_expected=total_documents
            )
            tasks_pool = []
            for bot_from_db in bots:
                await raw_redis_storage.hdel(
                    huey_app.storage.result_key,
                    f'{huey_app.name}.lock.btsk:{bot_from_db.unique_bot_id}'
                )
                await raw_redis_storage.hdel(
                    huey_app.storage.result_key,
                    f'{huey_app.name}.lock.btsk:admin:{bot_from_db.unique_bot_id}'
                )
                task = await sync_to_async(
                    global_bot_task_admin_action.schedule
                )(
                    kwargs={
                        "task_id": str(mailing_from_db.schedule_task_id),
                        "bot_token": bot_from_db.token,
                        "bot_id": bot_from_db.unique_bot_id,
                        "mailing_id": mailing_id,
                        "mailing_data": mailing_from_db.to_post()
                    },
                    delay=1
                )
                tasks_pool.append(task)
                await asyncio.sleep(2)
            while True:
                settings_from_cache = await get_bot_settings_with_connections(bot_id)
                if not settings_from_cache or settings_from_cache.is_not_active_global_action(
                    mailing_from_db.schedule_task_id
                ):
                    for bot_from_db in bots:
                        await update_bot_global_actions_settings(
                            None,
                            None,
                            bot_from_db.unique_bot_id,
                            None,
                            None,
                            redis_storage
                        )
                        await raw_redis_storage.hdel(
                            huey_app.storage.result_key,
                            f'{huey_app.name}.lock.btsk:admin:{bot_from_db.unique_bot_id}'
                        )
                    stop = True
                    del tasks_pool[:]
                    break
                if not tasks_pool:
                    break
                for task in tasks_pool.copy():
                    result = await raw_redis_storage.hget(task.huey.storage.result_key, str(task.id))
                    if result is not None:
                        with suppress(Exception):
                            result = task.huey.serializer.deserialize(result)
                            total_success_users_add, total_filed_users_add = result[0], result[1]
                            total_success_users += total_success_users_add
                            total_failed_users += total_filed_users_add
                            tasks_pool.remove(task)
                            await raw_redis_storage.hdel(task.huey.storage.result_key, str(task.id))
                            await update_bot_active_global_task_state(
                                bot_id=bot_id,
                                task_id=task_id,
                                total_processed=total_success_users_add + total_filed_users_add
                            )
                await asyncio.sleep(1)
        await _update_bot_settings_and_notify(
            user_locale,
            bot_settings,
            mailing_id,
            stop,
            user_id,
            bot_id,
            bot,
            bot_name,
            total_success_users,
            total_failed_users,
            start_at,
            True
        )
    finally:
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


@exception_handler_decorator(source=UsersStateActions.ADMIN_MAILING)
async def send_admin_mailings_duplicate_notify(
    task_id,
    user_id,
    bot_token,
    bot_id,
    bot_name,
    mailing_id: str,
    **kwargs
):
    bot = await async_get_bot_from_token(bot_token)
    sessionmaker = build_sql_session()
    user_locale = await get_user_locale(str(user_id))
    settings_from_cache = await get_bot_settings_with_connections(bot_id)
    represent_date = format_datetime(
        datetime.datetime.now(ZoneInfo(settings_from_cache.timezone)),
        format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale)
    )
    async with sessionmaker() as session:
        await update_task(
            task_id=task_id,
            session=session,
            command='set_success'
        )
        await update_mailing_state(
            mailing_id=mailing_id,
            status=MailingStatusChoices.FAILED,
            session=session,
            finished_at=datetime.datetime.now(ZoneInfo('UTC'))
        )
    with suppress(Exception):
        with i18n.context(), i18n.use_locale(user_locale or 'uk'):
            await notify_on_action(
                bot=bot,
                chat_id=user_id,
                message=admin_mailing_error_message(
                    id_=mailing_id,
                    bot_name=bot_name,
                    bot_task_action_type=settings_from_cache.bot_task_action_type,
                    represent_date=represent_date
                ),
                reply_markup=close_button()
            )
