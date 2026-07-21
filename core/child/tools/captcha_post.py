import asyncio
from contextlib import suppress
from dataclasses import asdict

from aiogram import Bot
from aiogram.types import Message

from core.child.tools.base import clear_messages_from_bot, get_redis_connection_storage, build_sql_all_sessions
from core.main.tools import CaptchaPost, GreetingEnums
from core_settings import settings
from domain.settings import SubscriptionType
from domain.users_state.models import UsersState
from infrastructure.services.redis_cache import RedisCacheRepository, RedisCacheKeys


async def get_captcha_post_with_connections(bot_id, is_async: bool = True) -> CaptchaPost | None:
    from application.services.query.captcha_posts.get_captcha_post import GetCaptchaPostByIdQuery

    base_storage, redis_storage = get_redis_connection_storage(is_async=is_async)
    captcha_post = await redis_storage.get(RedisCacheKeys.bot_captcha.format(bot_id=bot_id))
    if captcha_post.get("exists") is False:
        return
    
    if captcha_post:
        return CaptchaPost(**captcha_post)
    else:
        sessionmaker, shared_sessionmaker = build_sql_all_sessions()
        async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
            captcha_post_db = await GetCaptchaPostByIdQuery(redis_storage).handle(
                bot_id=bot_id,
                session=session,
                shared_session=shared_session
            )
            if captcha_post_db:
                return captcha_post_db
            else:
                # Set as never exists
                await redis_storage.set(
                    RedisCacheKeys.bot_captcha.format(
                        bot_id=bot_id
                    ),
                    data={"exists": False},
                    expiration=None
                )
    return None


async def update_captcha_post_in_cache(bot_id: str, captcha_post_data: dict, redis_storage: RedisCacheRepository):
    await redis_storage.set(
        RedisCacheKeys.bot_captcha.format(bot_id=bot_id),
        data=captcha_post_data,
        overwrite=True
    )


async def add_user_captcha_post_msg_id_in_cache(bot_id: str, user_id: str, message_id: str,
                                                   redis_storage: RedisCacheRepository):
    await redis_storage.lpush(
        RedisCacheKeys.user_captcha_msg_id.format(bot_id=bot_id, user_id=user_id),
        message_id,
        expiration=60 * 60 * 48
    )


async def add_user_captcha_post_join_link(bot_id: str, user_id: str, link: str,
                                          redis_storage: RedisCacheRepository):
    await redis_storage.simple_set(
        RedisCacheKeys.user_captcha_chain_links.format(bot_id=bot_id, user_id=user_id),
        link,
        expiration=60 * 60 * 48
    )


async def handle_captcha_buttons_stats(
    user_state: UsersState,
    message: Message,
    bot: Bot,
    captcha_post: CaptchaPost,
    redis_storage: RedisCacheRepository,
    sub_allowance: SubscriptionType
):
    if (captcha_post.is_active_with_sub(sub_allowance) and captcha_post.buttons_stats
            and str(message.text) in captcha_post.buttons_stats):
        await redis_storage.hincrby(
            RedisCacheKeys.bot_captcha_stats.format(bot_id=bot.id),
            nested_key=str(str(message.text))
        )
        msg_ids_to_clear = await redis_storage.get_list(
            RedisCacheKeys.user_captcha_msg_id.format(
                bot_id=bot.id,
                user_id=str(message.from_user.id)
            )
        )
        if msg_ids_to_clear:
            msg_ids_to_clear = msg_ids_to_clear + [message.message_id]
        else:
            msg_ids_to_clear = [message.message_id]
        await clear_messages_from_bot(msg_ids_to_clear, bot=bot, chat_id=str(message.from_user.id))
        await redis_storage.delete(
            RedisCacheKeys.user_captcha_msg_id.format(
                bot_id=bot.id,
                user_id=str(message.from_user.id)
            )
        )

        await redis_storage.publish(
            settings.ACTIONS_CHANNEL,
            {
                "function_name": 'async_handle_captcha_actions_user_request_state_handler',
                "bot_id": bot.id,
                "bot_token": bot.token,
                "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state
            }
        )
        # if captcha is optional we don't continue message chain
        if captcha_post.is_optional and sub_allowance.off_captcha is True:
            return

        chain_link = await redis_storage.simple_get(
            RedisCacheKeys.user_captcha_chain_links.format(
                bot_id=bot.id,
                user_id=str(message.from_user.id)
            )
        )
        chain_link = chain_link or None

        if chain_link:
            await redis_storage.delete(
                RedisCacheKeys.user_captcha_chain_links.format(
                    bot_id=bot.id,
                    user_id=str(message.from_user.id)
                )
            )
        await redis_storage.publish(
            settings.ACTIONS_CHANNEL,
            {
                "function_name": 'async_handle_captcha_actions_base_user_request_send_messages_handler',
                "bot_id": bot.id,
                "bot_token": bot.token,
                "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                "chain_link": chain_link
            }
        )
    else:
        chain_link = await redis_storage.simple_get(
            RedisCacheKeys.user_captcha_chain_links.format(
                bot_id=bot.id,
                user_id=str(message.from_user.id)
            )
        )
        chain_link = chain_link or None

        if chain_link:
            await redis_storage.delete(
                RedisCacheKeys.user_captcha_chain_links.format(
                    bot_id=bot.id,
                    user_id=str(message.from_user.id)
                )
            )
        await redis_storage.publish(
            settings.MESSAGES_CHANNEL,
            {
                "bot_id": bot.id,
                "bot_token": bot.token,
                "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
                "handler": 'send_default_message',
                "current_index": 0,
                "action_type": GreetingEnums.auto_answer,
                "request_time_diff": 0,
                "chain_link": chain_link
            }
        )
