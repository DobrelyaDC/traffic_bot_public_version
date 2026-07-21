import json

import xxhash
from aiogram import types
from aiogram.enums import ParseMode
from aiogram.utils.keyboard import InlineKeyboardBuilder

from core.kb import btn, ikb
from core.main.buttons import ButtonBack, ButtonCreateWithPic, ButtonCreatives, ButtonChangeText, \
    ButtonDetachMedia, ButtonAttachMedia, ButtonPreview, ButtonRemoveDescription, ButtonChangeDescription, \
    ButtonAddDescription, ButtonEditPostMedia, ButtonSpoilerWithPic, ButtonAddUrlButtons, ButtonRemoveUrlButtons, \
    ButtonCancel, ButtonSave, ButtonChangeLinks, ButtonCopy, ButtonCleaning, ButtonDelay, ButtonChangeLinksAll, \
    ButtonDeselectAll, ButtonChangeLinksSelectAll, ButtonWithoutDelay, ButtonApply, ButtonWithoutCleaning, \
    ButtonChangeOrder, ButtonDelete, ButtonTitle, ButtonEdit, ButtonCreate, ButtonAdditionalBranches, \
    ButtonDeleteAllLinks, ButtonChangeBranchLinks, ButtonAddLink, ButtonChangeBranch, ButtonMainBranch, ButtonBranch
from core.main.callback_buttons import BotAction, AutoAcceptableCD, EditPostLinkCD, EditPostLinks, BotCD
from core.main.callback_buttons_creative import get_buttons_markup
from core.main.message_bank import BaseMessages
from core.main.tools import GreetingPost, MediaFormat, get_link_name, convert_time_human_readable, GreetingEnums, \
    IndexGreetingTypeMapper, get_count_greetings
from domain.bots import BaseBot, ChildBot
from domain.creatives import BaseCreative
from domain.greetings import BaseGreetingChain


def greetings_main_menu_markup(
        groupby_greetings: dict,
        chain_name: str,
        count_after_request: int,
        count_repeat_request: int,
        count_after_joined: int,
        count_goodbye: int,
        count_auto_answer: int,
        **kwargs
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    greeting_types = [GreetingEnums.after_request, GreetingEnums.repeat_request,
                      GreetingEnums.after_joined, GreetingEnums.goodbye, GreetingEnums.auto_answer]
    for greeting_type in greeting_types:
        greetings = groupby_greetings.get(greeting_type, [])
        for greeting in greetings:
            greeting_type_to_smile = IndexGreetingTypeMapper.index_from_db_smiles.get(
                greeting_type,
                IndexGreetingTypeMapper.index_from_db_smiles[GreetingEnums.after_request]
            )
            delay_readable = convert_time_human_readable(greeting.delay)
            cleaning_readable = convert_time_human_readable(greeting.cleaning)
            button_text = greeting_type_to_smile + ' | ' + delay_readable + ' | ' + cleaning_readable
            builder.row(
                ikb(button_text, AutoAcceptableCD(
                    action=BotAction.SELECT_GREETING,
                    index=greeting.id
                ).pack()),
                ikb(greeting.name, AutoAcceptableCD(
                    action=BotAction.SELECT_GREETING,
                    index=greeting.id
                ).pack())
            )
    if count_after_request > 1 or count_repeat_request > 1 or \
            count_after_joined > 1 or count_goodbye > 1 or count_auto_answer > 1:
        builder.row(
            btn(ButtonChangeOrder, "greeting_select_type_for_change_order")
        )
    chain_name = ButtonMainBranch.text.value if chain_name is None else chain_name
    builder.row(
        ikb('⇦', AutoAcceptableCD(
                                       action=BotAction.SELECT_BRANCH_FOR_GREETING_MENU,
                                       index="LEFT"
                                   ).pack()),
        ikb(chain_name, "choice_branch_for_greeting_menu"),
        ikb('⇨', AutoAcceptableCD(
                                       action=BotAction.SELECT_BRANCH_FOR_GREETING_MENU,
                                       index="RIGHT"
                                   ).pack())
    )
    builder.row(btn(ButtonAdditionalBranches, "additional_branches_menu"))
    builder.row(
        btn(ButtonBack, "main_menu"),
        btn(ButtonCreateWithPic, "create_new_name_greeting")
    )

    return builder.as_markup()


def offer_send_new_greeting_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        btn(ButtonCreatives, "greeting_choice_creatives")
    )
    builder.row(
        btn(ButtonBack, "create_new_name_greeting")
    )

    return builder.as_markup()


