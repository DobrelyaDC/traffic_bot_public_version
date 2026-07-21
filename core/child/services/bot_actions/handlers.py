import asyncio
import functools
import typing
from contextlib import suppress
from dataclasses import asdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot
from asgiref.sync import async_to_sync, sync_to_async

from application.services.command.captcha_posts.update_captcha_post import UpdateCaptchaPostService
from application.services.query.bots.get_bots_by_id import GetBotByTokenQuery
from core.child.enums import ActionsEnum
from core.child.retry_handlers import retry_user_request_message_action, retry_delete_message_action
from core.child.services.send_message import send_captcha_post_message, send_default_greeting_message
from core.child.tools import get_captcha_post_with_connections, add_user_captcha_post_msg_id_in_cache, \
    get_bot_settings_with_connections, get_channel_settings, get_bot_subscription_status, \
    add_user_captcha_post_join_link
from core.child.tools.base import get_redis_connection_storage, build_sql_all_sessions
from core.child.tools.dynamic_attributes import apply_dynamic_attributes
from core.child.tools.greetings import get_bot_greetings_with_connections, UserRequestMessageHandler
from core.main.tools import CaptchaPost, GreetingEnums, AutoAcceptEnums, chunkify
from core_settings import settings
from domain.bulk_requests import RequestsHandleTypeChoices
from domain.users_state.enums import UsersStateCollection, UserStatsStatusChoices
from domain.users_state.models import UsersState
from domain.users_state.repositories import SyncUsersStateRepository, UsersStateRepository
from infrastructure.services.redis_cache import RedisCacheKeys
from huey_app import huey_app  # noqa


def sync_request_update_in_data_store(
    chat_id,
    user_state,
    bot_id,
    bot_token,
    action: str = UsersStateCollection.BOT_REQUESTS.value,
):
    from sync_globals import sync_mongo_engine
    mongo_repo = SyncUsersStateRepository(client=sync_mongo_engine)
    db = mongo_repo.get_db()
    collection = mongo_repo.get_collection(db=db, collection_name=action)
    is_exists_from_captcha = mongo_repo.do_find_one(
        collection,
        data={
            "user_id": str(user_state.user_id),
            "bot_id": str(user_state.bot_id),
            "status": UserStatsStatusChoices.NO_STATUS.value
        }
    )
    # first check if captcha record exists
    if is_exists_from_captcha:
        user_state.status = UserStatsStatusChoices.REQUESTED.value
        user_state.is_captcha_passed = is_exists_from_captcha.get("is_captcha_passed", False)
        user_state.is_active = True
        user_state.greetings_msg_ids = is_exists_from_captcha.get("greetings_msg_ids", [])
        user_state.mailing_msg_ids = is_exists_from_captcha.get("mailing_msg_ids", [])
        user_state.auto_action_id = None
        user_state.created_at = is_exists_from_captcha.get("created_at", user_state.created_at)
        mongo_repo.do_patch(
            collection,
            search_data={
                "_id": is_exists_from_captcha["_id"]
            },
            update_data=user_state.to_dict()
        )
        request_time_diff = None
    # otherwise check records per channel and update or create it
    else:
        is_exists = mongo_repo.do_find_one(
            collection,
            data={
                "chat_id": str(chat_id),
                "bot_id": str(user_state.bot_id),
                "internal_id": user_state.internal_id
            }
        )
        request_time_diff = None
        if not is_exists:
            mongo_repo.do_insert(
                collection,
                search_data={
                    "chat_id": str(chat_id),
                    "bot_id": str(user_state.bot_id),
                    "internal_id": user_state.internal_id
                },
                data=user_state.to_dict()
            )
        else:
            del is_exists["_id"]
            user_stats_from_db = UsersState.from_dict(is_exists)
            request_time_diff = (
                    datetime.now(ZoneInfo('UTC')) -
                    user_stats_from_db.processed_at.replace(tzinfo=ZoneInfo('UTC'))
            ).total_seconds()
            # force update processed_at date
            user_stats_from_db.is_active = True
            user_stats_from_db.processed_at = user_state.processed_at
            user_state.auto_action_id = None
            user_stats_from_db.status = UserStatsStatusChoices.REQUESTED.value
            mongo_repo.do_insert(
                collection,
                search_data={
                    "chat_id": str(chat_id),
                    "bot_id": str(user_state.bot_id),
                    "internal_id": user_stats_from_db.internal_id
                },
                data=user_stats_from_db.to_dict()
            )

    async_to_sync(user_request_state_handler)(
        bot_id=bot_id,
        bot_token=bot_token,
        user_state=user_state,
        from_captcha=False
    )
    async_to_sync(base_user_request_send_messages_handler)(
        bot_id=bot_id,
        bot_token=bot_token,
        user_state=asdict(user_state),
        request_time_diff=int(request_time_diff) if request_time_diff else request_time_diff,
        from_captcha=False
    )


