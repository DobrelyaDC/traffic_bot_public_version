import datetime
import json
import re
from zoneinfo import ZoneInfo

from aiogram import Router, F, Bot
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from babel.core import Locale
from babel.dates import format_datetime
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.command.bulk_requests.delete_bulk_requests import DeleteBulkRequestService
from application.services.command.bulk_requests.update_bulk_requests import UpdateBulkRequestService
from application.services.command.cleaning.delete_cleaning import DeleteCleaningService
from application.services.command.cleaning.update_cleaning import UpdateCleaningService
from application.services.command.mailing.delete_mailing import DeleteMailingService
from application.services.command.mailing.update_mailing import UpdateMailingPostService
from application.services.command.tasks.delete_task import DeleteTaskService
from application.services.command.tasks.update_task import UpdateTaskService
from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.bots.get_bots_by_id import GetAllBotsByUserIdQuery, GetBotByIdAndUserIdQuery
from application.services.query.bulk_requests.get_bulk_requests import GetAllBulkRequestsByBotIdQuery, \
    GetBulkRequestByIdQuery
from application.services.query.channels.get_channels import GetAllChannelsByBotIdQuery, GetChannelByIdQuery
from application.services.query.cleaning.get_cleaning import GetAllCleaningByBotIdQuery, GetCleaningByIdQuery
from application.services.query.mailings.get_mailings import GetAllMailingByBotIdQuery, GetMailingByIdQuery
from application.services.query.users.get_user import GetUserByUserIdQuery
from core.child.tasks import process_tasks
from core.child.tools import get_user_locale, DateTimeEncoder, get_bot_subscription_status
from core.main.actions_messages import cleaning_error_message, bulk_request_error_message, mailing_error_message
from core.main.buttons import ButtonContentPlanMailing, ButtonAllScheduledMailings, ButtonContentPlanCleaning, \
    ButtonAllScheduledCleanings, ButtonContentPlanBulkRequest, ButtonAllScheduledBulkRequests, \
    ButtonContentPlanBulkRequestInfo, ButtonApproveAll, ButtonScheduleBulkRequest, ButtonCleaningSchedule, \
    ButtonMessageSchedule
from core.main.callback_buttons import TemporaryDate, CalendarCD, BotAction, AutoAcceptableCD, BotCD, back_to_markup, \
    ApprovePostCD, close_button
from core_settings import settings
from core.main.callback_buttons_content_plan import content_plan_main_menu_markup, content_plan_mailing_menu_markup, \
    content_plan_show_all_scheduled_mailings, content_plan_cleaning_menu_markup, \
    content_plan_show_all_scheduled_cleanings, content_plan_bulk_request_menu_markup, \
    content_plan_show_all_scheduled_bulk_requests, content_plan_choice_channel, content_plan_cleaning_view_menu_markup, \
    content_plan_mailing_view_menu_markup, content_plan_bulk_request_view_menu_markup, \
    content_plan_offer_delete_bulk_request_markup, content_plan_offer_start_bulk_request_markup, \
    content_plan_bulk_request_edit_markup, content_plan_bulk_request_schedule_markup, \
    content_plan_bulk_request_scheduled_ready_markup, content_plan_offer_delete_cleaning_markup, \
    content_plan_offer_start_cleaning_markup, content_plan_cleaning_edit_markup, content_plan_cleaning_schedule_markup, \
    content_plan_cleaning_scheduled_ready_markup, cleaning_copy_to_bots_markup, content_plan_mailing_schedule_markup, \
    content_plan_offer_delete_mailing_markup, content_plan_offer_start_mailing_markup, choice_bot_for_event_markup, \
    content_plan_mailing_scheduled_ready_markup
from core.main.callback_buttons_creative import buttons_url_markup
from core.main.forms import Form
from core.main.message_bank import BaseMessages
from core.main.services import update_bot_global_actions_settings
from core.main.tools import FormEnums, get_dates_posts, ScheduleTimeEnums, get_mailing_scheduled_buttons, \
    get_cleaning_scheduled_buttons, get_bulk_request_scheduled_buttons, Cleaning, IndexCleaningTypeMapper, MailingPost, \
    clear_media_group_or_default_message, BulkRequest, custom_answer_message, handle_file_id_proxy
from domain.bulk_requests import BulkRequestStatusChoices
from domain.cleaning import CleaningEnums, CleaningStatusChoices
from domain.mailings import MailingStatusChoices
from domain.tasks import UpdateTaskBase
from domain.users_state.enums import UsersStateActions
from infrastructure.services.redis_cache import RedisCacheRepository

router = Router(name="router_content_plan")


async def _render_main_content_plan_window(send):
    await send(
        text=BaseMessages.content_plan_menu.value,
        reply_markup=content_plan_main_menu_markup()
    )


@router.callback_query(F.data == "main_content_plan_window")
async def callback_main_content_plan_window(call: CallbackQuery):
    await _render_main_content_plan_window(call.message.edit_text)


async def message_main_content_plan_window(message: Message):
    await _render_main_content_plan_window(message.answer)


@router.callback_query(F.data == "start_content_plan_mailing")
async def callback_start_content_plan_mailing(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    datenow = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))
    temporary_date = TemporaryDate(year=datenow.year, month=datenow.month, day=datenow.day)
    await state.update_data({
        FormEnums.temporary_date: json.dumps(temporary_date.__dict__),
        FormEnums.expand_calendar: False,
        FormEnums.content_plan_type: ScheduleTimeEnums.mailing
    })

    await callback_content_plan_mailing(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "start_content_plan_cleaning")
async def callback_start_content_plan_cleaning(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    datenow = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))
    temporary_date = TemporaryDate(year=datenow.year, month=datenow.month, day=datenow.day)
    await state.update_data({
        FormEnums.temporary_date: json.dumps(temporary_date.__dict__),
        FormEnums.expand_calendar: False,
        FormEnums.content_plan_type: ScheduleTimeEnums.cleaning
    })

    await callback_content_plan_cleaning(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "back_to_content_plan_bulk_request")
async def callback_start_content_plan_bulk_request(
        call: CallbackQuery,
        state: FSMContext,
):
    data = await state.get_data()
    channel_names = data.get(FormEnums.content_plan_channel_names)
    if len(channel_names) > 1:
        await call.message.edit_text(
            text=BaseMessages.choice_channel_or_all.value,
            reply_markup=content_plan_choice_channel(channel_names=channel_names)
        )
    else:
        await callback_main_content_plan_window(call=call)


@router.callback_query(F.data == "start_content_plan_bulk_request")
async def callback_start_content_plan_bulk_request(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    channels = await GetAllChannelsByBotIdQuery().handle(
        bot_id=bot_id,
        session=session
    )
    if len(channels) <= 0:
        return await call.answer(text=BaseMessages.missed_any_connected_channels.value)

    channel_ids = [str(channel.id) for channel in channels]
    channel_names = {str(channel.id): channel.title for channel in channels}
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    datenow = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))
    temporary_date = TemporaryDate(year=datenow.year, month=datenow.month, day=datenow.day)
    await state.update_data({
        FormEnums.temporary_date: json.dumps(temporary_date.__dict__),
        FormEnums.expand_calendar: False,
        FormEnums.content_plan_type: ScheduleTimeEnums.pending_requests,
        FormEnums.channel_ids: channel_ids,
        FormEnums.content_plan_channel_names: channel_names,
        FormEnums.content_plan_channel_name: channels[0].title if len(channels) == 1 else None
    })

    if len(channels) > 1:
        await call.message.edit_text(
            text=BaseMessages.choice_channel_or_all.value,
            reply_markup=content_plan_choice_channel(channel_names=channel_names)
        )
    else:
        await callback_content_plan_bulk_request(
            call=call,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )


