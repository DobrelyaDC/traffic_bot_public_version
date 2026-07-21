import calendar
import datetime

from aiogram import types
from aiogram.types import InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from babel.core import Locale
from babel.dates import get_month_names

from core.kb import btn, ikb
from core.main.buttons import ButtonBack, ButtonStatistics, ButtonMessage, ButtonCreate, ButtonEdit, ButtonChangeText, \
    ButtonDetachMedia, ButtonAttachMedia, ButtonRemoveDescription, ButtonChangeDescription, ButtonAddDescription, \
    ButtonSpoilerWithPic, ButtonKeyboard, ButtonPreview, ButtonSave, ButtonEditPostMedia, ButtonStandardKeyboard, \
    ButtonBigKeyboard, ButtonCaptcha, ButtonBeforeGreeting, ButtonAfterGreeting, ButtonApply, ButtonOptionalCaptcha, \
    ButtonStatisticsClicks, ButtonWeek, ButtonDay, ButtonMonth
from core.main.callback_buttons import BotAction, CaptchaTypeCD, AutoAcceptableCD
from core.main.message_bank import BaseMessages
from core.main.tools import wrapper_buttons, CaptchaPost, MediaFormat, CaptchaEnums, HumanReadableAbbrData
from core_settings import settings


def captcha_main_menu_markup(status_captcha: CaptchaEnums, after_greeting: str = "") -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if status_captcha == CaptchaEnums.off.value:
        when_to_send_text = ButtonCaptcha.text.value + ' ' + BaseMessages.f_full_off.value
    elif status_captcha == CaptchaEnums.before_greeting.value:
        when_to_send_text = ButtonBeforeGreeting.text.value
    else:
        when_to_send_text = ButtonAfterGreeting.text.format(number=" " + after_greeting)
    builder.row(btn(ButtonMessage, "captcha_message_menu"))
    builder.row(ikb(when_to_send_text, "captcha_when_to_send_menu"))
    builder.row(
        btn(ButtonBack, "main_menu"),
        btn(ButtonStatistics, "captcha_analytics")
    )

    return builder.as_markup()


def captcha_after_greeting_menu_markup(after_greeting: str = "") -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    max_greetings = settings.MAX_GREETINGS
    buttons = []
    for i in range(max_greetings):
        number = str(i + 1)
        pic_number = '🔸 ' if number == after_greeting else ''
        buttons.append(ikb(pic_number + number, AutoAcceptableCD(
            action=BotAction.SELECT_NUMBER_AFTER_GREETING,
            index=number
        ).pack()))
    builder.row(*buttons, width=5)
    builder.row(
        btn(ButtonBack, "captcha_when_to_send_menu"),
        btn(ButtonApply, "captcha_after_greeting_save")
    )

    return builder.as_markup()


def captcha_when_to_send_menu_markup(is_optional: bool, status_captcha: CaptchaEnums,
                                     after_greeting: str = "") -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    pic_captcha = '🔸 ' if status_captcha == CaptchaEnums.off.value else ''
    pic_before = '🔸 ' if status_captcha == CaptchaEnums.before_greeting.value else ''
    pic_after = '🔸 ' if status_captcha == CaptchaEnums.after_greeting.value else ''
    pic_optional = '🔸 ' if is_optional else ''
    if status_captcha == CaptchaEnums.after_greeting.value:
        after_greeting = " " + after_greeting
    else:
        after_greeting = ""
    builder.row(ikb(pic_captcha + ButtonCaptcha.text.value + ' ' + BaseMessages.f_full_off.value, AutoAcceptableCD(
                                               action=BotAction.TOGGLE_CAPTCHA_STATUS,
                                               index=CaptchaEnums.off.value
                                           ).pack()))
    builder.row(ikb(pic_before + ButtonBeforeGreeting.text.value, AutoAcceptableCD(
                                               action=BotAction.TOGGLE_CAPTCHA_STATUS,
                                               index=CaptchaEnums.before_greeting.value
                                           ).pack()))
    builder.row(ikb(pic_after + ButtonAfterGreeting.text.format(number=after_greeting), "captcha_after_greeting_menu"))
    builder.row(
        btn(ButtonBack, "main_captcha_window"),
        ikb(ButtonOptionalCaptcha.text.value + ' ' + pic_optional, AutoAcceptableCD(
                                       action=BotAction.TOGGLE_OPTIONAL_CAPTCHA_STATUS,
                                       index="0"
                                   ).pack())
    )

    return builder.as_markup()


def captcha_message_menu_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(btn(ButtonEdit, "captcha_edit_message"))
    builder.row(
        btn(ButtonBack, "back_to_captcha_main_menu"),
        btn(ButtonCreate, "captcha_create_new_message")
    )

    return builder.as_markup()


