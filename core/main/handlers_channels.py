import datetime
import json
import re
import typing
import uuid
from zoneinfo import ZoneInfo

from aiogram import Router, F, Bot
from aiogram.enums import ChatMemberStatus
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from asgiref.sync import sync_to_async
from babel.core import Locale
from babel.dates import format_datetime
from motor.motor_asyncio import AsyncIOMotorClientSession
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.command.bulk_requests.create_bulk_requests import CreateBulkRequestService
from application.services.command.channels.create_channel import CreateChannelService
from application.services.command.channels.delete_channel import DeleteChannelService
from application.services.command.channels.update_channel_settings import UpdateChannelSettingsService
from application.services.command.tasks.create_task import CreateTaskService
from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.bulk_requests.get_bulk_requests import GetAllBulkRequestsByBotIdQuery
from application.services.query.channels.get_channel_settings import GetSettingByIdQuery
from application.services.query.channels.get_channels import GetAllChannelsByBotIdQuery, GetChannelByIdQuery
from core.child.tasks import process_tasks
from core.child.tools import build_admins_map, ChannelSettings, get_bot_settings_with_connections, get_user_locale, \
    build_bot_settings_represent_date
from core.child.tools.base import DateTimeEncoder, clear_bot_active_global_task_state
from core.main.actions_messages import bulk_request_error_message
from core.main.buttons import ButtonChannelsMainMenu, ButtonChannelManage, ButtonApproveAll, ButtonRegularAccept, \
    ButtonScheduleBulkRequest
from core.main.callback_buttons import back_to_markup, AutoAcceptableCD, BotAction, BotCD, TemporaryDate, CalendarCD, \
    ApprovePostCD, close_button
from core.main.callback_buttons_channels import channels_main_menu_markup, channel_manage_markup, delete_channel_markup, \
    channel_accept_settings_markup, channel_handle_massive_requests_markup, channel_auto_accept_markup, \
    channel_business_hours_auto_accept_markup, channel_set_delay_auto_accept_markup, channel_regular_accept_markup, \
    choice_regular_weekday_markup, offer_accept_new_regular_accept_markup, choice_speed_pending_markup, \
    channel_offer_reset_indicators_markup, channel_schedule_approve_request_markup, \
    channel_bulk_request_scheduled_ready_markup
from core.main.forms import Form
from core.main.media_group import media_group_handler
from core.main.message_bank import BaseMessages
from core.main.services import update_bot_global_actions_settings
from core.main.tools import FormEnums, collect_media_group, get_id_or_channel_name_from_message, get_chat_from_bot, \
    AutoAcceptEnums, IndexAutoAcceptTypeMapper, validate_time, convert_time_human_readable, HumanReadableData, \
    get_count_regular_accept_tasks, set_new_sort_time_schedule, get_validate_schedule, get_regular_accept_task_dates, \
    exist_time_regular_accept_task, BulkRequest, TimeConverterBuilder, get_closest_regular_date_from_dict, \
    get_closest_date, ScheduleTimeEnums, get_dates_posts
from core_settings import settings
from domain.bulk_requests import RequestsHandleTypeChoices
from domain.users_state.enums import UsersStateActions, UsersStateCollection, UserStatsStatusChoices
from domain.users_state.repositories import UsersStateRepository
from huey_app import huey_app
from infrastructure.services.redis_cache import RedisCacheRepository, RedisCacheKeys

router = Router(name="router_channels")


