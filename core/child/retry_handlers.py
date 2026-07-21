import asyncio
import functools
import json
from dataclasses import asdict

from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramConflictError,
    TelegramForbiddenError,
    TelegramNotFound,
    TelegramRetryAfter,
    TelegramUnauthorizedError
)
from aiohttp import ClientOSError
from telegram.error import RetryAfter
from tenacity import AsyncRetrying, RetryError, stop_after_attempt

from core.child.tools import get_redis_connection_storage
from core_settings import settings
from domain.users_state.models import UsersState
from infrastructure.services.redis_cache import RedisCacheKeys


async def retry_bot_action(func, *args, callback=None, retries=20, **kwargs):
    message = False

    def print_exception(e, func, partial_msg="", non_partial_msg=""):
        if isinstance(func, functools.partial):
            print(partial_msg.format(e, func.func.__name__, repr(func.args), repr(func.keywords)))
        else:
            print(non_partial_msg.format(e, func.__name__))

    try:
        async for attempt in AsyncRetrying(stop=stop_after_attempt(retries)):
            with attempt:
                try:
                    message = await func(*args, **kwargs)
                except Exception as e:
                    if isinstance(e, ClientOSError):
                        await asyncio.sleep(0.1)
                        continue
                    if hasattr(e, "retry_after") and isinstance(e, (TelegramRetryAfter, RetryAfter)):
                        print(f"failed with {e} retry after {e.retry_after}")
                        await asyncio.sleep(e.retry_after + 0.1)
                        message = False
                        continue
                    elif isinstance(e, TelegramUnauthorizedError):
                        print_exception(
                            e,
                            func,
                            partial_msg="Fail with bot connection problems {} on function: {}, args: {}, kwargs: {}",
                            non_partial_msg="Fail with bot connection problems {} on function: {}"
                        )
                        break
                    elif isinstance(e, (
                            TelegramBadRequest,
                            TelegramForbiddenError,
                            TelegramConflictError,
                            TelegramNotFound
                    )):
                        print_exception(
                            e,
                            func,
                            partial_msg="Fail with bot connection problems {} on function: {}, args: {}, kwargs: {}",
                            non_partial_msg="Fail with bot connection problems {} on function: {}"
                        )
                        if callback:
                            try:
                                await callback()
                            except Exception as e:
                                print_exception(
                                    e,
                                    func,
                                    partial_msg="Callback failed with {} on function: {}, args: {}, kwargs: {}",
                                    non_partial_msg="Callback failed with {} on function: {}"
                                )
                                break
                        break
                    else:
                        print(f"retry_bot_action failed with {e} on function: {func.__name__}")
                        break
    except RetryError:
        return False
    return message


async def retry_bot_request_action(user_state: UsersState, func):
    try:
        async for attempt in AsyncRetrying(stop=stop_after_attempt(20)):
            with attempt:
                try:
                    await func()
                    return True
                except Exception as e:
                    if isinstance(e, ClientOSError):
                        await asyncio.sleep(0.1)
                        continue
                    if 'USER_ALREADY_PARTICIPANT' in str(e):
                        print(f"{user_state.chat_id} {user_state.user_id} failed with {e}")
                        break
                    elif hasattr(e, "retry_after") and isinstance(e, (TelegramRetryAfter, RetryAfter)):
                        print(f"{user_state.chat_id} {user_state.user_id} failed with {e} retry after {e.retry_after}")
                        await asyncio.sleep(e.retry_after + 0.1)
                        continue
                    elif isinstance(e, (
                            TelegramBadRequest,
                            TelegramUnauthorizedError,
                            TelegramForbiddenError,
                            TelegramConflictError,
                            TelegramNotFound
                    )):
                        print(f"{user_state.chat_id} {user_state.user_id} failed with {e}")
                        user_state.set_failed(exc_info=str(e))
                        break
                    else:
                        print(f"{user_state.chat_id} {user_state.user_id} failed with {e}")
                        user_state.set_failed(exc_info=str(e))
                        break
    except RetryError:
        user_state.set_failed(exc_info=str("Retry finished"))
    return False


