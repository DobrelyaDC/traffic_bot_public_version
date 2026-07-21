import xxhash
from aiogram import types
from aiogram.enums import ParseMode
from aiogram.utils.keyboard import InlineKeyboardBuilder

from core.kb import btn, ikb
from core.main.buttons import ButtonBack, ButtonCreateWithPic, ButtonCreatives, ButtonChangeText, \
    ButtonDetachMedia, ButtonAttachMedia, ButtonPreview, ButtonRemoveDescription, ButtonChangeDescription, \
    ButtonAddDescription, ButtonEditPostMedia, ButtonSpoilerWithPic, ButtonAddUrlButtons, ButtonRemoveUrlButtons, \
    ButtonCancel, ButtonChangeLinks, ButtonCopy, ButtonCleaning, ButtonChangeLinksAll, \
    ButtonDeselectAll, ButtonChangeLinksSelectAll, ButtonApply, ButtonWithoutCleaning, ButtonReady, ButtonStopMailing, \
    ButtonLaunch, ButtonSchedule, ButtonAccordingToScheduler, ButtonApproveSuccesData, ButtonChangeDate, ButtonSave, \
    ButtonLaunchAdmin
from core.main.callback_buttons import BotAction, AutoAcceptableCD, EditPostLinkCD, EditPostLinks, BotCD, \
    calender_builder, ApprovePostCD
from core.main.callback_buttons_creative import get_buttons_markup
from core.main.message_bank import BaseMessages
from core.main.tools import MediaFormat, get_link_name, convert_time_human_readable, MailingPost
from domain.bots import BaseBot, ChildBot
from domain.creatives import BaseCreative


def mailing_main_menu_markup(mailing_in_process: bool) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if mailing_in_process:
        builder.row(btn(ButtonStopMailing, "stop_task_mailing"))
    builder.row(
        btn(ButtonBack, "main_menu"),
        btn(ButtonCreateWithPic, "offer_send_new_mailing_post")
    )

    return builder.as_markup()


def offer_send_new_mailing_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(btn(ButtonCreatives, "mailing_choice_creatives"))
    builder.row(btn(ButtonBack, "main_mailing_window"))

    return builder.as_markup()


def creative_choice_for_mailing_markup(creatives: tuple[BaseCreative, ...]) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for creative in creatives:
        builder.row(ikb(creative.name, AutoAcceptableCD(
            action=BotAction.CHOICE_CREATIVE,
            index=str(creative.id)
        ).pack()))
    builder.row(btn(ButtonBack, "offer_send_new_mailing_post"))

    return builder.as_markup()