async def _render_main_channels_window(send, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    bot_name = data.get(FormEnums.bot_name)
    bot_uuid = data.get(FormEnums.bot_uuid)
    channels = await GetAllChannelsByBotIdQuery().handle(bot_id=bot_uuid, session=session)
    await send(
        text=ButtonChannelsMainMenu.reply_text.render(bot_name=bot_name),
        reply_markup=channels_main_menu_markup(channels=channels)
    )
    await state.update_data({
        FormEnums.channel_settings_internal_channel_id: None,
        FormEnums.channel_settings_tg_channel_id: None,
        FormEnums.channel_settings_internal_channel_title: None,
        FormEnums.channel_settings_invite_link: None,
        FormEnums.channel_count_subscriptions: None,
        FormEnums.bot_active_in_channel: None,
        FormEnums.channel_settings_id: None,
        FormEnums.channel_settings: None
    })


@router.callback_query(F.data == "main_channels_window")
async def callback_main_channels_window(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    await _render_main_channels_window(call.message.edit_text, state=state, session=session)


async def message_main_channels_window(message: Message, state: FSMContext, session: AsyncSession):
    await _render_main_channels_window(message.answer, state=state, session=session)


@router.callback_query(F.data == "add_new_channel")
async def callback_add_new_channel(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    await state.set_state(Form.add_new_channel)
    await call.message.edit_text(
        text=BaseMessages.send_link_or_forward_message.value,
        reply_markup=back_to_markup("main_channels_window")
    )


@router.message(Form.add_new_channel)
@router.callback_query(F.data == "settings_rerun_add_channel")
@media_group_handler(only_album=False)
async def callback_add_new_channel(
        messages: typing.List[Message],
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession
):
    message = collect_media_group(messages)

    data = await state.get_data()
    bot_name = data.get(FormEnums.bot_name)
    bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_token = data.get(FormEnums.bot_token)

    channel_id, is_channel_id = get_id_or_channel_name_from_message(message)

    new_bot = Bot(bot_token)
    chat = await get_chat_from_bot(new_bot, channel_id)

    # bot permissions checker
    async def on_exc_validation():
        await new_bot.session.close()

        return await message.answer(
            BaseMessages.bot_not_admin_callback.format(
                bot_name=bot_name
            ),
            reply_markup=back_to_markup("main_channels_window")
        )

    try:
        bot_admin = await new_bot.get_chat_member(chat.id, bot_id)
    except Exception as e:
        return await on_exc_validation()
    if not bot_admin.status == ChatMemberStatus.ADMINISTRATOR:
        return await on_exc_validation()

    administrators = await chat.get_administrators()
    administrators = [admin.user for admin in administrators if admin.user.is_bot is False]
    editors = build_admins_map([*administrators])
    count_subscription = await chat.get_member_count()
    channel_settings = ChannelSettings(
        id=str(uuid.uuid4()),
        invite_link=chat.invite_link,
        count_subscription=int(count_subscription),
        editors=editors
    )

    new_channel, already_exists = await CreateChannelService().handle(
        title=chat.title,
        username=chat.username,
        channel_id=str(chat.id),
        user_id=str(message.from_user.id),
        token=new_bot.token,
        base_setting=channel_settings,
        session=session,
        shared_session=shared_session
    )

    await message.answer(text=BaseMessages.success_added_channel.format(channel_name=chat.title))
    await new_bot.session.close()
    await message_main_channels_window(message=message, state=state, session=session)


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHOICE_CHANNEL))
async def callback_choice_channel(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository,
        mongo_session: AsyncIOMotorClientSession
):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    channel = await GetChannelByIdQuery().handle(id_=callback_data.index, session=session)
    channel_settings = await GetSettingByIdQuery(redis_storage).handle(
        id_=channel.id,
        tg_id_=channel.channel_id,
        bot_id=unique_bot_id,
        session=session,
        shared_session=shared_session
    )
    await state.update_data({
        FormEnums.channel_settings_internal_channel_id: str(channel.id),
        FormEnums.channel_settings_tg_channel_id: str(channel.channel_id),
        FormEnums.channel_settings_internal_channel_title: str(channel.title),
        FormEnums.channel_settings_invite_link: str(channel_settings.invite_link),
        FormEnums.channel_count_subscriptions: str(channel_settings.count_subscription),
        FormEnums.bot_active_in_channel: True,
        FormEnums.channel_settings_id: str(channel_settings.id),
        FormEnums.channel_settings: json.dumps(channel_settings.__dict__, cls=DateTimeEncoder)
    })
    await callback_channel_manage(call=call, state=state, session=session, mongo_session=mongo_session)


@router.callback_query(F.data == "channel_manage")
async def callback_channel_manage(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        mongo_session: AsyncIOMotorClientSession,
):
    await state.set_state(None)
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await get_bot_settings_with_connections(bot_unique_bot_id)
    settings_data = data.get(FormEnums.channel_settings)
    settings_dict = json.loads(settings_data)
    channel_settings = ChannelSettings(**settings_dict)

    channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    channel_chat_id = data.get(FormEnums.channel_settings_tg_channel_id)
    channel_settings_internal_channel_title = data.get(FormEnums.channel_settings_internal_channel_title)
    channel_count_subscriptions = data.get(FormEnums.channel_count_subscriptions)
    channel_settings_invite_link = data.get(FormEnums.channel_settings_invite_link)
    bot_active_in_channel = data.get(FormEnums.bot_active_in_channel)

    intervals_text = BaseMessages.all_intervals.lower()
    delay_text = ''
    limit_subscription_approve_text = str(channel_settings.limit_subscription_approve)

    if channel_settings.limit_subscription_approve is None or channel_settings.limit_subscription_approve <= 0:
        limit_subscription_approve_text = ButtonApproveAll.text.lower()
    if channel_settings.approve_business_hours is not None and len(channel_settings.approve_business_hours) > 0:
        intervals_text = ', '.join(channel_settings.approve_business_hours)
    if channel_settings.auto_accept_type == AutoAcceptEnums.delay.value:
        delay_text = ' ' + convert_time_human_readable(channel_settings.delay_approve_request)

    builder = TimeConverterBuilder(
        channel_settings.regular_accept_task_times,
        default_timezone=ZoneInfo('UTC'),
        target_timezone=ZoneInfo(bot_settings.timezone)
    )
    converted_times = builder.build()

    dates = get_regular_accept_task_dates(
        regular_accept_task_times=converted_times
    )
    user_locale = await get_user_locale(call.from_user.id)
    bulk_request_selector = GetAllBulkRequestsByBotIdQuery()
    latest_bulk_request = await bulk_request_selector.get_latest_success_bulk_request(
        channel_ids=[channel_id],
        session=session
    )
    next_bulk_request = await bulk_request_selector.get_latest_next_bulk_request(
        channel_ids=[channel_id],
        session=session
    )
    latest_bulk_request_date = '➖'
    if latest_bulk_request:
        latest_bulk_request_date, _ = await build_bot_settings_represent_date(
            latest_bulk_request.finished_at,
            bot_settings.timezone,
            user_locale,
            format='EEEE, d MMMM Y, HH:mm'
        )

    next_bulk_request_date = '➖'
    if next_bulk_request:
        next_bulk_request_date, _ = await build_bot_settings_represent_date(
            next_bulk_request.scheduled_at,
            bot_settings.timezone,
            user_locale,
            format='EEEE, d MMMM Y, HH:mm'
        )
    else:
        if channel_settings.regular_accept_task_times:
            closest_regular_date = get_closest_regular_date_from_dict(channel_settings.regular_accept_task_times)
            if closest_regular_date:
                next_bulk_request_date, _ = await build_bot_settings_represent_date(
                    closest_regular_date,
                    bot_settings.timezone,
                    user_locale,
                    format='EEEE, d MMMM Y, HH:mm'
                )

    user_stats_repo = UsersStateRepository(client=mongo_session.client, session=mongo_session)
    db = user_stats_repo.get_db()
    collection = await user_stats_repo.get_collection(
        db=db,
        collection_name=str(UsersStateCollection.BOT_REQUESTS.value)
    )
    pending_number = await collection.count_documents(
        {
            "bot_id": str(bot_unique_bot_id),
            "chat_id": str(channel_chat_id),
            "status": UserStatsStatusChoices.REQUESTED,
            "auto_action_id": None
        },
        session=mongo_session
    )

    await call.message.edit_text(
        text=ButtonChannelManage.reply_text.render(
            channel_link=channel_settings_invite_link,
            channel_name=channel_settings_internal_channel_title,
            active=bot_active_in_channel,
            count_subscriptions=channel_count_subscriptions,
            last_approve_request=latest_bulk_request_date,
            next_approve_request=next_bulk_request_date,
            pending_number=pending_number,
            approve_number=limit_subscription_approve_text,
            auto_accept=IndexAutoAcceptTypeMapper.index_from_db_names.get(
                channel_settings.auto_accept_type,
                IndexAutoAcceptTypeMapper.index_from_db_names[AutoAcceptEnums.off].value
            ).lower() + delay_text,
            opening_hours=intervals_text,
            regular_appointment=dates
        ),
        reply_markup=channel_manage_markup(),
        disable_web_page_preview=True
    )

    await state.update_data({FormEnums.regular_weekday: 0})


@router.callback_query(F.data == "channel_refresh")
async def callback_channel_refresh(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                   mongo_session: AsyncIOMotorClientSession, redis_storage: RedisCacheRepository):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_token = data.get(FormEnums.bot_token)
    new_bot = Bot(bot_token)
    channel_settings_tg_channel_id = data.get(FormEnums.channel_settings_tg_channel_id)
    channel_settings_internal_channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    channel_settings_data = data.get(FormEnums.channel_settings)

    chat = await get_chat_from_bot(new_bot, channel_settings_tg_channel_id)
    try:
        bot_admin = await new_bot.get_chat_member(chat.id, bot_id)
        administrators = await chat.get_administrators()
        administrators = [admin.user for admin in administrators if admin.user.is_bot is False]
        editors = build_admins_map([*administrators])
        count_subscription = await chat.get_member_count()
        channel_settings = ChannelSettings.from_json_dump(channel_settings_data)
        channel_settings.id = channel_settings_internal_channel_id
        channel_settings.invite_link = chat.invite_link
        channel_settings.count_subscription = int(count_subscription)
        channel_settings.editors = editors
        await state.update_data({
            FormEnums.channel_settings_internal_channel_title: str(chat.title),
            FormEnums.channel_settings_invite_link: str(channel_settings.invite_link),
            FormEnums.channel_count_subscriptions: str(channel_settings.count_subscription),
            FormEnums.bot_active_in_channel: True,
            FormEnums.channel_settings_id: str(channel_settings.id),
            FormEnums.channel_settings: json.dumps(channel_settings.__dict__, cls=DateTimeEncoder)
        })
        await UpdateChannelSettingsService().update_specific_fields(
            id_=channel_settings_internal_channel_id,
            session=session,
            data={
                "invite_link": str(channel_settings.invite_link),
                "count_subscription": int(channel_settings.count_subscription),
                "editors": str(channel_settings.editors),
            }
        )
        await redis_storage.set(
            RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=str(channel_settings_internal_channel_id)),
            data=channel_settings.__dict__
        )
        await redis_storage.set(
            RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=channel_settings_tg_channel_id),
            data=channel_settings.__dict__
        )
    except:
        await state.update_data({
            FormEnums.bot_active_in_channel: False
        })
        # UPDATE DATABASE

    await new_bot.session.close()
    await callback_channel_manage(call=call, state=state, session=session, mongo_session=mongo_session)


