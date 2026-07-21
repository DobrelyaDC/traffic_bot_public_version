import asyncio
import functools
import typing
import uuid
from contextlib import suppress
from dataclasses import asdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from asgiref.sync import sync_to_async
from huey import crontab
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.bots.get_all_bots import GetAllBotsQuery
from application.services.query.bots.get_bot_settings import GetBotsRegularTasksQuery
from application.services.query.channels.get_channel_settings import GetChannelBulkRequestRegularTasksQuery
from application.services.query.tasks.get_tasks import GetTaskService
from core.child.enums import ActionsEnum
from core.child.services.bot_actions.bulk_requests import bulk_request_duplicate_notify, process_bulk_request
from core.child.services.bot_actions.cleaning import send_cleaning_duplicate_notify, process_cleaning
from core.child.services.bot_actions.global_handlers import analyze_user, \
    analyze_bot_stats_unique_notify, analyze_bot_stats
from core.child.services.bot_actions.handlers import (
    sync_captcha_stats_into_db_handler,
    send_captcha_post, send_greeting_post, async_push_user_msg_ids_to_mongo,
    bot_delete_message_task, user_request_state_handler, base_user_request_send_messages_handler,
    async_update_user_state_in_data_store,
    async_update_user_state_for_channel_in_data_store, async_clear_user_msg_ids_to_mongo,
    async_request_update_in_data_store, async_left_or_joined_update_in_data_store, async_captcha_update_user_state
)
from core.child.services.bot_actions.mailings import send_mailing_to_user, send_mailings_duplicate_notify, \
    send_mailings, send_admin_mailings, send_admin_mailings_child, send_admin_mailings_duplicate_notify
from core.child.services.bot_actions.notifications import notify_on_subscription_expire, notify_on_cleaning_suggest
from core.child.services.bot_actions.pending_request_handlers import process_request_handler
from core.child.tools.base import build_sql_all_sessions, get_redis_connection_storage
from core.main.services import create_regular_cleaning_tasks, create_regular_channel_bulk_request_tasks
from core_settings import settings
from domain.orders import PaymentSystemChoices
from domain.tasks import TaskBase
from domain.users_state.enums import UsersStateCollection, UsersStateActions
from domain.users_state.models import UsersState
from huey_app import huey_app, huey_greenlet_app  # noqa
from core.child.services.handle_payments import handle_cryptomus_payment, handle_liqpay_payment


async def async_update_user_state_in_data_store_task(user_state, data: dict,
                                                     action: str = UsersStateCollection.BOT_REQUESTS.value):
    """
    Updates the state of a user in the data store.

    Parameters:
    - user_state (dict): The user's statistics.
    - data (dict): The data to be updated.
    - action (str): The action to be performed on the user's statistics.
    Default value is UsersStateCollection.BOT_REQUESTS.value.

    Returns:
    None
    """
    user_state = UsersState(**user_state)
    await async_update_user_state_in_data_store(
        user_state=user_state,
        data=data,
        action=str(action)
    )


async def async_update_user_state_for_channel_in_data_store_task(user_state, data: dict,
                                                                 action: str = UsersStateCollection.BOT_REQUESTS.value,
                                                                 **kwargs):
    user_state = UsersState(**user_state)
    await async_update_user_state_for_channel_in_data_store(
        user_state=user_state,
        data=data,
        action=str(action)
    )