def send_new_greeting_name_markup() -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        btn(ButtonBack, "main_greeting_window")
    )

    return builder.as_markup()


def creative_choice_for_greeting_markup(creatives: tuple[BaseCreative, ...]) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for creative in creatives:
        builder.row(ikb(creative.name, AutoAcceptableCD(
            action=BotAction.CHOICE_CREATIVE,
            index=str(creative.id)
        ).pack()))
    builder.row(
        btn(ButtonBack, "offer_send_new_greeting_post")
    )

    return builder.as_markup()


def edit_post_markup(post: GreetingPost) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for button in get_buttons_markup(post.buttons_url):
        builder.row(*button)

    spoiler_pic = BaseMessages.on.value if post.has_spoiler else BaseMessages.off.value
    if post.format == MediaFormat.text:
        builder.row(btn(ButtonChangeText, "greeting_change_description"))
        if len(post.media_url) > 0:
            builder.row(btn(ButtonDetachMedia, "greeting_remove_media"))
        else:
            builder.row(btn(ButtonAttachMedia, "greeting_attach_media"))

        if post.preview:
            preview = BaseMessages.off.value
        else:
            preview = BaseMessages.on.value

        builder.row(ikb(ButtonPreview.text.format(preview=preview), "greeting_toggle_preview")
        )

    if (post.format in {MediaFormat.photo, MediaFormat.video, MediaFormat.animation, MediaFormat.media_group}):
        if len(post.text) > 0:
            builder.row(btn(ButtonRemoveDescription, "greeting_remove_description"))
            builder.row(btn(ButtonChangeDescription, "greeting_change_description"))
        else:
            builder.row(btn(ButtonAddDescription, "greeting_add_description"))

    if post.format in [MediaFormat.photo, MediaFormat.video, MediaFormat.animation]:
        builder.row(
            btn(ButtonEditPostMedia, "greeting_edit_media")),
        builder.row(ikb(ButtonSpoilerWithPic.text.format(pic=spoiler_pic), "greeting_spoiler_post"))

    builder = _build_change_greeting_links_button(builder, post)

    if post.format != MediaFormat.media_group:
        if len(post.buttons_url) <= 0:
            builder.row(btn(ButtonAddUrlButtons, "greeting_add_new_buttons"))
        else:
            builder.row(btn(ButtonRemoveUrlButtons, "greeting_remove_buttons"))

    if (post.format in {MediaFormat.text, MediaFormat.photo, MediaFormat.video, MediaFormat.animation, MediaFormat.media_group}):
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
    greeting_type = IndexGreetingTypeMapper.index_from_db_names.get(
        post.greeting_type,
        IndexGreetingTypeMapper.index_from_db_names[GreetingEnums.after_request].value
    ).value
    builder.row(
        ikb('🔕' if post.disable_notification else '🔔', "greeting_toggle_notification"),
        ikb(greeting_type, "greeting_change_greeting_type")
    )
    builder.row(
        ikb(ButtonDelay.text.value + ': ' + convert_time_human_readable(post.delay), "greeting_set_delay"),
        ikb(ButtonCleaning.text.value + ': ' + convert_time_human_readable(post.cleaning), "greeting_set_cleaning")
    )
    chain_name = ButtonMainBranch.text.value if post.chain_name is None else post.chain_name
    builder.row(ikb(ButtonBranch.text.value + ': ' + chain_name, "change_branch_for_greeting"))
    if post.edit:
        builder.row(
            btn(ButtonCancel, "cancel_edit_greeting"),
            btn(ButtonSave, "ready_greeting")
        )
    else:
        builder.row(
            btn(ButtonCancel, "cancel_edit_greeting"),
            btn(ButtonCopy, AutoAcceptableCD(
                action=BotAction.CHOICE_BOT_FOR_COPY_GREETING,
                index="0"
            ).pack()),
            btn(ButtonCreate, "ready_greeting")
        )

    return builder.as_markup()