@router.callback_query(F.data == "channel_offer_to_delete")
async def callback_channel_offer_to_delete(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    channel_settings_internal_channel_title = data.get(FormEnums.channel_settings_internal_channel_title)

    await call.message.edit_text(
        text=BaseMessages.sure_about_delete_channel.format(channel_name=channel_settings_internal_channel_title),
        reply_markup=delete_channel_markup()
    )


@router.callback_query(F.data == "channel_accept_delete")
async def callback_channel_accept_delete(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    channel_settings_internal_channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    channel_settings_tg_channel_id = data.get(FormEnums.channel_settings_tg_channel_id)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)

    await DeleteChannelService().mark_soft_deleted(id_=channel_settings_internal_channel_id, session=session)
    await redis_storage.delete(
        RedisCacheKeys.settings.format(bot_id=bot_unique_bot_id, channel_id=str(channel_settings_internal_channel_id)),
    )
    await redis_storage.delete(
        RedisCacheKeys.settings.format(bot_id=bot_unique_bot_id, channel_id=str(channel_settings_tg_channel_id)),
    )
    await callback_main_channels_window(call=call, state=state, session=session)


@router.callback_query(F.data == "channel_accept_settings")
async def callback_channel_accept_settings(
        call: CallbackQuery,
        state: FSMContext
):
    await state.set_state(Form.add_new_limit_approve_subscriptions)
    data = await state.get_data()
    settings_data = data.get(FormEnums.channel_settings)
    settings_dict = json.loads(settings_data)
    channel_settings = ChannelSettings(**settings_dict)

    await call.message.edit_text(
        text=BaseMessages.choice_count_subscriptions.value,
        reply_markup=channel_accept_settings_markup(current_value=channel_settings.limit_subscription_approve)
    )
    await state.update_data(limit_subscriptions=channel_settings.limit_subscription_approve)


@router.callback_query(BotCD.filter(F.action == BotAction.SET_LIMIT_APPROVE_SUBSCRIPTIONS))
async def message_set_limit_approve_subscriptions(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: BotCD
):
    data = await state.get_data()
    limit_subscriptions = data.get("limit_subscriptions")

    if limit_subscriptions != callback_data.index:
        limit_subscriptions = callback_data.index

        await state.update_data(limit_subscriptions=limit_subscriptions)

        await call.message.edit_text(
            text=BaseMessages.choice_count_subscriptions.value,
            reply_markup=channel_accept_settings_markup(current_value=limit_subscriptions)
        )
    else:
        await call.answer(cache_time=0)


@router.callback_query(F.data == "channel_save_limit_approve_subscriptions")
async def callback_channel_save_limit_approve_subscriptions(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        mongo_session: AsyncIOMotorClientSession
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_unique_bot_id)
    channel_settings_internal_channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    channel_settings_tg_channel_id = data.get(FormEnums.channel_settings_tg_channel_id)
    settings_data = data.get(FormEnums.channel_settings)
    settings_dict = json.loads(settings_data)
    settings = ChannelSettings(**settings_dict)
    limit_subscriptions = data.get("limit_subscriptions")
    if settings.limit_subscription_approve != limit_subscriptions:
        settings.limit_subscription_approve = limit_subscriptions
        await UpdateChannelSettingsService().update_specific_fields(
            id_=channel_settings_internal_channel_id,
            session=session,
            data={"limit_subscription_approve": settings.limit_subscription_approve}
        )
        await state.update_data({FormEnums.channel_settings: json.dumps(settings.__dict__, cls=DateTimeEncoder)})
        await redis_storage.set(
            RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=str(channel_settings_internal_channel_id)),
            data=settings.__dict__
        )
        await redis_storage.set(
            RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=channel_settings_tg_channel_id),
            data=settings.__dict__
        )
    await state.set_state(None)
    await callback_channel_manage(call=call, state=state, session=session, mongo_session=mongo_session)


@router.message(Form.add_new_limit_approve_subscriptions, F.text)
async def message_add_new_limit_approve_subscriptions(message: Message, state: FSMContext):
    try:
        value = int(message.text)
        data = await state.get_data()
        limit_subscriptions = data.get("limit_subscriptions")

        if limit_subscriptions != value:
            limit_subscriptions = value

            await state.update_data(limit_subscriptions=limit_subscriptions)

            await message.answer(
                text=BaseMessages.choice_count_subscriptions.value,
                reply_markup=channel_accept_settings_markup(current_value=limit_subscriptions)
            )
    except:
        return await message.answer(
            text=BaseMessages.invalid_input_integer.value,
            reply_markup=back_to_markup("channel_manage")
        )


@router.callback_query(F.data == "channel_handle_massive_requests")
async def callback_channel_handle_massive_requests(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository,
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    user_locale = await get_user_locale(call.from_user.id)
    datenow = datetime.datetime.now(ZoneInfo(bot_settings.timezone))
    schedule_date = await get_closest_date(
        schedule_dict=bot_settings.schedule_data,
        schedule_time_type=ScheduleTimeEnums.pending_requests,
        bot_id=str(bot_id),
        session=session,
        fields=["id", "scheduled_at"],
        datenow=datenow,
        timezone=bot_settings.timezone
    )
    if schedule_date:
        schedule_pic = format_datetime(schedule_date, format='HH:mm, d MMMM (EE)', locale=Locale(user_locale))

        def datetime_serializer(dt):
            if isinstance(dt, datetime.datetime):
                return dt.strftime('%Y-%m-%d %H:%M')

        await state.update_data({FormEnums.schedule_date: json.dumps(schedule_date, default=datetime_serializer)})
    else:
        schedule_pic = ''
        await state.update_data({FormEnums.schedule_date: None})

    await state.set_state(None)
    edit_text = call.message.edit_text if isinstance(call, CallbackQuery) else call.answer
    await edit_text(
        text=BaseMessages.handle_massive_requests.value,
        reply_markup=channel_handle_massive_requests_markup(
            bool(
                bot_settings.global_bot_task_action_id
                and bot_settings.bot_task_action_type in [
                    UsersStateActions.BULK_ACCEPT,
                    UsersStateActions.BULK_DECLINE,
                    UsersStateActions.BULK_COLLECT_STATS,
                    UsersStateActions.BULK_EXPIRE,
                ]
            ),
            bot_settings.schedule,
            schedule_pic
        ))


@router.callback_query(F.data == "channel_auto_accept")
async def callback_channel_auto_accept(
        call: CallbackQuery,
        state: FSMContext
):
    data = await state.get_data()
    settings_data = data.get(FormEnums.channel_settings)
    settings_dict = json.loads(settings_data)
    channel_settings = ChannelSettings(**settings_dict)

    intervals_text = BaseMessages.all_intervals.lower()
    delay_text = ''

    if channel_settings.approve_business_hours is not None and len(channel_settings.approve_business_hours) > 0:
        intervals_text = ', '.join(channel_settings.approve_business_hours)
    if channel_settings.auto_accept_type == AutoAcceptEnums.delay.value:
        delay_text = ' ' + convert_time_human_readable(channel_settings.delay_approve_request)

    await call.message.edit_text(
        text=BaseMessages.auto_accept_menu.format(
            current_auto_accept=IndexAutoAcceptTypeMapper.index_from_db_names.get(
                channel_settings.auto_accept_type,
                IndexAutoAcceptTypeMapper.index_from_db_names[AutoAcceptEnums.off].value
            ).lower() + delay_text,
            business_hours=intervals_text),
        reply_markup=channel_auto_accept_markup(
            auto_accept_type=channel_settings.auto_accept_type
        )
    )
    await state.update_data({
        FormEnums.approve_business_hours: channel_settings.approve_business_hours,
        FormEnums.delay_approve_request: channel_settings.delay_approve_request
    })


@router.callback_query(F.data == "channel_business_hours_auto_accept")
async def callback_channel_business_hours_auto_accept(
        call: CallbackQuery,
        state: FSMContext
):
    data = await state.get_data()
    approve_business_hours = data.get(FormEnums.approve_business_hours)

    await call.message.edit_text(
        text=BaseMessages.business_hours_menu.value,
        reply_markup=channel_business_hours_auto_accept_markup(
            approve_business_hours=approve_business_hours
        )
    )


@router.callback_query(F.data == "channel_business_hours_apply")
async def callback_channel_business_hours_apply(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession
):
    data = await state.get_data()
    settings_data = data.get(FormEnums.channel_settings)
    settings_dict = json.loads(settings_data)
    channel_settings = ChannelSettings(**settings_dict)

    bot_id = data.get(FormEnums.bot_unique_bot_id)
    channel_settings_internal_channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    channel_settings_tg_channel_id = data.get(FormEnums.channel_settings_tg_channel_id)

    approve_business_hours = data.get(FormEnums.approve_business_hours)
    if channel_settings.approve_business_hours != approve_business_hours:
        sorted_time_list = sorted(approve_business_hours, key=lambda x: int(x.split('-')[0]))
        if len(sorted_time_list) >= 24:
            sorted_time_list = []
        channel_settings.approve_business_hours = sorted_time_list
        await UpdateChannelSettingsService().update_specific_fields(
            id_=channel_settings_internal_channel_id,
            session=session,
            data={"approve_business_hours": channel_settings.approve_business_hours}
        )
        await state.update_data(
            {FormEnums.channel_settings: json.dumps(channel_settings.__dict__, cls=DateTimeEncoder)})
        await redis_storage.set(
            RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=str(channel_settings_internal_channel_id)),
            data=channel_settings.__dict__
        )
        await redis_storage.set(
            RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=channel_settings_tg_channel_id),
            data=channel_settings.__dict__
        )
        await call.answer(text=BaseMessages.approve_new_business_hours.value)

    await callback_channel_auto_accept(call=call, state=state)