async def async_request_update_in_data_store(
    chat_id,
    user_state,
    bot_id,
    bot_token,
    action: str = UsersStateCollection.BOT_REQUESTS.value,
    **kwargs
):
    from shared_globals import mongo_engine
    async with await mongo_engine.start_session() as session:
        mongo_repo = UsersStateRepository(client=session.client, session=session)
        db = mongo_repo.get_db()
        collection = await mongo_repo.get_collection(db=db, collection_name=action)
        is_exists_from_captcha = await mongo_repo.do_find_one(
            collection,
            data={
                "user_id": str(user_state.user_id),
                "bot_id": str(user_state.bot_id),
                "status": UserStatsStatusChoices.NO_STATUS.value
            }
        )
        # first check if captcha record exists
        if is_exists_from_captcha:
            user_state.status = UserStatsStatusChoices.REQUESTED.value
            user_state.is_captcha_passed = is_exists_from_captcha.get("is_captcha_passed", False)
            user_state.is_active = True
            user_state.is_mailing_not_active_user = False
            user_state.greetings_msg_ids = is_exists_from_captcha.get("greetings_msg_ids", [])
            user_state.mailing_msg_ids = is_exists_from_captcha.get("mailing_msg_ids", [])
            user_state.auto_action_id = None
            user_state.created_at = is_exists_from_captcha.get("created_at", user_state.created_at)
            await mongo_repo.do_patch(
                collection,
                search_data={
                    "_id": is_exists_from_captcha["_id"]
                },
                update_data=user_state.to_dict()
            )
            request_time_diff = None
        # otherwise check records per channel and update or create it
        else:
            is_exists = await mongo_repo.do_find_one(
                collection,
                data={
                    "chat_id": str(chat_id),
                    "bot_id": str(user_state.bot_id),
                    "internal_id": user_state.internal_id
                }
            )
            request_time_diff = None
            if not is_exists:
                await mongo_repo.do_insert(
                    collection,
                    search_data={
                        "chat_id": str(chat_id),
                        "bot_id": str(user_state.bot_id),
                        "internal_id": user_state.internal_id
                    },
                    data=user_state.to_dict()
                )
            else:
                del is_exists["_id"]
                user_stats_from_db = UsersState.from_dict(is_exists)
                request_time_diff = (
                        datetime.now(ZoneInfo('UTC')) -
                        user_stats_from_db.processed_at.replace(tzinfo=ZoneInfo('UTC'))
                ).total_seconds()
                # force update processed_at date
                user_stats_from_db.is_active = True
                user_stats_from_db.processed_at = user_state.processed_at
                user_stats_from_db.auto_action_id = None
                user_stats_from_db.is_mailing_not_active_user = False
                user_stats_from_db.status = UserStatsStatusChoices.REQUESTED.value
                await mongo_repo.do_insert(
                    collection,
                    search_data={
                        "chat_id": str(chat_id),
                        "bot_id": str(user_state.bot_id),
                        "internal_id": user_stats_from_db.internal_id
                    },
                    data=user_stats_from_db.to_dict()
                )

    await user_request_state_handler(
        bot_id=bot_id,
        bot_token=bot_token,
        user_state=user_state,
        from_captcha=False
    )
    await base_user_request_send_messages_handler(
        bot_id=bot_id,
        bot_token=bot_token,
        user_state=asdict(user_state),
        request_time_diff=int(request_time_diff) if request_time_diff else request_time_diff,
        from_captcha=False,
        **kwargs
    )


