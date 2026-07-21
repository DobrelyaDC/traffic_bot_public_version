from aiogram import types
from aiogram.utils.keyboard import InlineKeyboardBuilder

from core.kb import btn, ikb
from core.main.buttons import ButtonBack, ButtonAddChannel, ButtonRefresh, ButtonDelete, ButtonSupport, \
    ButtonHandleMassiveRequests, ButtonAutoAccept, ButtonRegularAccept, ButtonAcceptSettings, \
    ButtonApproveAll, ButtonApply, ButtonAccordingToScheduler, ButtonCheckJoined, \
    ButtonDeclineAllPendings, ButtonApproveAllPendings, ButtonCancelRunningJob, ButtonTrashResetIndicators, \
    ButtonDisable, ButtonAfterRequest, ButtonAfterCaptcha, ButtonDelay, ButtonDeclineAll, ButtonBusinessHours, \
    ButtonAllIntervals, ButtonAddTime, ButtonScheduleAcceptRequests, ButtonResetIndicators, ButtonApproveSuccesData, \
    ButtonChangeDate, ButtonDeleteChannel
from core.main.callback_buttons import AutoAcceptableCD, BotAction, BotCD, calender_builder, ApprovePostCD
from core.main.tools import AutoAcceptEnums, convert_time_human_readable, HumanReadableAbbrData
from domain.channels import BaseChannel


def channels_main_menu_markup(channels: tuple[BaseChannel, ...]) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    buttons = []
    for channel in channels:
        buttons.append(ikb(channel.title, AutoAcceptableCD(
            action=BotAction.CHOICE_CHANNEL,
            index=str(channel.id)
        ).pack()))
    builder.row(*buttons, width=2)

    builder.row(
        btn(ButtonAddChannel, "add_new_channel")
    )
    builder.row(
        btn(ButtonBack, "main_menu")
    )

    return builder.as_markup()


def channel_manage_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonHandleMassiveRequests, "channel_handle_massive_requests")
    )
    builder.row(
        btn(ButtonAutoAccept, "channel_auto_accept")
    )
    builder.row(
        btn(ButtonRegularAccept, "channel_regular_accept")
    )
    builder.row(
        btn(ButtonAcceptSettings, "channel_accept_settings")
    )
    builder.row(
        btn(ButtonDeleteChannel, "channel_offer_to_delete")
    )

    builder.row(
        btn(ButtonBack, "main_channels_window"),
        ikb(ButtonRefresh.text.value + ' 🔄', "channel_refresh"),
    )

    return builder.as_markup()


def delete_channel_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(btn(ButtonDelete, "channel_accept_delete"))
    builder.row(
        btn(ButtonBack, "channel_manage"),
        btn(ButtonSupport, url="https://t.me/support_bot")
    )

    return builder.as_markup()


def channel_accept_settings_markup(current_value: int) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    list_numbers = [100, 500, 1000, 5000, 10000]
    buttons = []
    custom_value = True if current_value != 0 else False
    for number in list_numbers:
        if current_value == number:
            custom_value = False
        pic_number = '🔸 ' if current_value == number else ''
        buttons.append(ikb(pic_number + str(number), BotCD(
            action=BotAction.SET_LIMIT_APPROVE_SUBSCRIPTIONS,
            index=number
        ).pack()))
    builder.row(*buttons, width=5)
    pic_approve_all = '🔸 ' if current_value == 0 else ''
    builder.row(
        ikb(pic_approve_all + ButtonApproveAll.text.value, BotCD(
            action=BotAction.SET_LIMIT_APPROVE_SUBSCRIPTIONS,
            index=0
        ).pack())
    )
    if custom_value:
        builder.row(
            ikb('🔸 ' + str(current_value), BotCD(
                action=BotAction.SET_LIMIT_APPROVE_SUBSCRIPTIONS,
                index=current_value
            ).pack())
        )
    builder.row(
        btn(ButtonBack, "channel_manage"),
        btn(ButtonApply, "channel_save_limit_approve_subscriptions")
    )

    return builder.as_markup()