@router.callback_query(F.data == "channel_set_delay_auto_accept")
async def callback_channel_set_delay_auto_accept(
        call: CallbackQuery,
        state: FSMContext
):
    data = await state.get_data()
    delay_approve_request = data.get(FormEnums.delay_approve_request)

    await call.message.edit_text(
        text=BaseMessages.choice_time_when_accept_request.value,
        reply_markup=channel_set_delay_auto_accept_markup(current_value=delay_approve_request)
    )
    await state.set_state(Form.set_delay_auto_accept)


@router.message(Form.set_delay_auto_accept, F.text)
async def message_set_delay_auto_accept(
        message: Message,
        state: FSMContext
):
    try:
        new_delay = validate_time(message.text)

        hours = new_delay / 3600
        if hours > 1:
            return await message.answer(
                text=BaseMessages.limit_hours_for_auto_accept_action.value,
                reply_markup=back_to_markup('channel_auto_accept')
            )
    except:
        return await message.answer(
            text=BaseMessages.invalid_input_time.value,
            reply_markup=back_to_markup('channel_auto_accept')
        )

    await message.answer(
        text=BaseMessages.choice_time_when_accept_request.value,
        reply_markup=channel_set_delay_auto_accept_markup(current_value=new_delay)
    )
    await state.update_data({FormEnums.delay_approve_request: new_delay})


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SET_AUTO_ACCEPT_BUSINESS_HOURS))
async def callback_set_auto_accept_business_hours(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    approve_business_hours = data.get(FormEnums.approve_business_hours)

    if len(callback_data.index) > 1:
        if callback_data.index not in approve_business_hours:
            approve_business_hours.append(callback_data.index)
        else:
            approve_business_hours.remove(callback_data.index)
    else:
        approve_business_hours = []

    await state.update_data({FormEnums.approve_business_hours: approve_business_hours})
    await callback_channel_business_hours_auto_accept(call=call, state=state)


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SET_AUTO_ACCEPT_TYPE))
async def callback_set_auto_accept_type(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    settings_data = data.get(FormEnums.channel_settings)
    settings_dict = json.loads(settings_data)
    channel_settings = ChannelSettings(**settings_dict)

    bot_id = data.get(FormEnums.bot_unique_bot_id)
    channel_settings_internal_channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    channel_settings_tg_channel_id = data.get(FormEnums.channel_settings_tg_channel_id)

    if channel_settings.auto_accept_type != AutoAcceptEnums(callback_data.index):
        channel_settings.auto_accept_type = AutoAcceptEnums(callback_data.index)
        await UpdateChannelSettingsService().update_specific_fields(
            id_=channel_settings_internal_channel_id,
            session=session,
            data={"auto_accept_type": channel_settings.auto_accept_type}
        )
        await state.update_data(
            {FormEnums.channel_settings: json.dumps(channel_settings.__dict__, cls=DateTimeEncoder)})
        await redis_storage.set(
            RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=str(channel_settings_internal_channel_id)),
            data=channel_settings.__dict__
        )
        await redis_storage.set(
            RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=channel_settings_tg_channel_id),
            data=channel_settings.__dict__
        )
        await callback_channel_auto_accept(call=call, state=state)
    else:
        await call.answer(cache_time=0)


@router.callback_query(BotCD.filter(F.action == BotAction.SET_AUTO_ACCEPT_DELAY))
async def callback_set_auto_accept_delay(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: BotCD
):
    data = await state.get_data()

    delay_approve_request = data.get(FormEnums.delay_approve_request)

    if delay_approve_request != callback_data.index:
        delay_approve_request = callback_data.index
        await call.message.edit_text(
            text=BaseMessages.choice_time_when_accept_request.value,
            reply_markup=channel_set_delay_auto_accept_markup(current_value=delay_approve_request)
        )
        await state.update_data({FormEnums.delay_approve_request: delay_approve_request})
    else:
        await call.answer(cache_time=0)


@router.callback_query(F.data == "channel_auto_accept_delay_apply")
async def callback_channel_auto_accept_delay_apply(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession
):
    data = await state.get_data()
    settings_data = data.get(FormEnums.channel_settings)
    settings_dict = json.loads(settings_data)
    channel_settings = ChannelSettings(**settings_dict)

    bot_id = data.get(FormEnums.bot_unique_bot_id)
    channel_settings_internal_channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    channel_settings_tg_channel_id = data.get(FormEnums.channel_settings_tg_channel_id)

    delay_approve_request = data.get(FormEnums.delay_approve_request)
    channel_settings.delay_approve_request = delay_approve_request
    channel_settings.auto_accept_type = AutoAcceptEnums.delay if delay_approve_request > 0 else \
        AutoAcceptEnums.after_request
    await UpdateChannelSettingsService().update_specific_fields(
        id_=channel_settings_internal_channel_id,
        session=session,
        data={"delay_approve_request": channel_settings.delay_approve_request,
              "auto_accept_type": channel_settings.auto_accept_type}
    )
    await state.update_data({FormEnums.channel_settings: json.dumps(channel_settings.__dict__, cls=DateTimeEncoder)})
    await redis_storage.set(
        RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=str(channel_settings_internal_channel_id)),
        data=channel_settings.__dict__
    )
    await redis_storage.set(
        RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=channel_settings_tg_channel_id),
        data=channel_settings.__dict__
    )
    await state.set_state(None)
    await call.answer(text=BaseMessages.approve_new_auto_accept_delay.value)

    await callback_channel_auto_accept(call=call, state=state)


@router.callback_query(F.data == "channel_regular_accept")
async def callback_channel_regular_accept(
        call: CallbackQuery,
        state: FSMContext
):
    await state.set_state(None)
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await get_bot_settings_with_connections(bot_unique_bot_id)
    regular_weekday = data.get(FormEnums.regular_weekday)
    settings_data = data.get(FormEnums.channel_settings)
    settings_dict = json.loads(settings_data)
    channel_settings = ChannelSettings(**settings_dict)

    builder = TimeConverterBuilder(
        channel_settings.regular_accept_task_times,
        default_timezone=ZoneInfo('UTC'),
        target_timezone=ZoneInfo(bot_settings.timezone)
    )
    converted_times = builder.build()

    task_times_text = '' if converted_times is None else \
        converted_times.get(str(regular_weekday), '')

    dates = get_regular_accept_task_dates(
        regular_accept_task_times=converted_times
    )
    await call.message.edit_text(
        text=ButtonRegularAccept.reply_text.render(
            dates=dates,
            current_day_name=HumanReadableData().days[regular_weekday].lower()
        ),
        reply_markup=channel_regular_accept_markup(
            regular_weekday=regular_weekday,
            regular_times=task_times_text
        )
    )

    await state.update_data({FormEnums.regular_dict: converted_times})


@router.callback_query(BotCD.filter(F.action == BotAction.CHOICE_REGULAR_WEEKDAY))
async def callback_choice_regular_weekday(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: BotCD
):
    data = await state.get_data()
    regular_weekday = data.get(FormEnums.regular_weekday)

    if callback_data.index != regular_weekday:
        await state.update_data({FormEnums.regular_weekday: callback_data.index})
        await callback_channel_regular_accept(call=call, state=state)
    else:
        await call.answer(cache_time=0)


