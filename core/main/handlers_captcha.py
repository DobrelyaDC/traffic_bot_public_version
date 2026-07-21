import calendar
import json
import typing
from contextlib import suppress
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import Router, F, Bot
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, URLInputFile
from aiogram.utils.markdown import hide_link
from asyncpg.pgproto.pgproto import timedelta
from babel.core import Locale
from babel.dates import format_datetime, get_month_names, get_day_names
from dateutil.parser import parse
from motor.motor_asyncio import AsyncIOMotorClientSession
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.command.captcha_posts.update_captcha_post import UpdateCaptchaPostService
from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.captcha_posts.get_captcha_post import GetCaptchaPostByIdQuery
from core.child.tools import get_user_locale, update_captcha_post_in_cache, get_bot_subscription_status
from core.main.buttons import ButtonCaptchaMainMenu, ButtonCaptchaStatistics, ButtonReplyButtons, ButtonBigKeyboard, \
    ButtonStandardKeyboard, ButtonCaptchaAboveMessage, ButtonCaptchaWhenToSendMenu, ButtonWeek
from core.main.callback_buttons import back_to_markup, BotAction, CaptchaTypeCD, AutoAcceptableCD
from core.main.callback_buttons_captcha import captcha_main_menu_markup, captcha_message_menu_markup, \
    captcha_edit_post_markup, offer_set_new_keyboard_markup, captcha_when_to_send_menu_markup, \
    captcha_after_greeting_menu_markup, captcha_post_markup_review, captcha_analytics_buttons, add_months, \
    get_week_ranges
from core.main.forms import Form
from core.main.media_group import media_group_handler
from core.main.message_bank import BaseMessages
from core.main.services import get_bot_captcha_stats
from core.main.tools import clear_media_group_or_default_message, FormEnums, convert_message_to_class, \
    collect_media_group, MediaFormat, custom_answer_message, CaptchaPost, md_hidden_link, find_urls, \
    media_spoiler_handler, validate_keyboard, CaptchaEnums, handle_file_id_proxy
from core_settings import settings
from domain.captcha_posts import UpdateBaseCaptchaPost
from infrastructure.services.redis_cache import RedisCacheRepository, RedisCacheKeys
from infrastructure.services.storage import upload_media

router = Router(name="router_captcha")


async def _render_main_captcha_window(send, state: FSMContext, redis_storage: RedisCacheRepository, session: AsyncSession, shared_session: AsyncSession):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)

    captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    await send(
        text=ButtonCaptchaMainMenu.reply_text.render(
            site_link='https://example.com'
        ),
        reply_markup=captcha_main_menu_markup(
            status_captcha=captcha_post.status,
            after_greeting=str(captcha_post.send_after_message_num or 5)
        ),
        disable_web_page_preview=True
    )

    await state.update_data({
        FormEnums.choosen_period_statistics: 'MONTH',
        FormEnums.choosen_date_statistics: None
    })


@router.callback_query(F.data == "main_captcha_window")
async def callback_main_captcha_window(call: CallbackQuery, state: FSMContext, redis_storage: RedisCacheRepository,
                                       session: AsyncSession, shared_session: AsyncSession):
    await _render_main_captcha_window(call.message.edit_text, state=state, redis_storage=redis_storage, session=session, shared_session=shared_session)


async def message_main_captcha_window(state: FSMContext, message: Message, redis_storage: RedisCacheRepository,
                                      session: AsyncSession, shared_session: AsyncSession):
    await _render_main_captcha_window(message.answer, state=state, redis_storage=redis_storage, session=session, shared_session=shared_session)


class NumberInt:
    def __init__(self, value):
        self.value = int(value)

    def __repr__(self):
        return f'NumberInt("{self.value}")'


@router.callback_query(F.data.startswith("captcha_period:"))
async def handle_period_change(call: CallbackQuery, state: FSMContext, redis_storage: RedisCacheRepository,
                               session: AsyncSession, shared_session: AsyncSession,
                               mongo_session: AsyncIOMotorClientSession):
    data = await state.get_data()
    choosen_period_statistics = data.get(FormEnums.choosen_period_statistics, 'MONTH')
    period = call.data.split(":")[1].upper()  # 'DAY', 'WEEK', or 'MONTH'

    if choosen_period_statistics == period:
        return await call.answer(cache_time=0)

    await state.update_data({FormEnums.choosen_period_statistics: period})
    await callback_captcha_analytics(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session,
        mongo_session=mongo_session
    )


