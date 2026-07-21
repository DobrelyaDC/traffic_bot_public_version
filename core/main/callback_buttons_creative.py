import xxhash
from aiogram import types
from aiogram.enums import ParseMode
from aiogram.types import InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from core.kb import btn, ikb
from core.main.buttons import ButtonBack, ButtonAddCreative, ButtonChangeLinks, ButtonChangeText, ButtonDetachMedia, \
    ButtonAttachMedia, ButtonPreview, ButtonRemoveDescription, ButtonChangeDescription, ButtonAddDescription, \
    ButtonAddUrlButtons, ButtonRemoveUrlButtons, ButtonCancel, ButtonSave, ButtonChangeLinksAll, \
    ButtonChangeLinksSelectAll, ButtonDeselectAll, ButtonEditPostMedia, ButtonCopy, ButtonEdit, ButtonDelete, \
    ButtonTitle, ButtonUse, ButtonShare, ButtonForGreeting, ButtonForMailing, ButtonSpoilerWithPic
from core.main.callback_buttons import BotAction, EditPostLinkCD, EditPostLinks, AutoAcceptableCD
from core.main.message_bank import BaseMessages
from core.main.tools import MediaFormat, CreativePost, wrapper_buttons, get_link_name
from domain.bots import ChildBot, BaseBot
from domain.creatives import BaseCreative


def creative_main_menu_markup(creatives: tuple[BaseCreative, ...]) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for creative in creatives:
        builder.row(ikb(creative.name, AutoAcceptableCD(
            action=BotAction.CHOICE_CREATIVE,
            index=str(creative.id)
        ).pack()))
    builder.row(
        btn(ButtonBack, "main_menu"),
        btn(ButtonAddCreative, "add_new_creative"),
    )

    return builder.as_markup()


def buttons_url_markup(post: CreativePost) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for button in get_buttons_markup(post.buttons_url):
        builder.row(*button)

    return builder.as_markup()


def get_buttons_markup(buttons_url: str) -> list[list[InlineKeyboardButton]]:
    list_buttons = wrapper_buttons(buttons_url)
    buttons = []
    for button_text in list_buttons:
        parts = button_text.split(" | ")
        button_instances = []
        for part in parts:
            name, url = part.split(" - ")
            button_instances.append(ikb(name, url=url))
        buttons.append(button_instances)

    return buttons


def _build_change_creative_links_button(builder, post):
    links = post.collect_post_links()
    if links:
        builder.row(
            btn(ButtonChangeLinks, "change_creative_links"),
        )
    return builder


def build_edit_creative_links_many(links: dict) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for link, names in links.items():
        text = get_link_name(link, names)
        builder.row(ikb(text, EditPostLinkCD(
            action=BotAction.CHANGE_CREATIVE_LINK_CLICK,
            index=str(xxhash.xxh64(link).hexdigest())
        ).pack()))
    builder.row(
        btn(ButtonBack, "back_to_creative_post"),
        btn(ButtonChangeLinksAll, "change_creative_links_all"),
    )

    return builder.as_markup()


def build_edit_creative_links_nested_markup(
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
                    action=BotAction.SELECT_CREATIVE_LINK_CLICK,
                    index=str(xxhash.xxh64(link).hexdigest()),
                    nested_index=int(idx),
                    is_button=0
                ).pack()))
        builder.row(*text_buttons, width=1)
        if button_links_exists and text_buttons:
            builder.row(
                ikb('➖➖➖➖➖➖➖➖➖➖➖➖➖', "null"),
            )
        buttons = []
        for link_data in nested_links:
            is_button, idx, nested_idx, name, link, is_marked = link_data
            if is_button:
                name = name[:100] if name else link[:100]
                name = f'📌 {name}'
                text = '🔸' + name if is_marked else name
                buttons.append(ikb(text, EditPostLinks(
                    action=BotAction.SELECT_CREATIVE_LINK_CLICK,
                    index=str(xxhash.xxh64(link).hexdigest()),
                    nested_index=int(idx),
                    is_button=1
                ).pack()))
        builder.row(*buttons, width=1)
        arrow_buttons = []
        if current_page > 0:
            arrow_buttons.append(ikb("⇦", EditPostLinkCD(
                action=BotAction.CHANGE_CREATIVE_LINK_CLICK,
                index=str(xxhash.xxh64(link).hexdigest()),
                current_page=current_page - 1
            ).pack()))
        if end_index < total_items:
            arrow_buttons.append(ikb("⇨", EditPostLinkCD(
                action=BotAction.CHANGE_CREATIVE_LINK_CLICK,
                index=str(xxhash.xxh64(link).hexdigest()),
                current_page=current_page + 1
            ).pack()))
        builder.row(*arrow_buttons, width=2)
        builder.row(
            btn(ButtonDeselectAll, "change_creative_link_toggle_deselect_all"),
            btn(ButtonChangeLinksSelectAll, "change_creative_link_toggle_select_all"),
        )
    builder.row(
        btn(ButtonBack, "change_creative_links"),
    )
    return builder.as_markup()