@router.callback_query(F.data == "channel_add_new_time_regular_accept")
async def callback_channel_add_new_time_regular_accept(
        call: CallbackQuery,
        state: FSMContext
):
    data = await state.get_data()
    settings_data = data.get(FormEnums.channel_settings)
    settings_dict = json.loads(settings_data)
    channel_settings = ChannelSettings(**settings_dict)

    count_regular_accept_tasks = get_count_regular_accept_tasks(
        regular_accept_task_times=channel_settings.regular_accept_task_times
    )
    if count_regular_accept_tasks >= 2:
        return await call.answer(text=BaseMessages.limit_count_regular_accept.format(
            max_count_regular_accept=settings.MAX_REGULAR_ACCEPT,
        ), show_alert=True)

    await state.set_state(Form.add_new_time_regular_accept)

    await call.message.edit_text(
        text=BaseMessages.send_format_time_regular_accept.value,
        reply_markup=back_to_markup("channel_regular_accept")
    )


async def set_regular_task(regular_weekday: int, parsed_time: datetime.datetime):
    print('SET REGULAR TASK')


@router.message(Form.add_new_time_regular_accept)
async def message_wait_interval_regular_cleaning(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await get_bot_settings_with_connections(bot_unique_bot_id)

    def parse_date(input_str):
        pattern = re.compile(r'(\d{1,2})(?:[:. ]?(\d{1,2}))?(?:[:. ]?(\d{1,2}))?(?:[ .] ?(\d{1,2}))?(?:[ .] ?(\d{4}))?')

        match = pattern.match(input_str)

        if match:
            groups = match.groups()
            time_str = f"{groups[0]}:{groups[1]}" if groups[1] else f"{groups[0]}:00"

            datetime_str = f"{time_str}"
            return datetime.datetime.strptime(datetime_str, '%H:%M')
        raise ValueError('unparsed')

    try:
        regular_weekday = data.get(FormEnums.regular_weekday)

        parsed_datetime = parse_date(str(message.text))
        current_datetime = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone)).replace(
            hour=parsed_datetime.hour,
            minute=parsed_datetime.minute,
            second=0,
            microsecond=0
        )

        represent_date = current_datetime.strftime('%H:%M')
        if parsed_datetime:
            settings_data = data.get(FormEnums.channel_settings)
            settings_dict = json.loads(settings_data)
            channel_settings = ChannelSettings(**settings_dict)

            regular_dict = data.get(FormEnums.regular_dict)

            if exist_time_regular_accept_task(
                regular_accept_task_times=regular_dict,
                new_time=parsed_datetime,
                regular_weekday=regular_weekday
            ):
                return await message.answer(
                    text=BaseMessages.already_exist_regular_accept_on_this_time.value,
                    reply_markup=back_to_markup("channel_regular_accept")
                )
            if bot_settings.safe_mode:
                channel_settings_internal_channel_title = data.get(FormEnums.channel_settings_internal_channel_title)
                channel_settings_invite_link = data.get(FormEnums.channel_settings_invite_link)
                await state.update_data({FormEnums.represent_date: represent_date})
                return await message.answer(
                    text=BaseMessages.offer_accept_new_regular_accept.format(
                        link=channel_settings_invite_link,
                        channel_name=channel_settings_internal_channel_title,
                        date_accept=HumanReadableData().days[regular_weekday].lower() + ', ' + represent_date
                    ),
                    reply_markup=offer_accept_new_regular_accept_markup(),
                    disable_web_page_preview=True
                )
            else:
                bot_id = data.get(FormEnums.bot_unique_bot_id)
                channel_settings_internal_channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
                channel_settings_tg_channel_id = data.get(FormEnums.channel_settings_tg_channel_id)

                regular_dict = set_new_sort_time_schedule(
                    schedule_text=regular_dict,
                    weekday=regular_weekday,
                    new_time=[represent_date]
                )
                builder = TimeConverterBuilder(
                    regular_dict,
                    default_timezone=ZoneInfo(bot_settings.timezone),
                    target_timezone=ZoneInfo('UTC')
                )
                converted_times = builder.build()

                channel_settings.regular_accept_task_times = converted_times
                await UpdateChannelSettingsService().update_specific_fields(
                    id_=channel_settings_internal_channel_id,
                    session=session,
                    data={"regular_accept_task_times": channel_settings.regular_accept_task_times}
                )
                await state.update_data(
                    {FormEnums.channel_settings: json.dumps(channel_settings.__dict__, cls=DateTimeEncoder),
                     FormEnums.regular_dict: regular_dict
                     })
                await redis_storage.set(
                    RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=str(channel_settings_internal_channel_id)),
                    data=channel_settings.__dict__
                )
                await redis_storage.set(
                    RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=channel_settings_tg_channel_id),
                    data=channel_settings.__dict__
                )
                await state.set_state(None)
                task_times_text = '' if regular_dict is None else \
                    regular_dict.get(str(regular_weekday), '')
                dates = get_regular_accept_task_dates(
                    regular_accept_task_times=regular_dict
                )
                await message.answer(
                    text=ButtonRegularAccept.reply_text.render(
                        dates=dates,
                        current_day_name=HumanReadableData().days[regular_weekday].lower()
                    ),
                    reply_markup=channel_regular_accept_markup(
                        regular_weekday=regular_weekday,
                        regular_times=task_times_text
                    )
                )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_min_time.value,
                reply_markup=back_to_markup("channel_regular_accept")
            )
    except ValueError as e:
        await message.answer(
            text=BaseMessages.error_offer_handle_min_time.value,
            reply_markup=back_to_markup("channel_regular_accept")
        )


@router.callback_query(BotCD.filter(F.action == BotAction.REMOVE_TIME_REGULAR_WEEKDAY))
async def callback_remove_regular_weekday(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository,
        callback_data: BotCD
):
    data = await state.get_data()

    regular_weekday = data.get(FormEnums.regular_weekday)
    regular_dict = data.get(FormEnums.regular_dict)

    bot_id = data.get(FormEnums.bot_unique_bot_id)
    channel_settings_internal_channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    channel_settings_tg_channel_id = data.get(FormEnums.channel_settings_tg_channel_id)

    settings_data = data.get(FormEnums.channel_settings)
    settings_dict = json.loads(settings_data)
    channel_settings = ChannelSettings(**settings_dict)

    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    schedule: str = get_validate_schedule(data=regular_dict, value=str(regular_weekday))
    schedule_split = schedule.split(', ')

    if len(schedule_split) > 1:
        schedule_split.pop(callback_data.index)
        regular_dict[str(regular_weekday)] = ', '.join(schedule_split)
    else:
        regular_dict.pop(str(regular_weekday))

    builder = TimeConverterBuilder(
        regular_dict,
        default_timezone=ZoneInfo(bot_settings.timezone),
        target_timezone=ZoneInfo('UTC')
    )
    converted_times = builder.build()

    channel_settings.regular_accept_task_times = converted_times
    await UpdateChannelSettingsService().update_specific_fields(
        id_=channel_settings_internal_channel_id,
        session=session,
        data={"regular_accept_task_times": channel_settings.regular_accept_task_times}
    )
    await state.update_data(
        {FormEnums.channel_settings: json.dumps(channel_settings.__dict__, cls=DateTimeEncoder)})
    await redis_storage.set(
        RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=str(channel_settings_internal_channel_id)),
        data=channel_settings.__dict__
    )
    await redis_storage.set(
        RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=channel_settings_tg_channel_id),
        data=channel_settings.__dict__
    )

    await callback_channel_regular_accept(call=call, state=state)


@router.callback_query(BotCD.filter(F.action == BotAction.CHOICE_TIME_REGULAR_WEEKDAY))
async def callback_choice_regular_weekday(call: CallbackQuery, state: FSMContext, callback_data: BotCD):
    data = await state.get_data()

    regular_weekday = data.get(FormEnums.regular_weekday)

    channel_settings_internal_channel_title = data.get(FormEnums.channel_settings_internal_channel_title)
    channel_settings_invite_link = data.get(FormEnums.channel_settings_invite_link)

    regular_dict = data.get(FormEnums.regular_dict)

    schedule: str = get_validate_schedule(data=regular_dict, value=str(regular_weekday))
    schedule_split = schedule.split(', ')

    await call.message.edit_text(
        text=BaseMessages.choice_time_info.format(
            channel_name=channel_settings_internal_channel_title,
            link=channel_settings_invite_link,
            date_accept=HumanReadableData().days[regular_weekday].lower() + ', ' + schedule_split[callback_data.index]
        ),
        reply_markup=choice_regular_weekday_markup(current_regular_time_index=callback_data.index)
    )