def edit_post_markup(post: MailingPost) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for button in get_buttons_markup(post.buttons_url):
        builder.row(*button)

    spoiler_pic = BaseMessages.on.value if post.has_spoiler else BaseMessages.off.value
    if post.format == MediaFormat.text:
        builder.row(btn(ButtonChangeText, "mailing_change_description"))
        if len(post.media_url) > 0:
            builder.row(btn(ButtonDetachMedia, "mailing_remove_media"))
        else:
            builder.row(btn(ButtonAttachMedia, "mailing_attach_media"))

        preview = BaseMessages.off.value if post.preview else BaseMessages.on.value
        builder.row(ikb(ButtonPreview.text.format(preview=preview), "mailing_toggle_preview"))

    if post.format in {MediaFormat.photo, MediaFormat.video, MediaFormat.animation, MediaFormat.media_group}:
        if len(post.text) > 0:
            builder.row(btn(ButtonRemoveDescription, "mailing_remove_description"))
            builder.row(btn(ButtonChangeDescription, "mailing_change_description"))
        else:
            builder.row(btn(ButtonAddDescription, "mailing_add_description"))

    if post.format in [MediaFormat.photo, MediaFormat.video, MediaFormat.animation]:
        builder.row(btn(ButtonEditPostMedia, "mailing_edit_media"))
        builder.row(ikb(ButtonSpoilerWithPic.text.format(pic=spoiler_pic), "mailing_spoiler_post"))

    builder = _build_change_mailing_links_button(builder, post)

    if post.format != MediaFormat.media_group:
        if len(post.buttons_url) <= 0:
            builder.row(btn(ButtonAddUrlButtons, "mailing_add_new_buttons"))
        else:
            builder.row(btn(ButtonRemoveUrlButtons, "mailing_remove_buttons"))

    if post.format in {MediaFormat.text, MediaFormat.photo, MediaFormat.video, MediaFormat.animation,
                       MediaFormat.media_group}:
        pic_markdown = ""
        pic_html = ""
        if post.parse_mode == ParseMode.HTML.value:
            pic_html = "🔸"
        else:
            pic_markdown = "🔸"
        # builder.row(
        #    types.InlineKeyboardButton(
        #        text="{pic}Markdown".format(pic=pic_markdown), callback_data="toggle_parse_mode"
        #    ),
        #    ikb("{pic}HTML".format(pic=pic_html), "toggle_parse_mode")
        # )
    builder.row(
        ikb('🔕' if post.disable_notification else '🔔', "mailing_toggle_notification"),
        ikb(ButtonCleaning.text.value + ': ' + convert_time_human_readable(post.cleaning), "mailing_set_cleaning")
    )
    if post.edit:
        builder.row(
            btn(ButtonCancel, "content_plan_cancel_edit_mailing"),
            btn(ButtonCopy, AutoAcceptableCD(
                action=BotAction.CHOICE_BOT_FOR_COPY_MAILING,
                index="0"
            ).pack()),
            btn(ButtonSave, "content_plan_save_mailing")
        )
    else:
        builder.row(
            btn(ButtonCancel, "cancel_edit_mailing"),
            btn(ButtonCopy, AutoAcceptableCD(
                action=BotAction.CHOICE_BOT_FOR_COPY_MAILING,
                index="0"
            ).pack()),
            btn(ButtonReady, "ready_mailing")
        )

    return builder.as_markup()


def _build_change_mailing_links_button(builder, post):
    links = post.collect_post_links()
    if links:
        builder.row(btn(ButtonChangeLinks, "change_mailing_links"))
    return builder


def build_edit_mailing_links_many(links: dict) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for link, names in links.items():
        text = get_link_name(link, names)
        builder.row(ikb(text, EditPostLinkCD(
            action=BotAction.CHANGE_MAILING_LINK_CLICK,
            index=str(xxhash.xxh64(link).hexdigest())
        ).pack()))
    builder.row(
        btn(ButtonBack, "back_to_mailing_post"),
        btn(ButtonChangeLinksAll, "change_mailing_links_all"),
    )

    return builder.as_markup()


