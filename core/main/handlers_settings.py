import functools
import re
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, LabeledPrice
from asgiref.sync import sync_to_async
from babel.core import Locale
from babel.dates import format_datetime
from motor.motor_asyncio import AsyncIOMotorClientSession
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.command.bots.update_bot_settings import UpdateSettingService
from application.services.command.orders.create_order import CryptomusService, CreateOrderService, LiqPayService
from application.services.command.users.update_user import UpdateUserService
from application.services.command.users.update_user_settings import UpdateUserSettingsService
from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.users.get_user import GetUserByUserIdQuery
from application.services.query.users.user_state import clear_bot_stats_from_cache
from application.services.query.users.get_user_settings import GetUserSettingsByIdQuery
from core.child.services.handle_payments import process_bot_settings
from core.child.tools import get_user_locale, update_bot_settings_in_cache, BotSettings, \
    get_formatted_last_bot_analyze_action_date, clear_bot_active_global_task_state, get_bot_subscription_status, \
    build_bot_settings_represent_date
from core.main import jinja_env
from core.main.actions_messages import analyze_error_message
from core.main.buttons import ButtonImport, ButtonChoiceSubscriptionType, ButtonSubscriptionPayment
from core.main.callback_buttons import back_to_markup, BotAction, AutoAcceptableCD, start_window_markup, close_button, \
    BotCD
from core.main.callback_buttons_settings import main_menu_settings_markup, settings_timezone_markup, \
    settings_setup_timezone_markup, settings_keyboard_markup, settings_notification_markup, settings_analysis_markup, \
    settings_confirm_analysis_markup, settings_confirm_clean_inactive_users_markup, settings_schedule_menu_markup, \
    settings_add_new_time_schedule_accept_markup, settings_schedule_remove_markup, interval_time_first_step_markup, \
    choice_schedule_weekday_markup, subscription_selection_markup, count_subscription_days_selection_markup, \
    offer_to_pay_subscription_markup, offer_pay_by_bonus_menu_markup, offer_pay_by_telegram_stars_menu_markup
from core.main.forms import Form
from core.main.message_bank import BaseMessages
from core.child.message_bank import BaseMessages as ChildBaseMessages
from core.main.services import update_bot_global_actions_settings
from core.main.tools import FormEnums, get_timezones_by_offset, HumanReadableData, get_validate_schedule, \
    ScheduleTimeEnums, convert_to_human_readable, HumanReadableAbbrData, set_new_sort_time_schedule, \
    schedule_validate_time, TimeConverterBuilder, HumanReadableDeclensionData, remove_line_schedule, \
    IndexScheduleTimeTypeMapper, BotActionTypeMapper, is_valid_email
from core.child.tasks import global_bot_task_action
from core_settings import settings
from domain.orders import PaymentSystemChoices, BaseOrder
from domain.settings import BotSubscriptionTypes, get_subscription_allowance, get_subscription_price
from domain.users_state.enums import UsersStateActions, UsersStateCollection
from domain.users_state.repositories import UsersStateRepository
from huey_app import huey_app
from infrastructure.services.redis_cache import RedisCacheRepository

router = Router(name="router_settings")