@router.callback_query(F.data == "content_plan_mailing")
async def callback_content_plan_mailing(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    temporary_date_json = data.get(FormEnums.temporary_date)
    post_date_dict = json.loads(temporary_date_json)
    temporary_date = TemporaryDate(**post_date_dict)
    expand_calendar = data.get(FormEnums.expand_calendar)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_name = data.get(FormEnums.bot_name)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    datenow = datetime.datetime(year=temporary_date.year, month=temporary_date.month, day=temporary_date.day)

    user_locale = await get_user_locale(call.from_user.id)
    represent_date = format_datetime(datenow, format='d MMMM Y', locale=Locale(user_locale))
    start_date, end_date = get_dates_posts(date=datenow, timezone=str(bot_settings.timezone))
    mailings = await GetAllMailingByBotIdQuery().get_all_mailings_by_date_and_ids(
        bot_ids=[bot_id],
        start_date=start_date,
        end_date=end_date,
        session=session,
        limit=40
    )
    mailings_dict = get_mailing_scheduled_buttons(
        mailings=mailings,
        user_locale=user_locale,
        tz_info=bot_settings.timezone
    )

    await call.message.edit_text(
        text=ButtonContentPlanMailing.reply_text.render(
            bot_name=bot_name,
            date=represent_date,
            has_scheduled_mailing=len(mailings) > 0,
            count_mailings=len(mailings)
        ),
        reply_markup=content_plan_mailing_menu_markup(
            mailings_dict=mailings_dict,
            temporary_date=temporary_date,
            user_locale=user_locale,
            expand=expand_calendar
        )
    )


@router.callback_query(F.data == "content_plan_cleaning")
async def callback_content_plan_cleaning(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    temporary_date_json = data.get(FormEnums.temporary_date)
    post_date_dict = json.loads(temporary_date_json)
    temporary_date = TemporaryDate(**post_date_dict)
    expand_calendar = data.get(FormEnums.expand_calendar)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_name = data.get(FormEnums.bot_name)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    datenow = datetime.datetime(year=temporary_date.year, month=temporary_date.month, day=temporary_date.day)

    user_locale = await get_user_locale(call.from_user.id)
    represent_date = format_datetime(datenow, format='d MMMM Y', locale=Locale(user_locale))
    start_date, end_date = get_dates_posts(date=datenow, timezone=str(bot_settings.timezone))
    cleanings = await GetAllCleaningByBotIdQuery().get_all_cleanings_by_date_and_ids(
        bot_ids=[bot_id],
        start_date=start_date,
        end_date=end_date,
        session=session,
        limit=40
    )
    cleanings_dict = get_cleaning_scheduled_buttons(
        cleanings=cleanings,
        user_locale=user_locale,
        tz_info=bot_settings.timezone
    )

    await call.message.edit_text(
        text=ButtonContentPlanCleaning.reply_text.render(
            bot_name=bot_name,
            date=represent_date,
            has_scheduled_cleaning=len(cleanings) > 0,
            count_cleanings=len(cleanings)
        ),
        reply_markup=content_plan_cleaning_menu_markup(
            cleanings_dict=cleanings_dict,
            temporary_date=temporary_date,
            user_locale=user_locale,
            expand=expand_calendar
        )
    )


@router.callback_query(F.data == "content_plan_bulk_request")
async def callback_content_plan_bulk_request(call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    temporary_date_json = data.get(FormEnums.temporary_date)
    post_date_dict = json.loads(temporary_date_json)
    temporary_date = TemporaryDate(**post_date_dict)
    expand_calendar = data.get(FormEnums.expand_calendar)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    channel_ids = data.get(FormEnums.channel_ids)
    channel_name = data.get(FormEnums.content_plan_channel_name)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    datenow = datetime.datetime(year=temporary_date.year, month=temporary_date.month, day=temporary_date.day)

    user_locale = await get_user_locale(call.from_user.id)
    represent_date = format_datetime(datenow, format='d MMMM Y', locale=Locale(user_locale))
    start_date, end_date = get_dates_posts(date=datenow, timezone=str(bot_settings.timezone))
    bulk_requests = await GetAllBulkRequestsByBotIdQuery().get_all_bulk_requests_by_date_and_ids(
        channel_ids=channel_ids,
        start_date=start_date,
        end_date=end_date,
        session=session,
        limit=40
    )
    bulk_requests_dict = get_bulk_request_scheduled_buttons(
        bulk_requests=bulk_requests,
        user_locale=user_locale,
        tz_info=bot_settings.timezone
    )

    await call.message.edit_text(
        text=ButtonContentPlanBulkRequest.reply_text.render(
            all_channels=len(channel_ids) > 1,
            channel_name=channel_name,
            date=represent_date,
            has_scheduled_bulk_request=len(bulk_requests) > 0,
            count_bulk_requests=len(bulk_requests)
        ),
        reply_markup=content_plan_bulk_request_menu_markup(
            bulk_requests_dict=bulk_requests_dict,
            temporary_date=temporary_date,
            user_locale=user_locale,
            expand=expand_calendar
        )
    )


@router.callback_query(CalendarCD.filter(F.action == BotAction.CONTENT_PLAN_CALENDAR))
async def callback_content_calendar(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: CalendarCD,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    if callback_data.act == "IGNORE":
        await call.answer(cache_time=0)

    if callback_data.act == "DAY":
        try:
            data = await state.get_data()
            content_plan_type = data.get(FormEnums.content_plan_type)
            temporary_date = TemporaryDate(year=callback_data.year, month=callback_data.month, day=callback_data.day)
            await state.update_data({
                FormEnums.temporary_date: json.dumps(temporary_date.__dict__),
                FormEnums.expand_calendar: callback_data.expand
            })

            if content_plan_type == ScheduleTimeEnums.mailing:
                method_ins = callback_content_plan_mailing
            elif content_plan_type == ScheduleTimeEnums.cleaning:
                method_ins = callback_content_plan_cleaning
            else:
                method_ins = callback_content_plan_bulk_request

            await method_ins(
                call=call,
                state=state,
                redis_storage=redis_storage,
                session=session,
                shared_session=shared_session
            )
        except:  # noqa
            await call.answer(cache_time=0)


@router.callback_query(F.data == "content_plan_show_all_scheduled_mailings")
async def callback_content_plan_show_all_scheduled_mailings(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    mailings = await GetAllMailingByBotIdQuery().get_all_scheduled(
        bot_id=str(bot_id),
        session=session
    )
    if len(mailings) <= 0:
        return await call.answer(
            text=BaseMessages.missed_any_scheduled_mailings.value,
            show_alert=True
        )
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_name = data.get(FormEnums.bot_name)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    user_locale = await get_user_locale(call.from_user.id)
    mailings_dict = get_mailing_scheduled_buttons(
        mailings=mailings,
        tz_info=bot_settings.timezone,
        user_locale=user_locale,
        format_time="d MMMM HH:mm"
    )

    await call.message.edit_text(
        text=ButtonAllScheduledMailings.reply_text.render(
            bot_name=bot_name,
            count_mailings=len(mailings)
        ),
        reply_markup=content_plan_show_all_scheduled_mailings(
            mailings_dict=mailings_dict
        )
    )


@router.callback_query(F.data == "content_plan_show_all_scheduled_cleanings")
async def callback_content_plan_show_all_scheduled_cleanings(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    cleanings = await GetAllCleaningByBotIdQuery().get_all_scheduled(
        bot_id=str(bot_id),
        session=session
    )
    if len(cleanings) <= 0:
        return await call.answer(
            text=BaseMessages.missed_any_scheduled_cleanings.value,
            show_alert=True
        )
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_name = data.get(FormEnums.bot_name)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    user_locale = await get_user_locale(call.from_user.id)
    cleanings_dict = get_cleaning_scheduled_buttons(
        cleanings=cleanings,
        tz_info=bot_settings.timezone,
        user_locale=user_locale,
        format_time="d MMMM HH:mm"
    )

    await call.message.edit_text(
        text=ButtonAllScheduledCleanings.reply_text.render(
            bot_name=bot_name,
            count_cleanings=len(cleanings)
        ),
        reply_markup=content_plan_show_all_scheduled_cleanings(
            cleanings_dict=cleanings_dict
        )
    )


@router.callback_query(F.data == "content_plan_show_all_scheduled_bulk_requests")
async def callback_content_plan_show_all_scheduled_bulk_requests(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    channel_ids = data.get(FormEnums.channel_ids)
    channel_name = data.get(FormEnums.content_plan_channel_name)
    bulk_requests = await GetAllBulkRequestsByBotIdQuery().get_all_scheduled_by_ids(
        channel_ids=channel_ids,
        session=session
    )
    if len(bulk_requests) <= 0:
        return await call.answer(
            text=BaseMessages.missed_any_scheduled_bulk_requests.value,
            show_alert=True
        )
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    user_locale = await get_user_locale(call.from_user.id)
    bulk_requests_dict = get_bulk_request_scheduled_buttons(
        bulk_requests=bulk_requests,
        tz_info=bot_settings.timezone,
        user_locale=user_locale,
        format_time="d MMMM HH:mm"
    )

    await call.message.edit_text(
        text=ButtonAllScheduledBulkRequests.reply_text.render(
            all_channels=len(channel_ids) > 1,
            channel_name=channel_name,
            count_bulk_requests=len(bulk_requests)
        ),
        reply_markup=content_plan_show_all_scheduled_bulk_requests(
            bulk_requests_dict=bulk_requests_dict
        )
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CONTENT_PLAN_CHOICE_CHANNEL))
async def callback_content_plan_choice_channel(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    channel_names = data.get(FormEnums.content_plan_channel_names)
    channel_name = channel_names.get(callback_data.index, None)
    await state.update_data({
        FormEnums.channel_ids: [callback_data.index],
        FormEnums.content_plan_channel_name: channel_name
    })

    await callback_content_plan_bulk_request(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CONTENT_PLAN_SELECT_CLEANING))
async def callback_content_plan_select_cleaning(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    cleaning_from_db = await GetCleaningByIdQuery().handle(id_=callback_data.index, session=session)
    cleaning = Cleaning(**cleaning_from_db.model_dump())
    cleaning.scheduled_at = cleaning.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).replace(microsecond=0)
    await state.update_data({FormEnums.content_plan_cleaning: json.dumps(cleaning.to_dict(), cls=DateTimeEncoder)})

    await callback_content_plan_cleaning_view_menu(call=call, state=state)


@router.callback_query(F.data == "content_plan_cleaning_view_menu")
async def callback_content_plan_cleaning_view_menu(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    cleaning_data = data.get(FormEnums.content_plan_cleaning)
    cleaning = Cleaning(**json.loads(cleaning_data))

    cleaning_type = IndexCleaningTypeMapper.index_from_db_smiles.get(
        cleaning.cleaning_type,
        IndexCleaningTypeMapper.index_from_db_smiles[CleaningEnums.global_cleaning].lower()
    ).lower()
    user_locale = await get_user_locale(call.from_user.id)

    scheduled_at = datetime.datetime.strptime(cleaning.scheduled_at, '%Y-%m-%d %H:%M:%S%z')
    represent_date = format_datetime(scheduled_at, format="HH:mm, d MMM Y", locale=Locale(user_locale))

    await call.message.edit_text(
        text=BaseMessages.cleaning_description.format(cleaning_type=cleaning_type),
        reply_markup=content_plan_cleaning_view_menu_markup(
            cleaning=cleaning,
            represent_date=represent_date
        )
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CONTENT_PLAN_SELECT_MAILING))
async def callback_content_plan_select_mailing(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession,
        bot: Bot
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    mailing_from_db = await GetMailingByIdQuery().handle(id_=callback_data.index, session=session)
    mailing = MailingPost(**mailing_from_db.model_dump())
    mailing.scheduled_at = mailing.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).replace(microsecond=0)
    await state.update_data({FormEnums.content_plan_mailing: json.dumps(mailing.to_dict(), cls=DateTimeEncoder)})

    await callback_content_plan_mailing_view_menu(call=call, state=state, bot=bot)


@router.callback_query(F.data == "content_plan_mailing_view_menu")
async def callback_content_plan_mailing_view_menu(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    mailing_data = data.get(FormEnums.content_plan_mailing)
    mailing = MailingPost(**json.loads(mailing_data))

    user_locale = await get_user_locale(call.from_user.id)

    scheduled_at = datetime.datetime.strptime(mailing.scheduled_at, '%Y-%m-%d %H:%M:%S%z')
    represent_date = format_datetime(scheduled_at, format="HH:mm, d MMM Y", locale=Locale(user_locale))

    try:
        await call.message.delete()
    except:
        pass

    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=call.message,
        reply_markup=buttons_url_markup(
            post=mailing
        ),
        post=mailing,
        disable_web_preview=mailing.preview,
        parse_mode=mailing.parse_mode,
        skip_album=True
    )

    await call.message.answer(
        text=BaseMessages.mailing_above_this_message.value,
        reply_markup=content_plan_mailing_view_menu_markup(
            mailing=mailing,
            represent_date=represent_date
        )
    )
    await state.update_data({
        FormEnums.revealing_message: msg.message_id if msg else None,
        FormEnums.media_group_post_system_id: mailing.system_id
    })


@router.callback_query(F.data == "back_to_content_plan_mailing")
async def callback_back_to_content_plan_mailing(
        call: CallbackQuery,
        bot: Bot,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    revealing_message = data.get(FormEnums.revealing_message)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=revealing_message,
        post_system_id=media_group_post_system_id
    )

    await callback_content_plan_mailing(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CONTENT_PLAN_SELECT_BULK_REQUEST))
async def callback_content_plan_select_bulk_request(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    bulk_request_from_db = await GetBulkRequestByIdQuery().handle(id_=callback_data.index, session=session)
    bulk_request = BulkRequest(**bulk_request_from_db.model_dump())
    bulk_request.scheduled_at = bulk_request.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).replace(
        microsecond=0
    )

    channel = await GetChannelByIdQuery().handle(id_=bulk_request.channel_id, session=session)
    await state.update_data({
        FormEnums.content_plan_bulk_request: json.dumps(bulk_request.to_dict(), cls=DateTimeEncoder),
        FormEnums.content_plan_channel_choosen_name: channel.title
    })

    await callback_content_plan_bulk_request_view_menu(call=call, state=state)


@router.callback_query(F.data == "content_plan_bulk_request_view_menu")
async def callback_content_plan_bulk_request_view_menu(call: CallbackQuery, state: FSMContext):
    await state.set_state(None)
    data = await state.get_data()
    channel_name = data.get(FormEnums.content_plan_channel_choosen_name)
    bulk_request_data = data.get(FormEnums.content_plan_bulk_request)
    bulk_request = BulkRequest(**json.loads(bulk_request_data))

    user_locale = await get_user_locale(call.from_user.id)

    scheduled_at = datetime.datetime.strptime(bulk_request.scheduled_at, '%Y-%m-%d %H:%M:%S%z')
    represent_date = format_datetime(scheduled_at, format="HH:mm, d MMM Y", locale=Locale(user_locale))
    limit_subscription_approve_text = bulk_request.limit_subscription_approve
    if bulk_request.limit_subscription_approve is None or bulk_request.limit_subscription_approve <= 0:
        limit_subscription_approve_text = ButtonApproveAll.text.lower()
    await call.message.edit_text(
        text=ButtonContentPlanBulkRequestInfo.reply_text.render(
            channel_name=channel_name,
            bulk_request_scheduled=bulk_request.status == BulkRequestStatusChoices.SCHEDULED,
            approve_number=limit_subscription_approve_text,
            joined_number=bulk_request.total_accepted
        ),
        reply_markup=content_plan_bulk_request_view_menu_markup(
            bulk_request=bulk_request,
            represent_date=represent_date
        )
    )


@router.callback_query(F.data == "content_plan_bulk_request_change_date")
async def callback_content_plan_bulk_request_change_date(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bulk_request_data = data.get(FormEnums.content_plan_bulk_request)
    bulk_request = BulkRequest(**json.loads(bulk_request_data))
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    datenow = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))
    scheduled_at = datetime.datetime.strptime(bulk_request.scheduled_at, '%Y-%m-%d %H:%M:%S%z')

    if bulk_request.status != BulkRequestStatusChoices.SCHEDULED and scheduled_at <= datenow:
        return await call.answer(
            text=BaseMessages.date_bulk_request_can_be_changed.value
        )

    await callback_content_plan_bulk_request_schedule(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "content_plan_bulk_request_schedule")
async def callback_content_plan_bulk_request_schedule(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        shared_session: AsyncSession,
        session: AsyncSession
):
    await state.set_state(Form.content_plan_wait_schedule_bulk_request_time)
    data = await state.get_data()
    channel_name = data.get(FormEnums.content_plan_channel_choosen_name)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    bulk_request_data = data.get(FormEnums.content_plan_bulk_request)
    bulk_request = BulkRequest(**json.loads(bulk_request_data))

    now = datetime.datetime.strptime(bulk_request.scheduled_at, '%Y-%m-%d %H:%M:%S%z')
    temporary_date = TemporaryDate(year=now.year, month=now.month, day=now.day)
    user_locale = await get_user_locale(call.from_user.id)

    start_date, end_date = get_dates_posts(date=now, timezone=str(bot_settings.timezone))
    bulk_requests = await GetAllBulkRequestsByBotIdQuery().get_scheduled_bulk_requests_by_date_and_ids(
        channel_ids=[bulk_request.channel_id],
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
            channel_name=channel_name,
            has_scheduled_bulk_request=len(bulk_requests) > 0,
            count_scheduled_bulk_request=len(bulk_requests),
            times='\n'.join(times)
        ),
        reply_markup=content_plan_bulk_request_schedule_markup(
            temporary_date=temporary_date,
            action=BotAction.CONTENT_PLAN_MASSIVE_APPROVE_REQUESTS_CALENDAR,
            user_locale=user_locale
        )
    )

    await state.update_data(temporary_post_date=json.dumps(temporary_date.__dict__))


@router.message(Form.content_plan_wait_schedule_bulk_request_time)
async def message_content_plan_wait_schedule_bulk_request_time(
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
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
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

            return await message.answer(
                text=BaseMessages.bulk_request_offer_schedule.format(represent_date=represent_date),
                reply_markup=content_plan_bulk_request_scheduled_ready_markup(
                    hour=parsed_datetime.hour,
                    minute=parsed_datetime.minute,
                    second=parsed_datetime.second,
                    year=parsed_datetime.year,
                    month=parsed_datetime.month,
                    day=parsed_datetime.day
                )
            )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_time.value,
                reply_markup=back_to_markup("content_plan_bulk_request_view_menu")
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
                    reply_markup=back_to_markup("content_plan_bulk_request_view_menu")
                )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_time.value,
                reply_markup=back_to_markup("content_plan_bulk_request_view_menu")
            )


@router.callback_query(CalendarCD.filter(F.action == BotAction.CONTENT_PLAN_MASSIVE_APPROVE_REQUESTS_CALENDAR))
async def callback_content_plan_massive_approve_requests_calendar(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        callback_data: CalendarCD,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    channel_name = data.get(FormEnums.content_plan_channel_choosen_name)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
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
    temporary_date = TemporaryDate(year=current_date.year, month=current_date.month, day=current_date.day)
    user_locale = await get_user_locale(call.from_user.id)

    if callback_data.act == "IGNORE":
        await call.answer(cache_time=0)

    if callback_data.act == "DAY":
        try:
            bulk_request_data = data.get(FormEnums.content_plan_bulk_request)
            bulk_request = BulkRequest(**json.loads(bulk_request_data))

            start_date, end_date = get_dates_posts(date=current_date, timezone=str(bot_settings.timezone))
            bulk_requests = await GetAllBulkRequestsByBotIdQuery().get_scheduled_bulk_requests_by_date_and_ids(
                channel_ids=[bulk_request.channel_id],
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
                    channel_name=channel_name,
                    has_scheduled_bulk_request=len(bulk_requests) > 0,
                    count_scheduled_bulk_request=len(bulk_requests),
                    times='\n'.join(times)
                ),
                reply_markup=content_plan_bulk_request_schedule_markup(
                    temporary_date=temporary_date,
                    action=BotAction.CONTENT_PLAN_MASSIVE_APPROVE_REQUESTS_CALENDAR,
                    expand=callback_data.expand,
                    user_locale=user_locale
                )
            )
        except:  # noqa
            await call.answer(cache_time=0)

    await state.update_data(temporary_post_date=json.dumps(
        TemporaryDate(year=callback_data.year, month=callback_data.month, day=callback_data.day).__dict__)
    )


@router.callback_query(ApprovePostCD.filter(F.action == BotAction.CONTENT_PLAN_APPROVE_SCHEDULED_BULK_REQUESTS))
async def callback_content_plan_approve_bulk_requests_schedule(
        call: CallbackQuery,
        callback_data: ApprovePostCD,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    bulk_request_data = data.get(FormEnums.content_plan_bulk_request)
    bulk_request = BulkRequest(**json.loads(bulk_request_data))
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    target_time = datetime.datetime(
        hour=callback_data.hour,
        minute=callback_data.minute,
        second=callback_data.second,
        year=callback_data.year,
        month=callback_data.month,
        day=callback_data.day
    )
    target_time = target_time.replace(tzinfo=ZoneInfo(bot_settings.timezone))

    bulk_request.set_scheduled(target_time.astimezone(ZoneInfo('UTC')) + datetime.timedelta(seconds=1))
    is_updated = await UpdateBulkRequestService().update(
        _id=bulk_request.id,
        channel_id=bulk_request.channel_id,
        post_data=bulk_request,
        session=session
    )

    if is_updated:
        task_service = UpdateTaskService()
        task = UpdateTaskBase(id=str(bulk_request.schedule_task_id))
        new_data = task.set_new_eta(
            eta=bulk_request.scheduled_at
        )
        await task_service.update_specific_fields(
            id_=str(bulk_request.schedule_task_id),
            data=new_data,
            session=session
        )

    bulk_request.set_scheduled(bulk_request.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).replace(
        microsecond=0
    ))

    await state.update_data({
        FormEnums.content_plan_bulk_request: json.dumps(bulk_request.to_dict(), cls=DateTimeEncoder)
    })

    await call.answer(text=BaseMessages.bulk_request_schedule_time_updated.value)

    await callback_content_plan_bulk_request_view_menu(call=call, state=state)


@router.callback_query(F.data == "content_plan_offer_delete_bulk_request")
async def callback_content_plan_offer_delete_bulk_request(
        call: CallbackQuery
):
    await call.message.edit_text(
        text=BaseMessages.offer_delete_bulk_request.value,
        reply_markup=content_plan_offer_delete_bulk_request_markup()
    )


@router.callback_query(F.data == "content_plan_offer_start_bulk_request")
async def callback_content_plan_offer_start_bulk_request(
        call: CallbackQuery
):
    await call.message.edit_text(
        text=BaseMessages.offer_start_bulk_request.value,
        reply_markup=content_plan_offer_start_bulk_request_markup()
    )


@router.callback_query(F.data == "content_plan_approve_delete_bulk_request")
async def callback_content_plan_approve_delete_bulk_request(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bulk_request_data = data.get(FormEnums.content_plan_bulk_request)
    bulk_request = BulkRequest(**json.loads(bulk_request_data))

    await DeleteBulkRequestService().handle(
        bulk_request_id=bulk_request.id,
        channel_id=bulk_request.channel_id,
        session=session
    )
    if bulk_request.schedule_task_id:
        await DeleteTaskService().delete(
            id_=str(bulk_request.schedule_task_id),
            session=session
        )
    await state.update_data({FormEnums.content_plan_bulk_request: None})
    await call.answer(text=BaseMessages.bulk_request_deleted.value)

    await callback_content_plan_bulk_request(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "content_plan_approve_start_bulk_request")
async def callback_content_plan_approve_start_bulk_request(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bulk_request_data = data.get(FormEnums.content_plan_bulk_request)
    bulk_request = BulkRequest(**json.loads(bulk_request_data))
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_name = data.get(FormEnums.bot_name)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    channel = await GetChannelByIdQuery().handle(id_=str(bulk_request.channel_id), session=session)
    user_locale = await get_user_locale(str(call.from_user.id))
    represent_date = format_datetime(
        datetime.datetime.now(ZoneInfo(bot_settings.timezone)),
        format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale)
    )

    if bot_settings.global_bot_task_action_id:
        return await call.message.answer(
            text=bulk_request_error_message(
                id_=str(bulk_request.id),
                bot_name=bot_name,
                bot_task_action_type=bot_settings.bot_task_action_type,
                bulk_request_type=bulk_request.request_handle_type,
                channel_name=channel.title,
                represent_date=represent_date,
                is_regular=False
            ),
            reply_markup=close_button()
        )

    bulk_request.set_scheduled()
    is_updated = await UpdateBulkRequestService().update(
        _id=bulk_request.id,
        channel_id=bulk_request.channel_id,
        post_data=bulk_request,
        session=session
    )
    if is_updated:
        await update_bot_global_actions_settings(
            bulk_request.schedule_task_id,
            UsersStateActions.BULK_ACCEPT,
            bot_unique_bot_id,
            session,
            shared_session,
            redis_storage
        )
        task_service = UpdateTaskService()
        task = UpdateTaskBase(id=str(bulk_request.schedule_task_id))
        new_data = task.set_new_eta(
            eta=bulk_request.scheduled_at
        )
        updated = await task_service.update_specific_fields(
            id_=str(bulk_request.schedule_task_id),
            data=new_data,
            session=session
        )
        if updated:
            await process_tasks(str(bulk_request.schedule_task_id), str(bulk_request.schedule_task_id), session)

    datenow = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))
    temporary_date = TemporaryDate(year=datenow.year, month=datenow.month, day=datenow.day)
    await state.update_data({FormEnums.temporary_date: json.dumps(temporary_date.__dict__)})

    await call.answer(text=BaseMessages.bulk_request_started.value)

    await callback_content_plan_bulk_request(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "content_plan_bulk_request_edit")
async def callback_content_plan_bulk_request_edit(
        call: CallbackQuery,
        state: FSMContext
):
    await state.set_state(Form.content_plan_new_limit_approve_subscriptions)
    data = await state.get_data()
    bulk_request_data = data.get(FormEnums.content_plan_bulk_request)
    bulk_request = BulkRequest(**json.loads(bulk_request_data))

    await call.message.edit_text(
        text=BaseMessages.choice_count_subscriptions_edit.value,
        reply_markup=content_plan_bulk_request_edit_markup(current_value=bulk_request.limit_subscription_approve)
    )
    await state.update_data(limit_subscriptions=bulk_request.limit_subscription_approve)


@router.callback_query(BotCD.filter(F.action == BotAction.CONTENT_PLAN_SET_LIMIT_APPROVE_SUBSCRIPTIONS))
async def message_content_plan_set_limit_approve_subscriptions(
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
            text=BaseMessages.choice_count_subscriptions_edit.value,
            reply_markup=content_plan_bulk_request_edit_markup(current_value=limit_subscriptions)
        )
    else:
        await call.answer(cache_time=0)


@router.message(Form.content_plan_new_limit_approve_subscriptions, F.text)
async def message_content_plan_new_limit_approve_subscriptions(message: Message, state: FSMContext):
    try:
        value = int(message.text)
        data = await state.get_data()
        limit_subscriptions = data.get("limit_subscriptions")

        if limit_subscriptions != value:
            limit_subscriptions = value

            await state.update_data(limit_subscriptions=limit_subscriptions)

            await message.answer(
                text=BaseMessages.choice_count_subscriptions_edit.value,
                reply_markup=content_plan_bulk_request_edit_markup(current_value=limit_subscriptions)
            )
    except:
        return await message.answer(
            text=BaseMessages.invalid_input_integer.value,
            reply_markup=back_to_markup("content_plan_bulk_request_view_menu")
        )


@router.callback_query(F.data == "content_plan_save_limit_approve_subscriptions")
async def callback_content_plan_save_limit_approve_subscriptions(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession
):
    data = await state.get_data()
    limit_subscriptions = data.get("limit_subscriptions")
    bulk_request_data = data.get(FormEnums.content_plan_bulk_request)
    bulk_request = BulkRequest(**json.loads(bulk_request_data))

    bulk_request.limit_subscription_approve = limit_subscriptions

    await UpdateBulkRequestService().update(
        _id=bulk_request.id,
        channel_id=bulk_request.channel_id,
        post_data=bulk_request,
        session=session
    )

    await state.update_data({
        FormEnums.content_plan_bulk_request: json.dumps(bulk_request.to_dict(), cls=DateTimeEncoder)
    })

    await callback_content_plan_bulk_request_view_menu(call=call, state=state)


@router.callback_query(F.data == "content_plan_cleaning_change_date")
async def callback_content_plan_cleaning_change_date(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    cleaning_data = data.get(FormEnums.content_plan_cleaning)
    cleaning = BulkRequest(**json.loads(cleaning_data))
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    datenow = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))
    scheduled_at = datetime.datetime.strptime(cleaning.scheduled_at, '%Y-%m-%d %H:%M:%S%z')

    if cleaning.status != CleaningStatusChoices.SCHEDULED and scheduled_at <= datenow:
        return await call.answer(
            text=BaseMessages.date_cleaning_can_be_changed.value
        )

    await callback_content_plan_cleaning_schedule(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "content_plan_offer_delete_cleaning")
