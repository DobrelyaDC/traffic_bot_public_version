import asyncio
import typing
from contextlib import suppress
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import Bot
from babel import Locale
from babel.dates import format_datetime

from application.services.command.bots.update_bot_settings import UpdateSettingService
from application.services.query.bulk_requests.get_bulk_requests import GetBulkRequestByIdQuery
from core.child.message_bank import BaseMessages
from core.child.notifications import notify_on_action
from core.child.services.bot_actions.exceptions_handler import exception_handler_decorator
from core.child.services.bot_actions.helpers import get_runtime_info, \
    bulk_request_started_notify
from core.child.services.bot_actions.pending_request_handlers import bulk_process_request_handler, \
    bulk_expire_request_handler, bulk_collect_stats_request_handler
from core.child.tools import get_bot_settings_with_connections, update_bot_settings_in_cache, get_user_locale, \
    build_bot_settings_represent_date
from core.child.tools.base import build_sql_session, get_redis_connection_storage, build_sql_all_sessions, \
    clear_bot_active_global_task_state, get_users_to_notify
from core.main.actions_messages import bulk_request_error_message
from core.main.buttons import ButtonApproveAll
from core.main.callback_buttons import close_button
from core.main.services import update_task, update_bot_global_actions_settings, \
    update_bulk_request_state
from core.main.tools import BotActionTypeMapper
from core.main.utils import human_format, async_get_bot_from_token
from domain.bulk_requests import BaseBulkRequest, RequestsHandleTypeChoices, BulkRequestStatusChoices
from domain.users_state.enums import UsersStateCollection, UsersStateActions, UserStatsStatusChoices
from domain.users_state.repositories import UsersStateRepository
from infrastructure.services.redis_cache import RedisCacheKeys
from shared_globals import i18n