@router.callback_query(F.data.startswith(("captcha_day:", "captcha_week:", "captcha_month:")))
async def handle_navigation(call: CallbackQuery, state: FSMContext, redis_storage: RedisCacheRepository,
                            session: AsyncSession, shared_session: AsyncSession,
                            mongo_session: AsyncIOMotorClientSession):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    timezone = ZoneInfo(bot_settings.timezone)
    datenow = datetime.now(timezone)
    date_str = data.get(FormEnums.choosen_date_statistics) or datenow.strftime('%Y-%m-%d')

    # Make current_date timezone aware
    current_date = datetime.strptime(date_str, '%Y-%m-%d').replace(tzinfo=timezone)

    # Calculate date limits (-3 months and +1 month from now)
    min_date = add_months(datenow.replace(day=1), -3)  # 3 months back
    max_date = add_months(datenow.replace(day=1), 1)  # 1 month forward

    nav_type, direction = call.data.split(":")
    if direction == "skip":
        return await call.answer(cache_time=0)

    # Calculate new date
    if nav_type == "captcha_day":
        delta = timedelta(days=1 if direction == "next" else -1)
        new_date = current_date + delta
    elif nav_type == "captcha_week":
        # Get week ranges and select appropriate date
        prev_date, curr_date, next_date = get_week_ranges(current_date)
        new_date = next_date if direction == "next" else prev_date
    else:  # month
        new_date = add_months(current_date, 1 if direction == "next" else -1)

    # Normalize dates for comparison by setting them to first day of month
    compare_date = new_date.replace(day=1)
    min_compare = min_date.replace(day=1)
    max_compare = max_date.replace(day=1)

    # Check if new date is within allowed range
    if compare_date < min_compare:
        await call.answer(BaseMessages.history_captcha_statistics_stored_three_month.value, show_alert=True)
    elif compare_date > max_compare:
        await call.answer(BaseMessages.data_future_not_exist.value, show_alert=True)
    else:
        # Store date without timezone info
        await state.update_data({FormEnums.choosen_date_statistics: new_date.strftime('%Y-%m-%d')})
        await callback_captcha_analytics(
            call=call,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session,
            mongo_session=mongo_session
        )


def get_week_statistics(data: list) -> str:
    """Calculate statistics for a week"""
    total = sum(entry['total'] for entry in data)
    passed = sum(entry['passed'] for entry in data)
    rate = round((passed / total * 100), 1) if total > 0 else 0
    return BaseMessages.captcha_week_success_pass_result.format(total=total, passed=passed, rate=rate)


def get_week_range_text(start: int, end: int, month_names: dict, date: datetime) -> str:
    """Get formatted week range text"""
    month = month_names[date.month].lower()
    return f"{ButtonWeek.text.value} {((start-1)//7)+1} ({start:02d} {month} - {end:02d} {month})"


def get_statistics(clean_data: list, start_date: datetime, end_date: datetime = None,
                   period: str = 'MONTH', user_locale: str = 'en') -> str:
    """Get statistics for specified period"""

    # For month period, get first and last day of the month
    if period == 'MONTH':
        # Get first day of month
        start_date = start_date.replace(day=1)
        # Get last day of month
        end_date = start_date.replace(
            day=calendar.monthrange(start_date.year, start_date.month)[1]
        )
    # For week period
    elif period == 'WEEK':
        day = start_date.day
        if 1 <= day <= 7:
            start_date = start_date.replace(day=1)
            end_date = start_date.replace(day=7)
        elif 8 <= day <= 14:
            start_date = start_date.replace(day=8)
            end_date = start_date.replace(day=14)
        elif 15 <= day <= 21:
            start_date = start_date.replace(day=15)
            end_date = start_date.replace(day=21)
        elif 22 <= day <= 28:
            start_date = start_date.replace(day=22)
            end_date = start_date.replace(day=28)
        else:
            start_date = start_date.replace(day=29)
            end_date = start_date.replace(
                day=calendar.monthrange(start_date.year, start_date.month)[1]
            )
    else:  # DAY
        end_date = start_date

    # Filter data for the period
    period_data = [
        entry for entry in clean_data
        if start_date.date() <= entry['date'] <= end_date.date()
    ]

    # Calculate statistics
    total_tests = sum(entry['total'] for entry in period_data)
    total_passed = sum(entry['passed'] for entry in period_data)
    overall_pass_rate = round((total_passed / total_tests * 100), 1) if total_tests > 0 else 0

    # Get localized month names
    locale = Locale(user_locale)
    month_names = get_month_names('wide', locale=locale)
    weekday_names = get_day_names('wide', locale=locale)

    # Clean up names (remove periods and capitalize)
    month_names = {k: v.replace(".", "").capitalize() for k, v in month_names.items()}
    weekday_names = {k: v.replace(".", "").lower() for k, v in weekday_names.items()}

    # Format header based on period
    if period == 'DAY':
        weekday = weekday_names[start_date.weekday()]
        header = f"<b>{start_date.day} {month_names[start_date.month]} {start_date.year}, {weekday}</b>"
    elif period == 'WEEK':
        if start_date.month != end_date.month:
            header = (f"<b>{start_date.day} {month_names[start_date.month]} - "
                      f"{end_date.day} {month_names[end_date.month]} {end_date.year}</b>")
        else:
            header = f"<b>{start_date.day} - {end_date.day} {month_names[start_date.month]} {end_date.year}</b>"
    else:  # MONTH
        header = f"<b>{month_names[start_date.month]} {start_date.year}</b>"

    weekday_names = get_day_names('abbreviated', locale=locale)
    month_names_abbr = get_month_names('abbreviated', locale=locale)
    weekday_names = {k: v.replace(".", "").lower() for k, v in weekday_names.items()}

    result = BaseMessages.captcha_success_pass.format(period_pass=header)

    if period_data:
        result += "\n\n"
        sorted_data = sorted(period_data, key=lambda x: x['date'])
        show_week_numbers = len(sorted_data) > 7

        daily_stats = []
        week_data = []

        # Define week ranges for month
        week_ranges = [(1, 7), (8, 14), (15, 21), (22, 28), (29, 31)]
        current_week = None

        for entry in sorted_data:
            day = entry['date'].day

            # Find which week range this day belongs to
            for i, (start, end) in enumerate(week_ranges, 1):
                if start <= day <= end:
                    if current_week != i and show_week_numbers:
                        if current_week is not None:
                            if week_data:
                                daily_stats.append(get_week_statistics(week_data))
                            daily_stats.append('')
                            week_data = []
                        week_header = get_week_range_text(start, end, month_names_abbr, entry['date'])
                        daily_stats.append(f"<b>{week_header}</b>")
                        current_week = i
                    break

            week_data.append(entry)
            daily_stat = (
                f"{weekday_names[entry['date'].weekday()]} {entry['date'].strftime('%d.%m')} | "
                f"{entry['total']} / {entry['passed']} ({entry['pass_rate']}%)"
            )
            daily_stats.append(daily_stat)

        # Add statistics for the last week
        if show_week_numbers and week_data:
            daily_stats.append(get_week_statistics(week_data))

        result += '\n'.join(daily_stats)

    result += "\n\n"
    result += BaseMessages.captcha_success_pass_result.format(
        total_tests=total_tests,
        total_passed=total_passed,
        overall_pass_rate=overall_pass_rate
    )

    return result