def sync_left_or_joined_update_in_data_store(
    chat_id,
    user_state,
    bot_id,
    bot_token,
    action: str = UsersStateCollection.BOT_REQUESTS.value,
):
    from sync_globals import sync_mongo_engine
    mongo_repo = SyncUsersStateRepository(client=sync_mongo_engine)
    db = mongo_repo.get_db()
    collection = mongo_repo.get_collection(db=db, collection_name=action)
    is_exists_from_captcha = mongo_repo.do_find_one(
        collection,
        data={
            "user_id": str(user_state.user_id),
            "bot_id": str(user_state.bot_id),
            "status": UserStatsStatusChoices.NO_STATUS.value
        }
    )
    # first check if captcha record exists
    if is_exists_from_captcha:
        user_state.is_captcha_passed = is_exists_from_captcha.get("is_captcha_passed", False)
        user_state.is_active = is_exists_from_captcha.get("is_active", True)
        user_state.is_mailing_not_active_user = False
        user_state.greetings_msg_ids = is_exists_from_captcha.get("greetings_msg_ids", [])
        user_state.mailing_msg_ids = is_exists_from_captcha.get("mailing_msg_ids", [])
        user_state.auto_action_id = None
        user_state.created_at = is_exists_from_captcha.get("created_at", user_state.created_at)
        mongo_repo.do_patch(
            collection,
            search_data={
                "_id": is_exists_from_captcha["_id"]
            },
            update_data=user_state.to_dict()
        )


async def async_left_or_joined_update_in_data_store(
    chat_id,
    user_state,
    bot_id,
    bot_token,
    action: str = UsersStateCollection.BOT_REQUESTS.value,
):
    from shared_globals import mongo_engine
    async with await mongo_engine.start_session() as session:
        mongo_repo = UsersStateRepository(client=session.client, session=session)
        db = mongo_repo.get_db()
        collection = await mongo_repo.get_collection(db=db, collection_name=action)
        is_exists_from_captcha = await mongo_repo.do_find_one(
            collection,
            data={
                "user_id": str(user_state.user_id),
                "bot_id": str(user_state.bot_id),
                "status": UserStatsStatusChoices.NO_STATUS.value
            }
        )
        # first check if captcha record exists
        if is_exists_from_captcha:
            # set exists data from db
            user_state.is_captcha_passed = is_exists_from_captcha.get("is_captcha_passed", False)
            user_state.is_active = is_exists_from_captcha.get("is_active", True)
            user_state.is_mailing_not_active_user = False
            user_state.greetings_msg_ids = is_exists_from_captcha.get("greetings_msg_ids", [])
            user_state.mailing_msg_ids = is_exists_from_captcha.get("mailing_msg_ids", [])
            user_state.auto_action_id = None
            user_state.processed_at = is_exists_from_captcha.get("processed_at", user_state.processed_at)
            user_state.created_at = is_exists_from_captcha.get("created_at", user_state.created_at)
            await mongo_repo.do_patch(
                collection,
                search_data={
                    "_id": is_exists_from_captcha["_id"]
                },
                update_data=user_state.to_dict()
            )


def sync_update_user_state_in_data_store(user_state, data: dict,
                                         action: str = UsersStateCollection.BOT_REQUESTS.value):
    from sync_globals import sync_mongo_engine
    mongo_repo = SyncUsersStateRepository(client=sync_mongo_engine)
    db = mongo_repo.get_db()
    collection = mongo_repo.get_collection(db=db, collection_name=action)
    mongo_repo.do_patch_many(
        collection,
        search_data={
            "bot_id": str(user_state.bot_id),
            "user_id": user_state.user_id
        },
        update_data=data
    )


async def async_update_user_state_in_data_store(user_state, data: dict,
                                                action: str = UsersStateCollection.BOT_REQUESTS.value):
    from shared_globals import mongo_engine
    async with await mongo_engine.start_session() as session:
        mongo_repo = UsersStateRepository(client=session.client, session=session)
        db = mongo_repo.get_db()
        collection = await mongo_repo.get_collection(db=db, collection_name=action)
        await mongo_repo.do_patch_many(
            collection,
            search_data={
                "bot_id": str(user_state.bot_id),
                "user_id": user_state.user_id
            },
            update_data=data
        )