@router.callback_query(F.data == "channel_add_new_time_after_approve")
async def callback_channel_add_new_time_after_approve(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    represent_date = data.get(FormEnums.represent_date)
    regular_weekday = data.get(FormEnums.regular_weekday)
    regular_dict = data.get(FormEnums.regular_dict)

    settings_data = data.get(FormEnums.channel_settings)
    settings_dict = json.loads(settings_data)
    channel_settings = ChannelSettings(**settings_dict)

    bot_id = data.get(FormEnums.bot_unique_bot_id)
    channel_settings_internal_channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    channel_settings_tg_channel_id = data.get(FormEnums.channel_settings_tg_channel_id)

    regular_dict = set_new_sort_time_schedule(
        schedule_text=regular_dict,
        weekday=regular_weekday,
        new_time=[represent_date]
    )
    builder = TimeConverterBuilder(
        regular_dict,
        default_timezone=ZoneInfo(bot_settings.timezone),
        target_timezone=ZoneInfo('UTC')
    )
    converted_times = builder.build()

    channel_settings.regular_accept_task_times = converted_times
    await UpdateChannelSettingsService().update_specific_fields(
        id_=channel_settings_internal_channel_id,
        session=session,
        data={"regular_accept_task_times": channel_settings.regular_accept_task_times}
    )
    await state.update_data(
        {FormEnums.channel_settings: json.dumps(channel_settings.__dict__, cls=DateTimeEncoder)})
    await redis_storage.set(
        RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=str(channel_settings_internal_channel_id)),
        data=channel_settings.__dict__
    )
    await redis_storage.set(
        RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=channel_settings_tg_channel_id),
        data=channel_settings.__dict__
    )
    await callback_channel_regular_accept(call=call, state=state)


async def callback_edit_offer_action_pending(call: CallbackQuery, action: BotAction):
    await call.message.edit_text(
        text=BaseMessages.choice_speed_for_task.value,
        reply_markup=choice_speed_pending_markup(action=action)
    )


@router.callback_query(F.data == "channel_offer_approve_pending")
async def callback_channel_offer_approve_pending(call: CallbackQuery):
    await callback_edit_offer_action_pending(call=call, action=BotAction.APPROVE_PENDING)


@router.callback_query(F.data == "channel_offer_decline_pending")
async def callback_channel_offer_decline_pending(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    owner_id = data.get(FormEnums.owner_id)

    if str(call.from_user.id) != owner_id:
        return await call.answer(
            text=BaseMessages.only_owner_funcs.value,
            show_alert=True
        )
    await callback_edit_offer_action_pending(call=call, action=BotAction.DECLINE_PENDING)


async def start_bulk_request(
    bulk_request_type,
    bot_task_action_type,
    call: CallbackQuery,
    bot: Bot,
    state: FSMContext,
    session: AsyncSession,
    shared_session: AsyncSession,
    redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    tg_channel_id = data.get(FormEnums.channel_settings_tg_channel_id)
    channel_name = data.get(FormEnums.channel_settings_internal_channel_title, "")
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_token = data.get(FormEnums.bot_token)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    user_locale = await get_user_locale(call.from_user.id)
    utc_now = datetime.datetime.now(ZoneInfo('UTC'))
    represent_date = format_datetime(
        datetime.datetime.now(ZoneInfo(bot_settings.timezone)),
        format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale)
    )
    bot_name = data.get(FormEnums.bot_name)
    task_uuid = str(uuid.uuid4())

    if bot_settings.global_bot_task_action_id:
        return await call.message.answer(
            text=bulk_request_error_message(
                id_=task_uuid,
                bot_name=bot_name,
                bot_task_action_type=bot_settings.bot_task_action_type,
                bulk_request_type=bulk_request_type,
                channel_name=channel_name,
                represent_date=represent_date,
                is_regular=False,
            ),
            reply_markup=close_button()
        )
    await update_bot_global_actions_settings(
        task_uuid,
        bot_task_action_type,
        bot_unique_bot_id,
        session,
        shared_session,
        redis_storage
    )
    task = await CreateTaskService().handle(
        id_=str(task_uuid),
        task_type='global_bot_task_action',
        eta=utc_now,
        expire=utc_now + datetime.timedelta(days=5),
        submitted_kwargs={
            "bulk_request_id": str(task_uuid),
            "task_id": str(task_uuid),
            "chat_id": tg_channel_id,
            "bot_token": bot_token,
            "bot_id": str(bot_unique_bot_id),
            "user_id": call.from_user.id,
            "bulk_request_type": bulk_request_type,
            "action": bot_task_action_type,
            "bot_name": bot_name,
            "channel_name": channel_name
        },
        session=session
    )
    if task:
        await process_tasks(
            str(task_uuid),
            str(task_uuid),
            session
        )

    await task_handle_pending_approved(call=call)
    await callback_channel_handle_massive_requests(
        call=call,
        state=state,
        session=session,
        shared_session=shared_session,
        redis_storage=redis_storage,
    )


@router.callback_query(BotCD.filter(F.action == BotAction.APPROVE_PENDING))
async def callback_approve_pending(
        call: CallbackQuery,
        bot: Bot,
        state: FSMContext,
        callback_data: BotCD,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    tg_channel_id = data.get(FormEnums.channel_settings_tg_channel_id)
    channel_name = data.get(FormEnums.channel_settings_internal_channel_title, "")
    settings_data = data.get(FormEnums.channel_settings)
    channel_settings = ChannelSettings.from_json_dump(settings_data)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_token = data.get(FormEnums.bot_token)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    user_locale = await get_user_locale(call.from_user.id)
    utc_now = datetime.datetime.now(ZoneInfo('UTC'))
    represent_date = format_datetime(
        datetime.datetime.now(ZoneInfo(bot_settings.timezone)),
        format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale)
    )
    bot_name = data.get(FormEnums.bot_name)
    task_uuid = str(uuid.uuid4())

    if bot_settings.global_bot_task_action_id:
        return await call.message.answer(
            text=bulk_request_error_message(
                id_=task_uuid,
                bot_name=bot_name,
                bot_task_action_type=bot_settings.bot_task_action_type,
                bulk_request_type=RequestsHandleTypeChoices.APPROVE_ALL.value,
                channel_name=channel_name,
                represent_date=represent_date,
                is_regular=False,
            ),
            reply_markup=close_button()
        )

    bulk_request = BulkRequest(
        id=task_uuid,
        channel_id=channel_id,
        tg_channel_id=tg_channel_id,
        limit_subscription_approve=channel_settings.limit_subscription_approve
    )

    bulk_request.set_scheduled(utc_now + datetime.timedelta(seconds=1))
    bulk_request.generate_schedule_task_id()
    bulk_request_service = CreateBulkRequestService()
    is_created = await bulk_request_service.handle(
        **bulk_request.to_dict(),
        session=session
    )
    if is_created:
        await update_bot_global_actions_settings(
            str(bulk_request.schedule_task_id),
            UsersStateActions.BULK_ACCEPT,
            bot_unique_bot_id,
            session,
            shared_session,
            redis_storage
        )
        task = await CreateTaskService().handle(
            id_=str(bulk_request.schedule_task_id),
            task_type='global_bot_task_action',
            eta=bulk_request.scheduled_at,
            expire=bulk_request.scheduled_at + datetime.timedelta(days=5),
            submitted_kwargs={
                "bulk_request_id": str(bulk_request.id),
                "task_id": str(bulk_request.schedule_task_id),
                "chat_id": tg_channel_id,
                "bot_token": bot_token,
                "bot_id": str(bot_unique_bot_id),
                "user_id": call.from_user.id,
                "bulk_request_type": RequestsHandleTypeChoices.APPROVE_ALL.value,
                "action": UsersStateActions.BULK_ACCEPT.value,
                "bot_name": bot_name,
                "channel_name": channel_name
            },
            session=session
        )
        if task:
            await process_tasks(
                str(bulk_request.schedule_task_id),
                str(bulk_request.schedule_task_id),
                session
            )

    await task_handle_pending_approved(call=call)
    await callback_channel_handle_massive_requests(
        call=call,
        state=state,
        session=session,
        shared_session=shared_session,
        redis_storage=redis_storage,
    )


@router.callback_query(BotCD.filter(F.action == BotAction.DECLINE_PENDING))
async def callback_decline_pending(
        call: CallbackQuery,
        bot: Bot,
        state: FSMContext,
        callback_data: BotCD,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    await start_bulk_request(
        bulk_request_type=RequestsHandleTypeChoices.DECLINE_ALL.value,
        bot_task_action_type=UsersStateActions.BULK_DECLINE,
        call=call,
        bot=bot,
        state=state,
        session=session,
        shared_session=shared_session,
        redis_storage=redis_storage
    )


@router.callback_query(F.data == "channel_check_joined")
async def callback_check_joined(call: CallbackQuery, bot: Bot, state: FSMContext, session: AsyncSession,
                                shared_session: AsyncSession, redis_storage: RedisCacheRepository):
    await start_bulk_request(
        bulk_request_type=RequestsHandleTypeChoices.COLLECT_STATS.value,
        bot_task_action_type=UsersStateActions.BULK_COLLECT_STATS,
        call=call,
        bot=bot,
        state=state,
        session=session,
        shared_session=shared_session,
        redis_storage=redis_storage
    )


@router.callback_query(F.data == "channel_approved_reset_indicators")
async def callback_approved_reset_indicators(call: CallbackQuery, bot: Bot, state: FSMContext, session: AsyncSession,
                                             shared_session: AsyncSession,
                                             redis_storage: RedisCacheRepository):
    await start_bulk_request(
        bulk_request_type=RequestsHandleTypeChoices.EXPIRE.value,
        bot_task_action_type=UsersStateActions.BULK_EXPIRE,
        call=call,
        bot=bot,
        state=state,
        session=session,
        shared_session=shared_session,
        redis_storage=redis_storage
    )


@router.callback_query(F.data == "channel_offer_reset_indicators")
async def callback_channel_offer_reset_indicators(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    owner_id = data.get(FormEnums.owner_id)

    if str(call.from_user.id) != owner_id:
        return await call.answer(
            text=BaseMessages.only_owner_funcs.value,
            show_alert=True
        )
    await call.message.edit_text(
        text=BaseMessages.offer_reset_indicators.value,
        reply_markup=channel_offer_reset_indicators_markup()
    )


async def task_handle_pending_approved(call: CallbackQuery):
    await call.answer(
        text=BaseMessages.task_add_to_queue.value,
        show_alert=True
    )


@router.callback_query(F.data == "channel_handle_massive_requests_schedule")
async def callback_channel_handle_massive_requests_schedule(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession
):
    await state.set_state(Form.wait_schedule_approve_request_time)
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    channel_title = data.get(FormEnums.channel_settings_internal_channel_title)
    bot_settings = await get_bot_settings_with_connections(bot_unique_bot_id)
    now = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))
    user_locale = await get_user_locale(call.from_user.id)

    start_date, end_date = get_dates_posts(date=now, timezone=str(bot_settings.timezone))
    bulk_requests = await GetAllBulkRequestsByBotIdQuery().get_scheduled_bulk_requests_by_date_and_ids(
        channel_ids=[channel_id],
        start_date=start_date,
        end_date=end_date,
        session=session,
        limit=40
    )
    represent_date = format_datetime(now, format='d MMMM Y', locale=Locale(user_locale))
    times = [bulk_request.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).strftime("%H:%M")
             for bulk_request in bulk_requests]
    await call.message.edit_text(
        text=ButtonScheduleBulkRequest.reply_text.render(
            date=represent_date,
            channel_name=channel_title,
            has_scheduled_bulk_request=len(bulk_requests) > 0,
            count_scheduled_bulk_request=len(bulk_requests),
            times='\n'.join(times)
        ),
        reply_markup=channel_schedule_approve_request_markup(
            year=now.year,
            month=now.month,
            day=now.day,
            action=BotAction.MASSIVE_APPROVE_REQUESTS_CALENDAR,
            user_locale=user_locale
        )
    )

    temporary_date = TemporaryDate(year=now.year, month=now.month, day=now.day)
    await state.update_data(temporary_post_date=json.dumps(temporary_date.__dict__))


