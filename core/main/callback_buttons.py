import calendar
import enum
from datetime import timedelta, datetime
from urllib.parse import quote

from aiogram import types
from aiogram.filters.callback_data import CallbackData
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from babel.core import Locale
from babel.dates import get_month_names
from pydantic import field_validator

from core.kb import btn, ikb
from core.main.buttons import ButtonAddBot, ButtonBack, ButtonCleaning, ButtonMailing, ButtonCreatives, \
    ButtonMyBots, ButtonGreetings, ButtonCaptcha, ButtonChannels, ButtonRefresh, ButtonSettings, ButtonPurchase, \
    ButtonLanguage, ButtonContentPlan, ButtonCollapseCalendar, ButtonExpandCalendar, ButtonClose, ButtonTry, \
    ButtonTellFriendsURL, ButtonTellFriends
from core.main.tools import IndexKeyboardMapper, HumanReadableAbbrData
from domain.bots import BaseBot, ChildBot


class BotAction(enum.IntEnum):
    SELECT_BOT = 0
    SWITCH_BOT = 1
    SETTINGS_SETUP_TIMEZONE = 2
    SETTINGS_APPROVE_TIMEZONE = 3
    SETTINGS_CHANGE_NOTIFY_MESSAGE = 4
    SETTINGS_CHANGE_KEYBOARD = 5
    NEW_EVENT = 6
    CHANGE_LANGUAGE = 7
    CHANGE_CREATIVE_LINK_CLICK = 8
    SELECT_CREATIVE_LINK_CLICK = 9
    CHOICE_CREATIVE = 10
    CHOICE_BOT_FOR_COPY_CREATIVE = 11
    CHANGE_KEYBOARD_TYPE = 12
    TOGGLE_CAPTCHA_STATUS = 13
    SELECT_NUMBER_AFTER_GREETING = 14
    CHANGE_GREETING_LINK_CLICK = 15
    SELECT_GREETING_LINK_CLICK = 16
    CHOICE_BOT_FOR_COPY_GREETING = 17
    SELECT_DELAY_TIMER = 18
    SELECT_CLEANING_TIMER = 19
    SELECT_GREETING_TYPE = 20
    SELECT_REPEAT_REQUEST_TIMER = 21
    CHOICE_BOT_FOR_COPY_MAILING = 22
    CHANGE_MAILING_LINK_CLICK = 23
    SELECT_MAILING_LINK_CLICK = 24
    SELECT_MAILING_TYPE = 25
    SELECT_CLEANING_MAILING_TIMER = 26
    MAILING_CALENDAR = 27
    APPROVE_SCHEDULED_MAILING = 28
    SET_TYPE_CLEANING = 29
    CHOICE_BOT_FOR_COPY_CLEANING = 30
    CLEANING_CALENDAR = 31
    APPROVE_SCHEDULED_CLEANING = 32
    APPROVE_SCHEDULED_REGULAR_CLEANING = 33
    SET_TYPE_REGULAR_CLEANING = 34
    CHOICE_CHANNEL = 35
    TOGGLE_CHANNEL_SCHEDULE = 36
    ADD_SCHEDULE_APPROVE_PENDING = 37
    CHANNEL_APPROVE_SETTINGS_TIME = 38
    SET_LIMIT_APPROVE_SUBSCRIPTIONS = 39
    SET_AUTO_ACCEPT_TYPE = 40
    SET_AUTO_ACCEPT_BUSINESS_HOURS = 41
    SET_AUTO_ACCEPT_DELAY = 42
    CHOICE_REGULAR_WEEKDAY = 43
    REMOVE_TIME_REGULAR_WEEKDAY = 44
    CHOICE_TIME_REGULAR_WEEKDAY = 45
    ADD_NEW_REGULAR_ACCEPT_TIME = 46
    APPROVE_PENDING = 47
    DECLINE_PENDING = 48
    MASSIVE_APPROVE_REQUESTS_CALENDAR = 49
    SELECT_GREETING = 50
    SELECT_GREETING_TYPE_TO_CHANGE_ORDER = 51
    SELECT_GREETING_TO_CHANGE_ORDER = 52
    MOVE_GREETING = 53
    APPROVE_SCHEDULED_BULK_REQUESTS = 54
    CHOICE_SCHEDULE_WEEKDAY = 55
    CHOICE_TIME_SCHEDULE_WEEKDAY = 56
    CHANGE_TIME_TYPE_SCHEDULE = 57
    CHANGE_SCHEDULE_READ_PART = 58
    SET_NEW_TIME_TYPE = 59
    CONTENT_PLAN_CALENDAR = 60
    CONTENT_PLAN_CHOICE_CHANNEL = 61
    CONTENT_PLAN_SELECT_CLEANING = 62
    CONTENT_PLAN_SELECT_MAILING = 63
    CONTENT_PLAN_SELECT_BULK_REQUEST = 64
    CONTENT_PLAN_SET_LIMIT_APPROVE_SUBSCRIPTIONS = 65
    CONTENT_PLAN_MASSIVE_APPROVE_REQUESTS_CALENDAR = 66
    CONTENT_PLAN_APPROVE_SCHEDULED_BULK_REQUESTS = 67
    CONTENT_PLAN_SET_TYPE_CLEANING = 68
    CONTENT_PLAN_CLEANING_CALENDAR = 69
    CONTENT_PLAN_APPROVE_SCHEDULED_CLEANING = 70
    CONTENT_PLAN_CHOICE_BOT_FOR_COPY_CLEANING = 71
    CONTENT_PLAN_MAILING_CALENDAR = 72
    CONTENT_PLAN_SET_BOT = 73
    CONTENT_PLAN_APPROVE_SCHEDULED_MAILING = 74
    SELECT_BOT_FOR_PRIME = 75
    CHOICE_SUBSCRIPTION = 76
    CHOICE_SUBSCRIPTION_DAYS = 77
    TOGGLE_OPTIONAL_CAPTCHA_STATUS = 78
    CHOICE_BRANCH = 79
    CHANGE_BRANCH_STRAIGHT = 80
    CHANGE_BRANCH_IN_POST = 81
    SELECT_BRANCH_FOR_GREETING_MENU = 82
    SELECT_BRANCH_FOR_MAIN_GREETING_MENU = 83
    MY_BOTS_PAGE = 84