def sync_update_user_state_for_channel_in_data_store(user_state, data: dict,
                                                     action: str = UsersStateCollection.BOT_REQUESTS.value):
    from sync_globals import sync_mongo_engine
    mongo_repo = SyncUsersStateRepository(client=sync_mongo_engine)
    db = mongo_repo.get_db()
    collection = mongo_repo.get_collection(db=db, collection_name=action)
    mongo_repo.do_patch_many(
        collection,
        search_data={
            "bot_id": str(user_state.bot_id),
            "user_id": str(user_state.user_id),
            "internal_id": user_state.internal_id
        },
        update_data=data
    )


async def async_update_user_state_for_channel_in_data_store(user_state, data: dict,
                                                            action: str = UsersStateCollection.BOT_REQUESTS.value):
    from shared_globals import mongo_engine
    async with await mongo_engine.start_session() as session:
        mongo_repo = UsersStateRepository(client=session.client, session=session)
        db = mongo_repo.get_db()
        collection = await mongo_repo.get_collection(db=db, collection_name=action)
        await mongo_repo.do_patch_many(
            collection,
            search_data={
                "bot_id": str(user_state.bot_id),
                "user_id": str(user_state.user_id),
                "internal_id": user_state.internal_id
            },
            update_data=data
        )


def sync_push_user_msg_ids_to_mongo(
    message_ids,
    user_state,
    column: str = 'greetings_msg_ids',
    action: str = UsersStateCollection.BOT_REQUESTS.value
):
    from sync_globals import sync_mongo_engine
    mongo_repo = SyncUsersStateRepository(client=sync_mongo_engine)
    db = mongo_repo.get_db()
    collection = mongo_repo.get_collection(db=db, collection_name=action)
    mongo_repo.do_patch_array(
        collection,
        search_data={
            "user_id": str(user_state.user_id),
            "bot_id": str(user_state.bot_id)
        },
        data={column: {"$each": message_ids}}
    )


async def async_push_user_msg_ids_to_mongo(
    message_ids,
    user_state,
    column: str = 'greetings_msg_ids',
    action: str = UsersStateCollection.BOT_REQUESTS.value
):
    from shared_globals import mongo_engine
    async with await mongo_engine.start_session() as session:
        mongo_repo = UsersStateRepository(client=session.client, session=session)
        db = mongo_repo.get_db()
        collection = await mongo_repo.get_collection(db=db, collection_name=action)
        await mongo_repo.do_patch_array(
            collection,
            search_data={
                "user_id": str(user_state.user_id),
                "bot_id": str(user_state.bot_id)
            },
            data={column: {"$each": message_ids}}
        )


def sync_clear_user_msg_ids_to_mongo(
    message_ids,
    user_state,
    column: str = 'greetings_msg_ids',
    action: str = UsersStateCollection.BOT_REQUESTS.value
):
    from sync_globals import sync_mongo_engine
    mongo_repo = SyncUsersStateRepository(client=sync_mongo_engine)
    db = mongo_repo.get_db()
    collection = mongo_repo.get_collection(db=db, collection_name=action)
    mongo_repo.do_patch_array(
        collection,
        search_data={
            "user_id": str(user_state.user_id),
            "bot_id": str(user_state.bot_id)
        },
        data={column: {"$in": message_ids}},
        operation='$pull'
    )


async def async_clear_user_msg_ids_to_mongo(
    message_ids,
    user_state,
    column: str = 'greetings_msg_ids',
    action: str = UsersStateCollection.BOT_REQUESTS.value,
):
    from shared_globals import mongo_engine
    async with await mongo_engine.start_session() as session:
        mongo_repo = UsersStateRepository(client=session.client, session=session)
        db = mongo_repo.get_db()
        collection = await mongo_repo.get_collection(db=db, collection_name=action)
        r = await mongo_repo.do_patch_array(
            collection,
            search_data={
                "user_id": str(user_state.user_id),
                "bot_id": str(user_state.bot_id)
            },
            data={column: {"$in": message_ids}},
            operation='$pull'
        )


