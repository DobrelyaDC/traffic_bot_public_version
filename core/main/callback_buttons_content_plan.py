from aiogram import types
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from core.kb import btn, ikb
from core.main.buttons import ButtonBack, ButtonMailing, ButtonCleaning, ButtonApproveRequests, ButtonScheduledMailings, \
    ButtonScheduledCleanings, ButtonScheduledBulkRequests, ButtonChangeLinksSelectAll, ButtonDelete, ButtonLaunch, \
    ButtonEdit, ButtonDateWithPic, ButtonDuplicate, ButtonApply, ButtonApproveAll, ButtonChangeDate, \
    ButtonApproveSuccesData, ButtonOnlyMailings, ButtonOnlyGreetings, ButtonGlobalCleaning, ButtonCopy
from core.main.callback_buttons import calender_builder, TemporaryDate, BotAction, AutoAcceptableCD, BotCD, \
    ApprovePostCD, MyBotsPageCD, choice_bot_for_event_markup as _choice_bot_for_event_markup
from core.main.tools import Cleaning, BulkRequest
from domain.bots import BaseBot, ChildBot
from domain.bulk_requests import BulkRequestStatusChoices
from domain.cleaning import CleaningStatusChoices, CleaningEnums
from domain.mailings import MailingStatusChoices
from infrastructure.persistence import Mailing


def content_plan_main_menu_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(btn(ButtonMailing, "start_content_plan_mailing"))
    builder.row(btn(ButtonCleaning, "start_content_plan_cleaning"))
    builder.row(btn(ButtonApproveRequests, "start_content_plan_bulk_request"))

    builder.row(btn(ButtonBack, "main_menu"))

    return builder.as_markup()


def content_plan_mailing_menu_markup(
        mailings_dict: dict,
        temporary_date: TemporaryDate,
        user_locale: str,
        expand: bool = False
) -> types.InlineKeyboardMarkup:
    builder_mailings = InlineKeyboardBuilder()

    for key, value in mailings_dict.items():
        builder_mailings.row(ikb(value, AutoAcceptableCD(
            action=BotAction.CONTENT_PLAN_SELECT_MAILING,
            index=str(key)
        ).pack()))

    builder = calender_builder(
        year=temporary_date.year,
        month=temporary_date.month,
        day=temporary_date.day,
        action=BotAction.CONTENT_PLAN_CALENDAR,
        expand=expand,
        user_locale=user_locale
    )
    builder.row(btn(ButtonScheduledMailings, "content_plan_show_all_scheduled_mailings"))
    builder.row(btn(ButtonBack, "main_content_plan_window"))

    mailings_markup = builder_mailings.as_markup()
    builder_markup = builder.as_markup()

    buttons = []
    buttons.extend(mailings_markup.inline_keyboard)
    buttons.extend(builder_markup.inline_keyboard)

    merged_markup = InlineKeyboardMarkup(inline_keyboard=buttons)
    return merged_markup


def content_plan_cleaning_menu_markup(
        cleanings_dict: dict,
        temporary_date: TemporaryDate,
        user_locale: str,
        expand: bool = False
) -> types.InlineKeyboardMarkup:
    builder_cleanings = InlineKeyboardBuilder()

    for key, value in cleanings_dict.items():
        builder_cleanings.row(ikb(value, AutoAcceptableCD(
            action=BotAction.CONTENT_PLAN_SELECT_CLEANING,
            index=str(key)
        ).pack()))

    builder = calender_builder(
        year=temporary_date.year,
        month=temporary_date.month,
        day=temporary_date.day,
        action=BotAction.CONTENT_PLAN_CALENDAR,
        expand=expand,
        user_locale=user_locale
    )
    builder.row(btn(ButtonScheduledCleanings, "content_plan_show_all_scheduled_cleanings"))
    builder.row(btn(ButtonBack, "main_content_plan_window"))

    cleanings_markup = builder_cleanings.as_markup()
    builder_markup = builder.as_markup()

    buttons = []
    buttons.extend(cleanings_markup.inline_keyboard)
    buttons.extend(builder_markup.inline_keyboard)

    merged_markup = InlineKeyboardMarkup(inline_keyboard=buttons)
    return merged_markup