@huey_app.task()
def global_bot_task_action(
        task_id,
        user_id,
        bot_token,
        bot_id,
        bot_name,
        action,
        **kwargs
):
    from huey_app import run_async

    if huey_app.is_locked(f'btsk:{bot_id}') or huey_app.is_locked(f'btsk:admin:{bot_id}'):
        global_bot_task_duplicate_action.schedule(
            kwargs={
                "task_id": task_id,
                "user_id": user_id,
                "bot_token": bot_token,
                "bot_id": bot_id,
                "bot_name": bot_name,
                "action": action,
                **kwargs
            },
            eta=datetime.now(ZoneInfo('UTC')) + timedelta(seconds=2)
        )
        return
    with huey_app.lock_task(f'btsk:{bot_id}'):
        print(f"Start process {task_id} > {action} for bot id {bot_id}")
        handler = {
            UsersStateActions.ANALYZE.value: analyze_bot_stats,
            UsersStateActions.MAILING.value: send_mailings,
            UsersStateActions.ADMIN_MAILING.value: send_admin_mailings,
            UsersStateActions.CLEANING.value: process_cleaning,
            UsersStateActions.BULK_ACCEPT.value: process_bulk_request,
            UsersStateActions.BULK_COLLECT_STATS.value: process_bulk_request,
            UsersStateActions.BULK_DECLINE.value: process_bulk_request,
            UsersStateActions.BULK_EXPIRE.value: process_bulk_request
        }.get(action, analyze_bot_stats)
        run_async(handler(
            task_id=task_id,
            user_id=user_id,
            bot_token=bot_token,
            bot_id=bot_id,
            bot_name=bot_name,
            action=action,
            **kwargs
        ))
        print(f"Finish process {task_id} > {action} for bot id {bot_id}")


@huey_app.task()
def global_bot_task_admin_action(
        task_id,
        bot_token,
        bot_id,
        mailing_id,
        mailing_data,
        **kwargs
):
    from huey_app import run_async

    with huey_app.lock_task(f'btsk:admin:{bot_id}'):
        print(f"Start admin process {task_id} > for bot id {bot_id}")
        res = run_async(send_admin_mailings_child(
            task_id=task_id,
            bot_token=bot_token,
            bot_id=bot_id,
            mailing_id=mailing_id,
            mailing_data=mailing_data,
            **kwargs
        ))
        print(f"Finish admin process {task_id} > for bot id {bot_id}")
        return res


@huey_app.task()
def global_bot_task_duplicate_action(
        task_id,
        user_id,
        bot_token,
        bot_id,
        bot_name,
        action,
        **kwargs
):
    from huey_app import run_async

    print(f"Start duplicate process {action} for bot id {bot_id}")
    handler = {
        UsersStateActions.ANALYZE.value: analyze_bot_stats_unique_notify,
        UsersStateActions.MAILING.value: send_mailings_duplicate_notify,
        UsersStateActions.ADMIN_MAILING.value: send_admin_mailings_duplicate_notify,
        UsersStateActions.CLEANING.value: send_cleaning_duplicate_notify,
        UsersStateActions.BULK_ACCEPT.value: bulk_request_duplicate_notify,
        UsersStateActions.BULK_DECLINE.value: bulk_request_duplicate_notify,
        UsersStateActions.BULK_COLLECT_STATS.value: bulk_request_duplicate_notify,
        UsersStateActions.BULK_EXPIRE.value: bulk_request_duplicate_notify
    }.get(action, analyze_bot_stats_unique_notify)
    run_async(handler(
        task_id=task_id,
        user_id=user_id,
        bot_token=bot_token,
        bot_id=bot_id,
        bot_name=bot_name,
        **kwargs
    ))


@huey_app.task()
def sync_captcha_stats_into_db_task():
    from huey_app import run_async
    run_async(sync_captcha_stats_into_db_handler())


@huey_app.periodic_task(crontab(minute='*/5'))
def sync_captcha_stats_into_db_periodic():
    sync_captcha_stats_into_db_task()


@huey_greenlet_app.task()
def bot_message_action_task(
        bot_id,
        bot_token,
        user_state: dict,
        handler: str | ActionsEnum,
        **kwargs
):
    base_storage, redis_storage = get_redis_connection_storage(is_async=False)
    print(f"Start process {handler} for user_id: {user_state.get('user_id')} bot_id: {bot_id}")
    redis_storage.sync_publish(
        settings.MESSAGES_CHANNEL,
        {
            "bot_id": bot_id,
            "bot_token": bot_token,
            "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
            "handler": handler,
            **kwargs
        }
    )