def sync_captcha_update_user_state(
    user_state: UsersState,
    bot_id: str | int,
    action: str = UsersStateCollection.BOT_REQUESTS.value,
    is_captcha_passed: bool = True
):
    from sync_globals import sync_mongo_engine
    mongo_repo = SyncUsersStateRepository(client=sync_mongo_engine)
    db = mongo_repo.get_db()
    collection = mongo_repo.get_collection(db=db, collection_name=action)
    exists_records = mongo_repo.do_find(
        collection,
        data={
            "user_id": str(user_state.user_id),
            "bot_id": str(bot_id),
        }
    )
    if exists_records:
        mongo_repo.do_patch_many(
            collection,
            search_data={
                "bot_id": str(bot_id),
                "user_id": str(user_state.user_id)
            },
            update_data={
                "is_captcha_passed": is_captcha_passed,
                "is_mailing_not_active_user": False
            }
        )
    else:
        mongo_repo.do_insert(
            collection,
            search_data={
                "user_id": str(user_state.user_id),
                "bot_id": str(bot_id),
                "status": UserStatsStatusChoices.NO_STATUS.value
            },
            data={**user_state.to_dict(), "is_captcha_passed": is_captcha_passed}
        )


async def async_captcha_update_user_state(
    user_state: UsersState,
    bot_id: str | int,
    action: str = UsersStateCollection.BOT_REQUESTS.value,
    is_captcha_passed: bool = True
):
    from shared_globals import mongo_engine
    async with await mongo_engine.start_session() as session:
        mongo_repo = UsersStateRepository(client=session.client, session=session)
        db = mongo_repo.get_db()
        collection = await mongo_repo.get_collection(db=db, collection_name=action)
        exists_records = await mongo_repo.do_find(
            collection,
            data={
                "user_id": str(user_state.user_id),
                "bot_id": str(bot_id),
            }
        )
        if exists_records:
            await mongo_repo.do_patch_many(
                collection,
                search_data={
                    "bot_id": str(bot_id),
                    "user_id": str(user_state.user_id)
                },
                update_data={
                    "is_captcha_passed": is_captcha_passed,
                    "is_mailing_not_active_user": False
                }
            )
        else:
            await mongo_repo.do_insert(
                collection,
                search_data={
                    "user_id": str(user_state.user_id),
                    "bot_id": str(bot_id),
                    "status": UserStatsStatusChoices.NO_STATUS.value
                },
                data={**user_state.to_dict(), "is_captcha_passed": is_captcha_passed}
            )


async def send_captcha_post(
    user_state: UsersState,
    bot_id: str | int,
    bot_token: str,
    bot,
    current_index,
    request_time_diff,
    chain_link: typing.Optional[str] = None,
    **kwargs
):
    captcha_post = await get_captcha_post_with_connections(
        bot_id=bot_id
    )
    base_storage, redis_storage = get_redis_connection_storage()
    bot_settings = await get_bot_settings_with_connections(bot_id)
    sub_allowance = get_bot_subscription_status(bot_settings)
    if captcha_post.is_active_with_sub(sub_allowance):
        # mock text to apply dynamic attributes
        apply_dynamic_attributes(
            target=captcha_post,
            user_data=user_state.user_data,
            tz=bot_settings.timezone
        )

        msg, msg_ids = await retry_user_request_message_action(
            user_state=user_state,
            func=functools.partial(
                send_captcha_post_message,
                post=captcha_post,
                channel_id=user_state.user_id,
                bot=bot
            )
        )
        if captcha_post.is_optional and sub_allowance.off_captcha is True:
            await redis_storage.publish(
                settings.MESSAGES_CHANNEL,
                {
                    "bot_id": bot_id,
                    "bot_token": bot_token,
                    "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                    "handler": ActionsEnum.SEND_DEFAULT_MESSAGE.value,
                    "current_index": current_index + 1,
                    "action_type": GreetingEnums.after_request,
                    "request_time_diff": request_time_diff,
                    "chain_link": chain_link
                }
            )
        if msg:
            for msg_id in msg_ids:
                await add_user_captcha_post_msg_id_in_cache(
                    bot_id=str(bot.id),
                    user_id=str(user_state.user_id),
                    message_id=str(msg_id),
                    redis_storage=redis_storage
                )
            if chain_link:
                await add_user_captcha_post_join_link(
                    bot_id=str(bot.id),
                    user_id=str(user_state.user_id),
                    link=str(chain_link),
                    redis_storage=redis_storage
                )
            return True
    return False