class TemporaryDate:
    year: int
    month: int
    day: int

    def __init__(self, year: int, month: int, day: int):
        self.year = year
        self.month = month
        self.day = day


class LanguageCD(CallbackData, prefix='lang'):
    action: BotAction
    target: str


class ApprovePostCD(CallbackData, prefix="aps"):
    action: BotAction
    hour: int = 0
    minute: int = 0
    second: int = 0
    year: int = 0
    month: int = 0
    day: int = 0


class AutoAcceptableCD(CallbackData, prefix='ac'):
    action: BotAction
    index: str = ""
    uuid: str = " "


class CaptchaTypeCD(CallbackData, prefix='ct'):
    action: BotAction
    type: bool = False


class BotCD(CallbackData, prefix='bot'):
    action: BotAction
    index: int = 0


class MyBotsPageCD(CallbackData, prefix='mbp'):
    action: BotAction
    current_page: int = 0
    target_action: int = -1


class CalendarCD(CallbackData, prefix="calendar"):
    action: BotAction
    act: str = ""
    year: int = 0
    month: int = 0
    day: int = 0
    expand: bool = False

    @field_validator("act", mode='before')
    def transform_id_to_str(cls, value) -> str:
        return str(value)


class EditPostLinkCD(CallbackData, prefix='plcd'):
    action: BotAction
    index: str = ""
    current_page: int = 0

    @field_validator("index", mode='before')
    def transform_id_to_str(cls, value) -> str:
        return str(value)


class EditPostLinks(CallbackData, prefix='plk'):
    action: BotAction
    index: str = ""
    nested_index: int = 0
    is_button: int = 0

    @field_validator("index", mode='before')
    def transform_id_to_str(cls, value) -> str:
        return str(value)


class PostChannelCD(CallbackData, prefix='pc'):
    action: BotAction
    act: str = ""
    channel_id: str = ""

    @field_validator("channel_id", "act", mode='before')
    def transform_id_to_str(cls, value) -> str:
        return str(value)


def start_window_markup(keyboard_dict: dict) -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()

    buttons = []
    mapper = IndexKeyboardMapper().index_from_db_names
    for key, value in keyboard_dict.items():
        if value:
            current_name = str(mapper.get(key, ""))
            if len(current_name) > 0:
                buttons.append(KeyboardButton(text=current_name))

    builder.row(*buttons, width=2)
    builder.row(
        KeyboardButton(text=ButtonMyBots.text.value)
    )
    return builder.as_markup(resize_keyboard=True)


def my_bots_panel_markup(
    bots: BaseBot | tuple[ChildBot, ...],
    current_page: int = 0,
    total_items: int = 0,
    start_index: int = 0,
    end_index: int = 0
):
    builder = InlineKeyboardBuilder()
    for i, bot in enumerate(bots, start=start_index):
        builder.row(ikb(bot.name, AutoAcceptableCD(
            action=BotAction.SELECT_BOT,
            index=str(i),
            uuid=str(bot.id)
        ).pack()))

    arrow_buttons = []
    if current_page > 0:
        arrow_buttons.append(ikb("⇦", MyBotsPageCD(
            action=BotAction.MY_BOTS_PAGE,
            current_page=current_page - 1
        ).pack()))
    if end_index < total_items:
        arrow_buttons.append(ikb("⇨", MyBotsPageCD(
            action=BotAction.MY_BOTS_PAGE,
            current_page=current_page + 1
        ).pack()))
    if arrow_buttons:
        builder.row(*arrow_buttons, width=2)

    builder.row(btn(ButtonAddBot, "add_new_bot"))

    return builder.as_markup()