def content_plan_bulk_request_menu_markup(
        bulk_requests_dict: dict,
        temporary_date: TemporaryDate,
        user_locale: str,
        expand: bool = False
) -> types.InlineKeyboardMarkup:
    builder_bulk_requests = InlineKeyboardBuilder()

    for key, value in bulk_requests_dict.items():
        builder_bulk_requests.row(ikb(value, AutoAcceptableCD(
            action=BotAction.CONTENT_PLAN_SELECT_BULK_REQUEST,
            index=str(key)
        ).pack()))

    builder = calender_builder(
        year=temporary_date.year,
        month=temporary_date.month,
        day=temporary_date.day,
        action=BotAction.CONTENT_PLAN_CALENDAR,
        expand=expand,
        user_locale=user_locale
    )
    builder.row(btn(ButtonScheduledBulkRequests, "content_plan_show_all_scheduled_bulk_requests"))
    builder.row(btn(ButtonBack, "back_to_content_plan_bulk_request"))

    bulk_requests_markup = builder_bulk_requests.as_markup()
    builder_markup = builder.as_markup()

    buttons = []
    buttons.extend(bulk_requests_markup.inline_keyboard)
    buttons.extend(builder_markup.inline_keyboard)

    merged_markup = InlineKeyboardMarkup(inline_keyboard=buttons)
    return merged_markup


def content_plan_show_all_scheduled_mailings(mailings_dict: dict) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for key, value in mailings_dict.items():
        builder.row(ikb(value, AutoAcceptableCD(
            action=BotAction.CONTENT_PLAN_SELECT_MAILING,
            index=str(key)
        ).pack()))

    builder.row(btn(ButtonBack, "content_plan_mailing"))

    return builder.as_markup()


def content_plan_show_all_scheduled_cleanings(cleanings_dict: dict) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for key, value in cleanings_dict.items():
        builder.row(ikb(value, AutoAcceptableCD(
            action=BotAction.CONTENT_PLAN_SELECT_CLEANING,
            index=str(key)
        ).pack()))

    builder.row(btn(ButtonBack, "content_plan_cleaning"))

    return builder.as_markup()


def content_plan_show_all_scheduled_bulk_requests(bulk_requests_dict: dict) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for key, value in bulk_requests_dict.items():
        builder.row(ikb(value, AutoAcceptableCD(
            action=BotAction.CONTENT_PLAN_SELECT_BULK_REQUEST,
            index=str(key)
        ).pack()))

    builder.row(btn(ButtonBack, "content_plan_bulk_request"))

    return builder.as_markup()


def content_plan_choice_channel(channel_names: dict) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    buttons = []
    for key, value in channel_names.items():
        buttons.append(ikb(value, AutoAcceptableCD(
            action=BotAction.CONTENT_PLAN_CHOICE_CHANNEL,
            index=str(key)
        ).pack()))

    builder.row(*buttons, width=2)
    builder.row(btn(ButtonChangeLinksSelectAll, "content_plan_bulk_request"))
    builder.row(btn(ButtonBack, "main_content_plan_window"))

    return builder.as_markup()


def content_plan_cleaning_view_menu_markup(cleaning: Cleaning, represent_date: str) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(ikb(ButtonDateWithPic.text.format(pic=represent_date), "content_plan_cleaning_change_date"))
    if cleaning.status == CleaningStatusChoices.SCHEDULED:
        builder.row(btn(ButtonEdit, "content_plan_cleaning_edit"))
        builder.row(btn(ButtonLaunch, "content_plan_offer_start_cleaning"))
        builder.row(btn(ButtonDelete, "content_plan_offer_delete_cleaning"))

    builder.row(btn(ButtonBack, "content_plan_cleaning"))

    return builder.as_markup()


def content_plan_mailing_view_menu_markup(mailing: Mailing, represent_date: str) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(ikb(ButtonDateWithPic.text.format(pic=represent_date), "content_plan_mailing_change_date"))
    if mailing.status == MailingStatusChoices.SCHEDULED:
        builder.row(btn(ButtonEdit, "content_plan_mailing_edit"))
        builder.row(btn(ButtonDuplicate, "content_plan_offer_mailing_duplicate"))
        builder.row(btn(ButtonLaunch, "content_plan_offer_start_mailing"))
        builder.row(btn(ButtonDelete, "content_plan_offer_delete_mailing"))
    else:
        builder.row(btn(ButtonDuplicate, "content_plan_offer_mailing_duplicate"))

    builder.row(btn(ButtonBack, "back_to_content_plan_mailing"))

    return builder.as_markup()