async def send_greeting_post(
    user_state: UsersState,
    bot_id: str | int,
    bot_token: str,
    bot,
    current_index,
    action_type,
    request_time_diff,
    already_delay: bool = False,
    chain_link: typing.Optional[str] = None,
    **kwargs
):
    from core.child.tasks import bot_message_action_task

    captcha_post = await get_captcha_post_with_connections(
        bot_id=bot_id
    )
    bot_settings = await get_bot_settings_with_connections(
        bot_id=bot_id
    )
    sub_allowance = get_bot_subscription_status(bot_settings)
    greetings = await get_bot_greetings_with_connections(
        bot_id=bot_id,
        chain_link=chain_link,
        sub_allowance=sub_allowance
    )
    base_storage, redis_storage = get_redis_connection_storage()
    handler = UserRequestMessageHandler(
        bot_id=bot_id,
        bot_token=bot_token,
        action_type=action_type,
        captcha_message=captcha_post,
        greetings=greetings,
        request_time_diff=request_time_diff,
        sub_allowance=sub_allowance
    )
    queue = handler.collect_queue()
    finish = False
    if queue:
        try:
            greeting = queue[current_index]
        except:
            return

        # mock text to apply dynamic attributes
        apply_dynamic_attributes(
            target=greeting,
            user_data=user_state.user_data,
            tz=bot_settings.timezone
        )
        with_delay = (
            greeting.delay
            if (greeting.delay and greeting.delay > 0)
            else False
        )
        if (with_delay is False) or already_delay:
            msg, msg_ids = await retry_user_request_message_action(
                user_state=user_state,
                func=functools.partial(
                    send_default_greeting_message,
                    post=greeting,
                    channel_id=user_state.user_id,
                    bot=bot
                )
            )
            if msg:
                current_index = current_index + 1
                if current_index >= len(queue):
                    finish = True

                if not finish:
                    next_greeting = queue[current_index]
                    if isinstance(next_greeting, CaptchaPost):
                        handler = ActionsEnum.SEND_CAPTCHA_POST.value
                    else:
                        handler = ActionsEnum.SEND_DEFAULT_MESSAGE.value
                    await redis_storage.publish(
                        settings.MESSAGES_CHANNEL,
                        {
                            "bot_id": bot_id,
                            "bot_token": bot_token,
                            "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                            "handler": handler,
                            "current_index": current_index,
                            "action_type": action_type,
                            "request_time_diff": request_time_diff,
                            "chain_link": chain_link
                        }
                    )
                await redis_storage.publish(
                    settings.ACTIONS_CHANNEL,
                    {
                        "function_name": "async_bot_delete_message_task_prepare",
                        "cleaning": greeting.cleaning if (
                                    hasattr(greeting, 'cleaning') and greeting.cleaning > 0) else None,
                        "bot_id": bot_id,
                        "bot_token": bot_token,
                        "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                        "message_ids": msg_ids
                    }
                )
                return True
        else:
            await sync_to_async(
                functools.partial(
                    bot_message_action_task.schedule,
                    kwargs={
                        'bot_id': bot_id,
                        'bot_token': bot_token,
                        'user_state': asdict(user_state),
                        'handler': ActionsEnum.SEND_DEFAULT_MESSAGE.value,
                        'current_index': current_index,
                        'action_type': action_type,
                        'request_time_diff': request_time_diff,
                        'chain_link': chain_link,
                        'already_delay': True
                    },
                    eta=datetime.now(ZoneInfo('UTC')) + timedelta(seconds=with_delay)
                )
            )()
            return True
    return False


