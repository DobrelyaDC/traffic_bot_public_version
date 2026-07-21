import datetime
import json
import re
from zoneinfo import ZoneInfo

from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from asgiref.sync import sync_to_async
from babel.core import Locale
from babel.dates import format_datetime
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.command.bots.update_bot_settings import UpdateSettingService
from application.services.command.cleaning.create_cleaning import CreateCleaningService
from application.services.command.tasks.create_task import CreateTaskService
from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.bots.get_bots_by_id import GetAllBotsByUserIdQuery
from application.services.query.cleaning.get_cleaning import GetAllCleaningByBotIdQuery
from core.child.tasks import process_tasks
from core.child.tools import get_bot_settings_with_connections, get_user_locale, clear_bot_active_global_task_state, \
    BotSettings, update_bot_settings_in_cache, clear_messages_from_bot, get_bot_subscription_status
from core.main.actions_messages import cleaning_error_message
from core.main.buttons import ButtonCleaningMainMenu, ButtonCleaningSchedule, ButtonEveryday, ButtonEveryOtherDay
from core.main.callback_buttons import AutoAcceptableCD, BotAction, TemporaryDate, CalendarCD, back_to_markup, \
    ApprovePostCD, close_button
from core.main.callback_buttons_cleaning import cleaning_main_menu_markup, create_task_cleaning_markup, \
    pre_build_cleaning_markup, cleaning_copy_to_bots_markup, cleaning_ready_markup, cleaning_scheduled_markup, \
    cleaning_scheduled_ready_markup, regular_scheduled_ready_markup, set_interval_regular_cleaning_markup, \
    regular_cleaning_menu_markup, offer_cleaning_delete_regular_time_markup
from core.main.forms import Form
from core.main.message_bank import BaseMessages
from core.main.services import update_bot_global_actions_settings
from core.main.tools import CleaningEnums, FormEnums, RegularCleaningEnums, Cleaning, get_dates_posts, \
    get_cleaning_history, get_closest_date, ScheduleTimeEnums
from domain.users_state.enums import UsersStateActions
from huey_app import huey_app
from infrastructure.services.redis_cache import RedisCacheRepository

router = Router(name="router_cleaning")


@router.callback_query(F.data == "main_cleaning_window")
async def callback_main_cleaning_window(call: CallbackQuery, state: FSMContext,
                                        redis_storage: RedisCacheRepository,
                                        session: AsyncSession,
                                        shared_session: AsyncSession):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    utc_now = datetime.datetime.now(ZoneInfo(bot_settings.timezone))
    start_date, end_date = get_dates_posts(date=utc_now, timezone=bot_settings.timezone)

    cleanings = await GetAllCleaningByBotIdQuery().get_all_cleanings_by_date_and_ids(
        bot_ids=[bot_id],
        start_date=start_date,
        end_date=end_date,
        session=session,
        limit=40
    )
    cleanings_text = get_cleaning_history(cleanings=cleanings, tz_info=bot_settings.timezone)
    await state.update_data({FormEnums.type_cleaning: CleaningEnums.global_cleaning,
                             FormEnums.regular_cleaning: RegularCleaningEnums.every_day,
                             "bots_copy_cleaning": None})
    msg = call.message if isinstance(call, CallbackQuery) else call
    await msg.edit_text(
        text=ButtonCleaningMainMenu.reply_text.render(
            has_history=len(cleanings) > 0,
            represent_history=cleanings_text
        ),
        reply_markup=cleaning_main_menu_markup(
            regular_cleaning=bool(bot_settings.regular_cleaning_hour),
            cleaning_in_process=bool(
                bot_settings.global_bot_task_action_id
                and bot_settings.bot_task_action_type == UsersStateActions.CLEANING
            )
        )
    )