def build_edit_mailing_links_nested_markup(
        link,
        nested_links,
        total_items: int,
        current_page: int = 0,
        start_index: int = 0,
        end_index: int = 9999,
        full: bool = True
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if full and total_items > 1:
        text_buttons = []
        button_links_exists = False
        for link_data in nested_links:
            is_button, idx, nested_idx, name, link, is_marked = link_data
            if is_button and button_links_exists is False:
                button_links_exists = True
            if not is_button:
                name = name[:100] if name else link[:100]
                name = f'📄 {name}'
                text = '🔸' + name if is_marked else name
                text_buttons.append(ikb(text, EditPostLinks(
                    action=BotAction.SELECT_MAILING_LINK_CLICK,
                    index=str(xxhash.xxh64(link).hexdigest()),
                    nested_index=int(idx),
                    is_button=0
                ).pack()))
        builder.row(*text_buttons, width=1)
        if button_links_exists and text_buttons:
            builder.row(ikb('➖➖➖➖➖➖➖➖➖➖➖➖➖', "null"))
        buttons = []
        for link_data in nested_links:
            is_button, idx, nested_idx, name, link, is_marked = link_data
            if is_button:
                name = name[:100] if name else link[:100]
                name = f'📌 {name}'
                text = '🔸' + name if is_marked else name
                buttons.append(ikb(text, EditPostLinks(
                    action=BotAction.SELECT_MAILING_LINK_CLICK,
                    index=str(xxhash.xxh64(link).hexdigest()),
                    nested_index=int(idx),
                    is_button=1
                ).pack()))
        builder.row(*buttons, width=1)
        arrow_buttons = []
        if current_page > 0:
            arrow_buttons.append(ikb("⇦", EditPostLinkCD(
                action=BotAction.CHANGE_MAILING_LINK_CLICK,
                index=str(xxhash.xxh64(link).hexdigest()),
                current_page=current_page - 1
            ).pack()))
        if end_index < total_items:
            arrow_buttons.append(ikb("⇨", EditPostLinkCD(
                action=BotAction.CHANGE_MAILING_LINK_CLICK,
                index=str(xxhash.xxh64(link).hexdigest()),
                current_page=current_page + 1
            ).pack()))
        builder.row(*arrow_buttons, width=2)
        builder.row(
            btn(ButtonDeselectAll, "change_mailing_link_toggle_deselect_all"),
            btn(ButtonChangeLinksSelectAll, "change_mailing_link_toggle_select_all"),
        )
    builder.row(btn(ButtonBack, "change_mailing_links"))
    return builder.as_markup()


def mailing_copy_to_bots_markup(
        bots: BaseBot | tuple[ChildBot, ...],
        bots_copy: list[str]
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for bot in bots:
        pic = '🔸 ' if str(bot.id) in bots_copy else ''
        builder.row(ikb(pic + bot.name, AutoAcceptableCD(
            action=BotAction.CHOICE_BOT_FOR_COPY_MAILING,
            index=str(bot.id)
        ).pack()))

    builder.row(
        btn(ButtonBack, "back_to_mailing_post"),
        btn(ButtonCopy, "copy_mailing_and_back_to_mailing_post")
    )

    return builder.as_markup()


def mailing_set_cleaning_markup(cleaning: int) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder = mailing_value_builder(
        builder=builder,
        btn_text=ButtonWithoutCleaning.text.value,
        current_value=cleaning,
        action=BotAction.SELECT_CLEANING_MAILING_TIMER
    )
    builder.row(
        btn(ButtonBack, "back_to_mailing_post"),
        btn(ButtonApply, "mailing_apply_new_cleaning"),
    )

    return builder.as_markup()


def mailing_value_builder(
        builder: InlineKeyboardBuilder,
        btn_text: str,
        current_value: int,
        action: BotAction
) -> InlineKeyboardBuilder:
    list_values = [3, 5, 10, 15, 30, 60, 120, 180, 240, 300, 600, 900, 1800, 2700, 3600, 7200, 10800, 21600, 43200,
                   86400]
    buttons = []
    for value in list_values:
        pic = '🔸' if value == current_value else ''
        buttons.append(ikb(pic + convert_time_human_readable(value), BotCD(
            action=action,
            index=value
        ).pack()))

    builder.row(*buttons, width=5)
    pic = '🔸 ' if current_value == 0 else ''
    builder.row(ikb(pic + btn_text, BotCD(
        action=action,
        index=0
    ).pack()))

    return builder


def pre_build_mailing_markup(is_admin, is_admin_mailing, schedule_toggle: bool, schedule_pic: str):
    builder = InlineKeyboardBuilder()

    if schedule_toggle:
        builder.row(ikb(ButtonAccordingToScheduler.text.format(pic=schedule_pic), "mailing_schedule_calendar"))

    builder.row(btn(ButtonSchedule, "mailing_schedule"))
    if is_admin:
        pic = '🔸 ' if is_admin_mailing else ''
        builder.row(ikb(pic + ButtonLaunchAdmin.text.value, "toggle_admin_mailing"))
    builder.row(
        btn(ButtonBack, "back_to_mailing_post"),
        btn(ButtonLaunch, "approve_mailing_ready"),
    )

    return builder.as_markup()


def mailing_ready_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "ready_mailing"),
        btn(ButtonLaunch, "launch_task_mailing")
    )

    return builder.as_markup()


def post_scheduled_markup(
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

    builder.row(btn(ButtonBack, "ready_mailing"))
    return builder.as_markup()


def mailing_scheduled_ready_markup(
        hour: int,
        minute: int,
        second: int,
        year: int,
        month: int,
        day: int
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(btn(ButtonApproveSuccesData, ApprovePostCD(
        action=BotAction.APPROVE_SCHEDULED_MAILING,
        hour=hour,
        minute=minute,
        second=second,
        year=year,
        month=month,
        day=day
    ).pack()))
    builder.row(btn(ButtonChangeDate, "mailing_schedule"))
    builder.row(btn(ButtonBack, "ready_mailing"))
    return builder.as_markup()