async def callback_content_plan_offer_delete_cleaning(
        call: CallbackQuery
):
    await call.message.edit_text(
        text=BaseMessages.offer_delete_cleaning.value,
        reply_markup=content_plan_offer_delete_cleaning_markup()
    )


@router.callback_query(F.data == "content_plan_offer_start_cleaning")
async def callback_content_plan_offer_start_cleaning(
        call: CallbackQuery
):
    await call.message.edit_text(
        text=BaseMessages.offer_start_cleaning.value,
        reply_markup=content_plan_offer_start_cleaning_markup()
    )


@router.callback_query(F.data == "content_plan_approve_delete_cleaning")
async def callback_content_plan_approve_delete_cleaning(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    cleaning_data = data.get(FormEnums.content_plan_cleaning)
    cleaning = Cleaning(**json.loads(cleaning_data))

    await DeleteCleaningService().handle(
        cleaning_id=cleaning.id,
        bot_id=cleaning.bot_id,
        session=session
    )
    if cleaning.schedule_task_id:
        await DeleteTaskService().delete(
            id_=str(cleaning.schedule_task_id),
            session=session
        )
    await state.update_data({FormEnums.content_plan_cleaning: None})
    await call.answer(text=BaseMessages.cleaning_deleted.value)

    await callback_content_plan_cleaning(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "content_plan_approve_start_cleaning")
async def callback_content_plan_approve_start_cleaning(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    cleaning_data = data.get(FormEnums.content_plan_cleaning)
    cleaning = Cleaning(**json.loads(cleaning_data))
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_name = data.get(FormEnums.bot_name)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    user_locale = await get_user_locale(str(call.from_user.id))
    represent_date = format_datetime(
        datetime.datetime.now(ZoneInfo(bot_settings.timezone)),
        format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale)
    )

    if bot_settings.global_bot_task_action_id:
        return await call.message.answer(
            text=cleaning_error_message(
                id_=cleaning.id,
                bot_name=bot_name,
                bot_task_action_type=bot_settings.bot_task_action_type,
                cleaning_type=cleaning.cleaning_type,
                represent_date=represent_date,
                is_regular=cleaning.is_regular,
            ),
            reply_markup=close_button()
        )

    new_data = cleaning.set_scheduled()
    cleaning_service = UpdateCleaningService()
    is_updated = await cleaning_service.update_specific_fields(
        id_=str(cleaning.id),
        data=new_data,
        session=session
    )

    if is_updated:
        await update_bot_global_actions_settings(
            cleaning.schedule_task_id,
            UsersStateActions.CLEANING,
            bot_unique_bot_id,
            session,
            shared_session,
            redis_storage
        )
        task_service = UpdateTaskService()
        task = UpdateTaskBase(id=str(cleaning.schedule_task_id))
        new_data = task.set_new_eta(
            eta=cleaning.scheduled_at
        )
        updated = await task_service.update_specific_fields(
            id_=str(cleaning.schedule_task_id),
            data=new_data,
            session=session
        )
        if updated:
            await process_tasks(str(cleaning.schedule_task_id), str(cleaning.schedule_task_id), session)

    datenow = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))
    temporary_date = TemporaryDate(year=datenow.year, month=datenow.month, day=datenow.day)
    await state.update_data({FormEnums.temporary_date: json.dumps(temporary_date.__dict__)})

    await call.answer(text=BaseMessages.cleaning_started.value)
    await callback_content_plan_cleaning(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "content_plan_cleaning_edit")