@router.callback_query(F.data == "captcha_analytics")
async def callback_captcha_analytics(call: CallbackQuery, state: FSMContext, redis_storage: RedisCacheRepository,
                                     session: AsyncSession, shared_session: AsyncSession,
                                     mongo_session: AsyncIOMotorClientSession):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    choosen_period_statistics = data.get(FormEnums.choosen_period_statistics, 'MONTH')

    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    datenow = datetime.now(ZoneInfo(bot_settings.timezone))
    date_str = data.get(FormEnums.choosen_date_statistics) or datenow.strftime('%Y-%m-%d')
    datenow = datetime.strptime(date_str, '%Y-%m-%d')
    user_locale = await get_user_locale(str(call.from_user.id))

    data_analytics = await get_bot_captcha_stats(
        mongo_session=mongo_session,
        unique_bot_id=unique_bot_id,
        bot_timezone=bot_settings.timezone
    )
    clean_data = []
    for entry in data_analytics:
        clean_entry = {
            'date': datetime.strptime(entry['_id'], '%Y-%m-%d').date(),
            'total': entry['total'],
            'passed': entry['passed']
        }
        clean_entry['pass_rate'] = round((clean_entry['passed'] / clean_entry['total'] * 100), 1) \
            if clean_entry['total'] > 0 else 0
        clean_data.append(clean_entry)

    # Sort by date descending
    clean_data.sort(key=lambda x: x['date'], reverse=True)

    statistics_text = get_statistics(
        clean_data=clean_data,
        start_date=datenow,
        period=choosen_period_statistics,
        user_locale=user_locale
    )

    await call.message.edit_text(
        text=statistics_text,
        reply_markup=captcha_analytics_buttons(
            current_date=datenow,
            period=choosen_period_statistics,
            user_locale=user_locale
        )
    )


@router.callback_query(F.data == "captcha_statistics")
async def callback_captcha_statistics(call: CallbackQuery, state: FSMContext, redis_storage: RedisCacheRepository,
                                      session: AsyncSession, shared_session: AsyncSession):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_uuid = data.get(FormEnums.bot_uuid)

    captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle_no_cache(
        bot_id=str(bot_uuid),
        session=session
    )
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    updated_at = parse(captcha_post.updated_at) if isinstance(captcha_post.updated_at, str) else captcha_post.updated_at
    updated_at = updated_at.astimezone(ZoneInfo(bot_settings.timezone)).replace(tzinfo=ZoneInfo(bot_settings.timezone))
    user_locale = await get_user_locale(str(call.from_user.id))
    represent_date = f"{format_datetime(updated_at, format='d MMMM Y', locale=Locale(user_locale))}"

    await call.message.edit_text(
        text=ButtonCaptchaStatistics.reply_text.render(
            created_at=represent_date,
            buttons_stats=captcha_post.buttons_stats if captcha_post.buttons_stats else {}
        ),
        reply_markup=back_to_markup("captcha_analytics")
    )


@router.callback_query(F.data == "captcha_message_menu")
async def callback_captcha_message_menu(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                        shared_session: AsyncSession, redis_storage: RedisCacheRepository, bot: Bot):
    await state.set_state(None)
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)

    await call.message.delete()

    captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    # msg = await call.message.answer(
    #     text=captcha_post.text,
    #     parse_mode=ParseMode.HTML.value
    # )
    # I AM NOT SURE DANIEL ABOUT REPLY MARKUP!
    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=call.message,
        reply_markup=captcha_post_markup_review(captcha_post=captcha_post),
        post=captcha_post,
        disable_web_preview=captcha_post.preview,
        parse_mode=ParseMode.HTML.value,
        skip_album=True
    )
    resize_buttons = captcha_post.resize_buttons
    button_type = ButtonStandardKeyboard.text.value if resize_buttons else ButtonBigKeyboard.text.value
    await state.update_data({FormEnums.f_post_msg_id: msg.message_id})
    await call.message.answer(
        text=ButtonCaptchaAboveMessage.reply_text.render(type=button_type, has_buttons=False),
        reply_markup=captcha_message_menu_markup()
    )