async def retry_user_request_message_action(user_state: UsersState, func, with_update: bool = True):
    try:
        try:
            async for attempt in AsyncRetrying(stop=stop_after_attempt(20)):
                with attempt:
                    try:
                        msg, msg_ids = await func()
                        user_state.set_is_active(is_active=True)
                        return msg, msg_ids
                    except Exception as e:
                        if isinstance(e, ClientOSError):
                            await asyncio.sleep(0.1)
                            continue
                        if hasattr(e, "retry_after") and isinstance(e, (TelegramRetryAfter, RetryAfter)):
                            print(f"{user_state.chat_id} {user_state.user_id} {user_state.bot_id} "
                                  f"failed with {e} retry after {e.retry_after}")
                            await asyncio.sleep(e.retry_after + 0.1)
                            continue
                        elif isinstance(e, (
                            TelegramBadRequest,
                            TelegramNotFound,
                            TelegramForbiddenError
                        )):
                            # if bot blocked by user
                            # if we can send message to user
                            # skip wrong file
                            if 'wrong file' in str(e):
                                print(
                                    f"Wrong file: {user_state.chat_id} {user_state.user_id} {user_state.bot_id} "
                                    f"failed with {e}"
                                )
                            elif 'Unexpected end tag' in str(e):
                                print(
                                    f"Unexpected end tag: {user_state.chat_id} {user_state.user_id} "
                                    f"{user_state.bot_id} "
                                    f"failed with {e}"
                                )
                            else:
                                user_state.set_is_active(is_active=False)
                                print(f"{user_state.chat_id} {user_state.user_id} {user_state.bot_id} failed with {e}")
                            break
                        elif isinstance(e, (
                            TelegramUnauthorizedError,
                            TelegramConflictError
                        )):
                            print(f"{user_state.chat_id} {user_state.user_id} {user_state.bot_id} failed with {e}")
                            break
                        else:
                            print(f"{user_state.chat_id} {user_state.user_id} {user_state.bot_id} failed with {e}")
                            break
        except RetryError:
            print(f"{user_state.chat_id} {user_state.user_id} {user_state.bot_id} retry error")
            user_state.set_is_active(is_active=False)
        return False, []
    finally:
        if with_update:
            base_storage, redis_storage = get_redis_connection_storage()
            await redis_storage.publish(
                settings.ACTIONS_CHANNEL,
                {
                    "function_name": 'async_update_user_state_in_data_store_task',
                    "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                    "data": {"is_active": user_state.is_active}
                }
            )


async def retry_delete_message_action(user_state: UsersState, func) -> bool:
    try:
        async for attempt in AsyncRetrying(stop=stop_after_attempt(20)):
            with attempt:
                try:
                    await func()
                    user_state.set_is_active(is_active=True)
                    return True
                except Exception as e:
                    if isinstance(e, ClientOSError):
                        await asyncio.sleep(0.1)
                        continue
                    if hasattr(e, "retry_after") and isinstance(e, (TelegramRetryAfter, RetryAfter)):
                        print(f"{user_state.chat_id} {user_state.user_id} {user_state.bot_id} "
                              f"failed with {e} retry after {e.retry_after}")
                        await asyncio.sleep(e.retry_after + 0.1)
                        continue
                    elif isinstance(e, (
                        TelegramBadRequest,
                        TelegramNotFound,
                        TelegramForbiddenError
                    )):
                        if "message to delete not found" in str(e) or "message can't be deleted for everyone" in str(e):
                            break
                        else:
                            # if bot blocked by user
                            # if we can send message to user
                            # skip wrong file
                            if 'wrong file' in str(e):
                                print(f"Wrong file: {user_state.chat_id} {user_state.user_id} {user_state.bot_id}"
                                      f" failed with {e}")
                            elif 'Unexpected end tag' in str(e):
                                print(
                                    f"Unexpected end tag: {user_state.chat_id} {user_state.user_id} "
                                    f"{user_state.bot_id} "
                                    f"failed with {e}"
                                )
                            else:
                                user_state.set_is_active(is_active=False)
                                print(f"{user_state.chat_id} {user_state.user_id} {user_state.bot_id} failed with {e}")
                            break
                    elif isinstance(e, (
                        TelegramUnauthorizedError,
                        TelegramConflictError
                    )):
                        print(f"{user_state.chat_id} {user_state.user_id} {user_state.bot_id} failed with {e}")
                        break
                    else:
                        print(f"{user_state.chat_id} {user_state.user_id} {user_state.bot_id} failed with {e}")
                        break
    except RetryError:
        print(f"{user_state.chat_id} {user_state.user_id} {user_state.bot_id} retry error")
        user_state.set_is_active(is_active=False)
    return False