def content_plan_bulk_request_view_menu_markup(
        bulk_request: BulkRequest,
        represent_date: str
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(ikb(ButtonDateWithPic.text.format(pic=represent_date), "content_plan_bulk_request_change_date"))
    if bulk_request.status == BulkRequestStatusChoices.SCHEDULED:
        builder.row(btn(ButtonEdit, "content_plan_bulk_request_edit"))
        builder.row(btn(ButtonLaunch, "content_plan_offer_start_bulk_request"))
        builder.row(btn(ButtonDelete, "content_plan_offer_delete_bulk_request"))

    builder.row(btn(ButtonBack, "content_plan_bulk_request"))

    return builder.as_markup()


def content_plan_offer_delete_bulk_request_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "content_plan_bulk_request_view_menu"),
        btn(ButtonDelete, "content_plan_approve_delete_bulk_request")
    )

    return builder.as_markup()


def content_plan_offer_delete_cleaning_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "content_plan_cleaning_view_menu"),
        btn(ButtonDelete, "content_plan_approve_delete_cleaning")
    )

    return builder.as_markup()


def content_plan_offer_delete_mailing_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "content_plan_mailing_view_menu"),
        btn(ButtonDelete, "content_plan_approve_delete_mailing")
    )

    return builder.as_markup()


def content_plan_offer_start_bulk_request_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "content_plan_bulk_request_view_menu"),
        btn(ButtonLaunch, "content_plan_approve_start_bulk_request")
    )

    return builder.as_markup()


def content_plan_offer_start_cleaning_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "content_plan_cleaning_view_menu"),
        btn(ButtonLaunch, "content_plan_approve_start_cleaning")
    )

    return builder.as_markup()


def content_plan_offer_start_mailing_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "content_plan_mailing_view_menu"),
        btn(ButtonLaunch, "content_plan_approve_start_mailing")
    )

    return builder.as_markup()


def content_plan_bulk_request_edit_markup(current_value: int) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    list_numbers = [100, 500, 1000, 5000, 10000]
    buttons = []
    custom_value = True if current_value != 0 else False
    for number in list_numbers:
        if current_value == number:
            custom_value = False
        pic_number = '🔸 ' if current_value == number else ''
        buttons.append(ikb(pic_number + str(number), BotCD(
            action=BotAction.CONTENT_PLAN_SET_LIMIT_APPROVE_SUBSCRIPTIONS,
            index=number
        ).pack()))
    builder.row(*buttons, width=5)
    pic_approve_all = '🔸 ' if current_value == 0 else ''
    builder.row(
        ikb(pic_approve_all + ButtonApproveAll.text.value, BotCD(
            action=BotAction.CONTENT_PLAN_SET_LIMIT_APPROVE_SUBSCRIPTIONS,
            index=0
        ).pack())
    )
    if custom_value:
        builder.row(
            ikb('🔸 ' + str(current_value), BotCD(
                action=BotAction.CONTENT_PLAN_SET_LIMIT_APPROVE_SUBSCRIPTIONS,
                index=current_value
            ).pack())
        )
    builder.row(
        btn(ButtonBack, "content_plan_bulk_request_view_menu"),
        btn(ButtonApply, "content_plan_save_limit_approve_subscriptions")
    )

    return builder.as_markup()


def content_plan_cleaning_edit_markup(type_cleaning: CleaningEnums) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    pic_global = '🔸 ' if type_cleaning == CleaningEnums.global_cleaning.value else ''
    pic_only_greetings = '🔸 ' if type_cleaning == CleaningEnums.only_greetings.value else ''
    pic_only_mailings = '🔸 ' if type_cleaning == CleaningEnums.only_mailings.value else ''
    builder.row(
        ikb(pic_global + ButtonGlobalCleaning.text.value, AutoAcceptableCD(
            action=BotAction.CONTENT_PLAN_SET_TYPE_CLEANING,
            index=CleaningEnums.global_cleaning.value
        ).pack())
    )
    builder.row(
        ikb(pic_only_greetings + ButtonOnlyGreetings.text.value, AutoAcceptableCD(
            action=BotAction.CONTENT_PLAN_SET_TYPE_CLEANING,
            index=CleaningEnums.only_greetings.value
        ).pack()),
        ikb(pic_only_mailings + ButtonOnlyMailings.text.value, AutoAcceptableCD(
            action=BotAction.CONTENT_PLAN_SET_TYPE_CLEANING,
            index=CleaningEnums.only_mailings.value
        ).pack())
    )

    builder.row(
        btn(ButtonBack, "content_plan_cleaning_view_menu"),
        btn(ButtonCopy, "content_plan_cleaning_start_copy_menu"),
        btn(ButtonApply, "content_plan_save_cleaning_type")
    )

    return builder.as_markup()