@router.callback_query(F.data == "back_to_captcha_main_menu")
async def callback_back_to_captcha_main_menu(call: CallbackQuery, bot, state: FSMContext, session: AsyncSession,
                                             shared_session: AsyncSession, redis_storage: RedisCacheRepository):
    data = await state.get_data()
    f_post_msg_id = data.get(FormEnums.f_post_msg_id)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)
    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=f_post_msg_id,
        post_system_id=media_group_post_system_id
    )
    await state.update_data({FormEnums.f_post_msg_id: None,
                             FormEnums.media_group_post_system_id: None})
    await callback_main_captcha_window(call=call, state=state, redis_storage=redis_storage, session=session,
                                       shared_session=shared_session)


@router.callback_query(F.data == "captcha_create_new_message")
async def callback_captcha_create_new_message(call: CallbackQuery, bot, state: FSMContext):
    await state.set_state(Form.add_new_captcha)

    data = await state.get_data()
    f_post_msg_id = data.get(FormEnums.f_post_msg_id)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)
    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=f_post_msg_id,
        post_system_id=media_group_post_system_id
    )
    await state.update_data({FormEnums.f_post_msg_id: None,
                             FormEnums.media_group_post_system_id: None})

    await call.message.edit_text(
        text=BaseMessages.send_new_captcha.value,
        reply_markup=back_to_markup("captcha_message_menu")
    )


@router.message(Form.add_new_captcha)
@media_group_handler(only_album=False)
async def callback_add_new_captcha(
        messages: typing.List[Message],
        state: FSMContext,
        bot: Bot,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    message = collect_media_group(messages)
    c_message = convert_message_to_class(message=message)
    if c_message.format not in [MediaFormat.text, MediaFormat.photo, MediaFormat.video, MediaFormat.animation]:
        return await message.answer(
            text=BaseMessages.send_new_captcha.value,
            reply_markup=back_to_markup("captcha_message_menu")
        )

    await state.set_state(None)

    html = message.html_text
    md_text = message.md_text
    if message.entities is None and message.caption is None:
        html = message.text
        c_message.text = message.text

    if c_message.text is None:
        c_message.text = ""
        html = ""
        md_text = ""

    c_message.text = html

    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)

    exists_captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    buttons_url = exists_captcha_post.buttons_url
    buttons_stats = exists_captcha_post.buttons_stats
    captcha_post = CaptchaPost(
        name="",
        text=c_message.text,
        html_text=html,
        md_text=md_text,
        media_url="",
        file_id=c_message.file_id,
        format=c_message.format,
        options=c_message.options,
        first_name=c_message.first_name,
        last_name=c_message.last_name,
        phone_number=c_message.phone_number,
        vcard=c_message.vcard,
        buttons_url=buttons_url,
        preview=False,
        is_active=exists_captcha_post.is_active,
        send_after_message_num=exists_captcha_post.send_after_message_num,
        disable_notification=False,
        media_group_data=c_message.media_group_data,
        parse_mode=ParseMode.HTML.value,
        buttons_stats=buttons_stats
    )

    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=message,
        reply_markup=captcha_edit_post_markup(captcha_post=captcha_post),
        post=captcha_post,
        disable_web_preview=captcha_post.preview,
        parse_mode=captcha_post.parse_mode,
        skip_album=True
    )
    await state.update_data({
        FormEnums.captcha_post: json.dumps(captcha_post.to_dict()),
        FormEnums.f_post_msg_id: msg.message_id
    })


@router.callback_query(F.data == "available_after_publishing")
async def callback_available_after_publishing(call: CallbackQuery):
    return await call.answer(text=BaseMessages.function_available_after_send.value)


@router.callback_query(F.data == "captcha_change_post_description")
async def callback_captcha_change_post_description(call: CallbackQuery, state: FSMContext, bot: Bot):
    await state.set_state(Form.add_captcha_description)
    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        post_system_id=post.system_id
    )

    await call.message.delete()
    await call.message.answer(
        text=post.text,
        parse_mode=post.parse_mode,
        disable_web_page_preview=post.preview,
    )
    await call.message.answer(
        text=BaseMessages.send_bot_fixed_text.value,
        reply_markup=back_to_markup("back_to_captcha_post")
    )