def channel_handle_massive_requests_markup(
        active_process: bool,
        schedule_toggle: bool,
        schedule_pic: str
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    if schedule_toggle:
        if schedule_toggle:
            builder.row(ikb(ButtonAccordingToScheduler.text.format(pic=schedule_pic), "channel_bulk_request_schedule_calendar")
            )

    builder.row(
        btn(ButtonScheduleAcceptRequests, "channel_handle_massive_requests_schedule")
    )
    builder.row(
        btn(ButtonApproveAllPendings, "channel_offer_approve_pending"),
        btn(ButtonDeclineAllPendings, "channel_offer_decline_pending"),
    )
    builder.row(
        btn(ButtonCheckJoined, "channel_check_joined"),
        btn(ButtonTrashResetIndicators, "channel_offer_reset_indicators"),
    )
    if active_process:
        builder.row(btn(ButtonCancelRunningJob, "channel_cancel_running_job"))

    builder.row(btn(ButtonBack, "channel_manage"))

    return builder.as_markup()


def channel_auto_accept_markup(auto_accept_type: AutoAcceptEnums) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    pic_disable = '🔸 ' if auto_accept_type == AutoAcceptEnums.off.value else ''
    pic_after_request = '🔸 ' if auto_accept_type == AutoAcceptEnums.after_request.value else ''
    pic_after_captcha = '🔸 ' if auto_accept_type == AutoAcceptEnums.after_captcha.value else ''
    pic_delay = '🔸 ' if auto_accept_type == AutoAcceptEnums.delay.value else ''
    pic_decline_all = '🔸 ' if auto_accept_type == AutoAcceptEnums.decline_all.value else ''
    builder.row(
        ikb(pic_disable + ButtonDisable.text.value, AutoAcceptableCD(
            action=BotAction.SET_AUTO_ACCEPT_TYPE,
            index=AutoAcceptEnums.off.value
        ).pack())
    )
    builder.row(
        ikb(pic_after_request + ButtonAfterRequest.text.value, AutoAcceptableCD(
                                       action=BotAction.SET_AUTO_ACCEPT_TYPE,
                                       index=AutoAcceptEnums.after_request.value
                                   ).pack())
    )
    builder.row(
        ikb(pic_after_captcha + ButtonAfterCaptcha.text.value, AutoAcceptableCD(
                                       action=BotAction.SET_AUTO_ACCEPT_TYPE,
                                       index=AutoAcceptEnums.after_captcha.value
                                   ).pack())
    )
    builder.row(
        ikb(pic_delay + ButtonDelay.text.value, "channel_set_delay_auto_accept")
    )
    builder.row(
        ikb(pic_decline_all + ButtonDeclineAll.text.value, AutoAcceptableCD(
                                       action=BotAction.SET_AUTO_ACCEPT_TYPE,
                                       index=AutoAcceptEnums.decline_all.value
                                   ).pack())
    )

    builder.row(
        btn(ButtonBack, "channel_manage"),
        btn(ButtonBusinessHours, "channel_business_hours_auto_accept"),
    )

    return builder.as_markup()


def channel_business_hours_auto_accept_markup(approve_business_hours: list[str]) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    buttons = []
    for x in range(24):
        start_hour = f"{x:02d}"
        end_hour = f"{(x + 1) % 24:02d}"
        button_text = f"{start_hour}-{end_hour}"
        pic_button = '🔸 ' if button_text in approve_business_hours else ''
        buttons.append(ikb(pic_button + button_text, AutoAcceptableCD(
            action=BotAction.SET_AUTO_ACCEPT_BUSINESS_HOURS,
            index=button_text
        ).pack()))
    builder.row(*buttons, width=3)
    pic_all_intervals = '🔸 ' if approve_business_hours is None or len(approve_business_hours) <= 0 else ''
    builder.row(
        ikb(pic_all_intervals + ButtonAllIntervals.text.value, AutoAcceptableCD(
                                       action=BotAction.SET_AUTO_ACCEPT_BUSINESS_HOURS,
                                       index=' '
                                   ).pack())
    )
    builder.row(
        btn(ButtonBack, "channel_auto_accept"),
        btn(ButtonApply, "channel_business_hours_apply"),
    )

    return builder.as_markup()


def channel_set_delay_auto_accept_markup(current_value: int) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    list_values = [5, 15, 30, 60, 300, 600, 1800, 2700, 3600]
    buttons = []
    custom_value = True
    for value in list_values:
        if current_value == value:
            custom_value = False
        pic = '🔸 ' if value == current_value else ''
        buttons.append(ikb(pic + convert_time_human_readable(value), BotCD(
            action=BotAction.SET_AUTO_ACCEPT_DELAY,
            index=value
        ).pack()))
    builder.row(*buttons, width=3)
    if custom_value:
        builder.row(
            ikb('🔸 ' + convert_time_human_readable(current_value), BotCD(
                    action=BotAction.SET_AUTO_ACCEPT_DELAY,
                    index=current_value
                ).pack())
        )
    builder.row(
        btn(ButtonBack, "channel_auto_accept"),
        btn(ButtonApply, "channel_auto_accept_delay_apply"),
    )

    return builder.as_markup()


def channel_regular_accept_markup(regular_weekday: int, regular_times: str) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    buttons = []
    for i, day in enumerate(HumanReadableAbbrData().days):
        pic = '● ' if i == regular_weekday else ''
        buttons.append(ikb(pic + day.value, BotCD(
            action=BotAction.CHOICE_REGULAR_WEEKDAY,
            index=i
        ).pack()))
    builder.row(*buttons)

    splits_times = regular_times.split(', ')
    time_buttons = []
    for i, time in enumerate(splits_times):
        time_buttons.append(ikb(time, BotCD(
            action=BotAction.CHOICE_TIME_REGULAR_WEEKDAY,
            index=i
        ).pack()))
    builder.row(*time_buttons)

    builder.row(btn(ButtonAddTime, "channel_add_new_time_regular_accept"))
    builder.row(btn(ButtonBack, "channel_manage"))

    return builder.as_markup()


def choice_regular_weekday_markup(current_regular_time_index: int) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "channel_regular_accept"),
        btn(ButtonDelete, BotCD(
            action=BotAction.REMOVE_TIME_REGULAR_WEEKDAY,
            index=current_regular_time_index
        ).pack())
    )

    return builder.as_markup()