def content_plan_bulk_request_schedule_markup(
        temporary_date: TemporaryDate,
        action: int,
        user_locale,
        expand=False
) -> types.InlineKeyboardMarkup:
    builder = calender_builder(
        year=temporary_date.year,
        month=temporary_date.month,
        day=temporary_date.day,
        action=action,
        expand=expand,
        user_locale=user_locale
    )

    builder.row(
        btn(ButtonBack, "content_plan_bulk_request_view_menu"),
    )
    return builder.as_markup()


def content_plan_cleaning_schedule_markup(
        temporary_date: TemporaryDate,
        action: int,
        user_locale,
        expand=False
) -> types.InlineKeyboardMarkup:
    builder = calender_builder(
        year=temporary_date.year,
        month=temporary_date.month,
        day=temporary_date.day,
        action=action,
        expand=expand,
        user_locale=user_locale
    )

    builder.row(
        btn(ButtonBack, "content_plan_cleaning_view_menu"),
    )
    return builder.as_markup()


def content_plan_mailing_schedule_markup(
        temporary_date: TemporaryDate,
        action: int,
        user_locale,
        expand=False
) -> types.InlineKeyboardMarkup:
    builder = calender_builder(
        year=temporary_date.year,
        month=temporary_date.month,
        day=temporary_date.day,
        action=action,
        expand=expand,
        user_locale=user_locale
    )

    builder.row(
        btn(ButtonBack, "content_plan_mailing_view_menu"),
    )
    return builder.as_markup()


def content_plan_bulk_request_scheduled_ready_markup(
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
            action=BotAction.CONTENT_PLAN_APPROVE_SCHEDULED_BULK_REQUESTS,
            hour=hour,
            minute=minute,
            second=second,
            year=year,
            month=month,
            day=day
        ).pack())
    )
    builder.row(
        btn(ButtonChangeDate, "content_plan_bulk_request_schedule"),
    )
    builder.row(
        btn(ButtonBack, "content_plan_bulk_request_view_menu"),
    )
    return builder.as_markup()


def content_plan_cleaning_scheduled_ready_markup(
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
            action=BotAction.CONTENT_PLAN_APPROVE_SCHEDULED_CLEANING,
            hour=hour,
            minute=minute,
            second=second,
            year=year,
            month=month,
            day=day
        ).pack())
    )
    builder.row(
        btn(ButtonChangeDate, "content_plan_cleaning_schedule"),
    )
    builder.row(
        btn(ButtonBack, "content_plan_cleaning_view_menu"),
    )
    return builder.as_markup()


def content_plan_mailing_scheduled_ready_markup(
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
            action=BotAction.CONTENT_PLAN_APPROVE_SCHEDULED_MAILING,
            hour=hour,
            minute=minute,
            second=second,
            year=year,
            month=month,
            day=day
        ).pack())
    )
    builder.row(
        btn(ButtonChangeDate, "content_plan_mailing_schedule"),
    )
    builder.row(
        btn(ButtonBack, "content_plan_mailing_view_menu"),
    )
    return builder.as_markup()


def cleaning_copy_to_bots_markup(
        bots: dict,
        bot_id: str,
        bots_copy: list[str]
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for key, value in bots.items():
        if str(key) != str(bot_id):
            pic = '🔸 ' if str(key) in bots_copy else ''
            builder.row(ikb(pic + value, AutoAcceptableCD(
                action=BotAction.CONTENT_PLAN_CHOICE_BOT_FOR_COPY_CLEANING,
                index=str(key)
            ).pack()))

    builder.row(
        btn(ButtonBack, "content_plan_cleaning_edit"),
        btn(ButtonCopy, "content_plan_cleaning_copy_bot_ids")
    )

    return builder.as_markup()


def choice_bot_for_event_markup(
        bots: BaseBot | tuple[ChildBot, ...],
        current_page: int = 0,
        total_items: int = 0,
        start_index: int = 0,
        end_index: int = 0
):
    return _choice_bot_for_event_markup(
        bots=bots,
        action=BotAction.CONTENT_PLAN_SET_BOT,
        current_page=current_page,
        total_items=total_items,
        start_index=start_index,
        end_index=end_index,
        back_callback="content_plan_mailing_view_menu"
    )