def creative_in_action_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        btn(ButtonForGreeting, "creative_offer_create_name_for_greeting"),
        btn(ButtonForMailing, "creative_using_for_mailing")
    )

    builder.row(btn(ButtonBack, "back_to_creative_above"))

    return builder.as_markup()


def creative_copy_to_bots_markup(
        bots: BaseBot | tuple[ChildBot, ...],
        bots_copy: list[str]
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for bot in bots:
        pic = '🔸 ' if str(bot.id) in bots_copy else ''
        builder.row(ikb(pic + bot.name, AutoAcceptableCD(
            action=BotAction.CHOICE_BOT_FOR_COPY_CREATIVE,
            index=str(bot.id)
        ).pack()))

    builder.row(
        btn(ButtonBack, "back_to_creative_above"),
        btn(ButtonCopy, "copy_creative_and_back_to_creative_above")
    )

    return builder.as_markup()


def choice_creative_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(btn(ButtonUse, "creative_using_in_action"))
    builder.row(
        btn(ButtonCopy, AutoAcceptableCD(
                action=BotAction.CHOICE_BOT_FOR_COPY_CREATIVE,
                index="0"
            ).pack()),
        btn(ButtonEdit, "full_edit_creative_post")
    )
    builder.row(
        btn(ButtonDelete, "full_remove_creative"),
        btn(ButtonTitle, "edit_creative_name")
    )

    builder.row(btn(ButtonBack, "back_to_choice_creatives"))

    return builder.as_markup()


def edit_post_markup(post: CreativePost) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for button in get_buttons_markup(post.buttons_url):
        builder.row(*button)

    spoiler_pic = BaseMessages.on.value if post.has_spoiler else BaseMessages.off.value
    if post.format == MediaFormat.text:
        builder.row(btn(ButtonChangeText, "change_description"))
        if len(post.media_url) > 0:
            builder.row(btn(ButtonDetachMedia, "remove_media"))
        else:
            builder.row(btn(ButtonAttachMedia, "attach_media"))

        if post.preview:
            preview = BaseMessages.off.value
        else:
            preview = BaseMessages.on.value

        builder.row(ikb(ButtonPreview.text.format(preview=preview), "toggle_preview")
        )

    if (post.format in {MediaFormat.photo, MediaFormat.video, MediaFormat.animation, MediaFormat.media_group}):
        if len(post.text) > 0:
            builder.row(btn(ButtonRemoveDescription, "remove_description"))
            builder.row(btn(ButtonChangeDescription, "change_description"))
        else:
            builder.row(btn(ButtonAddDescription, "add_description"))

    if post.format in [MediaFormat.photo, MediaFormat.video, MediaFormat.animation]:
        builder.row(btn(ButtonEditPostMedia, "creative_edit_media")),
        builder.row(ikb(ButtonSpoilerWithPic.text.format(pic=spoiler_pic), "creative_spoiler_post"))

    builder = _build_change_creative_links_button(builder, post)

    if post.format != MediaFormat.media_group:
        if len(post.buttons_url) <= 0:
            builder.row(btn(ButtonAddUrlButtons, "add_new_buttons"))
        else:
            builder.row(btn(ButtonRemoveUrlButtons, "remove_buttons"))

    if (post.format in {MediaFormat.text, MediaFormat.photo, MediaFormat.video, MediaFormat.animation, MediaFormat.media_group}):
        pic_markdown = ""
        pic_html = ""
        if post.parse_mode == ParseMode.HTML.value:
            pic_html = "🔸"
        else:
            pic_markdown = "🔸"
        #builder.row(
        #    types.InlineKeyboardButton(
        #        text="{pic}Markdown".format(pic=pic_markdown), callback_data="toggle_parse_mode"
        #    ),
        #    ikb("{pic}HTML".format(pic=pic_html), "toggle_parse_mode")
        #)
    builder.row(
        btn(ButtonCancel, "cancel_edit_creative"),
        btn(ButtonSave, "ready_creative")
    )

    return builder.as_markup()