async def _update_bot_settings_and_notify(
    *,
    user_locale,
    bot_settings,
    bulk_request_id,
    bulk_request_type,
    is_regular,
    skip_update_settings,
    user_id,
    bot_id,
    bot,
    bot_name,
    channel_name,
    total_documents,
    accepted,
    not_accepted,
    skipped,
    start_at,
    admins_ids,
    limit_subscription_approve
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
        if bulk_request_type == RequestsHandleTypeChoices.APPROVE_ALL:
            await update_bulk_request_state(
                bulk_request_id=bulk_request_id,
                total_accepted=accepted,
                status=BulkRequestStatusChoices.SUCCESS if not skip_update_settings else BulkRequestStatusChoices.STOPPED,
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
        with i18n.context(), i18n.use_locale(user_locale or 'uk'):
            extra_args = {}
            if bulk_request_type == RequestsHandleTypeChoices.APPROVE_ALL:
                limit_subscription_approve_text = limit_subscription_approve
                if limit_subscription_approve is None or limit_subscription_approve <= 0:
                    limit_subscription_approve_text = ButtonApproveAll.text.lower()
                if not skip_update_settings:
                    message = BaseMessages.global_action_success_bulk_request
                    extra_args = {"approve_number": limit_subscription_approve_text}
                else:
                    message = BaseMessages.global_action_stopped_bulk_request
                    extra_args = {
                        "approve_number": limit_subscription_approve_text,
                        "left_number": human_format(total_documents - accepted - (skipped + not_accepted))
                    }
            else:
                message = (
                    BaseMessages.global_action_success_default_bulk_request
                    if not skip_update_settings
                    else BaseMessages.global_action_stopped_default_bulk_request
                )
            await notify_on_action(
                bot=bot,
                chat_id=user_id,
                message=message.format(
                    bulk_request_id=bulk_request_id,
                    bulk_request_type=(
                        BotActionTypeMapper.bulk_request_names[bulk_request_type].value
                        if bulk_request_type in BotActionTypeMapper.bulk_request_names
                        else ""
                    ),
                    regular_name=(
                        BotActionTypeMapper.regular_cleaning_names.get(
                            is_regular,
                            BotActionTypeMapper.regular_cleaning_names[False]
                        ).value
                    ),
                    bot_name=bot_name,
                    channel_name=channel_name,
                    start_date=start_at_represent_date_str,
                    finish_date=end_at_represent_date_str,
                    total_run_diff=time_diff,
                    pending_number=human_format(total_documents),
                    joined_number=human_format(accepted),
                    missed_number=human_format(skipped + not_accepted),
                    **extra_args
                ),
                reply_markup=close_button()
            )


async def _prepare_database(sessionmaker, shared_sessionmaker, bulk_request_id: str,
                            bulk_request_type: RequestsHandleTypeChoices, action: UsersStateActions,
                            task_id: str,
                            bot_id: int) -> BaseBulkRequest | None:
    bulk_request_from_db = None
    async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
        # if task not equals its means it one time task
        if bulk_request_type == RequestsHandleTypeChoices.APPROVE_ALL and task_id != bulk_request_id:
            bulk_request_from_db = await GetBulkRequestByIdQuery().handle(
                id_=str(bulk_request_id),
                session=session
            )
            await update_bulk_request_state(
                bulk_request_id=str(bulk_request_from_db.id),
                status=BulkRequestStatusChoices.RUNNING,
                session=session,
                finished_at=None
            )
            await update_task(
                task_id=task_id,
                session=session,
            )
        base_storage, redis_storage = get_redis_connection_storage()
        await update_bot_global_actions_settings(
            task_id,
            action,
            bot_id,
            session,
            shared_session,
            redis_storage
        )
    return bulk_request_from_db


@exception_handler_decorator(source='action')
async def process_bulk_request(
    task_id,
    chat_id,
    user_id,
    bot_token,
    bot_id,
    bot_name,
    channel_name: str,
    bulk_request_type: RequestsHandleTypeChoices,
    bulk_request_id: typing.Optional[str] = None,
    action: UsersStateActions = UsersStateActions.BULK_ACCEPT,
    admins_ids: typing.Optional[typing.List] = None,
    **kwargs
):
    from shared_globals import mongo_engine

    bot = await async_get_bot_from_token(bot_token)
    accepted = not_accepted = skipped = 0
    start_at = datetime.now(ZoneInfo('UTC'))
    sessionmaker, shared_sessionmaker = build_sql_all_sessions()
    user_locale = await get_user_locale(str(user_id))
    bot_settings = await get_bot_settings_with_connections(bot_id)
    base_storage, redis_storage = get_redis_connection_storage()
    results_key = RedisCacheKeys.bot_messages_results.format(task_id=task_id)
    state_key = RedisCacheKeys.bot_messages_state.format(task_id=task_id)

    if bot_settings:
        start_at_represent_date_str, start_at_represent_date = await build_bot_settings_represent_date(
            start_at,
            bot_settings.timezone,
            user_locale,
            format='EEEE, d MMMM Y, HH:mm'
        )

        # For now we schedule on accept all, hardcode these case
        bulk_request_from_db = await _prepare_database(
            sessionmaker,
            shared_sessionmaker,
            bulk_request_id,
            bulk_request_type,
            action,
            task_id,
            bot_id
        )
        # in case of deleted
        if bulk_request_from_db is None and bulk_request_id != task_id:
            return

        is_regular = bulk_request_from_db.is_regular if bulk_request_from_db else False
        limit_subscription_approve = bulk_request_from_db.limit_subscription_approve if bulk_request_from_db else 0
        async with await mongo_engine.start_session() as session:
            mongo_repo = UsersStateRepository(client=session.client, session=session)
            db = mongo_repo.get_db()
            collection = await mongo_repo.get_collection(
                db=db,
                collection_name=str(UsersStateCollection.BOT_REQUESTS.value)
            )
            q = {
                "chat_id": str(chat_id),
                "bot_id": str(bot_id),
                "status": UserStatsStatusChoices.REQUESTED,
                "auto_action_id": None
            }
            if limit_subscription_approve and limit_subscription_approve > 0:
                total_documents = await collection.count_documents(q)
                if total_documents > limit_subscription_approve:
                    total_documents = limit_subscription_approve
                cursor = collection.find(q).limit(limit_subscription_approve)
            else:
                total_documents = await collection.count_documents(q)
                cursor = collection.find(q)

            await bulk_request_started_notify(
                bot=bot,
                bot_name=bot_name,
                user_id=user_id,
                user_locale=user_locale,
                bulk_request_id=bulk_request_id,
                bulk_request_type=bulk_request_type,
                limit_subscription_approve=limit_subscription_approve,
                represent_date=start_at_represent_date_str,
                is_regular=is_regular,
                pending_number=total_documents,
                channel_name=channel_name,
                admins_ids=admins_ids
            )
            handler = {
                RequestsHandleTypeChoices.APPROVE_ALL: bulk_process_request_handler,
                RequestsHandleTypeChoices.DECLINE_ALL: bulk_process_request_handler,
                RequestsHandleTypeChoices.EXPIRE: bulk_expire_request_handler,
                RequestsHandleTypeChoices.COLLECT_STATS: bulk_collect_stats_request_handler,
            }.get(bulk_request_type, bulk_process_request_handler)
            try:
                try:
                    await bot.get_me()
                except:
                    await _update_bot_settings_and_notify(
                        user_locale=user_locale,
                        bot_settings=bot_settings,
                        bulk_request_id=bulk_request_id,
                        bulk_request_type=bulk_request_type,
                        is_regular=is_regular,
                        skip_update_settings=True,
                        user_id=user_id,
                        bot_id=bot_id,
                        bot=bot,
                        bot_name=bot_name,
                        channel_name=channel_name,
                        total_documents=total_documents,
                        accepted=accepted,
                        not_accepted=not_accepted,
                        skipped=skipped,
                        start_at=start_at,
                        admins_ids=admins_ids,
                        limit_subscription_approve=limit_subscription_approve
                    )

                stop, accepted, not_accepted, skipped = await handler(
                    task_id=task_id,
                    chat_id=chat_id,
                    bot_token=bot_token,
                    bot_id=bot_id,
                    action=bulk_request_type,
                    cursor=cursor,
                    total_documents=total_documents,
                    mongo_repo=mongo_repo,
                    collection=collection,
                    base_storage=base_storage,
                    redis_storage=redis_storage,
                    results_key=results_key,
                    state_key=state_key
                )

                await _update_bot_settings_and_notify(
                    user_locale=user_locale,
                    bot_settings=bot_settings,
                    bulk_request_id=bulk_request_id,
                    bulk_request_type=bulk_request_type,
                    is_regular=is_regular,
                    skip_update_settings=stop,
                    user_id=user_id,
                    bot_id=bot_id,
                    bot=bot,
                    bot_name=bot_name,
                    channel_name=channel_name,
                    total_documents=total_documents,
                    accepted=accepted,
                    not_accepted=not_accepted,
                    skipped=skipped,
                    start_at=start_at,
                    admins_ids=admins_ids,
                    limit_subscription_approve=limit_subscription_approve
                )
            finally:
                await redis_storage.delete(results_key)
                await redis_storage.delete(state_key)
                if bulk_request_type == RequestsHandleTypeChoices.APPROVE_ALL:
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


@exception_handler_decorator(source=UsersStateActions.BULK_ACCEPT)
async def bulk_request_duplicate_notify(
    task_id,
    user_id,
    bot_token,
    bot_id,
    bot_name,
    bulk_request_id: str,
    bulk_request_type: RequestsHandleTypeChoices,
    channel_name: str,
    admins_ids: typing.Optional[typing.List] = None,
    **kwargs
):
    bot = await async_get_bot_from_token(bot_token)
    sessionmaker = build_sql_session()
    user_locale = await get_user_locale(str(user_id))
    settings_from_cache = await get_bot_settings_with_connections(bot_id)
    represent_date = format_datetime(
        datetime.now(ZoneInfo(settings_from_cache.timezone)),
        format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale)
    )

    if bulk_request_type == RequestsHandleTypeChoices.APPROVE_ALL:
        async with sessionmaker() as session:
            bulk_request_from_db = await GetBulkRequestByIdQuery().handle(
                id_=str(bulk_request_id),
                session=session
            )
            await update_task(
                task_id=task_id,
                session=session,
                command='set_success'
            )
            await update_bulk_request_state(
                bulk_request_id=bulk_request_id,
                status=BulkRequestStatusChoices.FAILED,
                session=session,
                finished_at=datetime.now(ZoneInfo('UTC'))
            )
    users = get_users_to_notify(user_id, admins_ids)
    for user_id in users:
        with suppress(Exception):
            with i18n.context(), i18n.use_locale(user_locale or 'uk'):
                await notify_on_action(
                    bot=bot,
                    chat_id=user_id,
                    message=bulk_request_error_message(
                        id_=bulk_request_id,
                        bot_name=bot_name,
                        bulk_request_type=bulk_request_type,
                        represent_date=represent_date,
                        is_regular=bulk_request_from_db.is_regular if bulk_request_from_db else False,
                        bot_task_action_type=settings_from_cache.bot_task_action_type,
                        channel_name=channel_name
                    ),
                    reply_markup=close_button()
                )