def _build_change_greeting_links_button(builder, post):
    links = post.collect_post_links()
    if links:
        builder.row(
            btn(ButtonChangeLinks, "change_greeting_links"),
        )
    return builder


def build_edit_greeting_links_many(links: dict) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for link, names in links.items():
        text = get_link_name(link, names)
        builder.row(ikb(text, EditPostLinkCD(
            action=BotAction.CHANGE_GREETING_LINK_CLICK,
            index=str(xxhash.xxh64(link).hexdigest())
        ).pack()))
    builder.row(
        btn(ButtonBack, "back_to_greeting_post"),
        btn(ButtonChangeLinksAll, "change_greeting_links_all"),
    )

    return builder.as_markup()


def build_edit_greeting_links_nested_markup(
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
                    action=BotAction.SELECT_GREETING_LINK_CLICK,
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
                    action=BotAction.SELECT_GREETING_LINK_CLICK,
                    index=str(xxhash.xxh64(link).hexdigest()),
                    nested_index=int(idx),
                    is_button=1
                ).pack()))
        builder.row(*buttons, width=1)
        arrow_buttons = []
        if current_page > 0:
            arrow_buttons.append(ikb("⇦", EditPostLinkCD(
                action=BotAction.CHANGE_GREETING_LINK_CLICK,
                index=str(xxhash.xxh64(link).hexdigest()),
                current_page=current_page - 1
            ).pack()))
        if end_index < total_items:
            arrow_buttons.append(ikb("⇨", EditPostLinkCD(
                action=BotAction.CHANGE_GREETING_LINK_CLICK,
                index=str(xxhash.xxh64(link).hexdigest()),
                current_page=current_page + 1
            ).pack()))
        builder.row(*arrow_buttons, width=2)
        builder.row(
            btn(ButtonDeselectAll, "change_greeting_link_toggle_deselect_all"),
            btn(ButtonChangeLinksSelectAll, "change_greeting_link_toggle_select_all"),
        )
    builder.row(
        btn(ButtonBack, "change_greeting_links"),
    )
    return builder.as_markup()