async def bot_message_action_task_async(
        bot_id,
        bot_token,
        bot,
        user_state: dict,
        handler: str | ActionsEnum,
        **kwargs
):
    user_state = UsersState(**user_state)
    print(f"Start process {handler} for user_id: {user_state.user_id} bot_id: {bot_id}")
    handler_func = {
        ActionsEnum.SEND_CAPTCHA_POST: send_captcha_post,
        ActionsEnum.SEND_DEFAULT_MESSAGE: send_greeting_post,
        ActionsEnum.ANALYZE_USER: analyze_user,
        ActionsEnum.SEND_MAILING_MESSAGE: send_mailing_to_user,
        ActionsEnum.DELETE_MESSAGE: bot_delete_message_task
    }.get(handler, send_greeting_post)

    await handler_func(
        user_state=user_state,
        bot_id=bot_id,
        bot_token=bot_token,
        bot=bot,
        **kwargs
    )
    del user_state, handler_func


async def async_bot_delete_message_task_prepare(
        cleaning: int,
        bot_id,
        bot_token,
        user_state: dict,
        message_ids: list[int | str],
        column: str = 'greetings_msg_ids',
        action: str = UsersStateCollection.BOT_REQUESTS.value
):
    if message_ids:
        user_state = UsersState(**user_state)
        print(f"Start push msg ids for {user_state.user_id}")
        await async_push_user_msg_ids_to_mongo(
            message_ids=message_ids,
            user_state=user_state,
            column=column,
            action=action
        )
        if cleaning:
            await sync_to_async(
                functools.partial(
                    bot_message_action_task.schedule,
                    kwargs={
                        'bot_id': bot_id,
                        'bot_token': bot_token,
                        'user_state': asdict(user_state),
                        'message_ids': message_ids,
                        'handler': ActionsEnum.DELETE_MESSAGE.value,
                        'column': column
                    },
                    eta=datetime.now(ZoneInfo('UTC')) + timedelta(seconds=cleaning)
                )
            )()


async def async_clear_user_msg_ids_from_mongo_task(
        user_state: dict,
        message_ids: list[int | str],
        column: str = 'greetings_msg_ids',
        action: str = UsersStateCollection.BOT_REQUESTS.value,
):
    user_state = UsersState(**user_state)
    await async_clear_user_msg_ids_to_mongo(
        message_ids=message_ids,
        user_state=user_state,
        column=column,
        action=action
    )


async def async_request_update_in_data_store_task(
        chat_id,
        user_state,
        bot_id,
        bot_token,
        **kwargs
):
    user_state = UsersState(**user_state)
    await async_request_update_in_data_store(
        chat_id=chat_id,
        user_state=user_state,
        bot_id=bot_id,
        bot_token=bot_token,
        **kwargs
    )


async def async_handle_captcha_actions_user_request_state_handler(
        bot_id,
        bot_token,
        user_state
):
    user_state = UsersState(**user_state)
    await user_request_state_handler(
        bot_id=bot_id,
        bot_token=bot_token,
        user_state=user_state,
        from_captcha=True
    )


@huey_app.task()
def collect_bot_stats_task():
    from application.services.query.users.user_state import collect_bot_stats
    from huey_app import run_async
    run_async(collect_bot_stats())


# @huey_app.periodic_task(crontab(minute='*/30'))
# def collect_bot_stats_periodic():
#     collect_bot_stats_task()


async def async_handle_captcha_actions_base_user_request_send_messages_handler(
        bot_id,
        bot_token,
        user_state,
        **kwargs
):
    user_state = UsersState(**user_state)
    await base_user_request_send_messages_handler(
        bot_id=bot_id,
        bot_token=bot_token,
        user_state=asdict(user_state),
        request_time_diff=None,
        from_captcha=True,
        **kwargs
    )


async def async_left_or_joined_update_in_data_store_task(
        chat_id,
        user_state,
        bot_id,
        bot_token
):
    user_state = UsersState(**user_state)
    await async_left_or_joined_update_in_data_store(
        chat_id=chat_id,
        user_state=user_state,
        bot_id=bot_id,
        bot_token=bot_token
    )


async def async_captcha_update_user_state_task(
        user_state,
        bot_id
):
    user_state = UsersState(**user_state)
    await async_captcha_update_user_state(
        user_state=user_state,
        bot_id=bot_id
    )