@router.callback_query(F.data == "back_to_captcha_post")
async def callback_back_to_captcha_post(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    if post_data:
        post = CaptchaPost.from_json_dump(post_data)
        if post.format == MediaFormat.text:
            await call.message.edit_text(
                text=post.text,
                reply_markup=captcha_edit_post_markup(
                    captcha_post=post
                ),
                disable_web_page_preview=post.preview,
                parse_mode=post.parse_mode
            )
        else:
            await call.message.delete()
            msg = await custom_answer_message(
                bot=bot,
                state=state,
                message=call.message,
                reply_markup=captcha_edit_post_markup(
                    captcha_post=post
                ),
                post=post,
                disable_web_preview=post.preview,
                parse_mode=post.parse_mode
            )

            await state.update_data({
                FormEnums.captcha_post: json.dumps(post.to_dict()),
                FormEnums.f_post_msg_id: msg.message_id
            })


@router.message(Form.add_captcha_description)
async def message_add_captcha_description(message: Message, state: FSMContext, bot: Bot):
    c_message = convert_message_to_class(message=message)
    if c_message.format != MediaFormat.text:
        return await message.answer(
            text=BaseMessages.send_description_text_style.value,
            reply_markup=back_to_markup("back_to_captcha_post")
        )

    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)

    html = message.html_text
    md_text = message.md_text
    if message.entities is None and message.caption is None:
        html = message.text
        c_message.text = message.text
    else:
        if post.parse_mode == ParseMode.HTML.value:
            c_message.text = message.html_text

    if c_message.text is None:
        c_message.text = ""
        html = ""
        md_text = ""

    if post.parse_mode == ParseMode.MARKDOWN_V2.value:
        c_message.text = md_text

    post.text = html
    post.md_text = md_text
    post.html_text = html

    if len(post.media_url) > 0:
        if post.parse_mode == ParseMode.HTML.value and len(post.media_url) > 0:
            url = hide_link(post.media_url)
        else:
            url = md_hidden_link(post.media_url)

        post.text = url + post.text

    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=message,
        reply_markup=captcha_edit_post_markup(
            captcha_post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode
    )

    await state.update_data({
        FormEnums.captcha_post: json.dumps(post.to_dict()),
        FormEnums.f_post_msg_id: msg.message_id
    })


@router.callback_query(F.data == "captcha_remove_post_media")
async def callback_captcha_remove_post_media(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)

    post.media_url = ""
    if post.parse_mode == ParseMode.HTML.value:
        post.text = post.html_text
    else:
        post.text = post.md_text

    await call.message.edit_text(
        text=post.text,
        reply_markup=captcha_edit_post_markup(captcha_post=post),
        parse_mode=post.parse_mode,
        disable_web_page_preview=post.preview
    )

    await state.update_data({FormEnums.captcha_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "captcha_attach_post_media")
async def callback_captcha_attach_post_media(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_captcha_media)

    await call.message.edit_text(
        text=BaseMessages.send_media_for_preview.value,
        reply_markup=back_to_markup("back_to_captcha_post")
    )


@router.message(Form.add_captcha_media)
async def message_add_captcha_media(message: Message, bot: Bot, state: FSMContext):
    c_message = convert_message_to_class(message=message)
    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)

    if c_message.format == MediaFormat.text:
        urls = find_urls(message.text)
        if len(urls) > 0:
            if post.parse_mode == ParseMode.HTML.value:
                url = hide_link(urls[0])
            else:
                url = md_hidden_link(urls[0])

            post.media_url = urls[0]
            post.text = url + post.text
            post.preview = False
    elif (c_message.format in {MediaFormat.photo, MediaFormat.video, MediaFormat.animation}):
        file_id = c_message.file_id
        post.file_id = file_id

        try:
            file = await bot.get_file(file_id=file_id)
        except:
            return message.answer(
                text=BaseMessages.reached_limit_size_in_post.value
            )
        with suppress(Exception):
            file_size = file.file_size
            if file_size > settings.MAX_SIZE_POST_FILE:
                return message.answer(
                    text=BaseMessages.reached_limit_size_in_post.value
                )

        file_path = file.file_path.replace('.MP4', '.mp4')
        stored_url = await upload_media(
            bot=bot,
            stream=URLInputFile(
                f'https://api.telegram.org/file/bot{bot.token}/{file.file_path}'
            ),
            key=f"{bot.id}-{file.file_unique_id}/{file_path}"
        )
        url = hide_link(stored_url) if post.parse_mode == ParseMode.HTML.value else md_hidden_link(stored_url)
        post.media_url = stored_url
        post.text = url + post.text
        post.preview = False
    else:
        return await message.answer(
            text=BaseMessages.send_media_for_preview.value,
            reply_markup=back_to_markup("back_to_captcha_post")
        )

    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=message,
        reply_markup=captcha_edit_post_markup(
            captcha_post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode
    )

    await state.update_data({
        FormEnums.captcha_post: json.dumps(post.to_dict()),
        FormEnums.f_post_msg_id: msg.message_id
    })