async def retry_collect_stat_action(bot, user_state: UsersState, success_users, declined_users, failed_in_get_member):
    try:
        async for attempt in AsyncRetrying(stop=stop_after_attempt(20)):
            with attempt:
                try:
                    try:
                        r = await bot.get_chat_member(
                            chat_id=user_state.chat_id,
                            user_id=user_state.user_id
                        )
                        if r.status in [
                            ChatMemberStatus.CREATOR,
                            ChatMemberStatus.ADMINISTRATOR,
                            ChatMemberStatus.MEMBER,
                            ChatMemberStatus.RESTRICTED
                        ]:
                            success_users.append(user_state.user_id)
                        elif r.status in [
                            ChatMemberStatus.LEFT,
                            ChatMemberStatus.KICKED
                        ]:
                            declined_users.append(user_state.user_id)
                        return True
                    except TelegramBadRequest as e:
                        print(f"{user_state.chat_id} {user_state.user_id} failed with {e}")
                        failed_in_get_member.append(user_state.user_id)
                        break
                except Exception as e:
                    if isinstance(e, ClientOSError):
                        await asyncio.sleep(0.1)
                        continue
                    if hasattr(e, "retry_after") and isinstance(e, (TelegramRetryAfter, RetryAfter)):
                        print(f"{user_state.chat_id} {user_state.user_id} failed with {e} retry after {e.retry_after}")
                        await asyncio.sleep(e.retry_after + 0.1)
                        continue
                    elif isinstance(e, (
                            TelegramUnauthorizedError,
                            TelegramForbiddenError,
                            TelegramConflictError,
                            TelegramNotFound
                    )):
                        print(f"{user_state.chat_id} {user_state.user_id} failed with {e}")
                        break
                    else:
                        print(f"{user_state.chat_id} {user_state.user_id} failed with {e}")
                        break
    except RetryError:
        return False
    return False


async def retry_collect_stat_action_with_timeout(task_id, bot_id, bot_token, bot,
                                                 user_state: dict, timeout_seconds):
    user_state = UsersState(**user_state)
    base_storage, redis_storage = get_redis_connection_storage()
    success_users, declined_users, failed_in_get_member = [], [], []
    try:
        try:
            await asyncio.wait_for(retry_collect_stat_action(
                bot=bot,
                user_state=user_state,
                success_users=success_users,
                declined_users=declined_users,
                failed_in_get_member=failed_in_get_member
            ), timeout_seconds)
            if success_users:
                await redis_storage.lpush(
                    RedisCacheKeys.bot_messages_results.format(task_id=task_id),
                    json.dumps(["success", success_users[0]]),
                    expiration=60 * 60 * 24
                )
            elif declined_users:
                await redis_storage.lpush(
                    RedisCacheKeys.bot_messages_results.format(task_id=task_id),
                    json.dumps(["declined", declined_users[0]]),
                    expiration=60 * 60 * 24
                )
            elif failed_in_get_member:
                await redis_storage.lpush(
                    RedisCacheKeys.bot_messages_results.format(task_id=task_id),
                    json.dumps(["failed", failed_in_get_member[0]]),
                    expiration=60 * 60 * 24
                )
        except asyncio.TimeoutError:
            print(f"Task {user_state.chat_id} {user_state.user_id} timed out")
            return False
    finally:
        await redis_storage.incr(
            RedisCacheKeys.bot_messages_state.format(task_id=task_id),
            1,
            expiration=60 * 60 * 24
        )