def offer_set_new_keyboard_markup(resize_buttons: True) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    pic_standard = '🔸 ' if resize_buttons else ''
    pic_big = '' if resize_buttons else ' 🔸'
    builder.row(
        ikb(pic_standard + ButtonStandardKeyboard.text.value, CaptchaTypeCD(
            action=BotAction.CHANGE_KEYBOARD_TYPE,
            type=True
        ).pack()),
        ikb(ButtonBigKeyboard.text.value + pic_big, CaptchaTypeCD(
            action=BotAction.CHANGE_KEYBOARD_TYPE,
            type=False
        ).pack())
    )
    builder.row(btn(ButtonBack, "back_to_captcha_post"))

    return builder.as_markup()


def _build_post_buttons(builder, post):
    for button in get_buttons_markup(post.buttons_url):
        builder.row(*button)

    return builder


def get_buttons_markup(buttons_url: str) -> list[list[InlineKeyboardButton]]:
    list_buttons = wrapper_buttons(buttons_url)
    buttons = []
    for button_text in list_buttons:
        parts = button_text.split(" | ")
        button_instances = []
        for name in parts:
            button_instances.append(ikb(name, "available_after_publishing"))
        buttons.append(button_instances)

    return buttons


def captcha_post_markup_review(captcha_post: CaptchaPost):
    builder = InlineKeyboardBuilder()
    builder = _build_post_buttons(builder, captcha_post)
    return builder.as_markup()


def captcha_edit_post_markup(captcha_post: CaptchaPost):
    builder = InlineKeyboardBuilder()

    builder = _build_post_buttons(builder, captcha_post)

    builder.row(
        ikb('➖➖➖➖➖➖➖➖➖➖➖➖➖', "null"),
    )

    if captcha_post.format == MediaFormat.text:
        builder = _build_post_text_buttons(builder, captcha_post)
    elif captcha_post.is_media_format():
        builder = build_post_media_buttons(builder, captcha_post)

    builder.row(
        btn(ButtonKeyboard, "captcha_edit_keyboard")
    )
    preview_pic = BaseMessages.off.value if captcha_post.preview else BaseMessages.on.value

    if captcha_post.format == MediaFormat.text:
        builder.row(
            ikb('🔕' if captcha_post.disable_notification else '🔔', "captcha_toggle_notification"),
            ikb(ButtonPreview.text.format(preview=preview_pic), "captcha_toggle_preview")
        )

    if captcha_post.edit:
        builder.row(
            btn(ButtonBack, "captcha_message_menu"),
            btn(ButtonSave, "captcha_post_changes_save")
        )
    else:
        builder.row(
            btn(ButtonBack, "captcha_message_menu"),
            btn(ButtonSave, "captcha_post_save")
        )

    return builder.as_markup()


def _build_post_text_buttons(builder, post):
    builder.row(btn(ButtonChangeText, "captcha_change_post_description"))
    if len(post.media_url) > 0:
        builder.row(btn(ButtonDetachMedia, "captcha_remove_post_media"))
    else:
        builder.row(btn(ButtonAttachMedia, "captcha_attach_post_media"))
    return builder


def build_post_media_buttons(builder, post):
    spoiler_pic = BaseMessages.on.value if post.has_spoiler else BaseMessages.off.value
    if len(post.text) > 0:
        builder.row(btn(ButtonRemoveDescription, "captcha_remove_post_description"))
        builder.row(btn(ButtonChangeDescription, "captcha_change_post_description"))
    else:
        builder.row(btn(ButtonAddDescription, "captcha_add_post_description"))

    if post.format in [MediaFormat.photo, MediaFormat.video, MediaFormat.animation, MediaFormat.audio, MediaFormat.document]:
        builder.row(
            btn(ButtonEditPostMedia, "captcha_edit_media")
        )

    if not post.is_media_group_document():
        builder.row(
            ikb('🔕' if post.disable_notification else '🔔', "captcha_toggle_notification"),
            ikb(ButtonSpoilerWithPic.text.format(pic=spoiler_pic), "captcha_spoiler_post"))
    return builder


def get_week_ranges(current_date: datetime) -> tuple[datetime, datetime, datetime]:
    """Get start dates for previous, current and next week ranges"""
    # Get the day of the month
    day = current_date.day
    month_last_day = calendar.monthrange(current_date.year, current_date.month)[1]

    # Define the standard week ranges for this month
    ranges = [
        (1, 7),
        (8, 14),
        (15, 21),
        (22, 28)
    ]

    # Add the last range only if month has more than 28 days
    if month_last_day > 28:
        ranges.append((29, month_last_day))

    # Find current range
    current_range = next((r for r in ranges if r[0] <= day <= r[1]), ranges[-1])
    current_idx = ranges.index(current_range)

    # Initialize dates
    prev_date = current_date
    next_date = current_date

    # Handle previous range
    if current_idx == 0:
        # If we're in the first range, go to previous month
        prev_date = add_months(current_date, -1)
        prev_last_day = calendar.monthrange(prev_date.year, prev_date.month)[1]
        if prev_last_day >= 29:
            prev_date = prev_date.replace(day=29)
        else:
            prev_date = prev_date.replace(day=22)
    else:
        # Just go to previous range in same month
        prev_date = current_date.replace(day=ranges[current_idx - 1][0])

    # Handle next range
    if current_idx == len(ranges) - 1:
        # If we're in the last range, go to next month
        next_date = add_months(current_date, 1)
        next_date = next_date.replace(day=1)
    else:
        # Just go to next range in same month
        next_date = current_date.replace(day=ranges[current_idx + 1][0])

    # Set current date to start of current range
    current_date = current_date.replace(day=current_range[0])

    return prev_date, current_date, next_date