async def base_user_request_send_messages_handler(
    bot_id,
    bot_token,
    user_state,
    request_time_diff,
    from_captcha: bool = False,
    chain_link: typing.Optional[str] = None,
    **kwargs
):
    captcha_post = await get_captcha_post_with_connections(
        bot_id=bot_id,
    )
    bot_settings = await get_bot_settings_with_connections(
        bot_id=bot_id,
    )
    sub_allowance = get_bot_subscription_status(bot_settings)
    greetings = await get_bot_greetings_with_connections(
        bot_id=bot_id,
        chain_link=chain_link,
        sub_allowance=sub_allowance
    )
    handler = UserRequestMessageHandler(
        bot_id=bot_id,
        bot_token=bot_token,
        action_type=GreetingEnums.after_request,
        captcha_message=captcha_post,
        greetings=greetings,
        request_time_diff=request_time_diff,
        sub_allowance=sub_allowance
    )
    base_storage, redis_storage = get_redis_connection_storage()
    queue = handler.collect_queue()
    if queue:
        if from_captcha:
            current_index = handler.find_captcha_index(queue)
            if current_index is None:
                current_index = 0
            else:
                current_index = current_index + 1
        else:
            current_index = 0

        if current_index >= len(queue):
            return

        post = queue[current_index]
        if isinstance(post, CaptchaPost):
            handler = ActionsEnum.SEND_CAPTCHA_POST.value
        else:
            handler = ActionsEnum.SEND_DEFAULT_MESSAGE.value

        await redis_storage.publish(
            settings.MESSAGES_CHANNEL,
            {
                "bot_id": bot_id,
                "bot_token": bot_token,
                "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                "handler": handler,
                "current_index": current_index,
                "action_type": GreetingEnums.after_request,
                "request_time_diff": request_time_diff,
                "chain_link": chain_link
            }
        )


async def captcha_stats_into_db_handler_per_bot(semaphore, redis_storage, bot_id, buttons_stats):
    async with semaphore:
        sessionmaker, shared_sessionmaker = build_sql_all_sessions()
        async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
            bot = await GetBotByTokenQuery().handle_for_unique_id(
                unique_bot_id=str(bot_id),
                session=shared_session
            )
            if bot:
                await UpdateCaptchaPostService().update_buttons_stats(
                    bot_id_=str(bot.id),
                    data=buttons_stats,
                    session=session
                )
                captcha_post = await redis_storage.get(RedisCacheKeys.bot_captcha.format(bot_id=bot_id))
                captcha_post["buttons_stats"] = buttons_stats
                await redis_storage.set(
                    RedisCacheKeys.bot_captcha.format(bot_id=bot_id),
                    data=captcha_post,
                    overwrite=True
                )
            else:
                print(f"Cannot collect captcha stats for {bot_id}")


async def sync_captcha_stats_into_db_handler():
    base_storage, redis_storage = get_redis_connection_storage()
    bot_keys = await redis_storage.get_keys(RedisCacheKeys.bot_captcha_stats.format(bot_id="*"))
    concurrency_limit = 10
    semaphore = asyncio.Semaphore(concurrency_limit)
    tasks = []
    for bot_key in bot_keys:
        key_parts = bot_key.split(":")
        bot_id = key_parts[-1]
        buttons_stats = await redis_storage.hget_all(RedisCacheKeys.bot_captcha_stats.format(bot_id=bot_id))
        if buttons_stats:
            tasks.append(
                captcha_stats_into_db_handler_per_bot(semaphore, redis_storage, bot_id, buttons_stats)
            )
    await asyncio.gather(*tasks)
    del tasks


async def delete_post_message_from_user(
    user_state: UsersState,
    bot_id: str | int,
    bot_token: str,
    bot,
    message_ids: list[int | str]
):
    prev_is_active = user_state.is_active
    total_removed = 0
    base_storage, redis_storage = get_redis_connection_storage()

    for msg_ids in chunkify(message_ids, 100):
        if msg_ids:
            await retry_delete_message_action(
                user_state=user_state,
                func=functools.partial(
                    bot.delete_messages,
                    chat_id=user_state.user_id,
                    message_ids=msg_ids
                )
            )
        total_removed += len(msg_ids)
    # mark active or not if changed
    if prev_is_active != user_state.is_active:
        await redis_storage.publish(
            settings.ACTIONS_CHANNEL,
            {
                "function_name": "async_update_user_state_in_data_store_task",
                "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                "data": {"is_active": user_state.is_active}
            }
        )
    return total_removed