@router.callback_query(F.data == "main_settings_window")
async def callback_main_settings_window(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    created_at = data.get(FormEnums.created_at)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    datetime_created_at = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S.%f%z")
    user_locale = await get_user_locale(str(call.from_user.id))
    represent_date = f"{format_datetime(datetime_created_at, format='d MMMM Y', locale=Locale(user_locale))}"

    await call.message.edit_text(
        text=BaseMessages.main_settings_menu.format(created_at=represent_date),
        reply_markup=main_menu_settings_markup(safe_mode=bot_settings.safe_mode)
    )

    await state.update_data({
        FormEnums.schedule_weekday: 0,
        FormEnums.sublist_read_part: 0
    })


async def message_main_settings_window(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    created_at = data.get(FormEnums.created_at)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    datetime_created_at = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S.%f%z")
    user_locale = await get_user_locale(str(message.from_user.id))
    represent_date = f"{format_datetime(datetime_created_at, format='d MMMM Y', locale=Locale(user_locale))}"

    await message.answer(
        text=BaseMessages.main_settings_menu.format(created_at=represent_date),
        reply_markup=main_menu_settings_markup(safe_mode=bot_settings.safe_mode)
    )

    await state.update_data({
        FormEnums.schedule_weekday: 0,
        FormEnums.sublist_read_part: 0
    })


async def answer_main_settings_window(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    created_at = data.get(FormEnums.created_at)

    datetime_created_at = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S.%f%z")
    user_locale = await get_user_locale(str(call.from_user.id))
    represent_date = f"{format_datetime(datetime_created_at, format='d MMMM Y', locale=Locale(user_locale))}"

    await call.message.answer(
        text=BaseMessages.main_settings_menu.format(created_at=represent_date),
        reply_markup=main_menu_settings_markup(safe_mode=True)
    )


@router.callback_query(F.data == "subscription_selection")
async def callback_subscription_selection(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    user_locale = await get_user_locale(user_id=call.from_user.id)
    sub_allowance = get_bot_subscription_status(bot_settings)

    subscription_name = BotActionTypeMapper.bot_sub_types.get(
        bot_settings.subscription_type,
        BotActionTypeMapper.bot_sub_types[BotSubscriptionTypes.FREE]
    )

    subscription = True
    if sub_allowance.is_free:
        subscription_name = BotActionTypeMapper.bot_sub_types[BotSubscriptionTypes.FREE]
        subscription = False

    valid_until_subscription = '➖'
    if bot_settings.subscribe_until:
        valid_until_subscription, _ = await build_bot_settings_represent_date(
            bot_settings.subscribe_until,
            bot_settings.timezone,
            user_locale,
            format='EEEE, d MMMM Y, HH:mm'
        )

    edit_text = call.message.edit_text if isinstance(call, CallbackQuery) else call.answer
    return await edit_text(
        text=ButtonChoiceSubscriptionType.reply_text.render(
            subscription=subscription,
            subscription_name=subscription_name,
            valid_until=valid_until_subscription
        ),
        reply_markup=subscription_selection_markup(),
        disable_web_page_preview=True
    )


@router.callback_query(F.data == "toggle_safe_mode")
async def callback_toggle_safe_mode(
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
    new_data = bot_settings.toggle_safe_mode()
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

    await callback_main_settings_window(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "settings_timezone")
async def callback_settings_timezone(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_name = data.get(FormEnums.bot_name)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    try:
        await call.message.edit_text(
            text=jinja_env.get_template("settings_timezone.html").render(
                bot_name=bot_name,
                timezone=bot_settings.timezone
            ),
            reply_markup=settings_timezone_markup()
        )
    except:  # noqa
        await call.answer(cache_time=0)


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SETTINGS_SETUP_TIMEZONE))
async def callback_settings_setup_timezone(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    bot_name = data.get(FormEnums.bot_name)

    gmt_offset = int(callback_data.index)
    timezones = get_timezones_by_offset(gmt_offset)

    desired_timezone = ZoneInfo(timezones[0])
    current_date = datetime.now(desired_timezone)

    represent_gmt = str(gmt_offset) if gmt_offset < 0 else f'+{str(gmt_offset)}'
    represent_date = current_date.strftime(f'%H:%M %d.%m.%Y (GMT {represent_gmt})')

    if bot_name:
        await call.message.edit_text(
            text=jinja_env.get_template("settings_choice_timezone.html").render(
                bot_name=bot_name,
                date=represent_date
            ),
            reply_markup=settings_setup_timezone_markup(timezones=timezones)
        )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SETTINGS_APPROVE_TIMEZONE))
async def callback_settings_approve_timezone(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    await call.answer(text=BaseMessages.approve_timezone.value)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    new_data = bot_settings.set_timezone(callback_data.index)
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
    await callback_main_settings_window(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "settings_notification")
async def callback_settings_notification(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession,
        notification_dict: dict = None
):
    if notification_dict is None:
        data = await state.get_data()
        bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
        bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
            bot_id=str(bot_unique_bot_id),
            session=session,
            shared_session=shared_session
        )

        notification_dict = bot_settings.notification
    try:
        await call.message.edit_text(
            text=jinja_env.get_template("settings_notification.html").render(),
            reply_markup=settings_notification_markup(
                notification_info=notification_dict
            )
        )
    except:  # noqa
        await call.answer(cache_time=0)


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SETTINGS_CHANGE_NOTIFY_MESSAGE))
async def callback_settings_change_notify_message(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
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
    new_data = bot_settings.set_new_notifications(callback_data.index)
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

    await callback_settings_notification(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session,
        notification_dict=bot_settings.notification
    )


@router.callback_query(F.data == "settings_keyboard")
async def callback_settings_keyboard(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                     keyboard_dict: dict = None):
    if keyboard_dict is None:
        user_settings = await GetUserSettingsByIdQuery().handle(
            user_id=call.from_user.id,
            session=session,
            key='user_unique_id'
        )
        keyboard_dict = user_settings.keyboard

    await state.update_data(keyboard_dict=keyboard_dict)
    try:
        await call.message.edit_text(
            text=jinja_env.get_template("settings_keyboard.html").render(),
            reply_markup=settings_keyboard_markup(keyboard_dict=keyboard_dict)
        )
    except:  # noqa
        await call.answer(cache_time=0)


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SETTINGS_CHANGE_KEYBOARD))
async def callback_settings_change_keyboard(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    keyboard_dict = data.get("keyboard_dict", {})

    keyboard_dict[callback_data.index] = not keyboard_dict[callback_data.index]

    await callback_settings_keyboard(call=call, state=state, session=session, keyboard_dict=keyboard_dict)


@router.callback_query(F.data == "settings_save_keyboard")
async def callback_settings_save_keyboard(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    keyboard_dict = data.get("keyboard_dict", {})
    await UpdateUserSettingsService().update_specific_fields(
        user_id=call.from_user.id,
        update_user_fields={"keyboard": keyboard_dict},
        session=session
    )
    await call.message.delete()
    await call.message.answer(
        BaseMessages.approve_save_keyboard.value,
        reply_markup=start_window_markup(keyboard_dict=keyboard_dict)
    )
    await answer_main_settings_window(call=call, state=state)


@router.callback_query(F.data == "settings_analysis")
async def callback_settings_analysis(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                     shared_session: AsyncSession, redis_storage: RedisCacheRepository):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    user_locale = await get_user_locale(str(call.from_user.id))
    last_bot_analyze_action_date = await get_formatted_last_bot_analyze_action_date(
        bot_settings,
        user_locale
    )

    try:
        await call.message.edit_text(
            text=jinja_env.get_template("settings_analysis.html").render(
                last_analysis_date=last_bot_analyze_action_date
            ),
            reply_markup=settings_analysis_markup(analysis_in_process=bool(
                bot_settings.global_bot_task_action_id
                and bot_settings.bot_task_action_type == UsersStateActions.ANALYZE
            ))
        )
    except:  # noqa
        await call.answer(cache_time=0)


@router.callback_query(F.data == "settings_offer_start_analysis")
async def callback_settings_offer_start_analysis(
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

    if get_bot_subscription_status(bot_settings=bot_settings).bot_analyze is False:
        return await call.answer(
            text=BaseMessages.subscription_unavailable.value,
            show_alert=True
        )

    if bot_settings.safe_mode:
        await call.message.edit_text(
            text=BaseMessages.confirm_start_analysis.value,
            reply_markup=settings_confirm_analysis_markup()
        )
    else:
        await callback_settings_approve_analysis(
            call=call,
            state=state,
            session=session,
            shared_session=shared_session,
            redis_storage=redis_storage
        )


@router.callback_query(F.data == "settings_offer_clean_inactive_users")
async def callback_settings_offer_clean_inactive_users(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        mongo_session: AsyncIOMotorClientSession,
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
            text=BaseMessages.confirm_clean_inactive_users.value,
            reply_markup=settings_confirm_clean_inactive_users_markup()
        )
    else:
        await callback_settings_approve_clean_inactive_users(
            call=call,
            state=state,
            session=session,
            shared_session=shared_session,
            mongo_session=mongo_session,
            redis_storage=redis_storage
        )


@router.callback_query(F.data == "settings_approve_analysis")
async def callback_settings_approve_analysis(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                             shared_session: AsyncSession, redis_storage: RedisCacheRepository):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_token = data.get(FormEnums.bot_token)
    bot_name = data.get(FormEnums.bot_name)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    user_locale = await get_user_locale(str(call.from_user.id))
    represent_date, _ = await build_bot_settings_represent_date(
        bot_settings.last_bot_analyze_action_date,
        bot_settings.timezone,
        user_locale
    )
    new_task_id = str(uuid.uuid4())

    if bot_settings.global_bot_task_action_id:
        return await call.message.answer(
            text=analyze_error_message(
                id_=new_task_id,
                bot_name=bot_name,
                bot_task_action_type=bot_settings.bot_task_action_type,
                represent_date=represent_date
            ),
            reply_markup=close_button()
        )

    await update_bot_global_actions_settings(
        new_task_id,
        UsersStateActions.ANALYZE,
        bot_unique_bot_id,
        session,
        shared_session,
        redis_storage
    )
    await sync_to_async(
        functools.partial(
            global_bot_task_action,
            task_id=new_task_id,
            user_id=str(call.from_user.id),
            bot_token=bot_token,
            bot_id=bot_unique_bot_id,
            action=UsersStateActions.ANALYZE.value,
            bot_name=bot_name
        )
    )()
    await call.message.answer(
        text=ChildBaseMessages.analyze_started_text.format(
            bot_name=bot_name,
            analyze_id=new_task_id,
            date=represent_date
        ),
        reply_markup=close_button()
    )
    await callback_settings_analysis(call=call, state=state, session=session,
                                     shared_session=shared_session, redis_storage=redis_storage)


@router.callback_query(F.data == "settings_approve_clean_inactive_users")
async def callback_settings_approve_clean_inactive_users(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                                         shared_session: AsyncSession,
                                                         mongo_session: AsyncIOMotorClientSession,
                                                         redis_storage: RedisCacheRepository):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    user_stats_repo = UsersStateRepository(client=mongo_session.client, session=mongo_session)
    db = user_stats_repo.get_db()
    collection = await user_stats_repo.get_collection(
        db=db,
        collection_name=str(UsersStateCollection.BOT_REQUESTS.value)
    )
    result = await user_stats_repo.do_delete_many(
        collection=collection,
        search_data={
            "bot_id": str(bot_unique_bot_id),
            "is_active": False
        }
    )
    if result:
        deleted_count = result.deleted_count
        await clear_bot_stats_from_cache(
            redis_storage=redis_storage,
            bot_unique_bot_id=bot_unique_bot_id,
            deleted_count=deleted_count
        )
    await call.answer(text=BaseMessages.statistics_inactive_users_refreshed.value)
    await callback_settings_analysis(call=call, state=state, session=session,
                                     shared_session=shared_session, redis_storage=redis_storage)


@router.callback_query(F.data == "settings_stop_analysis")
async def callback_settings_stop_analysis(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                          shared_session: AsyncSession,
                                          redis_storage: RedisCacheRepository):
    # STOP THE TASK ANALYSIS
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    if await sync_to_async(huey_app.is_locked)(f'btsk:admin:{bot_unique_bot_id}'):
        return await call.answer(cache_time=0)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    bot_settings = BotSettings(**bot_settings.model_dump())
    new_data = bot_settings.set_bot_task_analyze_action_finished()

    user_locale = await get_user_locale(str(call.from_user.id))
    last_bot_analyze_action_date = await get_formatted_last_bot_analyze_action_date(
        bot_settings,
        user_locale
    )
    await clear_bot_active_global_task_state(
        bot_id=bot_unique_bot_id,
        task_id=bot_settings.global_bot_task_action_id
    )
    await redis_storage.hdel(
        huey_app.storage.result_key,
        f'{huey_app.name}.lock.btsk:{bot_unique_bot_id}'
    )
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

    try:
        await call.message.edit_text(
            text=jinja_env.get_template("settings_analysis.html").render(
                last_analysis_date=last_bot_analyze_action_date
            ),
            reply_markup=settings_analysis_markup(analysis_in_process=False)
        )
    except:  # noqa
        await call.answer(cache_time=0)


@router.callback_query(F.data == "in_developing")
async def callback_in_developing(call: CallbackQuery):
    await call.answer(text=BaseMessages.in_developing.value)


@router.callback_query(F.data == "settings_schedule")
async def callback_settings_schedule(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    schedule_weekday = data.get(FormEnums.schedule_weekday)
    sublist_read_part = data.get(FormEnums.sublist_read_part)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    builder = TimeConverterBuilder(
        bot_settings.schedule_data,
        default_timezone=ZoneInfo('UTC'),
        target_timezone=ZoneInfo(bot_settings.timezone)
    )
    converted_times = builder.build()

    schedule_dict = converted_times
    schedule_times: str = get_validate_schedule(data=schedule_dict, value=str(schedule_weekday))

    count_time = len(schedule_times.split(', '))
    chunk_size = 32
    total_pages = -(-count_time // chunk_size)

    if total_pages <= 1:
        sublist_read_part = 0

    if bot_settings.schedule:
        await call.message.edit_text(
            text=BaseMessages.settings_schedule_on_menu.format(
                weekday=HumanReadableData().days[schedule_weekday].lower()
            ),
            reply_markup=settings_schedule_menu_markup(
                schedule=bot_settings.schedule,
                schedule_times=schedule_times,
                schedule_weekday=schedule_weekday,
                read_part=sublist_read_part
            )
        )
    else:
        await call.message.edit_text(
            text=BaseMessages.settings_schedule_off_menu.value,
            reply_markup=settings_schedule_menu_markup(
                schedule=bot_settings.schedule,
                schedule_times=schedule_times,
                schedule_weekday=schedule_weekday,
                read_part=sublist_read_part
            )
        )

    await state.update_data({
        FormEnums.schedule_dict: schedule_dict,
        FormEnums.sublist_read_part: sublist_read_part
    })


@router.callback_query(F.data == "settings_schedule_toggle")
async def callback_settings_schedule_toggle(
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

    bot_settings.schedule = not bot_settings.schedule

    bot_settings = BotSettings(**bot_settings.model_dump())
    await UpdateSettingService().update_specific_fields(
        bot_id_=str(bot_settings.bot_id),
        data={"schedule": bot_settings.schedule},
        session=session
    )
    await update_bot_settings_in_cache(
        bot_id=str(bot_unique_bot_id),
        bot_settings=bot_settings.to_dict(),
        redis_storage=redis_storage
    )

    await callback_settings_schedule(
        call=call,
        state=state,
        session=session,
        shared_session=shared_session,
        redis_storage=redis_storage
    )


@router.callback_query(BotCD.filter(F.action == BotAction.CHOICE_SCHEDULE_WEEKDAY))
async def callback_choice_schedule_weekday(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: BotCD,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    schedule_weekday = data.get(FormEnums.schedule_weekday)

    if callback_data.index != schedule_weekday:
        await state.update_data({FormEnums.schedule_weekday: callback_data.index})
        await callback_settings_schedule(
            call=call,
            state=state,
            session=session,
            shared_session=shared_session,
            redis_storage=redis_storage
        )
    else:
        await call.answer(cache_time=0)


@router.callback_query(BotCD.filter(F.action == BotAction.CHOICE_TIME_SCHEDULE_WEEKDAY))
async def callback_choice_time_schedule_weekday(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: BotCD
):
    data = await state.get_data()

    schedule_weekday = data.get(FormEnums.schedule_weekday)

    data = await state.get_data()
    schedule_dict = data.get(FormEnums.schedule_dict)

    schedule: str = get_validate_schedule(data=schedule_dict, value=str(schedule_weekday))
    schedule_split = schedule.split(', ')

    time = schedule_split[callback_data.index]

    index_cleaning = time.find("!")
    index_pending_requests = time.find("#")

    if index_cleaning != -1:
        time = time.replace('!', '')
        schedule_time_type = ScheduleTimeEnums.cleaning
    elif index_pending_requests != -1:
        time = time.replace('#', '')
        schedule_time_type = ScheduleTimeEnums.pending_requests
    else:
        schedule_time_type = ScheduleTimeEnums.mailing

    await call.message.edit_text(
        text=BaseMessages.time_type_view.format(
            date=HumanReadableData().days[schedule_weekday].lower() + ', ' + time,
            time_type=IndexScheduleTimeTypeMapper().index_from_db_names.get(
                schedule_time_type,
                IndexScheduleTimeTypeMapper.index_from_db_names[ScheduleTimeEnums.mailing].lower()
            ).lower()
        ),
        reply_markup=choice_schedule_weekday_markup(
            schedule_time_type=schedule_time_type
        )
    )

    await state.update_data({FormEnums.schedule_day_index: callback_data.index})


@router.callback_query(F.data == "settings_add_new_time_schedule_accept")
async def callback_settings_add_new_time_schedule_accept(
        call: CallbackQuery,
        state: FSMContext
):
    schedule_time_type = ScheduleTimeEnums.mailing

    await state.set_state(Form.add_new_time_schedule)
    await call.message.edit_text(
        text=BaseMessages.send_format_time_schedule_accept.value,
        reply_markup=settings_add_new_time_schedule_accept_markup(schedule_time_type=schedule_time_type)
    )

    await state.update_data({FormEnums.schedule_time_type: schedule_time_type})


@router.message(Form.add_new_time_schedule)
async def message_add_new_time_schedule(
        message: Message,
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

    def parse_date(input_str):
        pattern = re.compile(r'(\d{1,2})(?:[:. ]?(\d{1,2}))?(?:[:. ]?(\d{1,2}))?(?:[ .] ?(\d{1,2}))?(?:[ .] ?(\d{4}))?')

        match = pattern.match(input_str)

        if match:
            groups = match.groups()
            time_str = f"{groups[0]}:{groups[1]}" if groups[1] else f"{groups[0]}:00"

            datetime_str = f"{time_str}"
            return datetime.strptime(datetime_str, '%H:%M')
        raise ValueError('unparsed')

    try:
        parsed_datetime = parse_date(str(message.text))
        current_datetime = datetime.now(tz=ZoneInfo(bot_settings.timezone)).replace(
            hour=parsed_datetime.hour,
            minute=parsed_datetime.minute,
            second=0,
            microsecond=0
        )

        represent_date = current_datetime.strftime('%H:%M')
        if parsed_datetime:
            schedule_dict = data.get(FormEnums.schedule_dict)
            schedule_weekday = data.get(FormEnums.schedule_weekday)
            schedule_time_type = data.get(FormEnums.schedule_time_type)
            sublist_read_part = data.get(FormEnums.sublist_read_part)

            if schedule_time_type == ScheduleTimeEnums.cleaning:
                represent_date += "!"
            elif schedule_time_type == ScheduleTimeEnums.pending_requests:
                represent_date += "#"
            else:
                pass

            schedule_dict = set_new_sort_time_schedule(
                schedule_text=schedule_dict,
                weekday=schedule_weekday,
                new_time=[represent_date]
            )
            builder = TimeConverterBuilder(
                schedule_dict,
                default_timezone=ZoneInfo(bot_settings.timezone),
                target_timezone=ZoneInfo('UTC')
            )
            converted_times = builder.build()

            bot_settings.schedule_data = converted_times
            bot_settings = BotSettings(**bot_settings.model_dump())
            await UpdateSettingService().update_specific_fields(
                bot_id_=str(bot_settings.bot_id),
                data={"schedule_data": bot_settings.schedule_data},
                session=session
            )
            await update_bot_settings_in_cache(
                bot_id=str(bot_unique_bot_id),
                bot_settings=bot_settings.to_dict(),
                redis_storage=redis_storage
            )

            schedule_times: str = get_validate_schedule(data=schedule_dict, value=str(schedule_weekday))
            await message.answer(
                text=BaseMessages.settings_schedule_on_menu.format(
                    weekday=HumanReadableData().days[schedule_weekday].lower()
                ),
                reply_markup=settings_schedule_menu_markup(
                    schedule=bot_settings.schedule,
                    schedule_times=schedule_times,
                    schedule_weekday=schedule_weekday,
                    read_part=sublist_read_part
                )
            )
            await state.update_data({FormEnums.schedule_dict: schedule_dict})

            await state.set_state(None)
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


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHANGE_TIME_TYPE_SCHEDULE))
async def callback_change_time_type_schedule(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    schedule_time_type = data.get(FormEnums.schedule_time_type)

    if schedule_time_type != callback_data.index:
        schedule_time_type = callback_data.index
        await state.update_data({FormEnums.schedule_time_type: schedule_time_type})

        await call.message.edit_reply_markup(
            reply_markup=settings_add_new_time_schedule_accept_markup(schedule_time_type=schedule_time_type)
        )
    else:
        await call.answer(cache_time=0)


@router.callback_query(F.data == "settings_schedule_export")
async def callback_settings_schedule_export(
        call: CallbackQuery,
        state: FSMContext
):
    data = await state.get_data()
    schedule_dict = data.get(FormEnums.schedule_dict)

    if schedule_dict is None or len(schedule_dict) <= 0:
        return await call.answer(
            text=BaseMessages.schedule_is_empty.value,
            show_alert=True
        )

    await call.answer(
        text=BaseMessages.schedule_exported.value,
        show_alert=True
    )

    schedule_text = convert_to_human_readable(schedule_text=schedule_dict)

    await call.message.answer(
        text=schedule_text
    )


@router.callback_query(F.data == "settings_schedule_import")
async def callback_settings_schedule_import(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text(
        text=ButtonImport.reply_text.render(),
        reply_markup=back_to_markup("settings_schedule")
    )

    await state.set_state(Form.import_schedule)


@router.message(Form.import_schedule)
async def message_import_schedule(message: Message, state: FSMContext, session: AsyncSession,
                                  redis_storage: RedisCacheRepository, shared_session: AsyncSession):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    schedule_weekday = data.get(FormEnums.schedule_weekday)
    sublist_read_part = data.get(FormEnums.sublist_read_part)
    schedule_dict = data.get(FormEnums.schedule_dict)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    message_text = message.text.strip().split('\n')
    error_message = BaseMessages.cant_handle_message_check_info.value
    error = True
    for i, day in enumerate(HumanReadableAbbrData().days):
        results = [string for string in message_text if f'{day.value}: ' in string]
        if results:
            for result in results:
                new_time = result.replace(f'{day.value}: ', '')
                times = new_time.split(', ')
                for time_ in times:
                    try:
                        new_time = schedule_validate_time(time_)
                    except:  # noqa
                        return await message.answer(
                            text=error_message,
                            reply_markup=back_to_markup("settings_schedule")
                        )
                    error = False
                    schedule_dict = set_new_sort_time_schedule(
                        schedule_text=schedule_dict,
                        weekday=str(i),
                        new_time=[new_time]
                    )
    if error:
        return await message.answer(
            text=error_message,
            reply_markup="settings_schedule"
        )
    builder = TimeConverterBuilder(
        schedule_dict,
        default_timezone=ZoneInfo(bot_settings.timezone),
        target_timezone=ZoneInfo('UTC')
    )
    converted_times = builder.build()

    bot_settings.schedule_data = converted_times
    bot_settings = BotSettings(**bot_settings.model_dump())
    await UpdateSettingService().update_specific_fields(
        bot_id_=str(bot_settings.bot_id),
        data={"schedule_data": bot_settings.schedule_data},
        session=session
    )
    await update_bot_settings_in_cache(
        bot_id=str(bot_unique_bot_id),
        bot_settings=bot_settings.to_dict(),
        redis_storage=redis_storage
    )

    schedule_times: str = get_validate_schedule(data=schedule_dict, value=str(schedule_weekday))

    await message.answer(
        text=BaseMessages.settings_schedule_on_menu.format(
            weekday=HumanReadableData().days[schedule_weekday].lower()
        ),
        reply_markup=settings_schedule_menu_markup(
            schedule=bot_settings.schedule,
            schedule_times=schedule_times,
            schedule_weekday=schedule_weekday,
            read_part=sublist_read_part
        )
    )

    await state.update_data({FormEnums.schedule_dict: schedule_dict})


@router.callback_query(F.data == "settings_schedule_remove")
async def callback_settings_schedule_remove(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    schedule_weekday = data.get(FormEnums.schedule_weekday)
    bot_name = data.get(FormEnums.bot_name)

    await call.message.edit_text(
        text=BaseMessages.clear_schedule.format(
            decweekday=HumanReadableDeclensionData().days[schedule_weekday].value.lower(),
            bot_name=bot_name
        ),
        reply_markup=settings_schedule_remove_markup()
    )


@router.callback_query(F.data == "settings_schedule_remove_line")
async def callback_remove_schedule_line_time(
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

    schedule_dict = data.get(FormEnums.schedule_dict)
    schedule_weekday = data.get(FormEnums.schedule_weekday)

    schedule_dict = remove_line_schedule(schedule_text=schedule_dict, weekday=str(schedule_weekday))

    builder = TimeConverterBuilder(
        schedule_dict,
        default_timezone=ZoneInfo(bot_settings.timezone),
        target_timezone=ZoneInfo('UTC')
    )
    converted_times = builder.build()

    bot_settings.schedule_data = converted_times
    bot_settings = BotSettings(**bot_settings.model_dump())
    await UpdateSettingService().update_specific_fields(
        bot_id_=str(bot_settings.bot_id),
        data={"schedule_data": bot_settings.schedule_data},
        session=session
    )
    await update_bot_settings_in_cache(
        bot_id=str(bot_unique_bot_id),
        bot_settings=bot_settings.to_dict(),
        redis_storage=redis_storage
    )

    await callback_settings_schedule(
        call=call,
        state=state,
        session=session,
        shared_session=shared_session,
        redis_storage=redis_storage
    )


async def get_body_add_tools(message: Message):
    try:
        datetime_str = schedule_validate_time(text=message.text)
        return datetime_str
    except:  # noqa
        await message.answer(
            text=BaseMessages.invalid_interval_time.value,
            reply_markup=back_to_markup("settings_schedule")
        )


@router.callback_query(F.data == "settings_schedule_interval")
async def callback_settings_schedule_interval(call: CallbackQuery, state: FSMContext):
    schedule_time_type = ScheduleTimeEnums.mailing

    await call.message.edit_text(
        text=BaseMessages.settings_schedule_interval.value,
        reply_markup=interval_time_first_step_markup(schedule_time_type=schedule_time_type)
    )
    await state.update_data({FormEnums.schedule_time_type: schedule_time_type})
    await state.set_state(Form.add_interval_time_first_step)


@router.message(Form.add_interval_time_first_step)
async def message_add_interval_time_first_step(message: Message, state: FSMContext):
    datetime_str = await get_body_add_tools(message=message)
    if datetime_str:
        await state.update_data({FormEnums.interval_time_first_step: datetime_str})
        await message.answer(
            text=BaseMessages.accept_schedule_interval_first_time.value,
            reply_markup=back_to_markup("settings_schedule")
        )

        await state.set_state(Form.add_interval_time_second_step)


@router.message(Form.add_interval_time_second_step)
async def message_add_interval_time_second_step(message: Message, state: FSMContext):
    data = await state.get_data()
    datetime_str = await get_body_add_tools(message=message)
    if datetime_str:
        interval_time_first_step = data.get(FormEnums.interval_time_first_step)
        datetime_first_step = datetime.strptime(interval_time_first_step, '%H:%M')
        datetime_second_step = datetime.strptime(datetime_str, '%H:%M')
        if datetime_second_step <= datetime_first_step:
            return await message.answer(
                text=BaseMessages.time_less_invalid_format.value,
                reply_markup=back_to_markup("settings_schedule")
            )

        await state.update_data({FormEnums.interval_time_second_step: datetime_str})
        await message.answer(
            text=BaseMessages.send_interval_time.value,
            reply_markup=back_to_markup("settings_schedule")
        )

        await state.set_state(Form.add_interval_time_third_step)


@router.message(Form.add_interval_time_third_step)
async def message_add_interval_time_third_step(
        message: Message,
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
    schedule_weekday = data.get(FormEnums.schedule_weekday)
    schedule_dict = data.get(FormEnums.schedule_dict)
    sublist_read_part = data.get(FormEnums.sublist_read_part)
    schedule_time_type = data.get(FormEnums.schedule_time_type)

    if message.text.isdigit() and int(message.text) > 2:
        interval = int(message.text)
        interval_time_first_step = data.get("interval_time_first_step")
        interval_time_second_step = data.get("interval_time_second_step")

        first_step_time = datetime.strptime(interval_time_first_step, "%H:%M")
        second_step_time = datetime.strptime(interval_time_second_step, "%H:%M")
        time_steps = []
        current_step_time = first_step_time
        while current_step_time <= second_step_time:
            if schedule_time_type == ScheduleTimeEnums.cleaning:
                extra = '!'
            elif schedule_time_type == ScheduleTimeEnums.pending_requests:
                extra = '#'
            else:
                extra = ''
            time_steps.append(current_step_time.strftime("%H:%M") + extra)
            current_step_time += timedelta(minutes=interval)

        schedule_dict: dict = set_new_sort_time_schedule(
            schedule_text=schedule_dict,
            weekday=schedule_weekday,
            new_time=time_steps
        )

        builder = TimeConverterBuilder(
            schedule_dict,
            default_timezone=ZoneInfo(bot_settings.timezone),
            target_timezone=ZoneInfo('UTC')
        )
        converted_times = builder.build()

        bot_settings.schedule_data = converted_times
        bot_settings = BotSettings(**bot_settings.model_dump())
        await UpdateSettingService().update_specific_fields(
            bot_id_=str(bot_settings.bot_id),
            data={"schedule_data": bot_settings.schedule_data},
            session=session
        )
        await update_bot_settings_in_cache(
            bot_id=str(bot_unique_bot_id),
            bot_settings=bot_settings.to_dict(),
            redis_storage=redis_storage
        )

        schedule_times: str = get_validate_schedule(data=schedule_dict, value=str(schedule_weekday))

        await message.answer(
            text=BaseMessages.settings_schedule_on_menu.format(
                weekday=HumanReadableData().days[schedule_weekday].lower()
            ),
            reply_markup=settings_schedule_menu_markup(
                schedule=bot_settings.schedule,
                schedule_times=schedule_times,
                schedule_weekday=schedule_weekday,
                read_part=sublist_read_part
            )
        )

        await state.update_data({
            FormEnums.schedule_dict: schedule_dict,
            FormEnums.interval_time_first_step: None,
            FormEnums.interval_time_second_step: None
        })
        await state.set_state(None)
    else:
        return await message.answer(
            text=BaseMessages.invalid_interval_minimum.value,
            reply_markup=back_to_markup("settings_schedule")
        )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHANGE_SCHEDULE_READ_PART))
async def callback_change_schedule_read_part(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository,
        callback_data: AutoAcceptableCD
):
    if callback_data.index == "IGNORE":
        await call.answer(cache_time=0)

    data = await state.get_data()
    sublist_read_part = data.get(FormEnums.sublist_read_part)
    schedule_weekday = data.get(FormEnums.schedule_weekday)
    schedule_dict = data.get(FormEnums.schedule_dict)

    schedule_times: str = get_validate_schedule(data=schedule_dict, value=str(schedule_weekday))

    count_time = len(schedule_times.split(', '))
    chunk_size = 32
    total_pages = -(-count_time // chunk_size)

    if total_pages <= 1:
        sublist_read_part = 0

    if callback_data.index == "LEFT":
        if sublist_read_part > 0:
            sublist_read_part -= 1
        else:
            sublist_read_part = total_pages - 1

    if callback_data.index == "RIGHT":
        if sublist_read_part + 1 < total_pages:
            sublist_read_part += 1
        else:
            sublist_read_part = 0

    await state.update_data({FormEnums.sublist_read_part: sublist_read_part})

    await callback_settings_schedule(
        call=call,
        state=state,
        session=session,
        shared_session=shared_session,
        redis_storage=redis_storage
    )


@router.callback_query(F.data == "settings_remove_time_index")
async def callback_settings_remove_time_index(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    schedule_dict = data.get(FormEnums.schedule_dict)
    schedule_weekday = data.get(FormEnums.schedule_weekday)
    schedule_day_index = data.get(FormEnums.schedule_day_index)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    schedule: str = get_validate_schedule(data=schedule_dict, value=str(schedule_weekday))
    schedule_split = schedule.split(', ')

    if len(schedule_split) > 1:
        schedule_split.pop(schedule_day_index)
        schedule_dict[str(schedule_weekday)] = ', '.join(schedule_split)
    else:
        schedule_dict.pop(str(schedule_weekday))

    builder = TimeConverterBuilder(
        schedule_dict,
        default_timezone=ZoneInfo(bot_settings.timezone),
        target_timezone=ZoneInfo('UTC')
    )
    converted_times = builder.build()

    bot_settings.schedule_data = converted_times

    bot_settings = BotSettings(**bot_settings.model_dump())
    await UpdateSettingService().update_specific_fields(
        bot_id_=str(bot_settings.bot_id),
        data={"schedule_data": bot_settings.schedule_data},
        session=session
    )
    await update_bot_settings_in_cache(
        bot_id=str(bot_unique_bot_id),
        bot_settings=bot_settings.to_dict(),
        redis_storage=redis_storage
    )

    await callback_settings_schedule(
        call=call,
        state=state,
        session=session,
        shared_session=shared_session,
        redis_storage=redis_storage
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SET_NEW_TIME_TYPE))
async def callback_set_new_time_type(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    schedule_dict = data.get(FormEnums.schedule_dict)
    schedule_weekday = data.get(FormEnums.schedule_weekday)
    schedule_day_index = data.get(FormEnums.schedule_day_index)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    schedule: str = get_validate_schedule(data=schedule_dict, value=str(schedule_weekday))
    schedule_split = schedule.split(', ')

    if ScheduleTimeEnums.cleaning == callback_data.index:
        if '!' not in schedule_split[schedule_day_index]:
            new_time = schedule_split[schedule_day_index]
            new_time = new_time.replace('!', '')
            new_time = new_time.replace('#', '')

            schedule_split[schedule_day_index] = new_time + '!'
            schedule_dict[str(schedule_weekday)] = ', '.join(schedule_split)
        else:
            return await call.answer(cache_time=0)
    elif ScheduleTimeEnums.pending_requests == callback_data.index:
        if '#' not in schedule_split[schedule_day_index]:
            new_time = schedule_split[schedule_day_index]
            new_time = new_time.replace('!', '')
            new_time = new_time.replace('#', '')

            schedule_split[schedule_day_index] = new_time + '#'
            schedule_dict[str(schedule_weekday)] = ', '.join(schedule_split)
        else:
            return await call.answer(cache_time=0)
    else:
        if '#' in schedule_split[schedule_day_index] or '!' in schedule_split[schedule_day_index]:
            new_time = schedule_split[schedule_day_index]
            new_time = new_time.replace('!', '')
            new_time = new_time.replace('#', '')

            schedule_split[schedule_day_index] = new_time
            schedule_dict[str(schedule_weekday)] = ', '.join(schedule_split)
        else:
            return await call.answer(cache_time=0)

    builder = TimeConverterBuilder(
        schedule_dict,
        default_timezone=ZoneInfo(bot_settings.timezone),
        target_timezone=ZoneInfo('UTC')
    )
    converted_times = builder.build()

    bot_settings.schedule_data = converted_times

    bot_settings = BotSettings(**bot_settings.model_dump())
    await UpdateSettingService().update_specific_fields(
        bot_id_=str(bot_settings.bot_id),
        data={"schedule_data": bot_settings.schedule_data},
        session=session
    )
    await update_bot_settings_in_cache(
        bot_id=str(bot_unique_bot_id),
        bot_settings=bot_settings.to_dict(),
        redis_storage=redis_storage
    )

    await state.update_data({FormEnums.schedule_dict: schedule_dict})

    await callback_choice_time_schedule_weekday(
        call=call,
        state=state,
        callback_data=BotCD(
            action=BotAction.CHOICE_SCHEDULE_WEEKDAY,
            index=schedule_day_index
        )
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHOICE_SUBSCRIPTION))
async def callback_choice_subscription(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD
):
    await state.update_data({FormEnums.choosen_subscription: callback_data.index})

    await callback_count_subscription_days_selection(call=call, state=state)


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHOICE_SUBSCRIPTION_DAYS))
async def callback_choice_subscription_days(
        call: CallbackQuery,
        state: FSMContext,
        shared_session: AsyncSession,
        callback_data: AutoAcceptableCD
):
    await state.update_data({FormEnums.choosen_subscription_days: callback_data.index})

    await callback_offer_to_pay_subscription(call=call, state=state, shared_session=shared_session)


@router.callback_query(F.data == "count_subscription_days_selection")
async def callback_count_subscription_days_selection(
        call: CallbackQuery,
        state: FSMContext
):
    data = await state.get_data()
    choosen_subscription = data.get(FormEnums.choosen_subscription)

    sub_allowance = get_subscription_allowance(
        BotSubscriptionTypes(choosen_subscription)
    )

    await call.message.edit_text(
        text=BaseMessages.offer_subscription_with_advice.format(
            subscription_name=BotActionTypeMapper.bot_sub_types[choosen_subscription]
        ),
        reply_markup=count_subscription_days_selection_markup(subscription_type=sub_allowance),
        disable_web_page_preview=True
    )


@router.callback_query(F.data == "offer_to_pay_subscription")
async def callback_offer_to_pay_subscription(
        call: CallbackQuery,
        state: FSMContext,
        shared_session: AsyncSession
):
    data = await state.get_data()
    owner_id = data.get(FormEnums.owner_id)
    bot_name = data.get(FormEnums.bot_name)
    bot_uuid = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    choosen_subscription = data.get(FormEnums.choosen_subscription)
    choosen_subscription_days = data.get(FormEnums.choosen_subscription_days)

    sub_allowance = get_subscription_allowance(
        BotSubscriptionTypes(choosen_subscription)
    )
    price = get_subscription_price(
        subscription_type=sub_allowance,
        days=int(choosen_subscription_days)
    )
    user = await GetUserByUserIdQuery().handle(
        user_id=owner_id,
        session=shared_session
    )
    user_locale = await get_user_locale(str(user.user_id))
    await state.update_data({FormEnums.user_bonus_balance: user.balance})
    email = '➖'
    if user.email:
        email = user.email

    cryptomus_order_id = str(uuid.uuid4())
    liqpay_order_id = str(uuid.uuid4())
    discount_percent = 0
    cryptomus_payment_link = await CryptomusService().handle(
        total_price=str(price),
        order_id=cryptomus_order_id,
        username=settings.MAIN_BOT_USERNAME,
        discount_percent=discount_percent
    )
    liqpay_link = await LiqPayService().handle(
        total_price=price,
        order_id=liqpay_order_id,
        username=settings.MAIN_BOT_USERNAME,
        chat_id=bot_unique_bot_id,
        discount_percent=discount_percent,
        description=bot_name,
        delivery_emails=[user.email] if (email and email != '➖') else [],
        language=user_locale,
        type_=BotActionTypeMapper.bot_sub_types[choosen_subscription]
    )
    await CreateOrderService().handle(
        id=cryptomus_order_id,
        total_price=price,
        user_id=str(call.from_user.id),
        session=shared_session,
        items_data={
            "bot_id": bot_uuid,
            "subscription_type": choosen_subscription,
            "bot_unique_id": bot_unique_bot_id
        },
        extend_days=int(choosen_subscription_days),
        bot_id=str(bot_uuid),
        payment_system=PaymentSystemChoices.CRYPTOMUS
    )
    await CreateOrderService().handle(
        id=liqpay_order_id,
        total_price=price,
        user_id=str(call.from_user.id),
        session=shared_session,
        items_data={
            "bot_id": bot_uuid,
            "subscription_type": choosen_subscription,
            "bot_unique_id": bot_unique_bot_id
        },
        extend_days=int(choosen_subscription_days),
        bot_id=str(bot_uuid),
        payment_system=PaymentSystemChoices.LIQPAY
    )
    edit_text = call.message.edit_text if isinstance(call, CallbackQuery) else call.answer
    await edit_text(
        text=BaseMessages.offer_subscription.format(
            bot_name=bot_name,
            subscription_name=BotActionTypeMapper.bot_sub_types[choosen_subscription],
            days_number=choosen_subscription_days,
            email=email,
            price=str(price)
        ),
        reply_markup=offer_to_pay_subscription_markup(
            cryptomus_payment_link=cryptomus_payment_link,
            liqpay_link=liqpay_link
        ),
        disable_web_page_preview=True
    )
    await state.set_state(None)


@router.callback_query(F.data == "offer_change_email")
async def callback_offer_change_email(
        call: CallbackQuery,
        state: FSMContext
):
    await state.set_state(Form.add_new_email)

    await call.message.edit_text(
        text=BaseMessages.input_email_for_check.value,
        reply_markup=back_to_markup('offer_to_pay_subscription')
    )


@router.message(Form.add_new_email, F.text)
async def message_add_new_email(message: Message, state: FSMContext, shared_session: AsyncSession):
    data = await state.get_data()
    owner_id = data.get(FormEnums.owner_id)

    if is_valid_email(message.text):
        update_service = UpdateUserService()
        await update_service.update_specific_fields(
            user_id=owner_id,
            session=shared_session,
            update_user_fields={
                "email": message.text
            }
        )
        await callback_offer_to_pay_subscription(call=message, state=state, shared_session=shared_session)
    else:
        await message.answer(
            text=BaseMessages.invalid_input_email.value,
            reply_markup=back_to_markup('offer_to_pay_subscription')
        )


@router.callback_query(F.data == "offer_pay_by_bonus")
async def callback_offer_pay_by_bonus(
        call: CallbackQuery,
        state: FSMContext
):
    data = await state.get_data()
    user_bonus_balance = data.get(FormEnums.user_bonus_balance)

    await call.message.edit_text(
        text=BaseMessages.pay_by_bonus_menu.format(
            balance=user_bonus_balance
        ),
        reply_markup=offer_pay_by_bonus_menu_markup()
    )


@router.callback_query(F.data == "offer_pay_by_telegram_stars")
async def callback_offer_pay_by_telegram_stars(
        call: CallbackQuery,
        state: FSMContext,
        shared_session: AsyncSession,
        session: AsyncSession,
):
    data = await state.get_data()
    owner_id = data.get(FormEnums.owner_id)
    bot_name = data.get(FormEnums.bot_name)
    bot_uuid = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    choosen_subscription = data.get(FormEnums.choosen_subscription)
    choosen_subscription_days = data.get(FormEnums.choosen_subscription_days)

    sub_allowance = get_subscription_allowance(
        BotSubscriptionTypes(choosen_subscription)
    )
    price = get_subscription_price(
        subscription_type=sub_allowance,
        days=int(choosen_subscription_days)
    )
    user = await GetUserByUserIdQuery().handle(
        user_id=owner_id,
        session=shared_session
    )
    await state.update_data({FormEnums.user_bonus_balance: user.balance})
    email = '➖'
    if user.email:
        email = user.email

    nearest_multiple = 5
    total_price = round(price * settings.TELEGRAM_STARS_PRICE_MULTIPLIER / nearest_multiple) * nearest_multiple
    prices = [LabeledPrice(label="XTR", amount=total_price)]
    order_id = str(uuid.uuid4())
    order = await CreateOrderService().handle(
        id=order_id,
        total_price=total_price,
        user_id=str(call.from_user.id),
        session=shared_session,
        items_data={
            "bot_id": bot_uuid,
            "subscription_type": choosen_subscription,
            "bot_unique_id": bot_unique_bot_id
        },
        extend_days=int(choosen_subscription_days),
        bot_id=str(bot_uuid),
        payment_system=PaymentSystemChoices.TG_STARS
    )
    if order:
        await call.message.delete()
        await call.message.answer_invoice(
            title=ButtonSubscriptionPayment.text.value,
            description=BaseMessages.offer_telegram_stars_subscription.format(
                bot_name=bot_name,
                subscription_name=BotActionTypeMapper.bot_sub_types[choosen_subscription],
                days_number=choosen_subscription_days,
                email=email,
                price=str(total_price)
            ),
            prices=prices,
            provider_token="",
            payload=order_id,
            currency="XTR",
            reply_markup=offer_pay_by_telegram_stars_menu_markup(price=total_price),
        )


@router.callback_query(F.data == "back_to_offer_pay_subscription")
async def callback_back_to_offer_pay_subscription(
        call: CallbackQuery,
        state: FSMContext,
        shared_session: AsyncSession
):
    await call.message.delete()
    await callback_offer_to_pay_subscription(
        call=call.message,
        state=state,
        shared_session=shared_session
    )


@router.callback_query(F.data == "pay_by_bonus")
async def callback_pay_by_bonus(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        mongo_session: AsyncIOMotorClientSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    user_bonus_balance = data.get(FormEnums.user_bonus_balance)
    owner_id = data.get(FormEnums.owner_id)
    choosen_subscription = data.get(FormEnums.choosen_subscription)
    choosen_subscription_days = data.get(FormEnums.choosen_subscription_days)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    user_locale = await get_user_locale(call.from_user.id)

    sub_allowance = get_subscription_allowance(
        BotSubscriptionTypes(choosen_subscription)
    )
    price = get_subscription_price(
        subscription_type=sub_allowance,
        days=int(choosen_subscription_days)
    )
    if user_bonus_balance < price:
        return await call.answer(
            text=BaseMessages.not_enough_bonus_for_payment.value,
            show_alert=True
        )

    update_service = UpdateUserService()
    result = await update_service.unincrement_balance(
        user_id=owner_id,
        session=shared_session,
        balance=price
    )
    if not result:
        return await call.answer(
            text=BaseMessages.not_enough_bonus_for_payment.value,
            show_alert=True
        )

    order = BaseOrder(
        id='',
        user_id=owner_id,
        bot_id=str(bot_id)
    )
    order.extend_days = int(choosen_subscription_days)
    await process_bot_settings(
        str(bot_id),
        bot_settings,
        bot_unique_bot_id,
        BotSubscriptionTypes(choosen_subscription),
        order,
        user_locale,
        session,
        redis_storage
    )
    await call.answer(
        text=BaseMessages.success_payment_subscription_by_bonus.format(
            days=choosen_subscription_days,
            subscription=BotActionTypeMapper.bot_sub_types[choosen_subscription]
        ),
        show_alert=True
    )
    from core.main.handlers import callback_main_menu
    await callback_main_menu(
        call=call,
        state=state,
        session=session,
        shared_session=shared_session,
        mongo_session=mongo_session,
        redis_storage=redis_storage
    )