async def message_main_cleaning_window(message: Message, state: FSMContext,
                                       redis_storage: RedisCacheRepository,
                                       session: AsyncSession,
                                       shared_session: AsyncSession):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    utc_now = datetime.datetime.now(ZoneInfo(bot_settings.timezone))
    start_date, end_date = get_dates_posts(date=utc_now, timezone=str(bot_settings.timezone))

    cleanings = await GetAllCleaningByBotIdQuery().get_all_cleanings_by_date_and_ids(
        bot_ids=[bot_id],
        start_date=start_date,
        end_date=end_date,
        session=session,
        limit=40
    )
    cleanings_text = get_cleaning_history(cleanings=cleanings, tz_info=bot_settings.timezone)
    await state.update_data({FormEnums.type_cleaning: CleaningEnums.global_cleaning,
                             FormEnums.regular_cleaning: RegularCleaningEnums.every_day})
    await message.answer(
        text=ButtonCleaningMainMenu.reply_text.render(
            has_history=len(cleanings) > 0,
            represent_history=cleanings_text
        ),
        reply_markup=cleaning_main_menu_markup(
            regular_cleaning=bool(bot_settings.regular_cleaning_hour),
            cleaning_in_process=bool(
                bot_settings.global_bot_task_action_id
                and bot_settings.bot_task_action_type == UsersStateActions.CLEANING
            ))
    )


