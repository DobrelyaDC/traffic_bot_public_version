import datetime
from zoneinfo import ZoneInfo

from aiogram import types
from aiogram.types import InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from core.kb import btn, ikb
from core.main.buttons import ButtonBack, ButtonRefreshTime, ButtonChooseAnotherTime, ButtonSave, ButtonGreetings, \
    ButtonMailing, ButtonCaptcha, ButtonCleaning, ButtonChannels, ButtonPurchase, ButtonCreatives, ButtonSettings, \
    ButtonSubscription, ButtonNotification, ButtonAnalysis, ButtonKeyboard, ButtonTimezone, ButtonGlobalLinkOfficial, \
    ButtonSafeModeWithPic, ButtonLastMailing, ButtonLastCleaning, ButtonGeoLang, ButtonCountGreetings, \
    ButtonCountCreatives, ButtonNotifySubscription, ButtonNotifyCleaning, ButtonNotifyPurchase, ButtonStartAnalysis, \
    ButtonCleanInactive, ButtonBegin, ButtonClean, ButtonStopAnalysis, ButtonContentPlan, ButtonTimeTable, \
    ButtonEnableTimeTable, ButtonDisableTimeTable, ButtonAddTime, ButtonApproveRequests, ButtonImport, ButtonExport, \
    ButtonTrashClear, ButtonIntervalLPic, ButtonDelete, ButtonChangeEmail, ButtonPayByBonus, ButtonPayByCard, ButtonPay, \
    ButtonPayCrypto
from core.main.callback_buttons import BotAction, AutoAcceptableCD, BotCD
from core.main.message_bank import BaseMessages
from core.main.tools import NotificationEnums, KeyboardEnums, HumanReadableAbbrData, ScheduleTimeEnums, \
    convert_schedule_to_buttons, BotActionTypeMapper
from domain.settings import BotSubscriptionTypes, SubscriptionType


def main_menu_settings_markup(safe_mode: bool):
    builder = InlineKeyboardBuilder()

    if safe_mode:
        pic = BaseMessages.on.value
    else:
        pic = BaseMessages.off.value

    builder.row(btn(ButtonSubscription, "subscription_selection"))
    builder.row(btn(ButtonTimeTable, "settings_schedule"))
    builder.row(
        btn(ButtonNotification, "settings_notification"),
        btn(ButtonAnalysis, "settings_analysis"),
    )
    builder.row(
        btn(ButtonKeyboard, "settings_keyboard"),
        btn(ButtonTimezone, "settings_timezone"),
    )
    builder.row(ikb(ButtonSafeModeWithPic.text.format(pic=pic), "toggle_safe_mode"))
    builder.row(btn(ButtonGlobalLinkOfficial, url="https://t.me/my_official_bot"))
    builder.row(btn(ButtonBack, "main_menu"))

    return builder.as_markup()


def settings_timezone_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    utc = datetime.datetime.now(ZoneInfo('UTC'))
    buttons = []
    for offset in range(-11, 15):
        time = utc + datetime.timedelta(hours=offset)
        represent_date = time.strftime('%H:%M')
        represent_date += f' (GMT {offset})' if offset < 0 else f' (GMT +{offset})'
        buttons.append(ikb(represent_date, AutoAcceptableCD(
                action=BotAction.SETTINGS_SETUP_TIMEZONE,
                index=str(offset)
            ).pack()))

    builder.row(*buttons, width=2)
    builder.row(btn(ButtonRefreshTime, "settings_timezone"))
    builder.row(btn(ButtonBack, "main_settings_window"))

    return builder.as_markup()


def settings_setup_timezone_markup(timezones: list) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    buttons = []
    for timezone in timezones:
        buttons.append(ikb(timezone, AutoAcceptableCD(
                action=BotAction.SETTINGS_APPROVE_TIMEZONE,
                index=timezone
            ).pack()))

    builder.row(*buttons, width=2)
    builder.row(btn(ButtonChooseAnotherTime, "settings_timezone"))
    builder.row(btn(ButtonBack, "main_settings_window"))

    return builder.as_markup()


