import copy
import json
from contextlib import suppress
from dataclasses import asdict
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import Router, Bot, F
from aiogram.enums import ChatMemberStatus
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.types import (
    ChatJoinRequest, Message
)
from aiogram.types import ChatMemberUpdated
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.command.channels.create_channel import CreateChannelService
from application.services.command.users.create_user import CreateUserService
from application.services.query.captcha_posts.get_captcha_post import GetCaptchaPostByIdQuery
from core.child.notifications import notify_on_action
from core.child.tools import build_admins_map, ChannelSettings, get_user_locale, handle_captcha_buttons_stats, \
    get_bot_settings_with_connections, get_bot_subscription_status
from core.main.callback_buttons import close_button
from core.main.forms import Form
from core.main.message_bank import BaseMessages
from core.main.tools import GreetingEnums, _GREETING_DEFAULT_OBJ
from core_settings import settings
from domain.users_state.enums import UserStatsStatusChoices
from domain.users_state.models import UsersState, UserStatsData
from infrastructure.services.redis_cache import (
    RedisCacheRepository
)

router = Router(name="child_handlers_router")


@router.chat_join_request()
async def callback_chat_join_request(chat: ChatJoinRequest, bot: Bot, redis_storage: RedisCacheRepository):
    chat_id = str(chat.chat.id)
    user_state = UsersState(
        auto_action_id=None,
        chat_id=chat_id,
        channel_title=chat.chat.title,
        user_id=str(chat.from_user.id),
        bot_id=str(bot.id),
        channel_username=chat.chat.username,
        processed_at=datetime.now(ZoneInfo('UTC')),
        status=UserStatsStatusChoices.REQUESTED,
        user_data=UserStatsData.generate_dto(json.loads(chat.from_user.model_dump_json())),
        created_at=datetime.now(ZoneInfo('UTC'))
    )
    user_state.build_internal_id()
    await redis_storage.publish(
        settings.ACTIONS_CHANNEL,
        {
            "function_name": 'async_request_update_in_data_store_task',
            "chat_id": chat_id,
            "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
            "bot_id": bot.id,
            "bot_token": bot.token,
            "chain_link": chat.invite_link.invite_link.replace('...', '') if chat.invite_link else _GREETING_DEFAULT_OBJ
        }
    )


@router.chat_member(
    (F.new_chat_member.status == ChatMemberStatus.LEFT)
    & (F.old_chat_member.status == ChatMemberStatus.MEMBER)
    & (F.new_chat_member.user.id == F.from_user.id)
)
async def user_leave_channel_handler(update: ChatMemberUpdated, bot: Bot, state: FSMContext,
                                     session: AsyncSession, redis_storage: RedisCacheRepository):
    chat_id = str(update.chat.id)
    user_state = UsersState(
        auto_action_id=None,
        chat_id=chat_id,
        channel_title=update.chat.title,
        user_id=str(update.from_user.id),
        bot_id=str(bot.id),
        channel_username=update.chat.username,
        processed_at=datetime.now(ZoneInfo('UTC')),
        status=UserStatsStatusChoices.LEFT,
        user_data=UserStatsData.generate_dto(json.loads(update.from_user.model_dump_json())),
        created_at=datetime.now(ZoneInfo('UTC'))
    )
    user_state.build_internal_id()
    await redis_storage.publish(
        settings.MESSAGES_CHANNEL,
        {
            "bot_id": bot.id,
            "bot_token": bot.token,
            "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
            "handler": 'send_default_message',
            "current_index": 0,
            "action_type": GreetingEnums.goodbye,
            "request_time_diff": 0,
            "chain_link": _GREETING_DEFAULT_OBJ
            # "chain_link": update.invite_link.invite_link.replace('...', '') if update.invite_link else _GREETING_DEFAULT_OBJ
        }
    )
    await redis_storage.publish(
        settings.ACTIONS_CHANNEL,
        {
            "function_name": 'async_left_or_joined_update_in_data_store_task',
            "chat_id": chat_id,
            "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
            "bot_id": bot.id,
            "bot_token": bot.token
        }
    )