@router.callback_query(F.data == "create_task_cleaning")
async def callback_create_task_cleaning(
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
    if get_bot_subscription_status(bot_settings=bot_settings).cleaning is False:
        return await call.answer(
            text=BaseMessages.subscription_unavailable.value,
            show_alert=True
        )
    type_cleaning = data.get(FormEnums.type_cleaning)

    await call.message.edit_text(
        text=BaseMessages.type_of_cleanings.value,
        reply_markup=create_task_cleaning_markup(type_cleaning=type_cleaning)
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SET_TYPE_CLEANING))
async def message_select_cleaning_cleaning_timer(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    type_cleaning = data.get(FormEnums.type_cleaning)

    if type_cleaning != callback_data.index:
        type_cleaning = callback_data.index

        await state.update_data({FormEnums.type_cleaning: type_cleaning})

        await call.message.edit_reply_markup(
            reply_markup=create_task_cleaning_markup(type_cleaning=type_cleaning)
        )
    else:
        await call.answer(cache_time=0)


@router.callback_query(F.data == "offer_start_cleaning")
async def callback_offer_start_cleaning(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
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
        schedule_time_type=ScheduleTimeEnums.cleaning,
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

    await call.message.edit_text(
        text=BaseMessages.launch_cleaning_now_or_schedule.value,
        reply_markup=pre_build_cleaning_markup(schedule_toggle=bot_settings.schedule, schedule_pic=schedule_pic)
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHOICE_BOT_FOR_COPY_CLEANING))
async def message_cleaning_copy_to_bots(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    if get_bot_subscription_status(bot_settings).copy_cleaning is False:
        return await call.answer(
            text=BaseMessages.subscription_unavailable.value,
            show_alert=True
        )
    bots_copy_cleaning_data = data.get("bots_copy_cleaning")
    bots_copy_cleaning = json.loads(bots_copy_cleaning_data) if bots_copy_cleaning_data else None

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

    if bots_copy_cleaning is not None:
        if len(callback_data.index) > 1:
            if callback_data.index in bots_copy_cleaning:
                bots_copy_cleaning.remove(callback_data.index)
            else:
                bots_copy_cleaning.append(callback_data.index)
    else:
        bots_copy_cleaning = [callback_data.index] if len(callback_data.index) > 1 else []

    await state.update_data(bots_copy_cleaning=json.dumps(bots_copy_cleaning))

    await call.message.edit_text(
        text=BaseMessages.choice_copy_cleaning_bots.value,
        reply_markup=cleaning_copy_to_bots_markup(bots=bots, bots_copy=bots_copy_cleaning)
    )


@router.callback_query(F.data == "copy_cleaning_and_back_to_cleaning_post")
async def callback_copy_cleaning_and_back_to_cleaning_post(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bots_copy_cleaning_data = data.get("bots_copy_cleaning")
    bots_copy_cleaning = json.loads(bots_copy_cleaning_data)
    if bots_copy_cleaning:
        if len(bots_copy_cleaning) > 0:
            await call.answer(text=BaseMessages.success_copy_cleaning.value)

    await callback_create_task_cleaning(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "approve_cleaning_ready")
async def callback_approve_cleaning_ready(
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

    if bot_settings.safe_mode:
        await call.message.edit_text(
            text=BaseMessages.approve_launch_cleaning.value,
            reply_markup=cleaning_ready_markup()
        )
    else:
        await callback_launch_task_cleaning(
            call=call,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )


@router.callback_query(F.data == "launch_task_cleaning")
async def callback_launch_task_cleaning(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_uuid = data.get(FormEnums.bot_uuid)
    bot_token = data.get(FormEnums.bot_token)
    bot_name = data.get(FormEnums.bot_name)
    bots_copy_cleaning_data = data.get("bots_copy_cleaning")
    bots_copy_cleaning = None
    if bots_copy_cleaning_data:
        bots_copy_cleaning = json.loads(bots_copy_cleaning_data)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    type_cleaning = data.get(FormEnums.type_cleaning)
    cleaning = Cleaning(
        bot_id=bot_uuid,
        cleaning_type=type_cleaning,
        copy_cleaning_bot_ids=bots_copy_cleaning
    )
    user_locale = await get_user_locale(str(call.from_user.id))
    utc_now = datetime.datetime.now(ZoneInfo('UTC'))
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

    cleaning.set_scheduled(utc_now)
    cleaning.generate_schedule_task_id()
    cleaning_service = CreateCleaningService()
    is_created = await cleaning_service.handle(
        **cleaning.to_dict(),
        session=session
    )
    if is_created:
        await update_bot_global_actions_settings(
            cleaning.schedule_task_id,
            UsersStateActions.CLEANING,
            bot_unique_bot_id,
            session,
            shared_session,
            redis_storage
        )

        task = await CreateTaskService().handle(
            id_=str(cleaning.schedule_task_id),
            task_type='global_bot_task_action',
            eta=utc_now,
            expire=utc_now + datetime.timedelta(days=5),
            submitted_kwargs={
                "cleaning_id": str(cleaning.id),
                "task_id": str(cleaning.schedule_task_id),
                "bot_token": bot_token,
                "bot_id": str(bot_unique_bot_id),
                "user_id": call.from_user.id,
                "action": UsersStateActions.CLEANING.value,
                "bot_name": bot_name
            },
            session=session
        )
        if task:
            await process_tasks(str(cleaning.schedule_task_id), str(cleaning.schedule_task_id), session)
            await call.answer(
                text=BaseMessages.cleaning_started_answer.value,
                show_alert=True
            )
            await callback_main_cleaning_window(
                call=call,
                state=state,
                redis_storage=redis_storage,
                session=session,
                shared_session=shared_session
            )
            await state.set_state(None)
            await state.update_data(bots_copy_cleaning=None)


@router.callback_query(F.data == "cleaning_schedule")
async def callback_cleaning_schedule(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    await state.set_state(Form.wait_schedule_time)
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_name = data.get(FormEnums.bot_name)
    bot_settings = await get_bot_settings_with_connections(bot_unique_bot_id)
    now = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))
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
        reply_markup=cleaning_scheduled_markup(
            year=now.year,
            month=now.month,
            day=now.day,
            action=BotAction.CLEANING_CALENDAR,
            user_locale=user_locale
        )
    )

    temporary_date = TemporaryDate(year=now.year, month=now.month, day=now.day)
    await state.update_data(temporary_post_date=json.dumps(temporary_date.__dict__))


@router.callback_query(CalendarCD.filter(F.action == BotAction.CLEANING_CALENDAR))
async def callback_cleaning_calendar(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: CalendarCD,
        session: AsyncSession
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_name = data.get(FormEnums.bot_name)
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
            text=BaseMessages.cleaning_cant_be_planned_on_past.value,
            show_alert=True
        )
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
                reply_markup=cleaning_scheduled_markup(
                    year=callback_data.year,
                    month=callback_data.month,
                    day=callback_data.day,
                    action=BotAction.CLEANING_CALENDAR,
                    expand=callback_data.expand,
                    user_locale=user_locale
                )
            )
        except:  # noqa
            await call.answer(cache_time=0)

    await state.update_data(temporary_post_date=json.dumps(
        TemporaryDate(year=callback_data.year, month=callback_data.month, day=callback_data.day).__dict__)
    )


@router.message(Form.wait_schedule_time)
async def message_post_wait_schedule_time(
        message: Message,
        state: FSMContext,
        session: AsyncSession,
        bot: Bot,
        redis_storage: RedisCacheRepository,
        shared_session: AsyncSession
):
    data = await state.get_data()
    temporary_post_date = data.get("temporary_post_date")
    post_date_dict = json.loads(temporary_post_date)
    date = TemporaryDate(**post_date_dict)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await get_bot_settings_with_connections(bot_unique_bot_id)
    user_locale = await get_user_locale(message.chat.id)

    def parse_date(input_str):
        """ Parse str date with defaults into datetime. Example:
            "18"
            "18 01"
            "18 01 16"
            "18 01 16 8"
            "18 01 16 8 2023"
            "18:01"
            "18:01 16"
            "18:01 16 8"
            "18:01 16 8 2023"
            "18:01 16."
            "18:01 16.8"
            "18:01 16.8.2023"
            "18 01 16."
            "18 01 16.8"
            "18 01 16.8.2023"
        """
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
                    text=BaseMessages.cleaning_offer_schedule.format(represent_date=represent_date),
                    reply_markup=cleaning_scheduled_ready_markup(
                        hour=parsed_datetime.hour,
                        minute=parsed_datetime.minute,
                        second=parsed_datetime.second,
                        year=parsed_datetime.year,
                        month=parsed_datetime.month,
                        day=parsed_datetime.day
                    )
                )
            else:
                await approve_cleaning_schedule(
                    call=message,
                    callback_data=ApprovePostCD(
                        action=BotAction.APPROVE_SCHEDULED_CLEANING,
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
                reply_markup=back_to_markup("offer_start_cleaning")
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
                    reply_markup=back_to_markup("offer_start_cleaning")
                )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_time.value,
                reply_markup=back_to_markup("offer_start_cleaning")
            )


@router.callback_query(ApprovePostCD.filter(F.action == BotAction.APPROVE_SCHEDULED_CLEANING))
async def approve_cleaning_schedule(
        call: CallbackQuery,
        callback_data: ApprovePostCD,
        bot: Bot,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_token = data.get(FormEnums.bot_token)
    bot_uuid = data.get(FormEnums.bot_uuid)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    bots_copy_cleaning_data = data.get("bots_copy_cleaning")
    bots_copy_cleaning = None
    if bots_copy_cleaning_data:
        bots_copy_cleaning = json.loads(bots_copy_cleaning_data)
    bot_name = data.get(FormEnums.bot_name)
    type_cleaning = data.get(FormEnums.type_cleaning)
    cleaning = Cleaning(
        bot_id=bot_uuid,
        cleaning_type=type_cleaning,
        copy_cleaning_bot_ids=bots_copy_cleaning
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

    cleaning.set_scheduled(target_time.astimezone(ZoneInfo('UTC')) + datetime.timedelta(seconds=1))
    cleaning.generate_schedule_task_id()
    cleaning_service = CreateCleaningService()
    is_created = await cleaning_service.handle(
        **cleaning.to_dict(),
        session=session
    )

    if is_created:
        task = await CreateTaskService().handle(
            id_=str(cleaning.schedule_task_id),
            task_type='global_bot_task_action',
            eta=cleaning.scheduled_at,
            expire=cleaning.scheduled_at + datetime.timedelta(days=5),
            submitted_kwargs={
                "cleaning_id": str(cleaning.id),
                "task_id": str(cleaning.schedule_task_id),
                "bot_token": bot_token,
                "bot_id": str(bot_unique_bot_id),
                "user_id": call.from_user.id,
                "action": UsersStateActions.CLEANING.value,
                "bot_name": bot_name
            },
            session=session
        )
        if task:
            if isinstance(call, CallbackQuery):
                await call.answer(
                    text=BaseMessages.cleaning_scheduled_answer.format(
                        date=represent_date
                    ),
                    show_alert=True
                )
                await call.message.delete()
                await message_main_cleaning_window(
                    message=call.message,
                    state=state,
                    redis_storage=redis_storage,
                    session=session,
                    shared_session=shared_session
                )
            else:
                await call.answer(
                    text=BaseMessages.cleaning_scheduled_answer.format(
                        date=represent_date
                    ),
                    reply_markup=close_button()
                )
                await call.delete()
                await message_main_cleaning_window(
                    message=call,
                    state=state,
                    redis_storage=redis_storage,
                    session=session,
                    shared_session=shared_session
                )
            await state.set_state(None)
            await state.update_data(bots_copy_cleaning=None)


@router.callback_query(ApprovePostCD.filter(F.action == BotAction.APPROVE_SCHEDULED_REGULAR_CLEANING))
async def approve_approve_scheduled_regular_cleaning(
        call: CallbackQuery,
        callback_data: ApprovePostCD,
        bot: Bot,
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
    cleaning_type = data.get(FormEnums.type_cleaning)
    regular_cleaning = data.get(FormEnums.regular_cleaning)
    new_data = bot_settings.set_regular_cleaning(
        cleaning_type=cleaning_type,
        regular_cleaning_hour=callback_data.hour,
        regular_cleaning_minute=callback_data.minute,
        regular_cleaning_type=regular_cleaning
    )
    bot_settings = BotSettings(**bot_settings.model_dump())
    await UpdateSettingService().update_specific_fields(
        bot_id_=str(bot_settings.bot_id),
        data=new_data,
        session=session
    )
    await update_bot_settings_in_cache(
        bot_id=str(bot_unique_bot_id),
        bot_settings=bot_settings.to_dict(),
        redis_storage=redis_storage
    )
    if isinstance(call, CallbackQuery):
        await call.answer(
            text=BaseMessages.cleaning_regular_answer.value,
            show_alert=True
        )
        # await call.message.delete()
    else:
        await call.answer(
            text=BaseMessages.cleaning_regular_answer.value,
            reply_markup=close_button()
        )
        # await call.delete()

    revealing_message = data.get(FormEnums.revealing_message)
    if revealing_message:
        await clear_messages_from_bot(bot=bot, chat_id=str(call.from_user.id), messages_ids=[revealing_message])

    await callback_main_cleaning_window(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )
    await state.set_state(None)
    await state.update_data({
        "bots_copy_cleaning": None,
        FormEnums.revealing_message: None
    })


@router.callback_query(F.data == "regular_cleaning_menu")
async def callback_regular_cleaning_menu(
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
    if get_bot_subscription_status(bot_settings=bot_settings).auto_cleaning_delay is False:
        return await call.answer(
            text=BaseMessages.subscription_unavailable.value,
            show_alert=True
        )
    if bot_settings.regular_cleaning_hour:
        info_day = ButtonEveryday.text.value.lower() if\
            bot_settings.regular_cleaning_type == RegularCleaningEnums.every_day.value \
            else ButtonEveryOtherDay.text.value.lower()

        represent_date = datetime.datetime.now(tz=ZoneInfo('UTC')).replace(
            hour=int(bot_settings.regular_cleaning_hour),
            minute=int(bot_settings.regular_cleaning_minute)
        ).astimezone(
            ZoneInfo(bot_settings.timezone)
        ).strftime('%H:%M')
        return await call.message.edit_text(
            text=BaseMessages.current_settings_regular_cleaning.format(
                day=info_day,
                time=represent_date
            ),
            reply_markup=regular_cleaning_menu_markup()
        )

    await state.set_state(Form.wait_interval_regular_cleaning)
    regular_cleaning = data.get(FormEnums.regular_cleaning)
    if regular_cleaning is None:
        regular_cleaning = RegularCleaningEnums.every_day.value
        await state.update_data({FormEnums.regular_cleaning: regular_cleaning})
    await call.message.edit_text(
        text=BaseMessages.set_interval_regular_cleaning.value,
        reply_markup=set_interval_regular_cleaning_markup(regular_cleaning=regular_cleaning)
    )
    await state.update_data({
        FormEnums.revealing_message: call.message.message_id
    })


@router.callback_query(F.data == "cleaning_change_regular_time")
async def callback_cleaning_change_regular_time(
        call: CallbackQuery,
        state: FSMContext
):
    data = await state.get_data()
    await state.set_state(Form.wait_interval_regular_cleaning)
    regular_cleaning = data.get(FormEnums.regular_cleaning)
    if regular_cleaning is None:
        regular_cleaning = RegularCleaningEnums.every_day.value
        await state.update_data({FormEnums.regular_cleaning: regular_cleaning})
    await call.message.edit_text(
        text=BaseMessages.set_interval_regular_cleaning.value,
        reply_markup=set_interval_regular_cleaning_markup(regular_cleaning=regular_cleaning)
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SET_TYPE_REGULAR_CLEANING))
async def approve_toggle_regular_type_cleaning(
        call: CallbackQuery,
        callback_data: AutoAcceptableCD,
        state: FSMContext,
):
    data = await state.get_data()
    regular_cleaning = data.get(FormEnums.regular_cleaning)

    if regular_cleaning != callback_data.index:
        regular_cleaning = RegularCleaningEnums(callback_data.index)
        await state.update_data({FormEnums.regular_cleaning: regular_cleaning})
        await call.message.edit_reply_markup(
            reply_markup=set_interval_regular_cleaning_markup(regular_cleaning=regular_cleaning)
        )
    else:
        await call.answer(cache_time=0)


@router.message(Form.wait_interval_regular_cleaning)
async def message_wait_interval_regular_cleaning(
        message: Message,
        bot: Bot,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    regular_cleaning = data.get(FormEnums.regular_cleaning)
    bot_settings = await get_bot_settings_with_connections(bot_unique_bot_id)
    user_locale = await get_user_locale(message.chat.id)
    now = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))

    def parse_date(input_str):
        """ Parse str date with defaults into datetime. Example:
            "18"
            "18 01"
            "18 01 16"
            "18 01 16 8"
            "18 01 16 8 2023"
            "18:01"
            "18:01 16"
            "18:01 16 8"
            "18:01 16 8 2023"
            "18:01 16."
            "18:01 16.8"
            "18:01 16.8.2023"
            "18 01 16."
            "18 01 16.8"
            "18 01 16.8.2023"
        """
        pattern = re.compile(r'(\d{1,2})(?:[:. ]?(\d{1,2}))?(?:[:. ]?(\d{1,2}))?(?:[ .] ?(\d{1,2}))?(?:[ .] ?(\d{4}))?')

        match = pattern.match(input_str)

        if match:
            groups = match.groups()
            time_str = f"{groups[0]}:{groups[1]}" if groups[1] else f"{groups[0]}:00"

            datetime_str = f"{time_str}"
            return datetime.datetime.strptime(datetime_str, '%H:%M')
        raise ValueError('unparsed')

    try:
        parsed_datetime = parse_date(str(message.text))
        if parsed_datetime:
            represent_date = format_datetime(parsed_datetime, format='HH:mm',
                                             locale=Locale(user_locale))

            now = now.replace(hour=parsed_datetime.hour, minute=parsed_datetime.minute).astimezone(ZoneInfo('UTC'))
            if bot_settings.safe_mode:
                info_day = ButtonEveryday.text.value.lower() if regular_cleaning == RegularCleaningEnums.every_day.value \
                    else ButtonEveryOtherDay.text.value.lower()
                return await message.answer(
                    text=BaseMessages.regular_cleaning_offer_schedule.format(
                        day=info_day,
                        represent_date=represent_date
                    ),
                    reply_markup=regular_scheduled_ready_markup(
                        hour=now.hour,
                        minute=now.minute,
                        second=now.second,
                        year=now.year,
                        month=now.month,
                        day=now.day
                    )
                )
            else:
                await approve_approve_scheduled_regular_cleaning(
                    call=message,
                    callback_data=ApprovePostCD(
                        action=BotAction.APPROVE_SCHEDULED_REGULAR_CLEANING,
                        hour=now.hour,
                        minute=now.minute,
                        second=now.second,
                        year=now.year,
                        month=now.month,
                        day=now.day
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
                reply_markup=back_to_markup("regular_cleaning_menu")
            )
    except ValueError as e:
        if len(e.args) > 1:
            error_message, error_code = e.args

            if error_message == 'passed':
                now = datetime.datetime.now(ZoneInfo(bot_settings.timezone)).replace(tzinfo=None)
                represent_now = format_datetime(now, format='HH:mm', locale=Locale(user_locale))
                return message.answer(
                    text=BaseMessages.error_time_has_left.format(
                        error_code=error_code,
                        represent_now=represent_now
                    ),
                    reply_markup=back_to_markup("regular_cleaning_menu")
                )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_time.value,
                reply_markup=back_to_markup("regular_cleaning_menu")
            )


@router.callback_query(F.data == "stop_task_cleaning")
async def callback_stop_task_cleaning(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                      shared_session: AsyncSession,
                                      redis_storage: RedisCacheRepository):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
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
        utc_now = datetime.datetime.now(ZoneInfo(bot_settings.timezone))
        start_date, end_date = get_dates_posts(date=utc_now, timezone=str(bot_settings.timezone))

        cleanings = await GetAllCleaningByBotIdQuery().get_all_cleanings_by_date_and_ids(
            bot_ids=[bot_id],
            start_date=start_date,
            end_date=end_date,
            session=session,
            limit=40
        )
        cleanings_text = get_cleaning_history(cleanings=cleanings, tz_info=bot_settings.timezone)
        await call.message.edit_text(
            text=ButtonCleaningMainMenu.reply_text.render(
                has_history=len(cleanings) > 0,
                represent_history=cleanings_text
            ),
            reply_markup=cleaning_main_menu_markup(
                regular_cleaning=bool(bot_settings.regular_cleaning_hour),
                cleaning_in_process=False
            )
        )
    except:  # noqa
        await call.answer(cache_time=0)


@router.callback_query(F.data == "offer_cleaning_delete_regular_time")
async def callback_offer_cleaning_delete_regular_time(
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
    if bot_settings.safe_mode:
        await call.message.edit_text(
            text=BaseMessages.offer_delete_regular_cleaning.value,
            reply_markup=offer_cleaning_delete_regular_time_markup()
        )
    else:
        await callback_approve_delete_regular_time(
            call=call,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )


@router.callback_query(F.data == "approve_delete_regular_time")
async def callback_approve_delete_regular_time(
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
    new_data = bot_settings.clear_regular_cleaning()
    bot_settings = BotSettings(**bot_settings.model_dump())
    await UpdateSettingService().update_specific_fields(
        bot_id_=str(bot_settings.bot_id),
        data=new_data,
        session=session
    )
    await update_bot_settings_in_cache(
        bot_id=str(bot_unique_bot_id),
        bot_settings=bot_settings.to_dict(),
        redis_storage=redis_storage
    )
    await call.answer(BaseMessages.approve_delete_regular_cleaning.value)
    await callback_main_cleaning_window(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "cleaning_schedule_calendar")
async def callback_cleaning_schedule_calendar(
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
        represent_date = format_datetime(parsed_datetime, format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale))

        return await call.message.edit_text(
            text=BaseMessages.cleaning_offer_schedule.format(represent_date=represent_date),
            reply_markup=cleaning_scheduled_ready_markup(
                hour=parsed_datetime.hour,
                minute=parsed_datetime.minute,
                second=parsed_datetime.second,
                year=parsed_datetime.year,
                month=parsed_datetime.month,
                day=parsed_datetime.day
            )
        )
    else:
        await approve_cleaning_schedule(
            call=call,
            callback_data=ApprovePostCD(
                action=BotAction.APPROVE_SCHEDULED_CLEANING,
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