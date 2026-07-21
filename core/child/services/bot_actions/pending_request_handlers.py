import asyncio
import functools
import json
import time
from dataclasses import asdict

from core.child.retry_handlers import (
    retry_bot_request_action
)
from core.child.services.bot_actions.helpers import waiter, calculate_sleep_duration
from core.child.tools import set_bot_active_global_task_state, update_bot_active_global_task_state, \
    get_bot_settings_with_connections, get_redis_connection_storage
from core.main.tools import chunkify
from core_settings import settings
from domain.bulk_requests import RequestsHandleTypeChoices
from domain.users_state.enums import UserStatsStatusChoices
from domain.users_state.models import UsersState
from infrastructure.services.redis_cache import RedisCacheKeys


async def process_request_handler(
    chat_id,
    user_state: UsersState,
    bot_token,
    bot_id,
    bot,
    action: RequestsHandleTypeChoices = RequestsHandleTypeChoices.APPROVE_ALL.value,
    from_batch: bool = False,
    task_id: str = None,
    **kwargs
):
    base_storage, redis_storage = get_redis_connection_storage()
    result_return = False
    try:
        is_approve = action == RequestsHandleTypeChoices.APPROVE_ALL.value
        result = await retry_bot_request_action(
            user_state=user_state,
            func=functools.partial(
                bot.approve_chat_join_request if is_approve else bot.decline_chat_join_request,
                chat_id=chat_id,
                user_id=user_state.user_id
            )
        )
        if not result:
            data = user_state.get_failed_data()
        elif is_approve:
            user_state.set_success()
            data = user_state.get_success_data()
        else:
            user_state.set_declined()
            data = user_state.get_success_data()

        await redis_storage.publish(
            settings.ACTIONS_CHANNEL,
            {
                "function_name": 'async_update_user_state_for_channel_in_data_store_task',
                "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                "data": data
            }
        )
        if user_state.is_success():
            result_return = True
        elif user_state.is_failed():
            result_return = False
        if from_batch and task_id:
            await redis_storage.lpush(
                RedisCacheKeys.bot_messages_results.format(task_id=task_id),
                int(result_return),
                expiration=60 * 60 * 24
            )
        return result_return
    except Exception as e:
        print(f"Process request {chat_id}, {user_state.user_id} skipped with {e}")
        if from_batch and task_id:
            await redis_storage.lpush(
                RedisCacheKeys.bot_messages_results.format(task_id=task_id),
                'skipped',
                expiration=60 * 60 * 24
            )
        return 'skipped'
    finally:
        if from_batch and task_id:
            await redis_storage.incr(
                RedisCacheKeys.bot_messages_state.format(task_id=task_id),
                1,
                expiration=60 * 60 * 24
            )


async def handle_results(redis_storage, results_key, accepted, not_accepted, skipped):
    task_results = await redis_storage.get_list(results_key)
    if task_results:
        accepted += sum(1 for _ in task_results if _ != 'skipped' and int(_) == 1)
        not_accepted += sum(1 for _ in task_results if _ != 'skipped' and int(_) == 0)
        skipped += sum(1 for _ in task_results if _ == 'skipped')
        await redis_storage.clear_list(results_key, len(task_results))
    return accepted, not_accepted, skipped


async def bulk_process_request_handler(
    task_id,
    chat_id,
    bot_token,
    bot_id,
    cursor,
    total_documents,
    base_storage,
    redis_storage,
    results_key,
    state_key,
    action: RequestsHandleTypeChoices = RequestsHandleTypeChoices.APPROVE_ALL.value,
    **kwargs
):
    accepted = 0
    not_accepted = 0
    rate = 21
    skipped = 0
    stop = False
    await redis_storage.delete(results_key)
    await redis_storage.simple_set(state_key, 0)

    await set_bot_active_global_task_state(
        bot_id=bot_id,
        task_id=task_id,
        total_expected=total_documents
    )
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

        for nested_docs in chunkify(documents, 3):
            await redis_storage.simple_set(state_key, 0)
            total_submitted = 0
            t = time.time()
            for user in nested_docs:
                r = await redis_storage.publish(
                    settings.BULK_REQUESTS_CHANNEL,
                    {
                        "function_name": 'async_bulk_request_join_task',
                        "chat_id": chat_id,
                        "user_state": asdict(UsersState.from_dict(user)),
                        "bot_token": bot_token,
                        "bot_id": bot_id,
                        "action": action,
                        "from_batch": True,
                        "task_id": task_id
                    }
                )
                if r:
                    total_submitted += 1

            await waiter(time.time() - t, task_id, redis_storage, state_key, total_submitted)
            accepted, not_accepted, skipped = await handle_results(redis_storage, results_key, accepted,
                                                                   not_accepted, skipped)
        documents = await cursor.to_list(length=rate)

    del documents
    if not stop:
        await asyncio.sleep(calculate_sleep_duration(total_documents))
        accepted, not_accepted, skipped = await handle_results(redis_storage, results_key, accepted, not_accepted,
                                                               skipped)
    return stop, accepted, not_accepted, skipped