def add_bot_markup():
    builder = InlineKeyboardBuilder()

    builder.row(btn(ButtonAddBot, "add_new_bot"))

    return builder.as_markup()


def back_to_markup(callback_data):
    builder = InlineKeyboardBuilder()

    builder.row(btn(ButtonBack, callback_data))

    return builder.as_markup()


def main_menu_markup(bots: BaseBot | tuple[ChildBot, ...]):
    builder = InlineKeyboardBuilder()

    if len(bots) > 1:
        builder.row(
            ikb('⇦', BotCD(
                action=BotAction.SWITCH_BOT,
                index=-1
            ).pack()),
            ikb('⇨', BotCD(
                action=BotAction.SWITCH_BOT,
                index=1
            ).pack())
        )

    builder.row(
        ikb('💬 ' + ButtonGreetings.text.value, "main_greeting_window"),
        ikb(ButtonMailing.text.value + ' 📢', "main_mailing_window")
    )
    builder.row(
        ikb('🧩 ' + ButtonCaptcha.text.value, "main_captcha_window"),
        ikb(ButtonCleaning.text.value + ' 🧹', "main_cleaning_window")
    )
    builder.row(
        ikb('🕹️ ' + ButtonChannels.text.value, "main_channels_window"),
        ikb(ButtonPurchase.text.value + ' 💲', "main_purchase_window")
    )
    builder.row(
        btn(ButtonContentPlan, "main_content_plan_window"),
        btn(ButtonCreatives, "main_creative_window")
    )
    builder.row(
        btn(ButtonBack, "my_bots"),
        btn(ButtonSettings, "main_settings_window"),
        ikb(ButtonRefresh.text.value + ' 🔄', "main_menu_refresh")
    )

    return builder.as_markup()


def choice_bot_for_event_markup(
        bots: BaseBot | tuple[ChildBot, ...],
        action: BotAction,
        current_page: int = 0,
        total_items: int = 0,
        start_index: int = 0,
        end_index: int = 0,
        back_callback: str = None
):
    builder = InlineKeyboardBuilder()
    for i, bot in enumerate(bots, start=start_index):
        builder.row(ikb(bot.name, AutoAcceptableCD(
            action=action,
            index=str(i),
            uuid=str(bot.id)
        ).pack()))

    arrow_buttons = []
    if current_page > 0:
        arrow_buttons.append(ikb("⇦", MyBotsPageCD(
            action=BotAction.MY_BOTS_PAGE,
            current_page=current_page - 1,
            target_action=int(action)
        ).pack()))
    if end_index < total_items:
        arrow_buttons.append(ikb("⇨", MyBotsPageCD(
            action=BotAction.MY_BOTS_PAGE,
            current_page=current_page + 1,
            target_action=int(action)
        ).pack()))
    if arrow_buttons:
        builder.row(*arrow_buttons, width=2)

    if back_callback:
        builder.row(btn(ButtonBack, back_callback))

    return builder.as_markup()


def change_language_markup(current, cls_callback, action) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    prefix = "🔸 "
    extra_text_ua = prefix if current == "uk" else ""
    extra_text_en = prefix if current == "en" else ""
    extra_text_ru = prefix if current == "ru" else ""
    builder.row(
        ikb(extra_text_ua + ButtonLanguage.ukrainian_lang.value, cls_callback(
            target="uk",
            action=action
        ).pack()),
        ikb(extra_text_en + ButtonLanguage.english_lang.value, cls_callback(
            target="en",
            action=action
        ).pack()),
        ikb(extra_text_ru + ButtonLanguage.russian_lang.value, cls_callback(
            target="ru",
            action=action
        ).pack())
    )
    return builder.as_markup()