def add_months(date: datetime, months: int) -> datetime:
    """Add months to date safely handling month transitions"""
    # Calculate new year and month
    year = date.year + ((date.month + months - 1) // 12)
    month = ((date.month + months - 1) % 12) + 1

    # Get the last day of target month
    _, last_day = calendar.monthrange(year, month)

    # Use the minimum of current day and last day of target month
    new_day = min(date.day, last_day)

    return date.replace(year=year, month=month, day=new_day)


def format_week_button_text(date: datetime) -> str:
    """Format week button text showing date range"""
    start_day = date.day
    # Find the end day
    if start_day == 1:
        end_day = 7
    elif start_day == 8:
        end_day = 14
    elif start_day == 15:
        end_day = 21
    elif start_day == 22:
        end_day = 28
    else:  # start_day is 29
        end_day = calendar.monthrange(date.year, date.month)[1]

    return f"{start_day:02d}-{end_day:02d}"


def _build_analytics_buttons(
        builder: InlineKeyboardBuilder,
        current_date: datetime.datetime,
        user_locale: str,
        period: str
):
    # Get localized month names
    locale = Locale(user_locale)
    month_names = get_month_names('abbreviated', locale=locale)
    month_names = {k: v.replace(".", "") for k, v in month_names.items()}

    # Get current month number and adjacent months
    current_month = current_date.month
    prev_month = 12 if current_month == 1 else current_month - 1
    next_month = 1 if current_month == 12 else current_month + 1

    # Get week number and dates
    current_week = current_date.isocalendar()[1]
    prev_week = (current_date - datetime.timedelta(days=7)).isocalendar()[1]
    next_week = (current_date + datetime.timedelta(days=7)).isocalendar()[1]

    previous_day = current_date - datetime.timedelta(days=1)
    next_day = current_date + datetime.timedelta(days=1)

    prev_day_name = HumanReadableAbbrData.days[previous_day.weekday()].value
    current_day_name = HumanReadableAbbrData.days[current_date.weekday()].value
    next_day_name = HumanReadableAbbrData.days[next_day.weekday()].value

    date_prev = "{abbr_day}, {day} {month}".format(
        abbr_day=prev_day_name,
        day=previous_day.day,
        month=month_names[previous_day.month]
    )
    date_curr = "{abbr_day}, {day} {month}".format(
        abbr_day=current_day_name,
        day=current_date.day,
        month=month_names[current_date.month]
    )
    date_next = "{abbr_day}, {day} {month}".format(
        abbr_day=next_day_name,
        day=next_day.day,
        month=month_names[next_day.month]
    )
    prev_date, curr_date, next_date = get_week_ranges(current_date)
    # Navigation buttons based on period
    period_buttons = {
        'DAY': [
            ikb(f"←{date_prev}", "captcha_day:prev"),
            ikb(f"{date_curr}", "captcha_day:skip"),
            ikb(f"{date_next}→", "captcha_day:next")
        ],
        'WEEK': [
            ikb(f"←{format_week_button_text(prev_date)} {month_names[prev_date.month]}", "captcha_week:prev"),
            ikb(f"{format_week_button_text(curr_date)} {month_names[curr_date.month]}", "captcha_week:skip"),
            ikb(f"{format_week_button_text(next_date)} {month_names[next_date.month]}→", "captcha_week:next")
        ],
        'MONTH': [
            ikb(f"←{month_names[prev_month]} {current_date.year if prev_month != 12 else current_date.year - 1}", "captcha_month:prev"),
            ikb(f"{month_names[current_month]} {current_date.year}", "captcha_week:skip"),
            ikb(f"{month_names[next_month]} {current_date.year if next_month != 1 else current_date.year + 1}→", "captcha_month:next")
        ]
    }

    # Add navigation buttons for the current period
    builder.row(*period_buttons[period])  # Default to month view, you can change this based on state

    # Time period selector buttons (Day/Week/Month)
    pic_day = '🔸 ' if period == 'DAY' else ''
    pic_week = ' 🔸' if period == 'WEEK' else ''
    pic_month = '🔸 ' if period == 'MONTH' else ''

    builder.row(
        ikb(pic_day + ButtonDay.text.value, "captcha_period:day"),
        ikb(ButtonWeek.text.value + pic_week, "captcha_period:week"),
    )
    builder.row(
        ikb(pic_month + ButtonMonth.text.value, "captcha_period:month")
    )

    return builder


def captcha_analytics_buttons(current_date: datetime.datetime, period: str, user_locale: str):
    builder = InlineKeyboardBuilder()

    builder = _build_analytics_buttons(builder, current_date, user_locale, period)

    builder.row(
        btn(ButtonStatisticsClicks, "captcha_statistics")
    )
    builder.row(
        btn(ButtonBack, "main_captcha_window")
    )
    return builder.as_markup()