@router.callback_query(CalendarCD.filter(F.action == BotAction.MASSIVE_APPROVE_REQUESTS_CALENDAR))
async def callback_massive_approve_requests_calendar(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: CalendarCD,
        session: AsyncSession
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    channel_title = data.get(FormEnums.channel_settings_internal_channel_title)
    bot_settings = await get_bot_settings_with_connections(bot_unique_bot_id)
    now = datetime.datetime.now(ZoneInfo(bot_settings.timezone))
    now = now.replace(hour=0, minute=0, second=0, microsecond=0)
    current_date = datetime.datetime(
        year=callback_data.year,
        month=callback_data.month,
        day=callback_data.day,
        tzinfo=ZoneInfo(bot_settings.timezone)
    )
    if now > current_date:
        return await call.answer(
            text=BaseMessages.approve_requests_cant_be_planned_on_past.value,
            show_alert=True
        )
    user_locale = await get_user_locale(call.from_user.id)

    if callback_data.act == "IGNORE":
        await call.answer(cache_time=0)

    if callback_data.act == "DAY":
        try:
            start_date, end_date = get_dates_posts(date=current_date, timezone=str(bot_settings.timezone))
            bulk_requests = await GetAllBulkRequestsByBotIdQuery().get_scheduled_bulk_requests_by_date_and_ids(
                channel_ids=[channel_id],
                start_date=start_date,
                end_date=end_date,
                session=session,
                limit=40
            )
            represent_date = format_datetime(current_date, format='d MMMM Y', locale=Locale(user_locale))
            times = [bulk_request.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).strftime("%H:%M")
                     for bulk_request in bulk_requests]
            await call.message.edit_text(
                text=ButtonScheduleBulkRequest.reply_text.render(
                    date=represent_date,
                    channel_name=channel_title,
                    has_scheduled_bulk_request=len(bulk_requests) > 0,
                    count_scheduled_bulk_request=len(bulk_requests),
                    times='\n'.join(times)
                ),
                reply_markup=channel_schedule_approve_request_markup(
                    year=callback_data.year,
                    month=callback_data.month,
                    day=callback_data.day,
                    action=BotAction.MASSIVE_APPROVE_REQUESTS_CALENDAR,
                    expand=callback_data.expand,
                    user_locale=user_locale
                )
            )
        except:  # noqa
            await call.answer(cache_time=0)

    await state.update_data(temporary_post_date=json.dumps(
        TemporaryDate(year=callback_data.year, month=callback_data.month, day=callback_data.day).__dict__)
    )