async def callback_content_plan_cleaning_edit(
        call: CallbackQuery,
        state: FSMContext
):
    data = await state.get_data()
    cleaning_data = data.get(FormEnums.content_plan_cleaning)
    cleaning = Cleaning(**json.loads(cleaning_data))

    await call.message.edit_text(
        text=BaseMessages.type_of_cleanings.value,
        reply_markup=content_plan_cleaning_edit_markup(type_cleaning=cleaning.cleaning_type)
    )

    await state.update_data({FormEnums.type_cleaning: cleaning.cleaning_type})


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CONTENT_PLAN_SET_TYPE_CLEANING))
async def callback_content_plan_set_type_cleaning(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    type_cleaning = data.get(FormEnums.type_cleaning)

    if type_cleaning != callback_data.index:
        type_cleaning = callback_data.index

        await call.message.edit_reply_markup(
            reply_markup=content_plan_cleaning_edit_markup(type_cleaning=type_cleaning)
        )

        await state.update_data({FormEnums.type_cleaning: type_cleaning})
    else:
        await call.answer(cache_time=0)


@router.callback_query(F.data == "content_plan_save_cleaning_type")
async def callback_content_plan_save_cleaning_type(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession
):
    data = await state.get_data()
    type_cleaning = data.get(FormEnums.type_cleaning)
    cleaning_data = data.get(FormEnums.content_plan_cleaning)
    cleaning = Cleaning(**json.loads(cleaning_data))

    if cleaning.cleaning_type != type_cleaning:
        cleaning.cleaning_type = type_cleaning
        await UpdateCleaningService().update(
            _id=cleaning.id,
            bot_id=cleaning.bot_id,
            post_data=cleaning,
            session=session
        )

        await state.update_data({FormEnums.content_plan_cleaning: json.dumps(cleaning.to_dict(), cls=DateTimeEncoder)})

    await callback_content_plan_cleaning_view_menu(
        call=call,
        state=state
    )


@router.callback_query(F.data == "content_plan_cleaning_schedule")
async def callback_content_plan_cleaning_schedule(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        shared_session: AsyncSession,
        session: AsyncSession
):
    await state.set_state(Form.content_plan_wait_schedule_cleaning_time)
    data = await state.get_data()
    bot_name = data.get(FormEnums.bot_name)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    cleaning_data = data.get(FormEnums.content_plan_cleaning)
    cleaning = Cleaning(**json.loads(cleaning_data))

    now = datetime.datetime.strptime(cleaning.scheduled_at, '%Y-%m-%d %H:%M:%S%z')
    temporary_date = TemporaryDate(year=now.year, month=now.month, day=now.day)
    user_locale = await get_user_locale(call.from_user.id)

    start_date, end_date = get_dates_posts(date=now, timezone=str(bot_settings.timezone))
    cleanings = await GetAllCleaningByBotIdQuery().get_scheduled_cleanings_by_date_and_ids(
        bot_ids=[bot_id],
        start_date=start_date,
        end_date=end_date,
        session=session,
        limit=40
    )
    represent_date = format_datetime(now, format='d MMMM Y', locale=Locale(user_locale))
    times = [cleaning.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).strftime("%H:%M")
             for cleaning in cleanings]

    await call.message.edit_text(
        text=ButtonCleaningSchedule.reply_text.render(
            date=represent_date,
            bot_name=bot_name,
            has_scheduled_cleanings=len(cleanings) > 0,
            count_scheduled_cleanings=len(cleanings),
            times='\n'.join(times)
        ),
        reply_markup=content_plan_cleaning_schedule_markup(
            temporary_date=temporary_date,
            action=BotAction.CONTENT_PLAN_CLEANING_CALENDAR,
            user_locale=user_locale
        )
    )

    await state.update_data(temporary_post_date=json.dumps(temporary_date.__dict__))