def settings_notification_markup(notification_info: dict) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    pic_last_mailing = "🔸 " if notification_info.get(NotificationEnums.last_mailing, False) else ""
    pic_last_cleaning = "🔸 " if notification_info.get(NotificationEnums.last_cleaning, False) else ""
    pic_geo_lang = "🔸 " if notification_info.get(NotificationEnums.geo_lang, False) else ""
    pic_count_greetings = "🔸 " if notification_info.get(NotificationEnums.count_greetings, False) else ""
    pic_subscription = " 🔸" if notification_info.get(NotificationEnums.subscription, False) else ""
    pic_cleaning = " 🔸" if notification_info.get(NotificationEnums.cleaning, False) else ""
    pic_end_purchase = " 🔸" if notification_info.get(NotificationEnums.end_purchase, False) else ""
    pic_count_creatives = " 🔸" if notification_info.get(NotificationEnums.count_creatives, False) else ""

    builder.row(
        ikb(pic_last_mailing + ButtonLastMailing.text.value, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_NOTIFY_MESSAGE,
                                       index=NotificationEnums.last_mailing
                                   ).pack()),
        ikb(ButtonNotifySubscription.text.value + pic_subscription, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_NOTIFY_MESSAGE,
                                       index=NotificationEnums.subscription
                                   ).pack())
    )
    builder.row(
        ikb(pic_last_cleaning + ButtonLastCleaning.text.value, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_NOTIFY_MESSAGE,
                                       index=NotificationEnums.last_cleaning
                                   ).pack()),
        ikb(ButtonNotifyCleaning.text.value + pic_cleaning, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_NOTIFY_MESSAGE,
                                       index=NotificationEnums.cleaning
                                   ).pack())
    )
    builder.row(
        ikb(pic_geo_lang + ButtonGeoLang.text.value, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_NOTIFY_MESSAGE,
                                       index=NotificationEnums.geo_lang
                                   ).pack()),
        ikb(ButtonNotifyPurchase.text.value + pic_end_purchase, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_NOTIFY_MESSAGE,
                                       index=NotificationEnums.end_purchase
                                   ).pack())
    )
    builder.row(
        ikb(pic_count_greetings + ButtonCountGreetings.text.value, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_NOTIFY_MESSAGE,
                                       index=NotificationEnums.count_greetings
                                   ).pack()),
        ikb(ButtonCountCreatives.text.value + pic_count_creatives, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_NOTIFY_MESSAGE,
                                       index=NotificationEnums.count_creatives
                                   ).pack())
    )
    builder.row(btn(ButtonBack, "main_settings_window"))

    return builder.as_markup()