async def bot_delete_message_task(
    user_state: UsersState,
    bot_id,
    bot_token,
    bot,
    message_ids: list[int | str],
    column: str = "greetings_msg_ids",
    from_bulk: bool = False,
    **kwargs
):
    base_storage, redis_storage = get_redis_connection_storage()
    total_removed = 0
    if message_ids:
        total_removed = await delete_post_message_from_user(
            bot_id=bot_id,
            bot_token=bot_token,
            bot=bot,
            user_state=user_state,
            message_ids=message_ids
        )
        await redis_storage.publish(
            settings.ACTIONS_CHANNEL,
            {
                "function_name": 'async_clear_user_msg_ids_from_mongo_task',
                "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                "column": column,
                "message_ids": message_ids,
            }
        )
    if from_bulk:
        task_id = kwargs.get("task_id")
        if task_id:
            await redis_storage.incr(
                RedisCacheKeys.bot_messages_results.format(task_id=str(task_id)),
                total_removed,
                expiration=60 * 60 * 24
            )
            await redis_storage.incr(
                RedisCacheKeys.bot_messages_state.format(task_id=str(task_id)),
                1,
                expiration=60 * 60 * 24
            )


async def user_request_state_handler(
    bot_id,
    bot_token,
    user_state,
    from_captcha: bool = False
):
    base_storage, redis_storage = get_redis_connection_storage()
    try:
        from core.child.tasks import bulk_request_join_task
        if from_captcha:
            from shared_globals import mongo_engine
            async with await mongo_engine.start_session() as session:
                mongo_repo = UsersStateRepository(client=session.client, session=session)
                db = mongo_repo.get_db()
                collection = await mongo_repo.get_collection(db=db, collection_name=UsersStateCollection.BOT_REQUESTS.value)
                exists_records = await mongo_repo.do_find(
                    collection,
                    data={
                        "user_id": str(user_state.user_id),
                        "bot_id": str(bot_id),
                    }
                )
                already_seen = set()
                users_to_handle = []
                for user in exists_records:
                    user = UsersState.from_dict(user)
                    if user.user_id not in already_seen:
                        users_to_handle.append(user)
                        already_seen.add(user.user_id)
        else:
            users_to_handle = [user_state]

        for _user_state in users_to_handle:
            channel_settings = await get_channel_settings(bot_id, _user_state.chat_id)
            if not channel_settings:
                return

            if channel_settings.handle_user_request_is_off():
                return

            # if from captcha but handler off for user channels
            if from_captcha and channel_settings.auto_accept_type != AutoAcceptEnums.after_captcha:
                return

            # if not from captcha but handler for captcha(on request)
            if not from_captcha and channel_settings.auto_accept_type == AutoAcceptEnums.after_captcha:
                return

            bot_settings = await get_bot_settings_with_connections(bot_id)
            utc_now = datetime.now(tz=ZoneInfo('UTC'))
            bot_now = datetime.now(tz=ZoneInfo(bot_settings.timezone))
            allowed_to_handle = True
            if channel_settings.approve_business_hours:
                hours = set(hour.split('-')[0] for hour in channel_settings.approve_business_hours)
                allowed_to_handle = str(bot_now.hour) in hours

            if allowed_to_handle:
                if channel_settings.auto_accept_type == AutoAcceptEnums.delay:
                    await sync_to_async(
                        functools.partial(
                            bulk_request_join_task.schedule,
                            kwargs={
                                'chat_id': _user_state.chat_id,
                                'user_state': asdict(_user_state),
                                'bot_token': bot_token,
                                'bot_id': bot_id,
                                'action': RequestsHandleTypeChoices.APPROVE_ALL.value,
                                'set_auto_action_id': True,
                            },
                            eta=utc_now + timedelta(seconds=channel_settings.delay_approve_request)
                        )
                    )()
                else:
                    action = {
                        AutoAcceptEnums.after_request: RequestsHandleTypeChoices.APPROVE_ALL,
                        AutoAcceptEnums.decline_all: RequestsHandleTypeChoices.DECLINE_ALL,
                        AutoAcceptEnums.after_captcha: RequestsHandleTypeChoices.APPROVE_ALL,
                    }.get(channel_settings.auto_accept_type, RequestsHandleTypeChoices.APPROVE_ALL)
                    await redis_storage.publish(
                        settings.BULK_REQUESTS_CHANNEL,
                        {
                            "function_name": 'async_bulk_request_join_task',
                            "chat_id": _user_state.chat_id,
                            "user_state": asdict(_user_state) if isinstance(_user_state, UsersState) else _user_state,
                            "bot_token": bot_token,
                            "bot_id": bot_id,
                            "action": action,
                            "set_auto_action_id": True
                        }
                    )
    except Exception as e:
        print(f"user_request_state_handler failed with {e}")