def offer_accept_new_regular_accept_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "channel_regular_accept"),
        btn(ButtonApply, "channel_add_new_time_after_approve")
    )

    return builder.as_markup()


def choice_speed_pending_markup(action: BotAction) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    list_values = [15, 30, 60, 90, 120, 150]
    buttons = []
    for value in list_values:
        buttons.append(ikb(str(value), BotCD(
            action=action,
            index=value
        ).pack()))
    builder.row(*buttons)
    builder.row(btn(ButtonBack, "channel_handle_massive_requests"))

    return builder.as_markup()


def channel_offer_reset_indicators_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(btn(ButtonResetIndicators, "channel_approved_reset_indicators"))
    builder.row(btn(ButtonBack, "channel_handle_massive_requests"))

    return builder.as_markup()


def channel_schedule_approve_request_markup(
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
        btn(ButtonBack, "channel_handle_massive_requests"),
    )
    return builder.as_markup()


def channel_bulk_request_scheduled_ready_markup(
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
            action=BotAction.APPROVE_SCHEDULED_BULK_REQUESTS,
            hour=hour,
            minute=minute,
            second=second,
            year=year,
            month=month,
            day=day
        ).pack())
    )
    builder.row(
        btn(ButtonChangeDate, "channel_handle_massive_requests_schedule"),
    )
    builder.row(
        btn(ButtonBack, "channel_handle_massive_requests"),
    )
    return builder.as_markup()