@router.callback_query(CalendarCD.filter(F.action == BotAction.CONTENT_PLAN_CLEANING_CALENDAR))
async def callback_content_plan_cleaning_calendar(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        callback_data: CalendarCD,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_name = data.get(FormEnums.bot_name)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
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
            text=BaseMessages.cleaning_cant_be_planned_on_past.value,
            show_alert=True
        )
    temporary_date = TemporaryDate(year=current_date.year, month=current_date.month, day=current_date.day)
    user_locale = await get_user_locale(call.from_user.id)

    if callback_data.act == "IGNORE":
        await call.answer(cache_time=0)

    if callback_data.act == "DAY":
        try:
            start_date, end_date = get_dates_posts(date=current_date, timezone=str(bot_settings.timezone))
            cleanings = await GetAllCleaningByBotIdQuery().get_scheduled_cleanings_by_date_and_ids(
                bot_ids=[bot_id],
                start_date=start_date,
                end_date=end_date,
                session=session,
                limit=40
            )
            represent_date = format_datetime(current_date, format='d MMMM Y', locale=Locale(user_locale))
            times = [cleaning.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).strftime("%H:%M")
                     for cleaning in cleanings]

            await call.message.edit_text(
                text=ButtonCleaningSchedule.reply_text.render(
                    date=represent_date,
                    bot_name=bot_name,
                    has_scheduled_cleanings=len(cleanings) > 0,
                    count_scheduled_cleanings=len(cleanings),
                    times='\n'.join(times)
                ),
                reply_markup=content_plan_cleaning_schedule_markup(
                    temporary_date=temporary_date,
                    action=BotAction.CONTENT_PLAN_CLEANING_CALENDAR,
                    user_locale=user_locale,
                    expand=callback_data.expand
                )
            )
        except:  # noqa
            await call.answer(cache_time=0)

    await state.update_data(temporary_post_date=json.dumps(
        TemporaryDate(year=callback_data.year, month=callback_data.month, day=callback_data.day).__dict__)
    )