@router.chat_member(
    (F.new_chat_member.status == ChatMemberStatus.MEMBER)
)
async def user_join_channel_handler(update: ChatMemberUpdated, bot: Bot, state: FSMContext,
                                    session: AsyncSession, redis_storage: RedisCacheRepository):
    chat_id = str(update.chat.id)
    user_state = UsersState(
        auto_action_id=None,
        chat_id=chat_id,
        channel_title=update.chat.title,
        user_id=str(update.new_chat_member.user.id),
        bot_id=str(bot.id),
        channel_username=update.chat.username,
        processed_at=datetime.now(ZoneInfo('UTC')),
        status=UserStatsStatusChoices.JOINED,
        user_data=UserStatsData.generate_dto(json.loads(update.new_chat_member.user.model_dump_json())),
        created_at=datetime.now(ZoneInfo('UTC'))
    )
    user_state.build_internal_id()
    await redis_storage.publish(
        settings.MESSAGES_CHANNEL,
        {
            "bot_id": bot.id,
            "bot_token": bot.token,
            "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
            "handler": 'send_default_message',
            "current_index": 0,
            "action_type": GreetingEnums.after_joined,
            "request_time_diff": 0,
            "chain_link": update.invite_link.invite_link.replace('...', '') if update.invite_link else _GREETING_DEFAULT_OBJ
        }
    )
    await redis_storage.publish(
        settings.ACTIONS_CHANNEL,
        {
            "function_name": 'async_left_or_joined_update_in_data_store_task',
            "chat_id": chat_id,
            "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
            "bot_id": bot.id,
            "bot_token": bot.token
        }
    )


@router.my_chat_member()
async def auto_channel_add_handler(chat_member_update: ChatMemberUpdated, bot: Bot, state: FSMContext,
                                   session: AsyncSession, shared_session: AsyncSession):
    from shared_globals import i18n

    chat_id = str(chat_member_update.chat.id)
    chat_title = chat_member_update.chat.title
    type = chat_member_update.chat.type
    bot_action_dto = chat_member_update.new_chat_member
    bot_id = bot_action_dto.user.id
    user_id = chat_member_update.from_user.id
    state.key = StorageKey(
        bot_id=bot.id,
        user_id=user_id,
        chat_id=user_id
    )
    if (
        bot_action_dto.user.is_bot
        and bot_id == bot.id
        and bot_action_dto.status == ChatMemberStatus.ADMINISTRATOR
        and type == "channel"
    ):
        user_created = await CreateUserService().handle(
            user_data=chat_member_update.from_user,
            session=shared_session
        )
        channel_link = f"https://t.me/c/{chat_id.replace('-100', '')}/999999999"
        try:
            chat = await bot.get_chat(chat_id)
            administrators = await chat.get_administrators()
            administrators = [admin.user for admin in administrators if admin.user.is_bot is False]
            editors = build_admins_map([*administrators])
            count_subscription = await chat.get_member_count()
        except Exception as e:
            print(e)
            return
        base_settings = ChannelSettings(
            invite_link=chat.invite_link,
            count_subscription=int(count_subscription),
            editors=editors
        )
        if user_created:
            channel, already_exists = await CreateChannelService().handle(
                title=chat.title,
                username=chat.username,
                channel_id=str(chat.id),
                user_id=str(user_id),
                token=bot.token,
                base_setting=base_settings,
                session=session,
                shared_session=shared_session
            )
            if not already_exists:
                user_locale = await get_user_locale(str(user_id))
                with i18n.context(), i18n.use_locale(user_locale):
                    await notify_on_action(
                        bot=bot,
                        chat_id=user_id,
                        message=BaseMessages.auto_add_bot_message.value.format(
                            bot_username=bot_action_dto.user.username,
                            channel_link=channel_link,
                            channel_title=chat_title
                        ),
                        reply_markup=close_button()
                    )
                await state.clear()
                await state.set_state(Form.add_new_bot)


@router.message()
async def callback_message(
    message: Message,
    bot: Bot,
    redis_storage: RedisCacheRepository,
    session: AsyncSession,
    shared_session: AsyncSession
):
    bot_settings = await get_bot_settings_with_connections(bot.id)
    sub_allowance = get_bot_subscription_status(bot_settings)
    user_state = UsersState(
        auto_action_id=None,
        chat_id="",
        channel_title="",
        user_id=str(message.from_user.id),
        bot_id=str(bot.id),
        channel_username="",
        processed_at=datetime.now(ZoneInfo('UTC')),
        status=UserStatsStatusChoices.NO_STATUS,
        user_data=UserStatsData.generate_dto(json.loads(message.from_user.model_dump_json())),
        created_at=datetime.now(ZoneInfo('UTC'))
    )
    user_state.build_internal_id()

    exists_captcha_post = None
    try:
        exists_captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle(
            bot_id=str(bot.id),
            session=session,
            shared_session=shared_session
        )
    except Exception as e:
        print(f"Failed to get captcha for {bot.id}")

    if exists_captcha_post:
        await handle_captcha_buttons_stats(
            user_state=user_state,
            message=message,
            bot=bot,
            captcha_post=exists_captcha_post,
            redis_storage=redis_storage,
            sub_allowance=sub_allowance
        )

    await redis_storage.publish(
        settings.ACTIONS_CHANNEL,
        {
            "function_name": 'async_captcha_update_user_state_task',
            "user_state": asdict(user_state) if isinstance(user_state, UsersState) else user_state,
            "bot_id": str(bot.id)
        }
    )