def greeting_copy_to_bots_markup(
        bots: BaseBot | tuple[ChildBot, ...],
        bots_copy: list[str]
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for bot in bots:
        pic = '🔸 ' if str(bot.id) in bots_copy else ''
        builder.row(ikb(pic + bot.name, AutoAcceptableCD(
            action=BotAction.CHOICE_BOT_FOR_COPY_GREETING,
            index=str(bot.id)
        ).pack()))

    builder.row(
        btn(ButtonBack, "back_to_greeting_post"),
        btn(ButtonCopy, "copy_greeting_and_back_to_greeting_post")
    )

    return builder.as_markup()


def greeting_set_delay_markup(delay: int) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder = greeting_value_builder(
        builder=builder,
        btn_text=ButtonWithoutDelay.text.value,
        current_value=delay,
        action=BotAction.SELECT_DELAY_TIMER
    )
    builder.row(
        btn(ButtonBack, "back_to_greeting_post"),
        btn(ButtonApply, "greeting_apply_new_delay"),
    )

    return builder.as_markup()


def greeting_set_cleaning_markup(cleaning: int) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder = greeting_value_builder(
        builder=builder,
        btn_text=ButtonWithoutCleaning.text.value,
        current_value=cleaning,
        action=BotAction.SELECT_CLEANING_TIMER
    )
    builder.row(
        btn(ButtonBack, "back_to_greeting_post"),
        btn(ButtonApply, "greeting_apply_new_cleaning"),
    )

    return builder.as_markup()


def greeting_value_builder(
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


def greeting_change_greeting_type_markup(
        greeting_type: GreetingEnums,
        repeat: int
) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    pic_after_request = '🔸 ' if greeting_type == GreetingEnums.after_request else ''
    pic_repeat_request = '🔸 ' if greeting_type == GreetingEnums.repeat_request else ''
    pic_after_joined = '🔸 ' if greeting_type == GreetingEnums.after_joined else ''
    pic_goodbye = '🔸 ' if greeting_type == GreetingEnums.goodbye else ''
    pic_auto_answer = '🔸 ' if greeting_type == GreetingEnums.auto_answer else ''

    builder.row(ikb(pic_after_request + IndexGreetingTypeMapper.index_from_db_names.get(
        GreetingEnums.after_request,
        IndexGreetingTypeMapper.index_from_db_names[GreetingEnums.after_request].value
    ).value, AutoAcceptableCD(
                                               action=BotAction.SELECT_GREETING_TYPE,
                                               index=GreetingEnums.after_request.value
                                           ).pack()))
    builder.row(ikb(pic_repeat_request + IndexGreetingTypeMapper.index_from_db_names.get(
            GreetingEnums.repeat_request,
            IndexGreetingTypeMapper.index_from_db_names[GreetingEnums.after_request].value
        ).value + ': ' + convert_time_human_readable(repeat), AutoAcceptableCD(
            action=BotAction.SELECT_GREETING_TYPE,
            index=GreetingEnums.repeat_request.value
        ).pack()))
    builder.row(ikb(pic_after_joined + IndexGreetingTypeMapper.index_from_db_names.get(
        GreetingEnums.after_joined,
        IndexGreetingTypeMapper.index_from_db_names[GreetingEnums.after_request].value
    ).value, AutoAcceptableCD(
                                               action=BotAction.SELECT_GREETING_TYPE,
                                               index=GreetingEnums.after_joined.value
                                           ).pack()))
    builder.row(ikb(pic_goodbye + IndexGreetingTypeMapper.index_from_db_names.get(
        GreetingEnums.goodbye,
        IndexGreetingTypeMapper.index_from_db_names[GreetingEnums.after_request].value
    ).value, AutoAcceptableCD(
                                               action=BotAction.SELECT_GREETING_TYPE,
                                               index=GreetingEnums.goodbye.value
                                           ).pack()))
    builder.row(ikb(pic_auto_answer + IndexGreetingTypeMapper.index_from_db_names.get(
        GreetingEnums.auto_answer,
        IndexGreetingTypeMapper.index_from_db_names[GreetingEnums.after_request].value
    ).value, AutoAcceptableCD(
                                               action=BotAction.SELECT_GREETING_TYPE,
                                               index=GreetingEnums.auto_answer.value
                                           ).pack()))

    builder.row(btn(ButtonBack, "back_to_greeting_post"))

    return builder.as_markup()


def greeting_repeat_request_menu_markup(repeat: int):
    builder = InlineKeyboardBuilder()
    list_values = [1800, 3600, 10800, 21600, 43200]
    buttons = []
    for value in list_values:
        pic = '🔸 ' if repeat == value else ''
        buttons.append(ikb(pic + convert_time_human_readable(value), BotCD(
                                                      action=BotAction.SELECT_REPEAT_REQUEST_TIMER,
                                                      index=value
                                                  ).pack()))

    builder.row(*buttons, width=5)

    builder.row(
        btn(ButtonBack, "greeting_change_greeting_type"),
        btn(ButtonApply, "greeting_repeat_request_apply"),
    )

    return builder.as_markup()


def greeting_select_type_for_change_order_markup(cache_groupby_greetings: dict):
    builder = InlineKeyboardBuilder()
    greeting_types = [GreetingEnums.after_request, GreetingEnums.repeat_request,
                      GreetingEnums.after_joined, GreetingEnums.goodbye, GreetingEnums.auto_answer]
    for greeting_type in greeting_types:
        count_greetings = get_count_greetings(json_greetings=cache_groupby_greetings.get(greeting_type, ''))

        if count_greetings > 1:
            builder.row(
                ikb(IndexGreetingTypeMapper.index_from_db_names.get(
                    greeting_type,
                    IndexGreetingTypeMapper.index_from_db_names[GreetingEnums.after_request].value
                ).value, AutoAcceptableCD(
                    action=BotAction.SELECT_GREETING_TYPE_TO_CHANGE_ORDER,
                    index=greeting_type
                ).pack())
            )

    builder.row(
        btn(ButtonBack, "main_greeting_window")
    )
    return builder.as_markup()


def greeting_edit_menu_markup():
    builder = InlineKeyboardBuilder()

    builder.row(btn(ButtonEdit, "full_edit_greeting_post"))

    builder.row(btn(ButtonChangeBranch, "full_change_branch"))
    builder.row(
        btn(ButtonDelete, "full_remove_greeting"),
        btn(ButtonTitle, "edit_greeting_name")
    )

    builder.row(btn(ButtonBack, "back_to_choice_greetings"))

    return builder.as_markup()


def buttons_url_markup(post: GreetingPost) -> types.InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for button in get_buttons_markup(post.buttons_url):
        builder.row(*button)

    return builder.as_markup()


def greeting_change_order_markup(greeting_type: str, cache_groupby_greetings: dict, greeting_selected: str):
    builder = InlineKeyboardBuilder()

    builder.row(
        ikb('ᐃ', AutoAcceptableCD(
            action=BotAction.MOVE_GREETING,
            index='UP'
        ).pack()),
        ikb('ᐁ', AutoAcceptableCD(
            action=BotAction.MOVE_GREETING,
            index='DOWN'
        ).pack())
    )

    for json_greeting in cache_groupby_greetings.get(greeting_type, ''):
        greeting = GreetingPost(**json.loads(json_greeting))
        pic = '🔸 ' if str(greeting.id) == greeting_selected else ''
        builder.row(ikb(pic + greeting.name, AutoAcceptableCD(
            action=BotAction.SELECT_GREETING_TO_CHANGE_ORDER,
            index=str(greeting.id)
        ).pack()))

    builder.row(
        btn(ButtonBack, "greeting_select_type_for_change_order"),
        btn(ButtonSave, "greeting_save_new_orders")
    )

    return builder.as_markup()


def additional_branches_menu_markup(branches: tuple[BaseGreetingChain, ...]):
    builder = InlineKeyboardBuilder()

    for branch in branches:
        builder.row(ikb(branch.name, AutoAcceptableCD(
            action=BotAction.CHOICE_BRANCH,
            index=str(branch.id)
        ).pack()))

    builder.row(
        btn(ButtonBack, "main_greeting_window"),
        btn(ButtonCreateWithPic, "create_new_branch")
    )

    return builder.as_markup()


def edit_branch_menu_markup(subscription: bool):
    builder = InlineKeyboardBuilder()

    if subscription:
        builder.row(btn(ButtonAddLink, "add_new_link_to_branch"))
        builder.row(
            btn(ButtonChangeBranchLinks, "change_branch_links"))
        builder.row(
            btn(ButtonDeleteAllLinks, "offer_delete_all_links"))
        builder.row(
            btn(ButtonDelete, "offer_delete_branch"),
            btn(ButtonTitle, "offer_change_branch_name")
        )
    else:
        builder.row(
            btn(ButtonDelete, "offer_delete_branch")
        )

    builder.row(btn(ButtonBack, "additional_branches_menu"))

    return builder.as_markup()


def offer_delete_branch_markup():
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "edit_branch_menu"),
        btn(ButtonDelete, "approve_delete_branch")
    )

    return builder.as_markup()


def offer_delete_links_markup():
    builder = InlineKeyboardBuilder()

    builder.row(
        btn(ButtonBack, "edit_branch_menu"),
        btn(ButtonDelete, "approve_delete_all_links")
    )

    return builder.as_markup()


def build_change_branch_for_greeting(
        branches: tuple[BaseGreetingChain, ...],
        back_action: str,
        action: BotAction,
        chain_id: str
):
    builder = InlineKeyboardBuilder()

    pic_main_branch = '🔸 ' if chain_id is None else ''
    builder.row(ikb(pic_main_branch + ButtonMainBranch.text.value, AutoAcceptableCD(
                                               action=action,
                                               index="MAIN"
                                           ).pack()))

    for branch in branches:
        pic_branch = '🔸 ' if chain_id and chain_id == str(branch.id) else ''

        builder.row(ikb(pic_branch + branch.name, AutoAcceptableCD(
                                                   action=action,
                                                   index=str(branch.id)
                                               ).pack()))

    builder.row(btn(ButtonBack, back_action))

    return builder.as_markup()