@router.message(Form.content_plan_wait_schedule_cleaning_time)
async def message_content_plan_wait_schedule_cleaning_time(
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
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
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

            return await message.answer(
                text=BaseMessages.cleaning_offer_schedule.format(represent_date=represent_date),
                reply_markup=content_plan_cleaning_scheduled_ready_markup(
                    hour=parsed_datetime.hour,
                    minute=parsed_datetime.minute,
                    second=parsed_datetime.second,
                    year=parsed_datetime.year,
                    month=parsed_datetime.month,
                    day=parsed_datetime.day
                )
            )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_time.value,
                reply_markup=back_to_markup("content_plan_cleaning_view_menu")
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
                    reply_markup=back_to_markup("content_plan_cleaning_view_menu")
                )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_time.value,
                reply_markup=back_to_markup("content_plan_cleaning_view_menu")
            )


@router.message(Form.content_plan_wait_schedule_mailing_time)
async def message_content_plan_wait_schedule_mailing_time(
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
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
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

            return await message.answer(
                text=BaseMessages.mailing_offer_schedule.format(represent_date=represent_date),
                reply_markup=content_plan_mailing_scheduled_ready_markup(
                    hour=parsed_datetime.hour,
                    minute=parsed_datetime.minute,
                    second=parsed_datetime.second,
                    year=parsed_datetime.year,
                    month=parsed_datetime.month,
                    day=parsed_datetime.day
                )
            )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_time.value,
                reply_markup=back_to_markup("content_plan_mailing_view_menu")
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
                    reply_markup=back_to_markup("content_plan_mailing_view_menu")
                )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_time.value,
                reply_markup=back_to_markup("content_plan_mailing_view_menu")
            )


@router.callback_query(ApprovePostCD.filter(F.action == BotAction.CONTENT_PLAN_APPROVE_SCHEDULED_MAILING))
async def callback_content_plan_approve_mailing_schedule(
        call: CallbackQuery,
        callback_data: ApprovePostCD,
        state: FSMContext,
        bot: Bot,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    mailing_data = data.get(FormEnums.content_plan_mailing)
    mailing = MailingPost(**json.loads(mailing_data))
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    target_time = datetime.datetime(
        hour=callback_data.hour,
        minute=callback_data.minute,
        second=callback_data.second,
        year=callback_data.year,
        month=callback_data.month,
        day=callback_data.day
    )
    target_time = target_time.replace(tzinfo=ZoneInfo(bot_settings.timezone))

    mailing.set_scheduled(target_time.astimezone(ZoneInfo('UTC')) + datetime.timedelta(seconds=1))
    is_updated = await UpdateMailingPostService().update(
        _id=mailing.id,
        bot_id=bot_id,
        post_data=mailing,
        session=session
    )
    if is_updated:
        task_service = UpdateTaskService()
        task = UpdateTaskBase(id=str(mailing.schedule_task_id))
        new_data = task.set_new_eta(
            eta=mailing.scheduled_at
        )
        await task_service.update_specific_fields(
            id_=str(mailing.schedule_task_id),
            data=new_data,
            session=session
        )

    mailing.set_scheduled(mailing.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).replace(
        microsecond=0
    ))
    await state.update_data({
        FormEnums.content_plan_mailing: json.dumps(mailing.to_dict(), cls=DateTimeEncoder)
    })

    await call.answer(text=BaseMessages.mailing_schedule_time_updated.value)

    await callback_content_plan_mailing_view_menu(call=call, state=state, bot=bot)


@router.callback_query(ApprovePostCD.filter(F.action == BotAction.CONTENT_PLAN_APPROVE_SCHEDULED_CLEANING))
async def callback_content_plan_approve_cleaning_schedule(
        call: CallbackQuery,
        callback_data: ApprovePostCD,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    cleaning_data = data.get(FormEnums.content_plan_cleaning)
    cleaning = Cleaning(**json.loads(cleaning_data))
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    target_time = datetime.datetime(
        hour=callback_data.hour,
        minute=callback_data.minute,
        second=callback_data.second,
        year=callback_data.year,
        month=callback_data.month,
        day=callback_data.day
    )
    target_time = target_time.replace(tzinfo=ZoneInfo(bot_settings.timezone))

    cleaning.set_scheduled(target_time.astimezone(ZoneInfo('UTC')) + datetime.timedelta(seconds=1))
    is_updated = await UpdateCleaningService().update(
        _id=cleaning.id,
        bot_id=bot_id,
        post_data=cleaning,
        session=session
    )
    if is_updated:
        task_service = UpdateTaskService()
        task = UpdateTaskBase(id=str(cleaning.schedule_task_id))
        new_data = task.set_new_eta(
            eta=cleaning.scheduled_at
        )
        await task_service.update_specific_fields(
            id_=str(cleaning.schedule_task_id),
            data=new_data,
            session=session
        )

    cleaning.set_scheduled(cleaning.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).replace(
        microsecond=0
    ))
    await state.update_data({
        FormEnums.content_plan_cleaning: json.dumps(cleaning.to_dict(), cls=DateTimeEncoder)
    })

    await call.answer(text=BaseMessages.cleaning_schedule_time_updated.value)

    await callback_content_plan_cleaning_view_menu(call=call, state=state)