@router.message(Form.wait_schedule_approve_request_time)
async def message_post_wait_schedule_time(
        message: Message,
        state: FSMContext,
        bot: Bot,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    temporary_post_date = data.get("temporary_post_date")
    post_date_dict = json.loads(temporary_post_date)
    date = TemporaryDate(**post_date_dict)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await get_bot_settings_with_connections(bot_unique_bot_id)
    user_locale = await get_user_locale(message.chat.id)

    def parse_date(input_str):
        pattern = re.compile(r'(\d{1,2})(?:[:. ]?(\d{1,2}))?(?:[:. ]?(\d{1,2}))?(?:[ .] ?(\d{1,2}))?(?:[ .] ?(\d{4}))?')

        match = pattern.match(input_str)

        if match:
            groups = match.groups()
            time_str = f"{groups[0]}:{groups[1]}" if groups[1] else f"{groups[0]}:00"
            day = int(groups[2]) if groups[2] else date.day
            month = int(groups[3]) if groups[3] else date.month
            year = int(groups[4]) if groups[4] else date.year

            datetime_str = f"{day}.{month}.{year} {time_str}"
            now = datetime.datetime.now(ZoneInfo(bot_settings.timezone)).replace(tzinfo=None)
            current = datetime.datetime.strptime(datetime_str, '%d.%m.%Y %H:%M')
            if now >= current:
                error_message = "passed"
                error_code = format_datetime(current, format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale))
                raise ValueError(error_message, error_code)
            return datetime.datetime.strptime(datetime_str, '%d.%m.%Y %H:%M')
        raise ValueError('unparsed')

    try:
        parsed_datetime = parse_date(str(message.text))
        if parsed_datetime:
            represent_date = format_datetime(parsed_datetime, format='EEEE, d MMMM Y, HH:mm',
                                             locale=Locale(user_locale))

            if bot_settings.safe_mode:
                return await message.answer(
                    text=BaseMessages.bulk_request_offer_schedule.format(represent_date=represent_date),
                    reply_markup=channel_bulk_request_scheduled_ready_markup(
                        hour=parsed_datetime.hour,
                        minute=parsed_datetime.minute,
                        second=parsed_datetime.second,
                        year=parsed_datetime.year,
                        month=parsed_datetime.month,
                        day=parsed_datetime.day
                    )
                )
            else:
                await approve_bulk_requests_schedule(
                    call=message,
                    callback_data=ApprovePostCD(
                        action=BotAction.APPROVE_SCHEDULED_BULK_REQUESTS,
                        hour=parsed_datetime.hour,
                        minute=parsed_datetime.minute,
                        second=parsed_datetime.second,
                        year=parsed_datetime.year,
                        month=parsed_datetime.month,
                        day=parsed_datetime.day
                    ),
                    bot=bot,
                    state=state,
                    session=session,
                    shared_session=shared_session,
                    redis_storage=redis_storage
                )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_time.value,
                reply_markup=back_to_markup("channel_handle_massive_requests")
            )
    except ValueError as e:
        if len(e.args) > 1:
            error_message, error_code = e.args

            if error_message == 'passed':
                now = datetime.datetime.now(ZoneInfo(bot_settings.timezone)).replace(tzinfo=None)
                represent_now = format_datetime(now, format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale))
                return message.answer(
                    text=BaseMessages.error_time_has_left.format(
                        error_code=error_code,
                        represent_now=represent_now
                    ),
                    reply_markup=back_to_markup("channel_handle_massive_requests")
                )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_time.value,
                reply_markup=back_to_markup("channel_handle_massive_requests")
            )


@router.callback_query(ApprovePostCD.filter(F.action == BotAction.APPROVE_SCHEDULED_BULK_REQUESTS))
async def approve_bulk_requests_schedule(
        call: CallbackQuery,
        callback_data: ApprovePostCD,
        bot: Bot,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    channel_id = data.get(FormEnums.channel_settings_internal_channel_id)
    tg_channel_id = data.get(FormEnums.channel_settings_tg_channel_id)
    channel_name = data.get(FormEnums.channel_settings_internal_channel_title, "")
    settings_data = data.get(FormEnums.channel_settings)
    channel_settings = ChannelSettings.from_json_dump(settings_data)

    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_token = data.get(FormEnums.bot_token)
    bot_uuid = data.get(FormEnums.bot_uuid)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    bot_name = data.get(FormEnums.bot_name)

    bulk_request = BulkRequest(
        channel_id=channel_id,
        tg_channel_id=tg_channel_id,
        limit_subscription_approve=channel_settings.limit_subscription_approve
    )
    user_locale = await get_user_locale(str(call.from_user.id))
    target_time = datetime.datetime(
        hour=callback_data.hour,
        minute=callback_data.minute,
        second=callback_data.second,
        year=callback_data.year,
        month=callback_data.month,
        day=callback_data.day
    )

    target_time = target_time.replace(tzinfo=ZoneInfo(bot_settings.timezone))
    represent_date = format_datetime(target_time, format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale))

    bulk_request.set_scheduled(target_time.astimezone(ZoneInfo('UTC')) + datetime.timedelta(seconds=1))
    bulk_request.generate_schedule_task_id()
    bulk_request_service = CreateBulkRequestService()
    is_created = await bulk_request_service.handle(
        **bulk_request.to_dict(),
        session=session
    )

    if is_created:
        task = await CreateTaskService().handle(
            id_=str(bulk_request.schedule_task_id),
            task_type='global_bot_task_action',
            eta=bulk_request.scheduled_at,
            expire=bulk_request.scheduled_at + datetime.timedelta(days=5),
            submitted_kwargs={
                "bulk_request_id": str(bulk_request.id),
                "task_id": str(bulk_request.schedule_task_id),
                "chat_id": tg_channel_id,
                "bot_token": bot_token,
                "bot_id": str(bot_unique_bot_id),
                "user_id": call.from_user.id,
                "bulk_request_type": RequestsHandleTypeChoices.APPROVE_ALL.value,
                "action": UsersStateActions.BULK_ACCEPT.value,
                "bot_name": bot_name,
                "channel_name": channel_name
            },
            session=session
        )
        if task:
            if isinstance(call, CallbackQuery):
                await call.answer(
                    text=BaseMessages.bulk_request_scheduled_answer.format(
                        date=represent_date,
                        channel_name=channel_name
                    ),
                    show_alert=True
                )
            else:
                await call.answer(
                    text=BaseMessages.bulk_request_scheduled_answer.format(
                        date=represent_date,
                        channel_name=channel_name
                    ),
                    reply_markup=close_button()
                )
                await call.delete()

            await callback_channel_handle_massive_requests(
                call=call,
                state=state,
                session=session,
                shared_session=shared_session,
                redis_storage=redis_storage
            )

            await state.set_state(None)


@router.callback_query(F.data == "channel_cancel_running_job")
async def callback_channel_cancel_running_job(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                              shared_session: AsyncSession,
                                              redis_storage: RedisCacheRepository):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    if await sync_to_async(huey_app.is_locked)(f'btsk:admin:{bot_unique_bot_id}'):
        return await call.answer(cache_time=0)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    await clear_bot_active_global_task_state(
        bot_id=bot_unique_bot_id,
        task_id=bot_settings.global_bot_task_action_id
    )
    await update_bot_global_actions_settings(
        None,
        None,
        bot_unique_bot_id,
        session,
        shared_session,
        redis_storage
    )
    await redis_storage.hdel(
        huey_app.storage.result_key,
        f'{huey_app.name}.lock.btsk:{bot_unique_bot_id}'
    )
    try:
        await callback_channel_handle_massive_requests(
            call=call,
            state=state,
            session=session,
            shared_session=shared_session,
            redis_storage=redis_storage,
        )
    except:  # noqa
        await call.answer(cache_time=0)


@router.callback_query(F.data == "channel_bulk_request_schedule_calendar")
async def callback_channel_bulk_request_schedule_calendar(
        call: CallbackQuery,
        state: FSMContext,
        bot: Bot,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    schedule_date = data.get(FormEnums.schedule_date)

    if schedule_date is None:
        return await call.answer(
            text=BaseMessages.begin_schedule.value,
            show_alert=True
        )
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    parsed_datetime = datetime.datetime.strptime(json.loads(schedule_date), "%Y-%m-%d %H:%M")

    if bot_settings.safe_mode:
        user_locale = await get_user_locale(call.from_user.id)
        represent_date = format_datetime(parsed_datetime, format='EEEE, d MMMM Y, HH:mm',
                                         locale=Locale(user_locale))
        return await call.message.edit_text(
            text=BaseMessages.bulk_request_offer_schedule.format(represent_date=represent_date),
            reply_markup=channel_bulk_request_scheduled_ready_markup(
                hour=parsed_datetime.hour,
                minute=parsed_datetime.minute,
                second=parsed_datetime.second,
                year=parsed_datetime.year,
                month=parsed_datetime.month,
                day=parsed_datetime.day
            )
        )
    else:
        await approve_bulk_requests_schedule(
            call=call,
            callback_data=ApprovePostCD(
                action=BotAction.APPROVE_SCHEDULED_BULK_REQUESTS,
                hour=parsed_datetime.hour,
                minute=parsed_datetime.minute,
                second=parsed_datetime.second,
                year=parsed_datetime.year,
                month=parsed_datetime.month,
                day=parsed_datetime.day
            ),
            bot=bot,
            state=state,
            session=session,
            shared_session=shared_session,
            redis_storage=redis_storage
        )
