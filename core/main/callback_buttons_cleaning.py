from aiogram import types
from aiogram.utils.keyboard import InlineKeyboardBuilder

from core.kb import btn, ikb
from core.main.buttons import ButtonBack, ButtonCreateWithPic, ButtonCopy, \
    ButtonReady, ButtonGlobalCleaning, ButtonOnlyGreetings, ButtonOnlyMailings, ButtonAccordingToScheduler, \
    ButtonSchedule, ButtonLaunch, ButtonApproveSuccesData, ButtonChangeDate, ButtonRegularCleaning, ButtonEveryOtherDay, \
    ButtonEveryday, ButtonChange, ButtonDelete, ButtonStopCleaning
from core.main.callback_buttons import AutoAcceptableCD, BotAction, calender_builder, ApprovePostCD
from core.main.tools import CleaningEnums, RegularCleaningEnums
from domain.bots import BaseBot, ChildBot


def cleaning_main_menu_markup(regular_cleaning: bool, cleaning_in_process: bool) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    pic_rc = '🔸 ' if regular_cleaning else ''
    builder.row(
        ikb(pic_rc + ButtonRegularCleaning.text.value, "regular_cleaning_menu")
    )
    if cleaning_in_process:
        builder.row(
            btn(ButtonStopCleaning, "stop_task_cleaning")
        )
    builder.row(
        btn(ButtonBack, "main_menu"),
        btn(ButtonCreateWithPic, "create_task_cleaning")
    )

    return builder.as_markup()


def create_task_cleaning_markup(type_cleaning: CleaningEnums) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    pic_global = '🔸 ' if type_cleaning == CleaningEnums.global_cleaning.value else ''
    pic_only_greetings = '🔸 ' if type_cleaning == CleaningEnums.only_greetings.value else ''
    pic_only_mailings = '🔸 ' if type_cleaning == CleaningEnums.only_mailings.value else ''
    builder.row(
        ikb(pic_global + ButtonGlobalCleaning.text.value, AutoAcceptableCD(
            action=BotAction.SET_TYPE_CLEANING,
            index=CleaningEnums.global_cleaning.value
        ).pack())
    )
    builder.row(
        ikb(pic_only_greetings + ButtonOnlyGreetings.text.value, AutoAcceptableCD(
            action=BotAction.SET_TYPE_CLEANING,
            index=CleaningEnums.only_greetings.value
        ).pack()),
        ikb(pic_only_mailings + ButtonOnlyMailings.text.value, AutoAcceptableCD(
            action=BotAction.SET_TYPE_CLEANING,
            index=CleaningEnums.only_mailings.value
        ).pack())
    )

    builder.row(
        btn(ButtonBack, "main_cleaning_window"),
        btn(ButtonCopy, AutoAcceptableCD(
            action=BotAction.CHOICE_BOT_FOR_COPY_CLEANING,
            index="0"
        ).pack()),
        btn(ButtonReady, "offer_start_cleaning")
    )

    return builder.as_markup()


def pre_build_cleaning_markup(schedule_toggle: bool, schedule_pic: str):
    builder = InlineKeyboardBuilder()

    if schedule_toggle:
        builder.row(ikb(ButtonAccordingToScheduler.text.format(pic=schedule_pic), "cleaning_schedule_calendar")
        )

    builder.row(
        btn(ButtonSchedule, "cleaning_schedule")
    )
    builder.row(
        btn(ButtonBack, "create_task_cleaning"),
        btn(ButtonLaunch, "approve_cleaning_ready"),
    )

    return builder.as_markup()


def cleaning_copy_to_bots_markup(
        bots: BaseBot | tuple[ChildBot, ...],
        bots_copy: list[str]
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for bot in bots:
        pic = '🔸 ' if str(bot.id) in bots_copy else ''
        builder.row(ikb(pic + bot.name, AutoAcceptableCD(
            action=BotAction.CHOICE_BOT_FOR_COPY_CLEANING,
            index=str(bot.id)
        ).pack()))

    builder.row(
        btn(ButtonBack, "create_task_cleaning"),
        btn(ButtonCopy, "copy_cleaning_and_back_to_cleaning_post")
    )

    return builder.as_markup()


def cleaning_ready_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "offer_start_cleaning"),
        btn(ButtonLaunch, "launch_task_cleaning")
    )

    return builder.as_markup()


def cleaning_scheduled_markup(
        year: int,
        month: int,
        day: int,
        action: int,
        user_locale,
        expand=False
) -> types.InlineKeyboardMarkup:
    builder = calender_builder(
        year=year,
        month=month,
        day=day,
        action=action,
        expand=expand,
        user_locale=user_locale
    )

    builder.row(
        btn(ButtonBack, "offer_start_cleaning"),
    )
    return builder.as_markup()


def cleaning_scheduled_ready_markup(
        hour: int,
        minute: int,
        second: int,
        year: int,
        month: int,
        day: int
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        btn(ButtonApproveSuccesData, ApprovePostCD(
            action=BotAction.APPROVE_SCHEDULED_CLEANING,
            hour=hour,
            minute=minute,
            second=second,
            year=year,
            month=month,
            day=day
        ).pack())
    )
    builder.row(
        btn(ButtonChangeDate, "cleaning_schedule"),
    )
    builder.row(
        btn(ButtonBack, "offer_start_cleaning"),
    )
    return builder.as_markup()


def regular_scheduled_ready_markup(
        hour: int,
        minute: int,
        second: int,
        year: int,
        month: int,
        day: int
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        btn(ButtonApproveSuccesData, ApprovePostCD(
            action=BotAction.APPROVE_SCHEDULED_REGULAR_CLEANING,
            hour=hour,
            minute=minute,
            second=second,
            year=year,
            month=month,
            day=day
        ).pack())
    )
    builder.row(
        btn(ButtonChangeDate, "regular_cleaning_menu"),
    )
    builder.row(
        btn(ButtonBack, "main_cleaning_window"),
    )
    return builder.as_markup()


def set_interval_regular_cleaning_markup(regular_cleaning: RegularCleaningEnums) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    pic_everyday = '🔸 ' if regular_cleaning == RegularCleaningEnums.every_day.value else ''
    pic_other_everyday = '🔸 ' if regular_cleaning == RegularCleaningEnums.every_other_day.value else ''

    builder.row(
        ikb(pic_everyday + ButtonEveryday.text.value, AutoAcceptableCD(
                                       action=BotAction.SET_TYPE_REGULAR_CLEANING,
                                       index=RegularCleaningEnums.every_day.value
                                   ).pack()),
        ikb(pic_other_everyday + ButtonEveryOtherDay.text.value, AutoAcceptableCD(
                                       action=BotAction.SET_TYPE_REGULAR_CLEANING,
                                       index=RegularCleaningEnums.every_other_day.value
                                   ).pack())
    )
    builder.row(
        btn(ButtonBack, "main_cleaning_window")
    )

    return builder.as_markup()


def regular_cleaning_menu_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(btn(ButtonChange, "cleaning_change_regular_time"))
    builder.row(btn(ButtonDelete, "offer_cleaning_delete_regular_time"))
    builder.row(btn(ButtonBack, "main_cleaning_window"))

    return builder.as_markup()


def offer_cleaning_delete_regular_time_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "regular_cleaning_menu"),
        btn(ButtonDelete, "approve_delete_regular_time"),
    )

    return builder.as_markup()