@router.callback_query(F.data == "content_plan_cleaning_start_copy_menu")
async def callback_content_plan_cleaning_start_copy_menu(
        call: CallbackQuery,
        state: FSMContext,
        shared_session: AsyncSession,
        session: AsyncSession
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    bots = await GetAllBotsByUserIdQuery().handle(user_id=call.from_user.id, session=shared_session)
    bots = [bot for bot in bots if str(bot.id) != bot_id]
    bot_ids = [str(bot.id) for bot in bots]
    bot_settings = await GetBotSettingsByIdQuery(None).get_all_by_ids(
        ids_=bot_ids,
        session=session
    )
    bot_settings_bank = {str(bot_setting.bot_id): bot_setting for bot_setting in bot_settings}
    bots = [bot for bot in bots if get_bot_subscription_status(bot_settings_bank[str(bot.id)]).cleaning]
    if len(bots) <= 0:
        return await call.answer(text=BaseMessages.no_more_bots_added_with_subscription.value)

    current_bot_ids = {str(bot.id): bot.name for bot in bots}

    data = await state.get_data()
    cleaning_data = data.get(FormEnums.content_plan_cleaning)
    cleaning = Cleaning(**json.loads(cleaning_data))

    copy_cleaning_bot_ids = [] if cleaning.copy_cleaning_bot_ids is None else cleaning.copy_cleaning_bot_ids
    await state.update_data({
        FormEnums.bot_copy_ids: copy_cleaning_bot_ids,
        FormEnums.current_bot_ids: current_bot_ids
    })

    await callback_content_plan_cleaning_copy_menu(call=call, state=state)


@router.callback_query(F.data == "content_plan_cleaning_copy_menu")
async def callback_content_plan_cleaning_copy_menu(
        call: CallbackQuery,
        state: FSMContext
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    copy_cleaning_bot_ids = data.get(FormEnums.bot_copy_ids)
    current_bot_ids = data.get(FormEnums.current_bot_ids)

    await call.message.edit_text(
        text=BaseMessages.choice_copy_cleaning_bots.value,
        reply_markup=cleaning_copy_to_bots_markup(bots=current_bot_ids, bot_id=bot_id, bots_copy=copy_cleaning_bot_ids)
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CONTENT_PLAN_CHOICE_BOT_FOR_COPY_CLEANING))
async def message_cleaning_copy_to_bots(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    copy_cleaning_bot_ids = data.get(FormEnums.bot_copy_ids)

    if callback_data.index not in copy_cleaning_bot_ids:
        copy_cleaning_bot_ids.append(callback_data.index)
    else:
        copy_cleaning_bot_ids.remove(callback_data.index)

    await state.update_data({FormEnums.bot_copy_ids: copy_cleaning_bot_ids})

    await callback_content_plan_cleaning_copy_menu(call=call, state=state)


@router.callback_query(F.data == "content_plan_cleaning_copy_bot_ids")
async def callback_content_plan_cleaning_copy_bot_ids(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession
):
    data = await state.get_data()
    copy_cleaning_bot_ids = data.get(FormEnums.bot_copy_ids)
    cleaning_data = data.get(FormEnums.content_plan_cleaning)
    cleaning = Cleaning(**json.loads(cleaning_data))

    cleaning.copy_cleaning_bot_ids = copy_cleaning_bot_ids

    await UpdateCleaningService().update(
        _id=cleaning.id,
        bot_id=cleaning.bot_id,
        post_data=cleaning,
        session=session
    )

    await state.update_data({FormEnums.content_plan_cleaning: json.dumps(cleaning.to_dict(), cls=DateTimeEncoder)})

    await call.answer(text=BaseMessages.success_copy_cleaning.value)

    await callback_content_plan_cleaning_edit(call=call, state=state)


@router.callback_query(F.data == "content_plan_mailing_change_date")
async def callback_content_plan_mailing_change_date(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession,
        bot: Bot
):
    data = await state.get_data()
    mailing_data = data.get(FormEnums.content_plan_mailing)
    mailing = MailingPost(**json.loads(mailing_data))
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    datenow = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))
    scheduled_at = datetime.datetime.strptime(mailing.scheduled_at, '%Y-%m-%d %H:%M:%S%z')

    if mailing.status != MailingStatusChoices.SCHEDULED and scheduled_at <= datenow:
        return await call.answer(
            text=BaseMessages.date_mailing_can_be_changed.value
        )

    revealing_message = data.get(FormEnums.revealing_message)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=revealing_message,
        post_system_id=media_group_post_system_id
    )

    await callback_content_plan_mailing_schedule(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "content_plan_mailing_schedule")
async def callback_content_plan_mailing_schedule(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        shared_session: AsyncSession,
        session: AsyncSession
):
    await state.set_state(Form.content_plan_wait_schedule_mailing_time)
    data = await state.get_data()
    bot_name = data.get(FormEnums.bot_name)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    mailing_data = data.get(FormEnums.content_plan_mailing)
    mailing = MailingPost(**json.loads(mailing_data))

    now = datetime.datetime.strptime(mailing.scheduled_at, '%Y-%m-%d %H:%M:%S%z')
    temporary_date = TemporaryDate(year=now.year, month=now.month, day=now.day)
    user_locale = await get_user_locale(call.from_user.id)

    start_date, end_date = get_dates_posts(date=now, timezone=str(bot_settings.timezone))
    mailings = await GetAllMailingByBotIdQuery().get_scheduled_mailings_by_date_and_ids(
        bot_ids=[bot_id],
        start_date=start_date,
        end_date=end_date,
        session=session,
        limit=40
    )
    represent_date = format_datetime(now, format='d MMMM Y', locale=Locale(user_locale))
    times = [mailing.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).strftime("%H:%M")
             for mailing in mailings]

    await call.message.edit_text(
        text=ButtonMessageSchedule.reply_text.render(
            date=represent_date,
            bot_name=bot_name,
            has_scheduled_mailings=len(mailings) > 0,
            count_scheduled_mailings=len(mailings),
            times='\n'.join(times)
        ),
        reply_markup=content_plan_mailing_schedule_markup(
            temporary_date=temporary_date,
            action=BotAction.CONTENT_PLAN_MAILING_CALENDAR,
            user_locale=user_locale
        )
    )

    await state.update_data(temporary_post_date=json.dumps(temporary_date.__dict__))


@router.callback_query(F.data == "content_plan_offer_delete_mailing")
async def callback_content_plan_offer_delete_mailing(
        call: CallbackQuery,
        state: FSMContext,
        bot: Bot
):
    data = await state.get_data()
    revealing_message = data.get(FormEnums.revealing_message)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=revealing_message,
        post_system_id=media_group_post_system_id
    )

    await call.message.edit_text(
        text=BaseMessages.offer_delete_mailing.value,
        reply_markup=content_plan_offer_delete_mailing_markup()
    )


@router.callback_query(F.data == "content_plan_offer_start_mailing")
async def callback_content_plan_offer_start_mailing(
        call: CallbackQuery,
        state: FSMContext,
        bot: Bot
):
    data = await state.get_data()
    revealing_message = data.get(FormEnums.revealing_message)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=revealing_message,
        post_system_id=media_group_post_system_id
    )

    await call.message.edit_text(
        text=BaseMessages.offer_start_mailing.value,
        reply_markup=content_plan_offer_start_mailing_markup()
    )


@router.callback_query(F.data == "content_plan_approve_delete_mailing")
async def callback_content_plan_approve_delete_mailing(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    mailing_data = data.get(FormEnums.content_plan_mailing)
    mailing = MailingPost(**json.loads(mailing_data))

    await DeleteMailingService().handle(
        mailing_id=mailing.id,
        bot_id=bot_id,
        session=session
    )
    if mailing.schedule_task_id:
        await DeleteTaskService().delete(
            id_=str(mailing.schedule_task_id),
            session=session
        )
    await state.update_data({FormEnums.content_plan_mailing: None})
    await call.answer(text=BaseMessages.mailing_deleted.value)

    await callback_content_plan_mailing(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "content_plan_approve_start_mailing")
async def callback_content_plan_approve_start_mailing(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    mailing_data = data.get(FormEnums.content_plan_mailing)
    mailing = MailingPost(**json.loads(mailing_data))
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_name = data.get(FormEnums.bot_name)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    bot_id = data.get(FormEnums.bot_uuid)
    user_locale = await get_user_locale(str(call.from_user.id))
    represent_date = format_datetime(
        datetime.datetime.now(ZoneInfo(bot_settings.timezone)),
        format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale)
    )

    if bot_settings.global_bot_task_action_id:
        return await call.message.answer(
            text=mailing_error_message(
                id_=mailing.id,
                bot_name=bot_name,
                bot_task_action_type=bot_settings.bot_task_action_type,
                represent_date=represent_date
            ),
            reply_markup=close_button()
        )

    mailing.set_scheduled()
    is_updated = await UpdateMailingPostService().update(
        _id=mailing.id,
        bot_id=bot_id,
        post_data=mailing,
        session=session
    )
    if is_updated:
        await update_bot_global_actions_settings(
            mailing.schedule_task_id,
            UsersStateActions.MAILING,
            bot_unique_bot_id,
            session,
            shared_session,
            redis_storage
        )
        task_service = UpdateTaskService()
        task = UpdateTaskBase(id=str(mailing.schedule_task_id))
        new_data = task.set_new_eta(
            eta=mailing.scheduled_at
        )
        updated = await task_service.update_specific_fields(
            id_=str(mailing.schedule_task_id),
            data=new_data,
            session=session
        )
        if updated:
            await process_tasks(str(mailing.schedule_task_id), str(mailing.schedule_task_id), session)

    datenow = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))
    temporary_date = TemporaryDate(year=datenow.year, month=datenow.month, day=datenow.day)
    await state.update_data({FormEnums.temporary_date: json.dumps(temporary_date.__dict__)})

    await call.answer(text=BaseMessages.mailing_started.value)
    await callback_content_plan_mailing(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "content_plan_offer_mailing_duplicate")
async def callback_content_plan_mailing_duplicate(
        call: CallbackQuery,
        state: FSMContext,
        shared_session: AsyncSession,
        bot: Bot
):
    data = await state.get_data()

    revealing_message = data.get(FormEnums.revealing_message)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=revealing_message,
        post_system_id=media_group_post_system_id
    )
    bots = await GetAllBotsByUserIdQuery().handle(user_id=str(call.from_user.id), session=shared_session)

    if len(bots) == 1:
        current_bot = bots[0]
        if current_bot.user_id != call.from_user.id:
            owner = await GetUserByUserIdQuery().handle(user_id=current_bot.user_id, session=shared_session)
            owner_name = owner.username if owner.username else owner.first_name
        else:
            owner_name = call.from_user.username if call.from_user.username else call.from_user.first_name

        await state.update_data(
            {
                FormEnums.bot_uuid: str(current_bot.id),
                FormEnums.bot_index: str(0),
                FormEnums.bot_name: current_bot.name,
                FormEnums.bot_token: current_bot.token,
                FormEnums.bot_unique_bot_id: current_bot.unique_bot_id,
                FormEnums.created_at: str(current_bot.created_at),
                FormEnums.owner_id: str(current_bot.user_id),
                FormEnums.owner_name: str(owner_name)
            }
        )

        await callback_content_plan_mailing_duplicate(call=call, state=state, bot=bot)
    else:
        total_items = len(bots)
        end_index = min(settings.PAGINATION_ITEMS_PER_PAGE, total_items)
        await call.message.edit_text(
            text=BaseMessages.choice_bots.value,
            reply_markup=choice_bot_for_event_markup(
                bots=bots[:end_index],
                current_page=0,
                total_items=total_items,
                start_index=0,
                end_index=end_index
            )
        )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CONTENT_PLAN_SET_BOT))