async def bulk_expire_request_handler(
    task_id,
    chat_id,
    bot_id,
    cursor,
    total_documents,
    mongo_repo,
    collection,
    **kwargs
):
    accepted = 0
    not_accepted = 0
    skipped = 0
    stop = False

    await set_bot_active_global_task_state(
        bot_id=bot_id,
        task_id=task_id,
        total_expected=total_documents
    )
    cursor.batch_size(100)
    documents = await cursor.to_list(length=1000)
    while documents:
        await update_bot_active_global_task_state(
            bot_id=bot_id,
            task_id=task_id,
            total_processed=len(documents)
        )

        settings_from_cache = await get_bot_settings_with_connections(bot_id)
        if not settings_from_cache or settings_from_cache.is_not_active_global_action(task_id):
            stop = True
            break

        users = {}
        for user in documents:
            users[user["_id"]] = UsersState.from_dict(user)
        result = await mongo_repo.do_update_many(
            collection=collection,
            id_data={'_id': {'$in': list(users.keys())}},
            data_to_replace={
                "status": UserStatsStatusChoices.EXPIRED
            }
        )
        accepted += result.modified_count
        skipped += len(users) - result.modified_count
        documents = await cursor.to_list(length=1000)
    del documents
    return stop, accepted, not_accepted, skipped


async def handle_results_stats(
        users,
        redis_storage,
        results_key,
        mongo_repo,
        collection,
        accepted,
        skipped,
        not_accepted
):
    declined_users = []
    success_users = []
    failed_in_get_member = []
    task_results = await redis_storage.get_list(results_key)
    if task_results:
        await redis_storage.clear_list(results_key, len(task_results))

        task_results = (json.loads(_) for _ in task_results)
        for result in task_results:
            if result[0] == "success":
                success_users.append(result[1])
            elif result[0] == "declined":
                declined_users.append(result[1])
            elif result[0] == "failed":
                failed_in_get_member.append(result[1])

    if success_users:
        result = await mongo_repo.do_update_many(
            collection=collection,
            id_data={
                '_id': {'$in': list(set(users[user_id] for user_id in success_users))},
            },
            data_to_replace={
                "status": UserStatsStatusChoices.SUCCESS
            }
        )
        accepted += result.modified_count

    if failed_in_get_member:
        skipped += len(list(set(failed_in_get_member)))

    if declined_users:
        not_accepted += len(list(set(declined_users)))
    return accepted, not_accepted, skipped


async def bulk_collect_stats_request_handler(
    task_id,
    chat_id,
    bot_token,
    bot_id,
    cursor,
    total_documents,
    mongo_repo,
    collection,
    base_storage,
    redis_storage,
    results_key,
    state_key,
    **kwargs
):
    accepted = 0
    not_accepted = 0
    skipped = 0
    stop = False
    await redis_storage.delete(results_key)
    await redis_storage.simple_set(state_key, 0)

    await set_bot_active_global_task_state(
        bot_id=bot_id,
        task_id=task_id,
        total_expected=total_documents
    )
    users = {}

    try:
        cursor.batch_size(100)
        documents = await cursor.to_list(length=300)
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
            users = {}
            t = time.time()
            for user in documents:
                user_stats = UsersState.from_dict(user)
                r = await redis_storage.publish(
                    settings.BULK_REQUESTS_ANALYZE_CHANNEL,
                    {
                        "bot_token": bot_token,
                        "bot_id": bot_id,
                        "timeout_seconds": 30,
                        "from_batch": True,
                        "user_state": asdict(user_stats),
                        "task_id": task_id
                    }
                )
                if r:
                    total_submitted += 1
                    users[user_stats.user_id] = user["_id"]
                del user_stats

            await waiter(time.time() - t, task_id, redis_storage, state_key, total_submitted)
            accepted, not_accepted, skipped = await handle_results_stats(
                    users,
                    redis_storage,
                    results_key,
                    mongo_repo,
                    collection,
                    accepted,
                    skipped,
                    not_accepted
            )
            documents = await cursor.to_list(length=300)

        del documents
        if not stop:
            await asyncio.sleep(calculate_sleep_duration(total_documents))
            accepted, not_accepted, skipped = await handle_results_stats(
                users,
                redis_storage,
                results_key,
                mongo_repo,
                collection,
                accepted,
                skipped,
                not_accepted
            )
        return stop, accepted, not_accepted, skipped
    finally:
        await redis_storage.delete(results_key)
        await redis_storage.delete(state_key)