def _build_args(submitted_args, submitted_kwargs):
    submitted_args = submitted_args if submitted_args is not None else tuple()
    submitted_kwargs = submitted_kwargs if submitted_kwargs is not None else dict()
    return submitted_args, submitted_kwargs


async def collect_regular_tasks(session: AsyncSession, shared_session: AsyncSession, now: datetime):
    cleaning_tasks = await GetBotsRegularTasksQuery().get_tasks_to_execute(
        session=session,
        now=now
    )
    channel_bulk_request_tasks = await GetChannelBulkRequestRegularTasksQuery().get_tasks_to_execute(
        session=session,
        now=now
    )

    ids = [
          cleaning_task.bot_id
          for cleaning_task
          in cleaning_tasks
    ] + [
          channel_bulk_request_task.channel.bot_id
          for channel_bulk_request_task
          in channel_bulk_request_tasks
    ]
    if ids:
        bots = await GetAllBotsQuery().get_all_ids_full_load(
            ids_=ids,
            session=shared_session
        )
        if bots:
            bots_map = {str(bot.id): bot for bot in bots}
            for cleaning_task in cleaning_tasks:
                cleaning_task.last_cleaning_datetime = now.replace(
                    hour=int(cleaning_task.regular_cleaning_hour),
                    minute=int(cleaning_task.regular_cleaning_minute),
                    second=0,
                    microsecond=0
                )
                await create_regular_cleaning_tasks(
                    now=now,
                    bots_map=bots_map,
                    bot_id=cleaning_task.bot_id,
                    cleaning_type=cleaning_task.cleaning_type,
                    session=session
                )
                with suppress(Exception):
                    await session.commit()

            for channel_bulk_request_task in channel_bulk_request_tasks:
                await create_regular_channel_bulk_request_tasks(
                    now=now,
                    bots_map=bots_map,
                    channel_settings=channel_bulk_request_task,
                    session=session
                )
                with suppress(Exception):
                    await session.commit()
    del ids[:], cleaning_tasks, channel_bulk_request_tasks


async def process_tasks(lock_task_id, special_id=None, exist_session=None,
                        trigger_time: typing.Optional[datetime] = None):
    # deprecated: lock_task_id
    tasks_mapper = {
        'global_bot_task_action': global_bot_task_action
    }

    now = trigger_time or datetime.now(ZoneInfo('UTC'))
    now = now.replace(
        second=0, microsecond=0, tzinfo=ZoneInfo('UTC')
    )

    async def _logic(session_):
        if special_id:
            task_model = await GetTaskService().get_by_id(session=session_, id_=special_id)
            if task_model:
                task_base = TaskBase.model_validate(task_model)
                submit_task = tasks_mapper.get(task_base.task_type)
                submitted_args, submitted_kwargs = _build_args(task_base.submitted_args, task_base.submitted_kwargs)

                bot_id = submitted_kwargs.get('bot_id')
                if not huey_app.is_locked(f'btsk:{bot_id}'):
                    res = submit_task(
                        **submitted_kwargs
                    )
                    task_base.set_requested(lock_task_id=res.id)
                    task_base.update_target_model(task_model)
                    with suppress(Exception):
                        await session_.commit()
                else:
                    functools.partial(
                        global_bot_task_duplicate_action.schedule,
                        kwargs=submitted_kwargs,
                        eta=datetime.now(ZoneInfo('UTC')) + timedelta(seconds=10)
                    )()
        else:
            delta = now + timedelta(minutes=1)

            collect_to_process = await GetTaskService().collect_to_process(session=session_, now=now, delta=delta)
            collect_missed_tasks = await GetTaskService().collect_missed_tasks(session=session_, now=now)
            collect_expired_tasks = await GetTaskService().collect_expired_tasks(session=session_, now=now)
            already_seen = set()
            to_process = collect_to_process + collect_missed_tasks
            to_process = sorted(to_process, key=lambda x: (x.eta, x.created_at), reverse=False)

            for task_model in to_process:
                task_base = TaskBase.model_validate(task_model)
                submit_task = tasks_mapper.get(task_base.task_type)
                if not submit_task:
                    continue

                if task_base.id not in already_seen:
                    submitted_args, submitted_kwargs = _build_args(task_base.submitted_args, task_base.submitted_kwargs)
                    try:
                        res = submit_task.schedule(
                            kwargs=submitted_kwargs,
                            eta=task_base.eta + timedelta(seconds=5)
                        )
                        task_base.set_requested(lock_task_id=res.id)
                        task_base.update_target_model(task_model)
                        with suppress(Exception):
                            await session_.commit()
                    except Exception as e:
                        task_base.set_failed(result=str(e))
                        task_base.update_target_model(task_model)
                    already_seen.add(task_base.id)
            for task_model in collect_expired_tasks:
                task_base = TaskBase.model_validate(task_model)
                if task_base.id not in already_seen:
                    task_base.set_expired()
                    task_base.update_target_model(task_model)
                    already_seen.add(task_model.id)
            with suppress(Exception):
                await session_.commit()

    # handle exists sessions
    if exist_session:
        await _logic(exist_session)
    else:
        sessionmaker, shared_sessionmaker = build_sql_all_sessions()
        async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
            if not special_id:
                # run only from beat
                await collect_regular_tasks(session=session, shared_session=shared_session, now=now)
            await _logic(session)