def settings_keyboard_markup(keyboard_dict: dict) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    pic_greeting = "🔸 " if keyboard_dict.get(KeyboardEnums.greeting, False) else ""
    pic_captcha = "🔸 " if keyboard_dict.get(KeyboardEnums.captcha, False) else ""
    pic_channels = "🔸 " if keyboard_dict.get(KeyboardEnums.channels, False) else ""
    pic_content_plan = "🔸 " if keyboard_dict.get(KeyboardEnums.content_plan, False) else ""
    pic_settings = "🔸 " if keyboard_dict.get(KeyboardEnums.settings, False) else ""
    pic_mailing = " 🔸" if keyboard_dict.get(KeyboardEnums.mailing, False) else ""
    pic_cleaning = " 🔸" if keyboard_dict.get(KeyboardEnums.cleaning, False) else ""
    pic_purchase = " 🔸" if keyboard_dict.get(KeyboardEnums.purchase, False) else ""
    pic_creatives = " 🔸" if keyboard_dict.get(KeyboardEnums.creatives, False) else ""

    builder.row(
        ikb(pic_greeting + ButtonGreetings.text.value, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_KEYBOARD,
                                       index=KeyboardEnums.greeting
                                   ).pack()),
        ikb(ButtonMailing.text.value + pic_mailing, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_KEYBOARD,
                                       index=KeyboardEnums.mailing
                                   ).pack())
    )
    builder.row(
        ikb(pic_captcha + ButtonCaptcha.text.value, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_KEYBOARD,
                                       index=KeyboardEnums.captcha
                                   ).pack()),
        ikb(ButtonCleaning.text.value + pic_cleaning, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_KEYBOARD,
                                       index=KeyboardEnums.cleaning
                                   ).pack())
    )
    builder.row(
        ikb(pic_channels + ButtonChannels.text.value, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_KEYBOARD,
                                       index=KeyboardEnums.channels
                                   ).pack()),
        ikb(ButtonPurchase.text.value + pic_purchase, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_KEYBOARD,
                                       index=KeyboardEnums.purchase
                                   ).pack())
    )
    builder.row(
        ikb(pic_content_plan + ButtonContentPlan.text.value, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_KEYBOARD,
                                       index=KeyboardEnums.content_plan
                                   ).pack()),
        ikb(ButtonCreatives.text.value + pic_creatives, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_KEYBOARD,
                                       index=KeyboardEnums.creatives
                                   ).pack())
    )
    builder.row(
        ikb(pic_settings + ButtonSettings.text.value, AutoAcceptableCD(
                                       action=BotAction.SETTINGS_CHANGE_KEYBOARD,
                                       index=KeyboardEnums.settings
                                   ).pack())
    )
    builder.row(
        btn(ButtonBack, "main_settings_window"),
        btn(ButtonSave, "settings_save_keyboard"),
    )

    return builder.as_markup()


def settings_analysis_markup(analysis_in_process: bool) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if analysis_in_process:
        builder.row(btn(ButtonStopAnalysis, "settings_stop_analysis"))
    else:
        builder.row(btn(ButtonStartAnalysis, "settings_offer_start_analysis"))

    builder.row(btn(ButtonCleanInactive, "settings_offer_clean_inactive_users"))
    builder.row(btn(ButtonBack, "main_settings_window"))

    return builder.as_markup()


def settings_confirm_analysis_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        btn(ButtonBack, "settings_analysis"),
        btn(ButtonBegin, "settings_approve_analysis"),
    )

    return builder.as_markup()


def settings_confirm_clean_inactive_users_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        btn(ButtonBack, "settings_analysis"),
        btn(ButtonClean, "settings_approve_clean_inactive_users"),
    )

    return builder.as_markup()