@router.callback_query(F.data == "captcha_remove_post_description")
async def callback_captcha_remove_post_description(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)
    post.text = ""
    post.md_text = ""
    post.html_text = ""
    if post.format == MediaFormat.text:
        await call.message.edit_text(
            text=post.text,
            reply_markup=captcha_edit_post_markup(captcha_post=post),
            parse_mode=post.parse_mode,
            disable_web_page_preview=post.preview
        )
    elif post.format == MediaFormat.media_group:
        media_group_messages_ids = data.get(f"{post.system_id}_media_group_messages_ids", {}) or {}
        if media_group_messages_ids.keys():
            await bot.edit_message_caption(
                chat_id=call.from_user.id,
                message_id=list(media_group_messages_ids.keys())[0],
                caption=post.text
            )
            await call.message.edit_reply_markup(
                reply_markup=captcha_edit_post_markup(captcha_post=post),
                parse_mode=post.parse_mode
            )
    else:
        await call.message.edit_caption(
            caption=post.text,
            reply_markup=captcha_edit_post_markup(captcha_post=post),
            parse_mode=post.parse_mode
        )

    await state.update_data({FormEnums.captcha_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "captcha_edit_media")
async def message_captcha_edit_media(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.edit_captcha_media)

    await call.message.delete()
    media_edit_extend_message_id = await call.message.answer(
        text=BaseMessages.send_bot_new_media.value,
        reply_markup=back_to_markup("back_to_captcha_post"),
    )
    await state.update_data({"media_edit_extend_message_id": [media_edit_extend_message_id.message_id]})


@router.message(Form.edit_captcha_media)
async def message_edit_captcha_media(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)
    media_edit_extend_message_id = data.get("media_edit_extend_message_id", []) or []

    c_message = convert_message_to_class(message)
    if c_message.format not in [
        MediaFormat.photo,
        MediaFormat.video,
        MediaFormat.document,
        MediaFormat.animation,
        MediaFormat.sticker,
        MediaFormat.audio,
        MediaFormat.voice
    ]:
        msg = await message.answer(
            text=BaseMessages.send_bot_valid_media_format.value,
            reply_markup=back_to_markup("back_to_captcha_post"),
        )
        media_edit_extend_message_id.append(msg.message_id)
        await state.update_data({"media_edit_extend_message_id": media_edit_extend_message_id})
        return

    post.file_id = c_message.file_id
    post.file_unique_id = c_message.file_unique_id
    post.format = c_message.format
    post.text = c_message.text if c_message.text else post.text
    post.initial_file_id = c_message.file_id
    post.initial_file_unique_id = c_message.file_unique_id
    post.water_mark_data = None

    if media_edit_extend_message_id:
        with suppress(Exception):
            await bot.delete_messages(chat_id=message.chat.id, message_ids=media_edit_extend_message_id)
        await state.update_data({"media_edit_extend_message_id": None})

    await custom_answer_message(
        bot=bot,
        state=state,
        message=message,
        post=post,
        reply_markup=captcha_edit_post_markup(captcha_post=post),
        parse_mode=post.parse_mode,
        disable_web_preview=post.preview
    )

    await state.update_data({FormEnums.captcha_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "captcha_toggle_preview")
async def callback_captcha_toggle_preview(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)

    post.preview = not post.preview

    if post.format == MediaFormat.text:
        await call.message.edit_text(
            text=post.text,
            disable_web_page_preview=post.preview,
            reply_markup=captcha_edit_post_markup(captcha_post=post),
            parse_mode=post.parse_mode
        )

    await state.update_data({FormEnums.captcha_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "captcha_toggle_notification")
async def callback_captcha_toggle_notification(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)

    post.disable_notification = not post.disable_notification

    await call.message.edit_reply_markup(
        reply_markup=captcha_edit_post_markup(captcha_post=post)
    )

    await state.update_data({FormEnums.captcha_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "captcha_add_post_description")
async def callback_captcha_add_post_description(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_captcha_description)

    await call.message.delete()
    await call.message.answer(
        text=BaseMessages.send_bot_description_to_media.value,
        reply_markup=back_to_markup("back_to_captcha_post")
    )


@router.callback_query(F.data == "captcha_spoiler_post")
async def callback_captcha_spoiler_post(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)

    post.has_spoiler = not post.has_spoiler
    post = await media_spoiler_handler(
        bot,
        data,
        call.message,
        call.from_user.id,
        post,
        captcha_edit_post_markup(captcha_post=post)
    )

    await state.update_data({FormEnums.captcha_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "captcha_edit_keyboard")
async def callback_captcha_edit_keyboard(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_captcha_keyboard)

    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)

    await state.update_data(pre_resize_buttons=post.resize_buttons)

    await call.message.delete()
    await call.message.answer(
        text=ButtonReplyButtons.reply_text.render(),
        reply_markup=offer_set_new_keyboard_markup(resize_buttons=post.resize_buttons)
    )


@router.callback_query(CaptchaTypeCD.filter(F.action == BotAction.CHANGE_KEYBOARD_TYPE))
async def callback_change_creative_nested_link(call: CallbackQuery, callback_data: CaptchaTypeCD, state: FSMContext):
    data = await state.get_data()
    pre_resize_buttons = data.get("pre_resize_buttons")

    if pre_resize_buttons != callback_data.type:
        pre_resize_buttons = callback_data.type

        await state.update_data(pre_resize_buttons=pre_resize_buttons)

        await call.message.edit_text(
            text=ButtonReplyButtons.reply_text.render(),
            reply_markup=offer_set_new_keyboard_markup(resize_buttons=pre_resize_buttons)
        )
    else:
        await call.answer(cache_time=0)


@router.message(Form.add_captcha_keyboard)
async def message_add_captcha_keyboard(message: Message, state: FSMContext, bot: Bot):
    try:
        data_buttons = validate_keyboard(message.text)
    except:  # noqa
        return await message.answer(
            text=BaseMessages.keyboard_like_this_cant_be_send.value,
            reply_markup=back_to_markup("back_to_captcha_post")
        )

    buttons = ";".join(data_buttons)

    data = await state.get_data()
    pre_resize_buttons = data.get("pre_resize_buttons")
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)

    buttons_stats = {x: 0 for x in set((item for sublist in data_buttons for item in sublist.split(' | ')))}

    post.buttons_url = buttons
    post.resize_buttons = pre_resize_buttons
    post.buttons_stats = buttons_stats

    await custom_answer_message(
        bot=bot,
        state=state,
        message=message,
        reply_markup=captcha_edit_post_markup(
            captcha_post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode
    )

    await state.update_data({
        FormEnums.captcha_post: json.dumps(post.to_dict()),
        "pre_resize_buttons": None
    })


@router.callback_query(F.data == "captcha_post_save")
async def callback_captcha_post_save(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                     shared_session: AsyncSession,
                                     redis_storage: RedisCacheRepository, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_uuid = data.get(FormEnums.bot_uuid)

    exists_captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    await handle_file_id_proxy(
        post,
        exists_captcha_post,
        bot
    )

    post.updated_at = datetime.now(ZoneInfo('UTC'))
    new_data = post.to_dict()
    updated_model = UpdateBaseCaptchaPost(**new_data)
    updated = await UpdateCaptchaPostService().update_specific_fields(
        bot_id_=str(bot_uuid),
        data=updated_model.model_dump(exclude=['created_at', 'updated_at']),
        session=session
    )
    if updated:
        await update_captcha_post_in_cache(
            bot_id=str(unique_bot_id),
            captcha_post_data=new_data,
            redis_storage=redis_storage
        )
        if exists_captcha_post.buttons_stats != updated_model.buttons_stats:
            await redis_storage.hset(
                RedisCacheKeys.bot_captcha_stats.format(bot_id=unique_bot_id),
                items=updated_model.buttons_stats
            )

        await state.set_state(None)
        await call.answer(text=BaseMessages.success_add_new_captcha.value)
        await call.message.delete()
        await message_main_captcha_window(
            message=call.message,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session,
            state=state
        )


@router.callback_query(F.data == "captcha_post_changes_save")
async def callback_captcha_post_changes_save(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                             redis_storage: RedisCacheRepository, shared_session: AsyncSession,
                                             bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.captcha_post)
    post = CaptchaPost.from_json_dump(post_data)
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_uuid = data.get(FormEnums.bot_uuid)
    exists_captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    await handle_file_id_proxy(
        post,
        exists_captcha_post,
        bot
    )

    post.updated_at = datetime.now(ZoneInfo('UTC'))
    new_data = post.to_dict()
    updated_model = UpdateBaseCaptchaPost(**new_data)
    updated = await UpdateCaptchaPostService().update_specific_fields(
        bot_id_=str(bot_uuid),
        data=updated_model.model_dump(exclude=['created_at', 'updated_at']),
        session=session
    )
    if updated:
        await update_captcha_post_in_cache(
            bot_id=str(unique_bot_id),
            captcha_post_data=new_data,
            redis_storage=redis_storage
        )
        if exists_captcha_post.buttons_stats != updated_model.buttons_stats:
            await redis_storage.hset(
                RedisCacheKeys.bot_captcha_stats.format(bot_id=unique_bot_id),
                items=updated_model.buttons_stats
            )

    await state.set_state(None)
    await call.answer(text=BaseMessages.success_update_new_captcha.value)
    await call.message.delete()
    await message_main_captcha_window(
        message=call.message,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session,
        state=state
    )


@router.callback_query(F.data == "captcha_edit_message")
async def callback_captcha_edit_message(call: CallbackQuery, bot: Bot, state: FSMContext, session: AsyncSession,
                                        redis_storage: RedisCacheRepository, shared_session: AsyncSession):
    data = await state.get_data()
    f_post_msg_id = data.get(FormEnums.f_post_msg_id)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)
    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=f_post_msg_id,
        post_system_id=media_group_post_system_id
    )
    await state.update_data({FormEnums.f_post_msg_id: None,
                             FormEnums.media_group_post_system_id: None})
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)

    captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    await call.message.delete()
    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=call.message,
        reply_markup=captcha_edit_post_markup(captcha_post=captcha_post),
        post=captcha_post,
        disable_web_preview=captcha_post.preview,
        parse_mode=captcha_post.parse_mode,
        skip_album=True
    )
    await state.update_data({
        FormEnums.captcha_post: json.dumps(captcha_post.to_dict()),
        FormEnums.f_post_msg_id: msg.message_id
    })


@router.callback_query(F.data == "captcha_when_to_send_menu")
async def callback_captcha_when_to_send_menu(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                             redis_storage: RedisCacheRepository, shared_session: AsyncSession):
    await state.update_data(after_greeting_number=None)
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    if get_bot_subscription_status(bot_settings=bot_settings).off_captcha is False:
        return await call.answer(
            text=BaseMessages.subscription_unavailable.value,
            show_alert=True
        )

    captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    await call.message.edit_text(
        text=ButtonCaptchaWhenToSendMenu.reply_text.render(
            status_captcha=captcha_post.status,
            is_optional=captcha_post.is_optional,
            after_number=str(captcha_post.send_after_message_num or 5)
        ),
        reply_markup=captcha_when_to_send_menu_markup(
            status_captcha=captcha_post.status,
            is_optional=captcha_post.is_optional,
            after_greeting=str(captcha_post.send_after_message_num or 5)
        )
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.TOGGLE_CAPTCHA_STATUS))
async def callback_change_after_greeting_index(call: CallbackQuery, callback_data: AutoAcceptableCD, state: FSMContext,
                                               session: AsyncSession, redis_storage: RedisCacheRepository,
                                               shared_session: AsyncSession):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_uuid = data.get(FormEnums.bot_uuid)

    captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    if captcha_post.status == callback_data.index:
        return await call.answer(cache_time=0)

    captcha_post.updated_at = datetime.now(ZoneInfo('UTC'))
    captcha_post.status = callback_data.index
    captcha_post.send_after_message_num = None
    await UpdateCaptchaPostService().update_specific_fields(
        bot_id_=str(bot_uuid),
        data={
            "status": captcha_post.status,
            "send_after_message_num": captcha_post.send_after_message_num
        },
        session=session
    )
    await update_captcha_post_in_cache(
        bot_id=str(unique_bot_id),
        captcha_post_data=captcha_post.to_dict(),
        redis_storage=redis_storage
    )

    await callback_captcha_when_to_send_menu(call=call, state=state, session=session, redis_storage=redis_storage,
                                             shared_session=shared_session)


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.TOGGLE_OPTIONAL_CAPTCHA_STATUS))
async def callback_optional_captcha(call: CallbackQuery, callback_data: AutoAcceptableCD, state: FSMContext,
                                    session: AsyncSession, redis_storage: RedisCacheRepository,
                                    shared_session: AsyncSession):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_uuid = data.get(FormEnums.bot_uuid)

    captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    await UpdateCaptchaPostService().update_specific_fields(
        bot_id_=str(bot_uuid),
        data={
            "is_optional": not captcha_post.is_optional
        },
        session=session
    )
    captcha_post.is_optional = not captcha_post.is_optional
    await update_captcha_post_in_cache(
        bot_id=str(unique_bot_id),
        captcha_post_data=captcha_post.to_dict(),
        redis_storage=redis_storage
    )

    await callback_captcha_when_to_send_menu(call=call, state=state, session=session, redis_storage=redis_storage,
                                             shared_session=shared_session)