def calender_builder(
        year: int,
        month: int,
        day: int,
        action: BotAction,
        user_locale,
        expand: bool = False
) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()

    ignore_callback = CalendarCD(action=action, act="IGNORE", year=year, month=month, day=day, expand=expand).pack()

    month_names = get_month_names('wide', locale=Locale(user_locale))
    month_name = month_names[month].capitalize()

    month_calendar = calendar.monthcalendar(year, month)

    current_date = datetime(year, month, day)
    previous_day = current_date - timedelta(days=1)
    next_day = current_date + timedelta(days=1)

    prev_day_of_week = calendar.weekday(previous_day.year, previous_day.month, previous_day.day)
    prev_day_name = HumanReadableAbbrData.days[prev_day_of_week].value

    current_day_of_week = calendar.weekday(year, month, day)
    current_day_name = HumanReadableAbbrData.days[current_day_of_week].value

    next_day_of_week = calendar.weekday(next_day.year, next_day.month, next_day.day)
    next_day_name = HumanReadableAbbrData.days[next_day_of_week].value

    next_month = month
    next_year = year

    prev_month = month
    prev_year = year

    if month + 1 <= 12:
        next_month = month + 1
    else:
        next_month = 1
        next_year = year + 1

    if month - 1 > 0:
        prev_month = month - 1
    else:
        prev_month = 12
        prev_year = year - 1

    if expand:
        builder.row(
            ikb("←", CalendarCD(
                action=action,
                act="DAY",
                year=prev_year,
                month=prev_month,
                day=1,
                expand=expand).pack()),
            ikb("{month} {year}".format(month=month_name, year=year), ignore_callback),
            ikb("→", CalendarCD(
                action=action,
                act="DAY",
                year=next_year,
                month=next_month,
                day=1,
                expand=expand).pack())
        )
        month_calendar_next = calendar.monthcalendar(year=next_year, month=next_month)
        month_calendar_prev = calendar.monthcalendar(year=prev_year, month=prev_month)

        month_calendar_next = list(filter(lambda x: x != 0, month_calendar_next[0]))
        flattened_list = []
        for sublist in month_calendar_prev:
            flattened_list.extend(sublist)

        month_calendar_prev = list(filter(lambda x: x != 0, flattened_list))

        buttons = []
        count_week = 0
        week_calendar = month_calendar[0].count(0)
        for week in month_calendar:
            for day_calendar in week:
                if day_calendar == 0:
                    if count_week == 0:
                        cur_day = month_calendar_prev.pop(len(month_calendar_prev) - week_calendar)
                        week_calendar -= 1
                        buttons.append(ikb(str(cur_day), CalendarCD(
                                action=action,
                                act="DAY",
                                year=prev_year,
                                month=prev_month,
                                day=cur_day,
                                expand=expand).pack()))
                    else:
                        cur_day = month_calendar_next.pop(0)
                        buttons.append(ikb(str(cur_day), CalendarCD(
                                action=action,
                                act="DAY",
                                year=next_year,
                                month=next_month,
                                day=cur_day,
                                expand=expand).pack()))
                else:
                    buttons.append(ikb("{pic}".format(pic="🔸" if day_calendar == day else "") + str(day_calendar), CalendarCD(
                            action=action,
                            act="DAY",
                            year=current_date.year,
                            month=current_date.month,
                            day=day_calendar,
                            expand=expand).pack()))

            count_week += 1

        builder.row(*buttons, width=7)

    builder.row(
        ikb("←{day_name}, {day} {month}".format(
            day_name=prev_day_name,
            day=previous_day.day,
            month=month_names[previous_day.month]
        ), CalendarCD(
            action=action,
            act="DAY",
            year=previous_day.year,
            month=previous_day.month,
            day=previous_day.day,
            expand=expand).pack()),
        ikb("{day_name}, {day} {month}".format(
            action=action,
            day_name=current_day_name,
            day=current_date.day,
            month=month_names[current_date.month]
        ), ignore_callback),
        ikb("{day_name}, {day} {month}→".format(
            action=action,
            day_name=next_day_name,
            day=next_day.day,
            month=month_names[next_day.month]
        ), CalendarCD(
            action=action,
            act="DAY",
            year=next_day.year,
            month=next_day.month,
            day=next_day.day,
            expand=expand).pack())
    )
    if expand is False:
        builder.row(btn(ButtonExpandCalendar, CalendarCD(
            action=action,
            act="DAY",
            year=year,
            month=month,
            day=day,
            expand=True).pack()))
    else:
        builder.row(btn(ButtonCollapseCalendar, CalendarCD(
            action=action,
            act="DAY",
            year=year,
            month=month,
            day=day,
            expand=False).pack()))

    return builder


def close_button() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        btn(ButtonClose, "close_message"),
    )
    return builder.as_markup()


def partners_markup(ref_link) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    try_text = quote(ButtonTry.text.value, safe='')
    try_text = try_text.replace(' ', '%20')
    tell_friends = quote(ButtonTellFriendsURL.text.value, safe='')
    tell_friends = tell_friends.replace(' ', '%20')

    telegram_share_link = f"https://t.me/share/url?url={try_text} {ref_link}&text={tell_friends}"

    builder.row(btn(ButtonTellFriends, url=telegram_share_link)
    )

    return builder.as_markup()