def settings_schedule_menu_markup(
        schedule: bool,
        schedule_times: str,
        schedule_weekday: int,
        read_part: int
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if schedule:
        buttons = []
        for i, day in enumerate(HumanReadableAbbrData().days):
            pic = '● ' if i == schedule_weekday else ''
            buttons.append(ikb(pic + day.value, BotCD(
                action=BotAction.CHOICE_SCHEDULE_WEEKDAY,
                index=i
            ).pack()))
        builder.row(*buttons)

        time_buttons = convert_schedule_to_buttons(
            action=BotAction.CHOICE_TIME_SCHEDULE_WEEKDAY,
            schedule=schedule_times
        )

        chunk_size = 32
        if len(time_buttons) >= chunk_size:
            sublists = [time_buttons[i:i + chunk_size] for i in range(0, len(time_buttons), chunk_size)]
            builder.row(*sublists[read_part], width=4)
            builder.row(
                ikb("←", AutoAcceptableCD(
                    action=BotAction.CHANGE_SCHEDULE_READ_PART,
                    index="LEFT"
                ).pack()),
                ikb(f'{read_part + 1}/{len(sublists)}', AutoAcceptableCD(
                    action=BotAction.CHANGE_SCHEDULE_READ_PART,
                    index="IGNORE"
                ).pack()),
                ikb("→", AutoAcceptableCD(
                    action=BotAction.CHANGE_SCHEDULE_READ_PART,
                    index="RIGHT"
                ).pack())
            )
        else:
            builder.row(*time_buttons, width=4)

        builder.row(btn(ButtonAddTime, "settings_add_new_time_schedule_accept"))
        builder.row(
            btn(ButtonIntervalLPic, "settings_schedule_interval")
        )
        if len(time_buttons) > 0:
            builder.add(
                btn(ButtonTrashClear, "settings_schedule_remove")
            )
        builder.row(
            btn(ButtonImport, "settings_schedule_import"),
            btn(ButtonExport, "settings_schedule_export")
        )

        builder.row(btn(ButtonDisableTimeTable, "settings_schedule_toggle"))
    else:
        builder.row(btn(ButtonEnableTimeTable, "settings_schedule_toggle"))

    builder.row(btn(ButtonBack, "main_settings_window"))

    return builder.as_markup()


def settings_add_new_time_schedule_accept_markup(schedule_time_type: ScheduleTimeEnums) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    pic_mailing = '🔸 ' if schedule_time_type == ScheduleTimeEnums.mailing else ''
    pic_cleaning = '🔸 ' if schedule_time_type == ScheduleTimeEnums.cleaning else ''
    pic_pending_requests = '🔸 ' if schedule_time_type == ScheduleTimeEnums.pending_requests else ''

    builder.row(ikb(pic_mailing + ButtonMailing.text.value, AutoAcceptableCD(
                                               action=BotAction.CHANGE_TIME_TYPE_SCHEDULE,
                                               index=ScheduleTimeEnums.mailing
                                           ).pack()))
    builder.row(ikb(pic_cleaning + ButtonCleaning.text.value, AutoAcceptableCD(
                                               action=BotAction.CHANGE_TIME_TYPE_SCHEDULE,
                                               index=ScheduleTimeEnums.cleaning
                                           ).pack()))
    builder.row(ikb(pic_pending_requests + ButtonApproveRequests.text.value, AutoAcceptableCD(
                                               action=BotAction.CHANGE_TIME_TYPE_SCHEDULE,
                                               index=ScheduleTimeEnums.pending_requests
                                           ).pack()))

    builder.row(btn(ButtonBack, "settings_schedule"))

    return builder.as_markup()


def settings_schedule_remove_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(btn(ButtonTrashClear, "settings_schedule_remove_line"))

    builder.row(btn(ButtonBack, "settings_schedule"))

    return builder.as_markup()


def interval_time_first_step_markup(schedule_time_type: ScheduleTimeEnums) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    pic_mailing = '🔸 ' if schedule_time_type == ScheduleTimeEnums.mailing else ''
    pic_cleaning = '🔸 ' if schedule_time_type == ScheduleTimeEnums.cleaning else ''
    pic_pending_requests = '🔸 ' if schedule_time_type == ScheduleTimeEnums.pending_requests else ''

    builder.row(ikb(pic_mailing + ButtonMailing.text.value, AutoAcceptableCD(
                                               action=BotAction.CHANGE_TIME_TYPE_SCHEDULE,
                                               index=ScheduleTimeEnums.mailing
                                           ).pack()))
    builder.row(ikb(pic_cleaning + ButtonCleaning.text.value, AutoAcceptableCD(
                                               action=BotAction.CHANGE_TIME_TYPE_SCHEDULE,
                                               index=ScheduleTimeEnums.cleaning
                                           ).pack()))
    builder.row(ikb(pic_pending_requests + ButtonApproveRequests.text.value, AutoAcceptableCD(
                                               action=BotAction.CHANGE_TIME_TYPE_SCHEDULE,
                                               index=ScheduleTimeEnums.pending_requests
                                           ).pack()))

    builder.row(btn(ButtonBack, "settings_schedule"))

    return builder.as_markup()


def choice_schedule_weekday_markup(schedule_time_type: ScheduleTimeEnums) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    pic_mailing = '🔸 ' if schedule_time_type == ScheduleTimeEnums.mailing else ''
    pic_cleaning = '🔸 ' if schedule_time_type == ScheduleTimeEnums.cleaning else ''
    pic_pending_requests = '🔸 ' if schedule_time_type == ScheduleTimeEnums.pending_requests else ''

    builder.row(ikb(pic_mailing + ButtonMailing.text.value, AutoAcceptableCD(
                                               action=BotAction.SET_NEW_TIME_TYPE,
                                               index=ScheduleTimeEnums.mailing
                                           ).pack()))
    builder.row(ikb(pic_cleaning + ButtonCleaning.text.value, AutoAcceptableCD(
                                               action=BotAction.SET_NEW_TIME_TYPE,
                                               index=ScheduleTimeEnums.cleaning
                                           ).pack()))
    builder.row(ikb(pic_pending_requests + ButtonApproveRequests.text.value, AutoAcceptableCD(
                                               action=BotAction.SET_NEW_TIME_TYPE,
                                               index=ScheduleTimeEnums.pending_requests
                                           ).pack()))

    builder.row(
        btn(ButtonBack, "settings_schedule"),
        btn(ButtonDelete, "settings_remove_time_index")
    )

    return builder.as_markup()


def subscription_selection_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(ikb(BotActionTypeMapper.bot_sub_types[BotSubscriptionTypes.PRIME], AutoAcceptableCD(
                                               action=BotAction.CHOICE_SUBSCRIPTION,
                                               index=BotSubscriptionTypes.PRIME
                                           ).pack()))
    builder.row(ikb(BotActionTypeMapper.bot_sub_types[BotSubscriptionTypes.PRIME_PRO], AutoAcceptableCD(
                                               action=BotAction.CHOICE_SUBSCRIPTION,
                                               index=BotSubscriptionTypes.PRIME_PRO
                                           ).pack()))
    builder.row(ikb(BotActionTypeMapper.bot_sub_types[BotSubscriptionTypes.PRIME_BUSINESS], AutoAcceptableCD(
                                               action=BotAction.CHOICE_SUBSCRIPTION,
                                               index=BotSubscriptionTypes.PRIME_BUSINESS
                                           ).pack()))

    builder.row(btn(ButtonBack, "main_settings_window"))

    return builder.as_markup()


def count_subscription_days_selection_markup(subscription_type: SubscriptionType) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    thirty_days = '🌕 30 ' + BaseMessages.subscribe_expire_days_prefix_text.value + ' — ' + '₴ ' + str(subscription_type.price_thirty_days)
    ninety_days = '🌑 90 ' + BaseMessages.subscribe_expire_days_prefix_text.value + ' — ' + '₴ ' + str(subscription_type.price_ninety_days)

    builder.row(ikb(thirty_days, AutoAcceptableCD(
           action=BotAction.CHOICE_SUBSCRIPTION_DAYS,
           index="30"
        ).pack())
    )
    builder.row(ikb(ninety_days, AutoAcceptableCD(
            action=BotAction.CHOICE_SUBSCRIPTION_DAYS,
            index="90"
        ).pack())
    )

    builder.row(btn(ButtonBack, "subscription_selection"))

    return builder.as_markup()


def offer_to_pay_subscription_markup(cryptomus_payment_link: str, liqpay_link: str) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(btn(ButtonPayByCard, url=liqpay_link))
    if cryptomus_payment_link:
        builder.row(btn(ButtonPayCrypto, url=cryptomus_payment_link))
    builder.row(ikb(f'{ButtonPay.text.value} Telegram Stars', "offer_pay_by_telegram_stars"))
    builder.row(btn(ButtonPayByBonus, "offer_pay_by_bonus"))
    builder.row(btn(ButtonChangeEmail, "offer_change_email"))

    builder.row(
        btn(ButtonBack, "count_subscription_days_selection")
    )

    return builder.as_markup()


def offer_pay_by_bonus_menu_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(btn(ButtonPay, "pay_by_bonus"))

    builder.row(
        btn(ButtonBack, "offer_to_pay_subscription")
    )

    return builder.as_markup()


def offer_pay_by_telegram_stars_menu_markup(price: float) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(types.InlineKeyboardButton(text=f"{ButtonPay.text.value} ⭐️{price}", pay=True))

    builder.row(
        btn(ButtonBack, "back_to_offer_pay_subscription")
    )

    return builder.as_markup()