@huey_app.task()
def collect_tasks(trigger_time):
    from huey_app import run_async
    run_async(process_tasks(str(uuid.uuid4()), None, None, trigger_time))


@huey_app.periodic_task(crontab(minute='*/1'))
def collect_tasks_schedule():
    collect_tasks(
        trigger_time=datetime.now(ZoneInfo('UTC'))
    )


@huey_greenlet_app.task()
def bulk_request_join_task(chat_id, user_state, bot_token, bot_id, action, set_auto_action_id: bool = False, **kwargs):
    base_storage, redis_storage = get_redis_connection_storage(is_async=False)
    redis_storage.sync_publish(
        settings.BULK_REQUESTS_CHANNEL,
        {
            "function_name": 'async_bulk_request_join_task',
            "chat_id": chat_id,
            "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
            "bot_token": bot_token,
            "bot_id": bot_id,
            "action": action,
            "set_auto_action_id": set_auto_action_id
        }
    )


async def async_bulk_request_join_task(chat_id, user_state, bot_token, bot_id, bot,
                                       action, set_auto_action_id: bool = False,
                                       from_batch: bool = False, task_id: str = None, **kwargs):
    print(f"Start process async_bulk_request_join_task for {bot_id}")
    user_state = UsersState.from_dict(user_state) if isinstance(user_state, dict) else user_state
    if set_auto_action_id:
        user_state.set_auto_action_id()
    await process_request_handler(
        chat_id=chat_id,
        user_state=user_state,
        bot_token=bot_token,
        bot_id=bot_id,
        bot=bot,
        action=action,
        from_batch=from_batch,
        task_id=task_id,
        **kwargs
    )


@huey_app.task()
def notify_on_subscription_expire_task():
    from huey_app import run_async
    run_async(notify_on_subscription_expire())


@huey_app.periodic_task(crontab(hour=12, minute=0))
def notify_on_subscription_expire_periodic():
    notify_on_subscription_expire_task()


@huey_app.task()
def notify_on_cleaning_suggest_task():
    from huey_app import run_async
    run_async(notify_on_cleaning_suggest())


@huey_app.periodic_task(crontab(minute=0))
def notify_on_cleaning_suggest_periodic():
    notify_on_cleaning_suggest_task()


@huey_app.task()
def handle_cryptomus_payment_task(data: dict):
    from huey_app import run_async

    from infrastructure.services.payments.cryptomus.dto import \
        WebhookData as CryptomusWebhookData
    payment_data = CryptomusWebhookData(**data)
    run_async(handle_cryptomus_payment(payment_data, 'uuid', PaymentSystemChoices.CRYPTOMUS))


@huey_app.task()
def handle_liqpay_payment_task(data: dict):
    from huey_app import run_async

    from infrastructure.services.payments.liqpay.dto import \
        WebhookData as LiqPayWebhookData
    payment_data = LiqPayWebhookData(**data)
    run_async(handle_liqpay_payment(payment_data))