@router.callback_query(F.data == "captcha_after_greeting_menu")
async def callback_captcha_after_greeting_menu(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)

    captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    await state.update_data({FormEnums.after_greeting_number: str(captcha_post.send_after_message_num or 5)})
    await call.message.edit_text(
        text=BaseMessages.captcha_after_greeting_menu.value,
        reply_markup=captcha_after_greeting_menu_markup(after_greeting=str(captcha_post.send_after_message_num or 5))
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SELECT_NUMBER_AFTER_GREETING))
async def callback_select_number_after_greeting(call: CallbackQuery, callback_data: AutoAcceptableCD,
                                                state: FSMContext):
    data = await state.get_data()
    after_greeting_number = data.get(FormEnums.after_greeting_number)
    if after_greeting_number is not None:
        if after_greeting_number == callback_data.index:
            return await call.answer(cache_time=0)

    await state.update_data({FormEnums.after_greeting_number: callback_data.index})

    await call.message.edit_reply_markup(
        reply_markup=captcha_after_greeting_menu_markup(after_greeting=callback_data.index)
    )


@router.callback_query(F.data == "captcha_after_greeting_save")
async def callback_captcha_after_greeting_save(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                               redis_storage: RedisCacheRepository, shared_session: AsyncSession):
    data = await state.get_data()
    after_greeting_number = data.get(FormEnums.after_greeting_number)
    if after_greeting_number:
        unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
        bot_uuid = data.get(FormEnums.bot_uuid)

        captcha_post = await GetCaptchaPostByIdQuery(redis_storage).handle(
            bot_id=str(unique_bot_id),
            session=session,
            shared_session=shared_session
        )
        captcha_post.updated_at = datetime.now(ZoneInfo('UTC'))
        captcha_post.send_after_message_num = int(after_greeting_number)
        captcha_post.status = CaptchaEnums.after_greeting
        await UpdateCaptchaPostService().update_specific_fields(
            bot_id_=str(bot_uuid),
            data={
                "status": captcha_post.status,
                "send_after_message_num": captcha_post.send_after_message_num
            },
            session=session
        )
        await update_captcha_post_in_cache(
            bot_id=str(unique_bot_id),
            captcha_post_data=captcha_post.to_dict(),
            redis_storage=redis_storage
        )

    await callback_captcha_when_to_send_menu(call=call, state=state, session=session, redis_storage=redis_storage,
                                             shared_session=shared_session)