async def command_new_event_handler(
        call: CallbackQuery,
        callback_data: AutoAcceptableCD,
        state: FSMContext,
        bot: Bot,
        shared_session: AsyncSession
):
    current_bot = await GetBotByIdAndUserIdQuery().handle(
        bot_id=str(callback_data.uuid),
        user_id=str(call.from_user.id),
        session=shared_session
    )
    if not current_bot:
        return

    if current_bot.user_id != call.from_user.id:
        owner = await GetUserByUserIdQuery().handle(user_id=current_bot.user_id, session=shared_session)
        owner_name = owner.username if owner.username else owner.first_name
    else:
        owner_name = call.from_user.username if call.from_user.username else call.from_user.first_name

    await state.update_data(
        {
            FormEnums.bot_uuid: str(current_bot.id),
            FormEnums.bot_index: str(callback_data.index),
            FormEnums.bot_name: current_bot.name,
            FormEnums.bot_token: current_bot.token,
            FormEnums.bot_unique_bot_id: current_bot.unique_bot_id,
            FormEnums.created_at: str(current_bot.created_at),
            FormEnums.owner_id: str(current_bot.user_id),
            FormEnums.owner_name: str(owner_name)
        }
    )

    await callback_content_plan_mailing_duplicate(call=call, state=state, bot=bot)


@router.callback_query(F.data == "content_plan_mailing_duplicate")
async def callback_content_plan_mailing_duplicate(
        call: CallbackQuery,
        state: FSMContext,
        bot: Bot
):
    data = await state.get_data()

    mailing_data = data.get(FormEnums.content_plan_mailing)
    mailing = MailingPost(**json.loads(mailing_data))

    revealing_message = data.get(FormEnums.revealing_message)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=revealing_message,
        post_system_id=media_group_post_system_id
    )

    post = MailingPost(
        text=mailing.text,
        html_text=mailing.html_text,
        md_text=mailing.md_text,
        media_url=mailing.media_url,
        file_id=mailing.file_id,
        format=mailing.format,
        options=mailing.options,
        first_name=mailing.first_name,
        last_name=mailing.last_name,
        phone_number=mailing.phone_number,
        vcard=mailing.vcard,
        buttons_url=mailing.buttons_url,
        preview=mailing.preview,
        media_group_data=mailing.media_group_data,
        parse_mode=ParseMode.HTML.value
    )
    from core.main.callback_buttons_mailing import edit_post_markup as edit_markup
    await call.message.delete()
    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=call.message,
        reply_markup=edit_markup(
            post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode
    )
    await state.update_data({
        FormEnums.mailing_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id,
        FormEnums.media_group_post_system_id: post.system_id
    })


@router.callback_query(F.data == "content_plan_mailing_edit")
async def callback_content_plan_mailing_edit(
        call: CallbackQuery,
        state: FSMContext,
        bot: Bot
):
    data = await state.get_data()

    mailing_data = data.get(FormEnums.content_plan_mailing)
    mailing = MailingPost(**json.loads(mailing_data))

    revealing_message = data.get(FormEnums.revealing_message)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=revealing_message,
        post_system_id=media_group_post_system_id
    )

    mailing.edit = True
    from core.main.callback_buttons_mailing import edit_post_markup as edit_markup
    await call.message.delete()
    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=call.message,
        reply_markup=edit_markup(
            post=mailing
        ),
        post=mailing,
        disable_web_preview=mailing.preview,
        parse_mode=mailing.parse_mode
    )
    await state.update_data({
        FormEnums.mailing_post: json.dumps(mailing.to_dict()),
        FormEnums.revealing_message: msg.message_id,
        FormEnums.media_group_post_system_id: mailing.system_id
    })


@router.callback_query(F.data == "content_plan_cancel_edit_mailing")
async def callback_content_plan_cancel_edit_mailing(
        call: CallbackQuery,
        state: FSMContext,
        bot: Bot
):
    data = await state.get_data()

    mailing_data = data.get(FormEnums.content_plan_mailing)
    mailing = MailingPost(**json.loads(mailing_data))

    revealing_message = data.get(FormEnums.revealing_message)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await call.answer(text=BaseMessages.updating_mailing_canceled.value)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=revealing_message,
        post_system_id=media_group_post_system_id
    )

    user_locale = await get_user_locale(call.from_user.id)
    scheduled_at = datetime.datetime.strptime(mailing.scheduled_at, '%Y-%m-%d %H:%M:%S%z')
    represent_date = format_datetime(scheduled_at, format="HH:mm, d MMM Y", locale=Locale(user_locale))

    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=call.message,
        reply_markup=buttons_url_markup(
            post=mailing
        ),
        post=mailing,
        disable_web_preview=mailing.preview,
        parse_mode=mailing.parse_mode,
        skip_album=True
    )

    await call.message.answer(
        text=BaseMessages.mailing_above_this_message.value,
        reply_markup=content_plan_mailing_view_menu_markup(
            mailing=mailing,
            represent_date=represent_date
        )
    )

    await state.update_data({
        FormEnums.revealing_message: msg.message_id if msg else None,
        FormEnums.media_group_post_system_id: mailing.system_id,
        FormEnums.mailing_post: None
    })


@router.callback_query(F.data == "content_plan_save_mailing")
async def callback_content_plan_save_mailing(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        bot: Bot
):
    data = await state.get_data()

    bot_id = data.get(FormEnums.bot_uuid)
    mailing_data = data.get(FormEnums.mailing_post)
    mailing = MailingPost(**json.loads(mailing_data))
    mailing_from_db = await GetMailingByIdQuery().handle(
        id_=str(mailing.id),
        session=session
    )
    revealing_message = data.get(FormEnums.revealing_message)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await call.answer(text=BaseMessages.edit_mailing_success.value)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=revealing_message,
        post_system_id=media_group_post_system_id
    )
    await handle_file_id_proxy(
        mailing,
        mailing_from_db,
        bot
    )
    await UpdateMailingPostService().update(
        _id=mailing.id,
        bot_id=bot_id,
        post_data=mailing,
        session=session
    )
    await state.update_data({
        FormEnums.content_plan_mailing: json.dumps(mailing.to_dict(), cls=DateTimeEncoder),
        FormEnums.mailing_post: None
    })

    await callback_content_plan_mailing_view_menu(call=call, state=state, bot=bot)


@router.callback_query(CalendarCD.filter(F.action == BotAction.CONTENT_PLAN_MAILING_CALENDAR))
async def callback_content_plan_mailing_calendar(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        callback_data: CalendarCD,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_name = data.get(FormEnums.bot_name)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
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
            text=BaseMessages.mailing_cant_be_planned_on_past.value,
            show_alert=True
        )
    temporary_date = TemporaryDate(year=current_date.year, month=current_date.month, day=current_date.day)
    user_locale = await get_user_locale(call.from_user.id)

    if callback_data.act == "IGNORE":
        await call.answer(cache_time=0)

    if callback_data.act == "DAY":
        try:
            start_date, end_date = get_dates_posts(date=current_date, timezone=str(bot_settings.timezone))
            mailings = await GetAllMailingByBotIdQuery().get_scheduled_mailings_by_date_and_ids(
                bot_ids=[bot_id],
                start_date=start_date,
                end_date=end_date,
                session=session,
                limit=40
            )
            represent_date = format_datetime(current_date, format='d MMMM Y', locale=Locale(user_locale))
            times = [mailing.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).strftime("%H:%M")
                     for mailing in mailings]

            await call.message.edit_text(
                text=ButtonMessageSchedule.reply_text.render(
                    date=represent_date,
                    bot_name=bot_name,
                    has_scheduled_mailings=len(mailings) > 0,
                    count_scheduled_mailings=len(mailings),
                    times='\n'.join(times)
                ),
                reply_markup=content_plan_mailing_schedule_markup(
                    temporary_date=temporary_date,
                    action=BotAction.CONTENT_PLAN_MAILING_CALENDAR,
                    user_locale=user_locale,
                    expand=callback_data.expand
                )
            )
        except:  # noqa
            await call.answer(cache_time=0)

    await state.update_data(temporary_post_date=json.dumps(
        TemporaryDate(year=callback_data.year, month=callback_data.month, day=callback_data.day).__dict__)
    )