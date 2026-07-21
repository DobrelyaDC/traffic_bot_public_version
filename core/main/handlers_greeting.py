import copy
import json
import re
import typing
from collections import defaultdict
from contextlib import suppress
from itertools import chain

from aiogram import Bot, F, Router
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, URLInputFile
from aiogram.utils.markdown import hide_link
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.command.greetings.create_greeting_chain import CreateGreetingChainService
from application.services.command.greetings.create_greetings import CreateGreetingService
from application.services.command.greetings.delete_greeting_chain import DeleteGreetingChainService
from application.services.command.greetings.delete_greetings import DeleteGreetingService
from application.services.command.greetings.update_greeting_chain import UpdateGreetingChainService
from application.services.command.greetings.update_greetings import UpdateGreetingPostService
from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.bots.get_bots_by_id import GetAllBotsByUserIdQuery
from application.services.query.creatives.get_creatives import GetAllCreativesByBotIdQuery
from application.services.query.greetings.get_greeting_chains import GetAllGreetingsChainsByBotIdQuery, \
    GetGreetingChainByIdQuery
from application.services.query.greetings.get_greetings import GetAllGreetingsByBotIdQuery, GetGreetingByIdQuery
from core.child.tools import DateTimeEncoder, get_bot_subscription_status
from core.main.buttons import ButtonAvailableGreetingTypes, ButtonGreetingMainMenu, ButtonUrlButtons
from core.main.callback_buttons import (
    AutoAcceptableCD,
    BotAction,
    BotCD,
    EditPostLinkCD,
    EditPostLinks,
    back_to_markup,
)
from core.main.callback_buttons_greeting import (
    build_edit_greeting_links_many,
    build_edit_greeting_links_nested_markup,
    creative_choice_for_greeting_markup,
    edit_post_markup,
    greeting_change_greeting_type_markup,
    greeting_copy_to_bots_markup,
    greeting_repeat_request_menu_markup,
    greeting_set_cleaning_markup,
    greeting_set_delay_markup,
    greetings_main_menu_markup,
    offer_send_new_greeting_markup,
    send_new_greeting_name_markup, greeting_select_type_for_change_order_markup, greeting_edit_menu_markup,
    buttons_url_markup, greeting_change_order_markup, additional_branches_menu_markup, edit_branch_menu_markup,
    offer_delete_branch_markup, offer_delete_links_markup, build_change_branch_for_greeting
)
from core.main.forms import Form
from core.main.media_group import media_group_handler
from core.main.message_bank import BaseMessages
from core.main.tools import (
    FormEnums,
    GreetingEnums,
    GreetingPost,
    MediaFormat,
    clear_media_group_or_default_message,
    collect_media_group,
    convert_message_to_class,
    custom_answer_message,
    find_urls,
    get_link_name,
    md_hidden_link,
    media_spoiler_handler,
    search_link,
    validate_time,
    validate_url_buttons, handle_file_id_proxy, set_bot_greetings_cache, get_count_greetings,
)
from core_settings import settings
from domain.greetings import BaseGreeting, BaseGreetingChain
from infrastructure.services.redis_cache import RedisCacheRepository
from infrastructure.services.storage import upload_media

router = Router(name="router_greeting")


async def _build_greetings_stats(state: FSMContext, session: AsyncSession) -> typing.Tuple[typing.Dict[str, int], list, dict, str]:
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    main_menu_chain_id = data.get(FormEnums.main_menu_chain_id)

    main_menu_chain_id = None if main_menu_chain_id is None or main_menu_chain_id == "MAIN" else main_menu_chain_id
    records = await GetAllGreetingsByBotIdQuery().get_current_bot_greetings(
        bot_id=bot_id,
        session=session,
        chain_id=main_menu_chain_id,
        with_lock=False
    )
    greeting_counts = {
        'count_greetings': len(records),
        f'count_{GreetingEnums.after_request.value}': 0,
        f'count_{GreetingEnums.repeat_request.value}': 0,
        f'count_{GreetingEnums.after_joined.value}': 0,
        f'count_{GreetingEnums.goodbye.value}': 0,
        f'count_{GreetingEnums.auto_answer.value}': 0
    }
    groupby_greetings = defaultdict(list)
    for record in records:
        greeting_counts[f'count_{record.greeting_type}'] += 1
        groupby_greetings[record.greeting_type].append(record)

    for key in groupby_greetings.keys():
        groupby_greetings[key] = sorted(groupby_greetings[key], key=lambda x: x.order_id)

    cache_groupby_greetings = {}
    for key, list_greetings in groupby_greetings.items():
        cache_groupby_greetings.setdefault(key, [])

        for greeting in list_greetings:
            base_greeting = BaseGreeting.model_validate(greeting)
            cache_groupby_greetings[key].append(json.dumps(base_greeting.to_post(), cls=DateTimeEncoder))

    return greeting_counts, groupby_greetings, cache_groupby_greetings, main_menu_chain_id


@router.callback_query(F.data == "main_greeting_window")
async def callback_main_greeting_window(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    greeting_counts,\
        groupby_greetings,\
        cache_groupby_greetings,\
        main_menu_chain_id = await _build_greetings_stats(state=state, session=session)

    branch = await GetGreetingChainByIdQuery().handle(
        id_=main_menu_chain_id,
        session=session
    )
    chain_name = None if branch is None else branch.name

    await call.message.edit_text(
        text=ButtonGreetingMainMenu.reply_text.render(
            **greeting_counts
        ),
        reply_markup=greetings_main_menu_markup(
            **greeting_counts,
            groupby_greetings=groupby_greetings,
            chain_name=chain_name
        )
    )

    await state.update_data({FormEnums.cache_groupby_greetings: cache_groupby_greetings})


async def message_main_greeting_window(message: Message, state: FSMContext, session: AsyncSession):
    greeting_counts, \
        groupby_greetings, \
        cache_groupby_greetings, \
        main_menu_chain_id = await _build_greetings_stats(state=state, session=session)

    branch = await GetGreetingChainByIdQuery().handle(
        id_=main_menu_chain_id,
        session=session
    )
    chain_name = None if branch is None else branch.name

    await message.answer(
        text=ButtonGreetingMainMenu.reply_text.render(
            **greeting_counts
        ),
        reply_markup=greetings_main_menu_markup(
            **greeting_counts,
            groupby_greetings=groupby_greetings,
            chain_name=chain_name
        )
    )

    await state.update_data({FormEnums.cache_groupby_greetings: cache_groupby_greetings})


@router.callback_query(F.data == "create_new_name_greeting")
async def callback_create_new_name_greeting(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_new_greeting_name)
    await call.message.edit_text(
        text=BaseMessages.add_new_greeting.value,
        reply_markup=send_new_greeting_name_markup()
    )


@router.message(Form.add_new_greeting_name, F.text)
async def message_add_new_greeting_name(message: Message, state: FSMContext):
    await state.update_data({
        FormEnums.name_greeting: message.text,
        FormEnums.name_creative: None,
        FormEnums.name_mailing: None
    })
    await state.set_state(Form.add_new_greeting_post)
    await message.answer(
        text=BaseMessages.offer_send_new_greeting.value,
        reply_markup=offer_send_new_greeting_markup()
    )


@router.callback_query(F.data == "offer_send_new_greeting_post")
async def callback_offer_send_new_greeting_post(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_new_greeting_post)
    await call.message.edit_text(
        text=BaseMessages.offer_send_new_greeting.value,
        reply_markup=offer_send_new_greeting_markup()
    )


@router.callback_query(F.data == "greeting_choice_creatives")
async def callback_greeting_choice_creatives(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    creatives = await GetAllCreativesByBotIdQuery().handle(bot_id=str(bot_id), session=session)
    if len(creatives) <= 0:
        return await call.answer(BaseMessages.no_one_creative_created.value)

    await call.message.edit_text(
        text=BaseMessages.offer_choice_creative_for_greeting.value,
        reply_markup=creative_choice_for_greeting_markup(creatives=creatives)
    )


@router.message(Form.add_new_greeting_post)
@media_group_handler(only_album=False)
async def message_add_new_greeting_post(
        messages: typing.List[Message],
        state: FSMContext,
        bot: Bot,
        session: AsyncSession
):
    data = await state.get_data()
    name_greeting = data.get(FormEnums.name_greeting)
    main_menu_chain_id = data.get(FormEnums.main_menu_chain_id)

    if name_greeting:
        message = collect_media_group(messages)
        c_message = convert_message_to_class(message=message)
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

        branch = await GetGreetingChainByIdQuery().handle(
            id_=main_menu_chain_id,
            session=session
        )
        chain_name = None if branch is None else branch.name
        post = GreetingPost(
            name=name_greeting,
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
            buttons_url=c_message.buttons_url,
            preview=False,
            media_group_data=c_message.media_group_data,
            parse_mode=ParseMode.HTML.value,
            chain_id=main_menu_chain_id,
            chain_name=chain_name
        )

        await state.set_state(None)
        msg = await custom_answer_message(
            bot=bot,
            state=state,
            message=message,
            reply_markup=edit_post_markup(
                post=post
            ),
            post=post,
            disable_web_preview=post.preview,
            parse_mode=post.parse_mode
        )
        await state.update_data({
            FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder),
            FormEnums.revealing_message: msg.message_id
        })


@router.callback_query(F.data == "greeting_change_description")
async def callback_greeting_change_description(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_greeting_description)
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    if post.format != MediaFormat.text:
        await call.message.delete()
        await call.message.answer(
            text=post.text,
            parse_mode=post.parse_mode
        )
    else:
        await call.message.edit_text(
            text=post.text,
            parse_mode=post.parse_mode
        )
    await call.message.answer(
        text=BaseMessages.send_bot_fixed_text.value,
        reply_markup=back_to_markup("back_to_greeting_post")
    )


@router.callback_query(F.data == "back_to_greeting_post")
async def callback_back_to_greeting_post(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    if post_data:
        post = GreetingPost.from_json_dump(post_data)
        if post.format == MediaFormat.text:
            await call.message.edit_text(
                text=post.text,
                reply_markup=edit_post_markup(
                    post=post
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
                reply_markup=edit_post_markup(
                    post=post
                ),
                post=post,
                disable_web_preview=post.preview,
                parse_mode=post.parse_mode
            )

            await state.update_data({
                FormEnums.revealing_message: msg.message_id
            })


@router.message(Form.add_greeting_description)
async def message_add_greeting_description(message: Message, state: FSMContext, bot: Bot):
    c_message = convert_message_to_class(message=message)
    if c_message.format != MediaFormat.text:
        return await message.answer(
            text=BaseMessages.send_description_text_style.value,
            reply_markup=back_to_markup("back_to_greeting_post")
        )

    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    html = message.html_text
    md_text = message.md_text
    if message.entities is None and message.caption is None:
        html = message.text
        c_message.text = message.text
    else:
        if post.parse_mode == 'HTML':
            c_message.text = message.html_text

    if c_message.text is None:
        c_message.text = ""
        html = ""
        md_text = ""

    if post.parse_mode == 'MarkdownV2':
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
        reply_markup=edit_post_markup(
            post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode
    )

    await state.update_data({
        FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(F.data == "greeting_remove_media")
async def callback_greeting_remove_media(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    post.media_url = ""
    if post.parse_mode == ParseMode.HTML.value:
        post.text = post.html_text
    else:
        post.text = post.md_text

    await call.message.edit_text(
        text=post.text,
        reply_markup=edit_post_markup(post=post),
        parse_mode=post.parse_mode,
        disable_web_page_preview=post.preview
    )

    await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})


@router.callback_query(F.data == "greeting_attach_media")
async def callback_greeting_attach_media(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_greeting_media)

    await call.message.edit_text(
        text=BaseMessages.send_media_for_preview.value,
        reply_markup=back_to_markup("back_to_greeting_post")
    )


@router.message(Form.add_greeting_media)
async def message_add_greeting_media(message: Message, bot: Bot, state: FSMContext):
    c_message = convert_message_to_class(message=message)
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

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
            reply_markup=back_to_markup("back_to_greeting_post")
        )

    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=message,
        reply_markup=edit_post_markup(
            post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode
    )

    await state.update_data({
        FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(F.data == "greeting_toggle_preview")
async def callback_greeting_toggle_preview(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    post.preview = not post.preview

    if post.format == MediaFormat.text:
        await call.message.edit_text(
            text=post.text,
            disable_web_page_preview=post.preview,
            reply_markup=edit_post_markup(post=post),
            parse_mode=post.parse_mode
        )

    await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})


@router.callback_query(F.data == "greeting_remove_description")
async def callback_greeting_remove_description(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    post.text = ""
    post.md_text = ""
    post.html_text = ""
    if post.format == MediaFormat.text:
        await call.message.edit_text(
            text=post.text,
            reply_markup=edit_post_markup(post=post),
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
                reply_markup=edit_post_markup(post=post),
                parse_mode=post.parse_mode
            )
    else:
        await call.message.edit_caption(
            caption=post.text,
            reply_markup=edit_post_markup(post=post),
            parse_mode=post.parse_mode
        )

    await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})


@router.callback_query(F.data == "greeting_add_description")
async def callback_greeting_add_description(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_greeting_description)

    await call.message.delete()
    await call.message.answer(
        text=BaseMessages.send_bot_description_to_media.value,
        reply_markup=back_to_markup("back_to_greeting_post")
    )


@router.callback_query(F.data == "greeting_edit_media")
async def message_greeting_edit_media(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.edit_greeting_media)

    await call.message.delete()
    media_edit_extend_message_id = await call.message.answer(
        text=BaseMessages.send_bot_new_media.value,
        reply_markup=back_to_markup("back_to_greeting_post"),
    )
    await state.update_data({"media_edit_extend_message_id": [media_edit_extend_message_id.message_id]})


@router.callback_query(F.data == "greeting_spoiler_post")
async def callback_greeting_spoiler_post(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    post.has_spoiler = not post.has_spoiler
    post = await media_spoiler_handler(
        bot,
        data,
        call.message,
        call.from_user.id,
        post,
        edit_post_markup(post=post)
    )

    await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})


@router.callback_query(F.data == "greeting_add_new_buttons")
async def callback_greeting_add_new_buttons(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_buttons_greeting_post)

    await call.message.delete()
    await call.message.answer(
        text=ButtonUrlButtons.reply_text.render(),
        reply_markup=back_to_markup("back_to_greeting_post"),
    )


@router.message(Form.add_buttons_greeting_post)
async def message_add_buttons_greeting_post(message: Message, state: FSMContext, bot: Bot):
    try:
        data_buttons = validate_url_buttons(message.text)
    except:  # noqa
        return await message.answer(
            text=BaseMessages.keyboard_like_this_cant_be_send.value,
            reply_markup=back_to_markup("back_to_greeting_post")
        )

    buttons = ";".join(data_buttons)

    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    post.buttons_url = buttons

    try:
        msg = await custom_answer_message(
            bot=bot,
            state=state,
            message=message,
            reply_markup=edit_post_markup(
                post=post
            ),
            post=post,
            disable_web_preview=post.preview,
            parse_mode=post.parse_mode
        )
    except:  # noqa
        return await message.answer(
            text=BaseMessages.keyboard_like_this_cant_be_send.value,
            reply_markup=back_to_markup("back_to_greeting_post")
        )

    await state.update_data({
        FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(F.data == "greeting_remove_buttons")
async def callback_greeting_remove_buttons(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    post.buttons_url = ""

    if post.format == MediaFormat.text:
        await call.message.edit_text(
            text=post.text,
            reply_markup=edit_post_markup(post=post),
            parse_mode=post.parse_mode,
            disable_web_page_preview=post.preview
        )
    elif post.format == MediaFormat.media_group:
        await call.message.edit_text(
            text=BaseMessages.what_to_do_with_album.value,
            reply_markup=edit_post_markup(post=post),
            parse_mode=post.parse_mode,
            disable_web_page_preview=post.preview
        )
    else:
        await call.message.edit_caption(
            caption=post.text,
            reply_markup=edit_post_markup(post=post),
            parse_mode=post.parse_mode
        )

    await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})


@router.callback_query(F.data == "greeting_toggle_notification")
async def callback_greeting_toggle_notification(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    post.disable_notification = not post.disable_notification

    await call.message.edit_reply_markup(
        reply_markup=edit_post_markup(post=post)
    )

    await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})


@router.message(Form.edit_greeting_media)
async def message_edit_greeting_media(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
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
            reply_markup=back_to_markup("back_to_greeting_post"),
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
        reply_markup=edit_post_markup(post=post),
        parse_mode=post.parse_mode,
        disable_web_preview=post.preview
    )

    await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})


@router.callback_query(F.data == "change_greeting_links")
async def callback_change_greeting_links(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    links = post.collect_post_links()

    if not links:
        return await call.answer(
            text=BaseMessages.edit_post_link_empty.value
        )

    await state.update_data({f"change_greeting_links:{post.system_id}": links})
    await call.message.delete()
    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        post_system_id=post.system_id,
        chat_id=call.from_user.id
    )
    return await call.message.answer(
        text=BaseMessages.edit_post_link_many.value,
        reply_markup=build_edit_greeting_links_many(links)
    )


@router.callback_query(F.data == "change_greeting_links_all")
async def callback_change_greeting_links_all(call: CallbackQuery, state: FSMContext, session: AsyncSession, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    links = data.get(f"change_greeting_links:{post.system_id}", []) or post.collect_post_links()
    total_items = data.get(f"change_greeting_link:total_items:{post.system_id}", 0) or 0
    await state.update_data({f"change_greeting_links:{post.system_id}": links})
    await state.update_data({f"change_greeting_link:idx:{post.system_id}": "all"})
    await state.set_state(Form.change_greeting_single_link)
    return await call.message.edit_text(
        text=BaseMessages.edit_post_link_all.value,
        reply_markup=build_edit_greeting_links_nested_markup(None, {}, full=False, total_items=total_items)
    )


@router.callback_query(F.data == "change_greeting_link_toggle_select_all")
async def callback_change_greeting_link_toggle_select_all(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    links = data.get(f"change_greeting_links:{post.system_id}", []) or post.collect_post_links()
    link_index = data.get(f"change_greeting_link:idx:{post.system_id}", None)

    link, nested_links = search_link(links, link_index)
    for nidx, nested_link in enumerate(nested_links):
        is_button, idx, nested_idx, name, link, is_marked = nested_link
        nested_links[nidx] = (is_button, idx, nested_idx, name, link, True)

    text = get_link_name(link, nested_links)
    original_nested_links = copy.deepcopy(nested_links)
    total_items = data.get(f"change_greeting_link:total_items:{post.system_id}", 0) or 0
    current_page = data.get(f"change_greeting_link:current_page:{post.system_id}", 0) or 0
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    await state.update_data({f"change_greeting_links:{post.system_id}": links})
    await state.set_state(Form.change_greeting_single_link)
    return await call.message.edit_text(
        text=BaseMessages.edit_post_link_specific.value.format(link_name=text, link=link),
        reply_markup=build_edit_greeting_links_nested_markup(
                link,
                nested_links,
                total_items,
                current_page,
                start_index,
                end_index
        )
    )


@router.message(Form.change_greeting_single_link)
async def callback_change_greeting_single_link(message: Message, bot: Bot, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    links = data.get(f"change_greeting_links:{post.system_id}", []) or post.collect_post_links()
    link_index = data.get(f"change_greeting_link:idx:{post.system_id}", None)
    validation_messages_pool = data.get(f"validation_messages_pool:{post.system_id}", []) or []
    if validation_messages_pool:
        with suppress(Exception):
            await bot.delete_messages(chat_id=message.chat.id, message_ids=validation_messages_pool)

    if not link_index:
        return

    if link_index == "all":
        link, nested_links, full = None, [], False
        change_all = True
    else:
        link, nested_links = search_link(links, link_index)
        change_all = False
        full = True

    original_nested_links = copy.deepcopy(nested_links)
    total_items = data.get(f"change_greeting_link:total_items:{post.system_id}", 0) or 0
    current_page = data.get(f"change_greeting_link:current_page:{post.system_id}", 0) or 0
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    c_message = convert_message_to_class(message)
    if c_message.format != MediaFormat.text:
        msg = await message.answer(
            text=BaseMessages.invalid_input_url.value,
            reply_markup=back_to_markup("change_greeting_links")
        )
        validation_messages_pool.append(msg.message_id)
        await state.update_data({f"validation_messages_pool:{post.system_id}": validation_messages_pool})
        return

    pattern = r"https?://\S+"
    match = re.match(pattern, c_message.text)
    if not match:
        msg = await message.answer(
            text=BaseMessages.invalid_input_url.value,
            reply_markup=back_to_markup("change_greeting_links")
        )
        validation_messages_pool.append(msg.message_id)
        await state.update_data({f"validation_messages_pool:{post.system_id}": validation_messages_pool})
        return

    target_url = match.group().replace('\\', '')

    if change_all:
        links_to_change = list(chain(*links.values()))
    else:
        # get all marked
        links_to_change = [_ for _ in original_nested_links if _[-1] is True]

    if len(links_to_change) == len(original_nested_links):
        change_all = True

    text_links_to_change = [_ for _ in links_to_change if _[0] is False]
    buttons_links_to_change = [_ for _ in links_to_change if _[0] is True]

    already_changed_text = defaultdict(int)
    for link_data in text_links_to_change:
        is_button, idx, nested_idx, name, link, is_marked = link_data
        post.change_post_link_in_text(link, target_url, nested_idx - already_changed_text[link], change_all=change_all)
        already_changed_text[link] += 1

    already_changed_buttons = defaultdict(int)
    for link_data in buttons_links_to_change:
        is_button, idx, nested_idx, name, link, is_marked = link_data
        post.change_post_link_in_buttons(link, target_url,
                                         nested_idx - already_changed_buttons[link], change_all=change_all)
        already_changed_buttons[link] += 1

    await post.change_post_link_for_md(bot=bot, chat_id=message.chat.id)

    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=message,
        reply_markup=edit_post_markup(
            post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode
    )

    await state.update_data({
        FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder),
        FormEnums.revealing_message: msg.message_id,
        f"validation_messages_pool:{post.system_id}": []
    })


@router.callback_query(EditPostLinkCD.filter(F.action == BotAction.CHANGE_GREETING_LINK_CLICK))
async def callback_change_greeting_link(call: CallbackQuery, callback_data: EditPostLinkCD, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    links = data.get(f"change_greeting_links:{post.system_id}", []) or post.collect_post_links()

    link, nested_links = search_link(links, callback_data.index)
    text = get_link_name(link, nested_links)

    original_nested_links = copy.deepcopy(nested_links)
    total_items = len(original_nested_links)
    current_page = callback_data.current_page
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    await state.set_state(Form.change_greeting_single_link)
    await state.update_data(
        {
            f"change_greeting_link:idx:{post.system_id}": callback_data.index,
            f"change_greeting_link:total_items:{post.system_id}": total_items,
            f"change_greeting_link:current_page:{post.system_id}": current_page
        }
    )

    if len(original_nested_links) > 1:
        return await call.message.edit_text(
            text=BaseMessages.edit_post_link_specific.value.format(link_name=text, link=link),
            reply_markup=build_edit_greeting_links_nested_markup(
                link,
                nested_links,
                total_items,
                current_page,
                start_index,
                end_index
            )
        )
    else:
        return await call.message.edit_text(
            text=BaseMessages.edit_post_link_single.value.format(link_name=text, link=link),
            reply_markup=build_edit_greeting_links_nested_markup(link, nested_links, full=False, total_items=1)
        )


@router.callback_query(EditPostLinks.filter(F.action == BotAction.SELECT_GREETING_LINK_CLICK))
async def callback_change_greeting_nested_link(call: CallbackQuery, callback_data: EditPostLinks, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    links = data.get(f"change_greeting_links:{post.system_id}", []) or post.collect_post_links()

    link, nested_links = search_link(links, callback_data.index)

    for nidx, nested_link in enumerate(nested_links):
        is_button, idx, nested_idx, name, link, is_marked = nested_link
        if is_button is bool(callback_data.is_button) and idx == int(callback_data.nested_index):
            nested_links[nidx] = (is_button, idx, nested_idx, name, link, not is_marked)
            break
    original_nested_links = copy.deepcopy(nested_links)
    text = get_link_name(link, original_nested_links)
    total_items = data.get(f"change_greeting_link:total_items:{post.system_id}", 0) or 0
    current_page = data.get(f"change_greeting_link:current_page:{post.system_id}", 0) or 0
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    await state.update_data({f"change_greeting_links:{post.system_id}": links})
    await state.set_state(Form.change_greeting_single_link)
    return await call.message.edit_text(
        text=BaseMessages.edit_post_link_specific.value.format(link_name=text, link=link),
        reply_markup=build_edit_greeting_links_nested_markup(
                link,
                nested_links,
                total_items,
                current_page,
                start_index,
                end_index
        )
    )


@router.callback_query(F.data == "change_greeting_link_toggle_deselect_all")
async def callback_change_greeting_link_toggle_deselect_all(
        call: CallbackQuery,
        state: FSMContext,
):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    links = data.get(f"change_greeting_links:{post.system_id}", []) or post.collect_post_links()
    link_index = data.get(f"change_greeting_link:idx:{post.system_id}", None)

    link, nested_links = search_link(links, link_index)
    for nidx, nested_link in enumerate(nested_links):
        is_button, idx, nested_idx, name, link, is_marked = nested_link
        nested_links[nidx] = (is_button, idx, nested_idx, name, link, False)

    text = get_link_name(link, nested_links)
    original_nested_links = copy.deepcopy(nested_links)
    total_items = data.get(f"change_greeting_link:total_items:{post.system_id}", 0) or 0
    current_page = data.get(f"change_greeting_link:current_page:{post.system_id}", 0) or 0
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    await state.update_data({f"change_greeting_links:{post.system_id}": links})
    await state.set_state(Form.change_greeting_single_link)
    return await call.message.edit_text(
        text=BaseMessages.edit_post_link_specific.value.format(link_name=text, link=link),
        reply_markup=build_edit_greeting_links_nested_markup(
                link,
                nested_links,
                total_items,
                current_page,
                start_index,
                end_index
        )
    )


@router.callback_query(F.data == "cancel_edit_greeting")
async def callback_cancel_edit_greeting(call: CallbackQuery, bot: Bot, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    if post.edit:
        await call.answer(text=BaseMessages.updating_greeting_canceled.value)
        await callback_select_greeting(
            call=call,
            callback_data=AutoAcceptableCD(action=BotAction.SELECT_GREETING, index=post.id),
            state=state,
            session=session,
            bot=bot
        )
    else:
        await call.answer(text=BaseMessages.creating_greeting_canceled.value)
        await clear_media_and_go_main(post=post, bot=bot, data=data, call=call, state=state, session=session)


async def clear_media_and_go_main(
        state: FSMContext,
        session: AsyncSession,
        post: GreetingPost,
        bot: Bot,
        data: dict,
        call: CallbackQuery
):
    revealing_message = data.get(FormEnums.revealing_message, None) if post.format != MediaFormat.media_group else None
    if post.format != MediaFormat.text:
        if post.format == MediaFormat.media_group:
            await call.message.delete()

        await clear_media_group_or_default_message(
            bot=bot,
            data=data,
            chat_id=call.message.chat.id,
            msg_id=revealing_message,
            post_system_id=post.system_id
        )
        await message_main_greeting_window(message=call.message, state=state, session=session)
    else:
        await callback_main_greeting_window(call=call, state=state, session=session)


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHOICE_BOT_FOR_COPY_GREETING))
async def message_greeting_copy_to_bots(
        call: CallbackQuery,
        state: FSMContext,
        shared_session: AsyncSession,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    bots_copy_greeting_data = data.get("bots_copy_greeting")
    bots_copy_greeting = json.loads(bots_copy_greeting_data) if bots_copy_greeting_data else None

    bot_id = data.get(FormEnums.bot_uuid)
    bots = await GetAllBotsByUserIdQuery().handle(user_id=call.from_user.id, session=shared_session)
    bots = [bot for bot in bots if str(bot.id) != bot_id]
    if len(bots) <= 0:
        return await call.answer(text=BaseMessages.no_more_bots_added.value)

    if bots_copy_greeting is not None:
        if len(callback_data.index) > 1:
            if callback_data.index in bots_copy_greeting:
                bots_copy_greeting.remove(callback_data.index)
            else:
                bots_copy_greeting.append(callback_data.index)
    else:
        bots_copy_greeting = [callback_data.index] if len(callback_data.index) > 1 else []

    await state.update_data(bots_copy_greeting=json.dumps(bots_copy_greeting))

    if call.message.content_type == MediaFormat.text:
        await call.message.edit_text(
            text=BaseMessages.choice_copy_greeting_bots.value,
            reply_markup=greeting_copy_to_bots_markup(bots=bots, bots_copy=bots_copy_greeting)
        )
    else:
        await call.message.delete()
        await call.message.answer(
            text=BaseMessages.choice_copy_greeting_bots.value,
            reply_markup=greeting_copy_to_bots_markup(bots=bots, bots_copy=bots_copy_greeting)
        )


@router.callback_query(F.data == "copy_greeting_and_back_to_greeting_post")
async def callback_copy_greeting_and_back_to_greeting_post(call: CallbackQuery, state: FSMContext, bot: Bot,
                                                           session: AsyncSession, shared_session: AsyncSession,
                                                           redis_storage: RedisCacheRepository):
    data = await state.get_data()
    bots_copy_greeting_data = data.get("bots_copy_greeting")
    bots_copy_greeting = json.loads(bots_copy_greeting_data) if bots_copy_greeting_data else None
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    if bots_copy_greeting:
        bots = await GetAllBotsByUserIdQuery().handle(user_id=call.from_user.id, session=shared_session)
        bots = {str(bot.id): bot for bot in bots}
        bot_settings = await GetBotSettingsByIdQuery(None).get_all_by_ids(
            ids_=list(bots.keys()),
            session=session
        )
        bot_settings_bank = {str(bot_setting.bot_id): bot_setting for bot_setting in bot_settings}
        for bot_id in bots_copy_greeting:
            chain_id = None
            chain_links = None
            bot_settings = bot_settings_bank.get(str(bot_id))
            if bot_settings:
                sub_allowance = get_bot_subscription_status(bot_settings)
                if sub_allowance.copy_greeting is False:
                    continue

                post_copy = copy.deepcopy(post)
                await handle_file_id_proxy(
                    post_copy,
                    None,
                    bot
                )
                create_service = CreateGreetingService()
                result = await create_service.handle(
                    bot_id=bot_id,
                    session=session,
                    **post_copy.to_dict()
                )
                bot_from_map = bots.get(bot_id)
                if result is False:
                    await call.answer(text=BaseMessages.failed_copy_greeting.format(
                        bot_name=bot_from_map.name if bot_from_map else ""
                    ))
                else:
                    if bot_from_map:
                        bot_greetings = await GetAllGreetingsByBotIdQuery().get_all_chains(
                            bot_id=bot_id,
                            session=session
                        )
                        await set_bot_greetings_cache(
                            bot_id=bot_from_map.unique_bot_id,
                            greetings=bot_greetings,
                            redis_storage=redis_storage
                        )

                    await call.answer(text=BaseMessages.success_copy_greeting.format(
                        bot_name=bot_from_map.name if bot_from_map else ""
                    ))

    await state.update_data(bots_copy_greeting=None)
    await callback_back_to_greeting_post(call=call, state=state, bot=bot)


@router.callback_query(F.data == "greeting_change_greeting_type")
async def callback_greeting_change_greeting_type(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    if call.message.content_type == MediaFormat.text:
        await call.message.edit_text(
            text=ButtonAvailableGreetingTypes.reply_text.render(),
            reply_markup=greeting_change_greeting_type_markup(greeting_type=post.greeting_type,
                                                              repeat=post.repeat_joined)
        )
    else:
        await call.message.delete()
        await call.message.answer(
            text=ButtonAvailableGreetingTypes.reply_text.render(),
            reply_markup=greeting_change_greeting_type_markup(greeting_type=post.greeting_type,
                                                              repeat=post.repeat_joined)
        )


@router.callback_query(F.data == "greeting_set_delay")
async def callback_greeting_set_delay(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_new_greeting_delay)
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    await state.update_data(greeting_delay=post.delay)

    if call.message.content_type == MediaFormat.text:
        await call.message.edit_text(
            text=BaseMessages.choice_time_delay.value,
            reply_markup=greeting_set_delay_markup(delay=post.delay)
        )
    else:
        await call.message.delete()
        await call.message.answer(
            text=BaseMessages.choice_time_delay.value,
            reply_markup=greeting_set_delay_markup(delay=post.delay)
        )


@router.callback_query(F.data == "greeting_set_cleaning")
async def callback_greeting_set_cleaning(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_new_greeting_cleaning)
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    await state.update_data(greeting_cleaning=post.cleaning)

    if call.message.content_type == MediaFormat.text:
        await call.message.edit_text(
            text=BaseMessages.choice_time_cleaning.value,
            reply_markup=greeting_set_cleaning_markup(cleaning=post.cleaning)
        )
    else:
        await call.message.delete()
        await call.message.answer(
            text=BaseMessages.choice_time_cleaning.value,
            reply_markup=greeting_set_cleaning_markup(cleaning=post.cleaning)
        )


@router.callback_query(BotCD.filter(F.action == BotAction.SELECT_DELAY_TIMER))
async def message_select_delay_timer(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: BotCD
):
    data = await state.get_data()
    greeting_delay = data.get("greeting_delay")

    if greeting_delay != callback_data.index:
        greeting_delay = callback_data.index

        await state.update_data(greeting_delay=greeting_delay)

        await call.message.edit_text(
            text=BaseMessages.choice_time_delay.value,
            reply_markup=greeting_set_delay_markup(delay=greeting_delay)
        )
    else:
        await call.answer(cache_time=0)


@router.callback_query(BotCD.filter(F.action == BotAction.SELECT_CLEANING_TIMER))
async def message_select_cleaning_timer(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: BotCD
):
    data = await state.get_data()
    greeting_cleaning = data.get("greeting_cleaning")

    if greeting_cleaning != callback_data.index:
        greeting_cleaning = callback_data.index

        await state.update_data(greeting_cleaning=greeting_cleaning)

        await call.message.edit_text(
            text=BaseMessages.choice_time_cleaning.value,
            reply_markup=greeting_set_cleaning_markup(cleaning=greeting_cleaning)
        )
    else:
        await call.answer(cache_time=0)


@router.callback_query(F.data == "greeting_apply_new_cleaning")
async def callback_greeting_apply_new_cleaning(call: CallbackQuery, state: FSMContext, bot: Bot):
    await state.set_state(None)
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    greeting_cleaning = data.get("greeting_cleaning")

    if post.cleaning != greeting_cleaning:
        post.cleaning = greeting_cleaning
        await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})

    await callback_back_to_greeting_post(call=call, state=state, bot=bot)


@router.callback_query(F.data == "greeting_apply_new_delay")
async def callback_greeting_apply_new_delay(call: CallbackQuery, state: FSMContext, bot: Bot):
    await state.set_state(None)
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    greeting_delay = data.get("greeting_delay")

    if post.delay != greeting_delay:
        post.delay = greeting_delay
        await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})

    await callback_back_to_greeting_post(call=call, state=state, bot=bot)


@router.message(Form.add_new_greeting_delay, F.text)
async def callback_add_new_greeting_delay(message: Message, bot: Bot, state: FSMContext):
    try:
        new_delay = validate_time(message.text)

        hours = new_delay / 3600
        if hours > 24:
            return await message.answer(
                text=BaseMessages.limit_hours_for_greeting_action.value,
                reply_markup='back_to_greeting_post'
            )
    except:
        return await message.answer(
            text=BaseMessages.invalid_input_time.value,
            reply_markup='back_to_greeting_post'
        )
    await state.set_state(None)
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    if post.delay != new_delay:
        post.delay = new_delay

    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=message,
        reply_markup=edit_post_markup(
            post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode
    )

    await state.update_data({
        FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder),
        FormEnums.revealing_message: msg.message_id
    })


@router.message(Form.add_new_greeting_cleaning, F.text)
async def callback_add_new_greeting_cleaning(message: Message, bot: Bot, state: FSMContext):
    try:
        new_cleaning = validate_time(message.text)

        hours = new_cleaning / 3600
        if hours > 24:
            return await message.answer(
                text=BaseMessages.limit_hours_for_greeting_action.value,
                reply_markup=back_to_markup('back_to_greeting_post')
            )
    except:
        return await message.answer(
            text=BaseMessages.invalid_input_time.value,
            reply_markup=back_to_markup('back_to_greeting_post')
        )
    await state.set_state(None)
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    if post.cleaning != new_cleaning:
        post.cleaning = new_cleaning

    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=message,
        reply_markup=edit_post_markup(
            post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode
    )

    await state.update_data({
        FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SELECT_GREETING_TYPE))
async def callback_select_greeting_type(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    if callback_data.index == GreetingEnums.repeat_request.value:
        await state.update_data(repeat_joined=post.repeat_joined)
        return await call.message.edit_text(
            text=BaseMessages.choice_time_for_repeat_request.value,
            reply_markup=greeting_repeat_request_menu_markup(repeat=post.repeat_joined)
        )
    if post.greeting_type != GreetingEnums(callback_data.index):
        post.greeting_type = GreetingEnums(callback_data.index)

        await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})
        await call.message.edit_text(
            text=ButtonAvailableGreetingTypes.reply_text.render(),
            reply_markup=greeting_change_greeting_type_markup(greeting_type=post.greeting_type,
                                                              repeat=post.repeat_joined)
        )
    else:
        await call.answer(cache_time=0)


@router.callback_query(BotCD.filter(F.action == BotAction.SELECT_REPEAT_REQUEST_TIMER))
async def message_select_repeat_request_timer(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: BotCD
):
    data = await state.get_data()
    repeat_joined = data.get("repeat_joined")

    if repeat_joined != callback_data.index:
        repeat_joined = callback_data.index

        await state.update_data(repeat_joined=repeat_joined)

        await call.message.edit_text(
            text=BaseMessages.choice_time_for_repeat_request.value,
            reply_markup=greeting_repeat_request_menu_markup(repeat=repeat_joined)
        )
    else:
        await call.answer(cache_time=0)


@router.callback_query(F.data == "greeting_repeat_request_apply")
async def callback_greeting_repeat_request_apply(call: CallbackQuery, state: FSMContext, bot: Bot):
    await state.set_state(None)
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    repeat_joined = data.get("repeat_joined")

    post.repeat_joined = repeat_joined
    post.greeting_type = GreetingEnums.repeat_request

    await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})

    await callback_greeting_change_greeting_type(call=call, state=state)


@router.callback_query(F.data == "ready_greeting")
async def callback_ready_greeting(call: CallbackQuery, bot: Bot, state: FSMContext, session: AsyncSession,
                                  redis_storage: RedisCacheRepository):
    data = await state.get_data()
    bot_name = data.get(FormEnums.bot_name)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data[FormEnums.bot_unique_bot_id]
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    chain_links_from_db = await GetGreetingChainByIdQuery().handle(
        id_=post.chain_id,
        session=session
    )
    chain_links = None if chain_links_from_db is None else list(chain_links_from_db.links.keys())

    if post.edit:
        exists_post = await GetGreetingByIdQuery().handle(
            id_=str(post.id),
            session=session
        )
        if exists_post:
            if exists_post.chain_id != post.chain_id:
                greeting_type = exists_post.greeting_type
                old_chain = exists_post.chain_id
                records = await GetAllGreetingsByBotIdQuery().get_current_bot_greetings_by_type(
                    bot_id=bot_id,
                    session=session,
                    chain_id=old_chain,
                    greeting_type=greeting_type,
                    with_lock=True
                )
                target_records = await GetAllGreetingsByBotIdQuery().get_current_bot_greetings(
                    bot_id=bot_id,
                    session=session,
                    chain_id=post.chain_id,
                    with_lock=True
                )
                records_count = len(target_records)
                if records_count >= settings.MAX_GREETINGS:
                    return await call.answer(text=BaseMessages.greeting_limit_reached.format(
                        bot_name=bot_name,
                        allowed_num=settings.MAX_GREETINGS
                    ), show_alert=True)
                records = [record for record in records if str(record.id) != str(post.id)]
                for idx, record in enumerate(records, start=1):
                    record.order_id = idx
                await UpdateGreetingPostService().update_into_order_chain(
                    _id=post.id,
                    bot_id=bot_id,
                    session=session,
                    post_data=post
                )
                await UpdateGreetingPostService().bulk_update_order(
                    bot_id=bot_id,
                    greeting_type=greeting_type,
                    session=session,
                    chain_id=old_chain,
                    items=records
                )
            else:
                update_service = UpdateGreetingPostService()
                await handle_file_id_proxy(
                    post,
                    exists_post,
                    bot
                )
                await update_service.update_into_order(
                    _id=post.id,
                    bot_id=bot_id,
                    session=session,
                    exists_post=exists_post,
                    post_data=post
                )
            bot_greetings = await GetAllGreetingsByBotIdQuery().get_all_chains(
                bot_id=bot_id,
                session=session
            )
            await set_bot_greetings_cache(
                bot_id=bot_unique_bot_id,
                greetings=bot_greetings,
                redis_storage=redis_storage
            )
        await call.answer(text=BaseMessages.greeting_succesfully_updated.format(bot_name=bot_name))
    else:
        await handle_file_id_proxy(
            post,
            None,
            bot
        )
        create_service = CreateGreetingService()
        result = await create_service.handle(
            bot_id=bot_id,
            session=session,
            **post.to_dict()
        )
        if result is False:
            return await call.answer(text=BaseMessages.greeting_limit_reached.format(
                bot_name=bot_name,
                allowed_num=settings.MAX_GREETINGS
            ))

        bot_greetings = await GetAllGreetingsByBotIdQuery().get_all_chains(
            bot_id=bot_id,
            session=session
        )
        await set_bot_greetings_cache(
            bot_id=bot_unique_bot_id,
            greetings=bot_greetings,
            redis_storage=redis_storage
        )
        await call.answer(text=BaseMessages.greeting_succesfully_created.format(bot_name=bot_name))

    await clear_media_and_go_main(post=post, bot=bot, data=data, call=call, state=state, session=session)


@router.callback_query(F.data == "greeting_select_type_for_change_order")
async def callback_greeting_select_type_for_change_order(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    cache_groupby_greetings = data.get(FormEnums.cache_groupby_greetings)

    await call.message.edit_text(
        text=BaseMessages.choice_type_of_greeting_for_change.value,
        reply_markup=greeting_select_type_for_change_order_markup(cache_groupby_greetings=cache_groupby_greetings)
    )

    await state.update_data({FormEnums.greeting_selected: ''})


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SELECT_GREETING))
async def callback_select_greeting(
        call: CallbackQuery,
        callback_data: AutoAcceptableCD,
        state: FSMContext,
        session: AsyncSession,
        bot: Bot
):
    greeting_from_db = await GetGreetingByIdQuery().handle(id_=callback_data.index, session=session)

    post_dict = greeting_from_db.to_post()
    greeting = GreetingPost(**post_dict)

    await state.update_data({FormEnums.greeting_post: json.dumps(greeting.to_dict(), cls=DateTimeEncoder)})

    await callback_greeting_edit_menu(call=call, state=state, bot=bot)


@router.callback_query(F.data == "greeting_edit_menu")
async def callback_greeting_edit_menu(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    try:
        await call.message.delete()
    except:
        pass
    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=call.message,
        reply_markup=buttons_url_markup(
            post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode,
        skip_album=True
    )
    await state.update_data(
        {
            FormEnums.media_group_post_system_id: post.system_id,
            FormEnums.f_post_msg_id: msg.message_id if msg else None,
            FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)
        }
    )
    await call.message.answer(
        text=BaseMessages.greeting_above_this_message.value,
        reply_markup=greeting_edit_menu_markup()
    )


async def message_greeting_edit_menu(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=message,
        reply_markup=buttons_url_markup(
            post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode,
        skip_album=True
    )
    await state.update_data(
        {
            FormEnums.media_group_post_system_id: post.system_id,
            FormEnums.f_post_msg_id: msg.message_id if msg else None,
            FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)
        }
    )
    await message.answer(
        text=BaseMessages.greeting_above_this_message.value,
        reply_markup=greeting_edit_menu_markup()
    )


@router.callback_query(F.data == "back_to_choice_greetings")
async def callback_back_to_choice_greetings(
        call: CallbackQuery,
        bot: Bot,
        state: FSMContext,
        session: AsyncSession
):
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

    await callback_main_greeting_window(call=call, state=state, session=session)


@router.callback_query(F.data == "edit_greeting_name")
async def callback_edit_greeting_name(call: CallbackQuery, bot: Bot, state: FSMContext):
    data = await state.get_data()

    f_post_msg_id = data.get(FormEnums.f_post_msg_id)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await state.set_state(Form.change_greeting_name)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=f_post_msg_id,
        post_system_id=media_group_post_system_id
    )

    await call.message.edit_text(
        text=BaseMessages.choice_new_name_greeting.value,
        reply_markup=back_to_markup("greeting_edit_menu")
    )


@router.message(Form.change_greeting_name, F.text)
async def callback_change_greeting_name(message: Message, state: FSMContext, session: AsyncSession, bot: Bot):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    if post:
        post.name = message.text
        await UpdateGreetingPostService().update(
            _id=post.id,
            bot_id=bot_id,
            session=session,
            post_data=post
        )
    await message.answer(
        text=BaseMessages.name_greeting_changed.value
    )

    await state.set_state(None)
    await message_greeting_edit_menu(message=message, state=state, bot=bot)


@router.callback_query(F.data == "full_remove_greeting")
async def callback_full_remove_greeting(
    call: CallbackQuery,
    bot: Bot,
    state: FSMContext,
    session: AsyncSession,
    redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data[FormEnums.bot_unique_bot_id]
    f_post_msg_id = data.get(FormEnums.f_post_msg_id)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)
    chain_id = None
    chain_links = None

    await DeleteGreetingService().handle(
        session=session,
        greeting_id=post.id
    )
    bot_greetings = await GetAllGreetingsByBotIdQuery().get_all_chains(
        bot_id=bot_id,
        session=session
    )
    await set_bot_greetings_cache(
        bot_id=bot_unique_bot_id,
        greetings=bot_greetings,
        redis_storage=redis_storage
    )

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=f_post_msg_id,
        post_system_id=media_group_post_system_id
    )
    await call.answer(text=BaseMessages.greeting_deleted.value)
    await state.update_data(
        {
            FormEnums.greeting_post: None,
            FormEnums.media_group_post_system_id: None
        }
    )

    await callback_main_greeting_window(call=call, state=state, session=session)


@router.callback_query(F.data == "full_edit_greeting_post")
async def callback_full_edit_greeting_post(call: CallbackQuery, bot: Bot, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    f_post_msg_id = data.get(FormEnums.f_post_msg_id)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    post.edit = True
    branch = await GetGreetingChainByIdQuery().handle(
        id_=post.chain_id,
        session=session
    )
    post.chain_name = None if branch is None else branch.name

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=f_post_msg_id,
        post_system_id=media_group_post_system_id
    )

    if post.format == 'text':
        await call.message.edit_text(
            text=post.text,
            disable_web_page_preview=post.preview,
            parse_mode=post.parse_mode,
            reply_markup=edit_post_markup(
                post=post
            )
        )
    else:
        await call.message.delete()
        await custom_answer_message(
            bot=bot,
            state=state,
            message=call.message,
            reply_markup=edit_post_markup(
                post=post
            ),
            post=post,
            disable_web_preview=post.preview,
            parse_mode=post.parse_mode
        )

    await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SELECT_GREETING_TYPE_TO_CHANGE_ORDER))
async def callback_select_greeting_type_to_change_order(
        call: CallbackQuery,
        callback_data: AutoAcceptableCD,
        state: FSMContext
):
    data = await state.get_data()
    cache_groupby_greetings = data.get(FormEnums.cache_groupby_greetings)

    if cache_groupby_greetings:
        count_greetings = get_count_greetings(json_greetings=cache_groupby_greetings.get(callback_data.index, ''))
        if count_greetings <= 1:
            return await call.answer(
                text=BaseMessages.only_one_or_less_greetings.format(count_greetings=count_greetings)
            )
        await state.update_data({FormEnums.greeting_type_choosen: callback_data.index})
        await callback_edit_greeting_name(call=call, state=state)


@router.callback_query(F.data == "greeting_change_order")
async def callback_edit_greeting_name(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    greeting_type_choosen = data.get(FormEnums.greeting_type_choosen)
    cache_groupby_greetings = data.get(FormEnums.cache_groupby_greetings)
    greeting_selected = data.get(FormEnums.greeting_selected)

    await call.message.edit_text(
        text=BaseMessages.choice_greeting_order.value,
        reply_markup=greeting_change_order_markup(
            greeting_type=greeting_type_choosen,
            cache_groupby_greetings=cache_groupby_greetings,
            greeting_selected=greeting_selected
        )
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SELECT_GREETING_TO_CHANGE_ORDER))
async def callback_select_greeting_to_change_order(
        call: CallbackQuery,
        callback_data: AutoAcceptableCD,
        state: FSMContext
):
    data = await state.get_data()
    greeting_type_choosen = data.get(FormEnums.greeting_type_choosen)
    cache_groupby_greetings = data.get(FormEnums.cache_groupby_greetings)
    greeting_selected = data.get(FormEnums.greeting_selected)

    if len(greeting_selected) > 0 and greeting_selected != callback_data.index:
        json_all_greetings = cache_groupby_greetings.get(greeting_type_choosen, '')
        all_greetings = [GreetingPost(**json.loads(json_str)) for json_str in json_all_greetings]

        new_greeting = next((greeting for greeting in all_greetings if str(greeting.id) == greeting_selected), None)
        old_greeting = next((greeting for greeting in all_greetings if str(greeting.id) == callback_data.index), None)

        if new_greeting and old_greeting:
            new_greeting.order_id, old_greeting.order_id = old_greeting.order_id, new_greeting.order_id

        list_new_values = []
        for greeting in all_greetings:
            if str(greeting.id) == greeting_selected:
                greeting = new_greeting
            if str(greeting.id) == callback_data.index:
                greeting = old_greeting

            list_new_values.append(greeting)

        sorted_new_values = sorted([greeting for greeting in list_new_values], key=lambda x: x.order_id)
        sorted_new_values = [json.dumps(greeting.to_dict(), cls=DateTimeEncoder) for greeting in sorted_new_values]
        cache_groupby_greetings[greeting_type_choosen] = sorted_new_values

        greeting_selected = ''
    else:
        greeting_selected = callback_data.index if greeting_selected != callback_data.index else ''

    await state.update_data({
        FormEnums.greeting_selected: greeting_selected,
        FormEnums.cache_groupby_greetings: cache_groupby_greetings
    })

    await call.message.edit_reply_markup(
        reply_markup=greeting_change_order_markup(
            greeting_type=greeting_type_choosen,
            cache_groupby_greetings=cache_groupby_greetings,
            greeting_selected=greeting_selected
        )
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.MOVE_GREETING))
async def callback_move_greeting(
        call: CallbackQuery,
        callback_data: AutoAcceptableCD,
        state: FSMContext
):
    data = await state.get_data()
    greeting_selected = data.get(FormEnums.greeting_selected)

    if len(greeting_selected) <= 0:
        return await call.answer(cache_time=0)

    greeting_type_choosen = data.get(FormEnums.greeting_type_choosen)
    cache_groupby_greetings = data.get(FormEnums.cache_groupby_greetings)

    json_all_greetings = cache_groupby_greetings.get(greeting_type_choosen, '')
    all_greetings = [GreetingPost(**json.loads(json_str)) for json_str in json_all_greetings]
    if callback_data.index == 'UP':
        new_greeting = next((greeting for greeting in all_greetings if str(greeting.id) == greeting_selected), None)
        new_greeting_index = new_greeting.order_id - 1

        old_greeting_index = new_greeting_index - 1 if new_greeting_index - 1 >= 0 else len(all_greetings) - 1
        old_greeting = all_greetings[old_greeting_index]

        if new_greeting and old_greeting:
            new_greeting.order_id, old_greeting.order_id = old_greeting.order_id, new_greeting.order_id

        all_greetings[new_greeting_index] = old_greeting
        all_greetings[old_greeting_index] = new_greeting
    else:
        new_greeting = next((greeting for greeting in all_greetings if str(greeting.id) == greeting_selected), None)
        new_greeting_index = new_greeting.order_id - 1

        old_greeting_index = new_greeting_index + 1 if new_greeting_index < len(all_greetings) - 1 else 0
        old_greeting = all_greetings[old_greeting_index]

        if new_greeting and old_greeting:
            new_greeting.order_id, old_greeting.order_id = old_greeting.order_id, new_greeting.order_id

        all_greetings[new_greeting_index] = old_greeting
        all_greetings[old_greeting_index] = new_greeting

    json_all_greetings = [json.dumps(greeting.to_dict(), cls=DateTimeEncoder) for greeting in all_greetings]
    cache_groupby_greetings[greeting_type_choosen] = json_all_greetings

    await state.update_data({FormEnums.cache_groupby_greetings: cache_groupby_greetings})

    await call.message.edit_reply_markup(
        reply_markup=greeting_change_order_markup(
            greeting_type=greeting_type_choosen,
            cache_groupby_greetings=cache_groupby_greetings,
            greeting_selected=greeting_selected
        )
    )


@router.callback_query(F.data == "greeting_save_new_orders")
async def callback_greeting_save_new_orders(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                            redis_storage: RedisCacheRepository):
    data = await state.get_data()
    bot_uuid = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data[FormEnums.bot_unique_bot_id]

    greeting_type_choosen = data.get(FormEnums.greeting_type_choosen)
    cache_groupby_greetings = data.get(FormEnums.cache_groupby_greetings)
    chain_id = data.get(FormEnums.main_menu_chain_id)

    all_greetings = [
        GreetingPost.from_json_dump(json_str)
        for json_str
        in cache_groupby_greetings.get(greeting_type_choosen, [])
    ]

    if greeting_type_choosen and all_greetings:
        await UpdateGreetingPostService().bulk_update_order(
            bot_id=bot_uuid,
            greeting_type=greeting_type_choosen,
            chain_id=chain_id,
            items=all_greetings,
            session=session
        )
        bot_greetings = await GetAllGreetingsByBotIdQuery().get_all_chains(
            bot_id=bot_uuid,
            session=session
        )
        await set_bot_greetings_cache(
            bot_id=bot_unique_bot_id,
            greetings=bot_greetings,
            redis_storage=redis_storage
        )

    await callback_main_greeting_window(call=call, state=state, session=session)


@router.callback_query(F.data == "additional_branches_menu")
async def callback_additional_branches_menu(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession
):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)

    branches = await GetAllGreetingsChainsByBotIdQuery().handle(
        bot_id=str(unique_bot_id),
        session=session
    )

    edit_text = call.message.edit_text if isinstance(call, CallbackQuery) else call.answer
    await edit_text(
        text=BaseMessages.additional_branches_menu.value,
        reply_markup=additional_branches_menu_markup(branches=branches)
    )


@router.callback_query(F.data == "create_new_branch")
async def callback_create_new_branch(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)

    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    sub_allowance = get_bot_subscription_status(bot_settings)

    if sub_allowance.branches is False:
        return await call.answer(
            text=BaseMessages.subscription_pro_unavailable.value,
            show_alert=True
        )

    await state.set_state(Form.name_for_branch)

    await call.message.edit_text(
        text=BaseMessages.name_for_branch.value,
        reply_markup=back_to_markup('additional_branches_menu')
    )


@router.message(Form.name_for_branch, F.text)
async def message_name_for_branch(message: Message, state: FSMContext):
    if validate_name_for_branch(message.text) is False:
        pass  # FOR FEATURE

    await state.set_state(Form.links_for_branch)
    await state.update_data({FormEnums.name_for_branch: message.text})

    await message.answer(
        text=BaseMessages.links_for_branch.value,
        reply_markup=back_to_markup('create_new_branch')
    )


@router.message(Form.links_for_branch, F.text)
async def message_links_for_branch(
        message: Message,
        state: FSMContext,
        session: AsyncSession
):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    name_for_branch = data.get(FormEnums.name_for_branch)

    error = message.answer(
            text=BaseMessages.failed_links_for_branch.value,
            reply_markup=back_to_markup('create_new_branch')
        )

    try:
        parsed_urls = message.text.split()
        pattern = r"https?://\S+"
        urls = []

        for url in parsed_urls:
            match = re.match(pattern, url)
            if match:
                urls.append(url)

        if not urls:
            return await error

        if len(urls) > settings.MAX_LINKS_IN_BRANCH:
            return await message.answer(
                text=BaseMessages.max_count_branch_links.format(number=settings.MAX_LINKS_IN_BRANCH),
                reply_markup=back_to_markup('create_new_branch')
            )

        url_dict = {url: "" for url in urls}
    except:
        return await error

    await CreateGreetingChainService().handle(
        bot_id=str(unique_bot_id),
        name=name_for_branch,
        links=url_dict,
        session=session
    )
    await state.set_state(None)

    await callback_additional_branches_menu(
        call=message,
        state=state,
        session=session
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHOICE_BRANCH))
async def callback_choice_branch(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        callback_data: AutoAcceptableCD,
        session: AsyncSession,
        shared_session: AsyncSession
):
    await state.update_data({FormEnums.branch_id: callback_data.index})

    await callback_edit_branch_menu(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "edit_branch_menu")
async def callback_edit_branch_menu(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    branch_id = data.get(FormEnums.branch_id)
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)

    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    sub_allowance = get_bot_subscription_status(bot_settings)

    branch = await GetGreetingChainByIdQuery().handle(
        id_=branch_id,
        session=session
    )

    links = '➖'
    if branch.links:
        links = '\n'.join(branch.links.keys())
        if len(branch.links) > 1:
            links = '\n' + links

    edit_text = call.message.edit_text if isinstance(call, CallbackQuery) else call.answer
    await edit_text(
        text=BaseMessages.edit_branch_menu.format(
            branch_name=branch.name,
            links=links
        ),
        reply_markup=edit_branch_menu_markup(subscription=sub_allowance.branches),
        disable_web_page_preview=True
    )


@router.callback_query(F.data == "offer_change_branch_name")
async def callback_offer_change_branch_name(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.change_name_for_branch)

    await call.message.edit_text(
        text=BaseMessages.change_branch_name.value,
        reply_markup=back_to_markup("edit_branch_menu")
    )


def validate_name_for_branch(name: str) -> bool:
    return True


@router.message(Form.change_name_for_branch, F.text)
async def message_change_name_for_branch(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    if validate_name_for_branch(message.text) is False:
        pass  # FOR FEATURE

    data = await state.get_data()
    branch_id = data.get(FormEnums.branch_id)

    await UpdateGreetingChainService().update_specific_fields(
        id_=branch_id,
        data={"name": message.text},
        session=session
    )
    await state.set_state(None)

    await callback_edit_branch_menu(
        call=message,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "offer_delete_branch")
async def callback_offer_delete_branch(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    await call.message.edit_text(
        text=BaseMessages.offer_delete_branch.value,
        reply_markup=offer_delete_branch_markup()
    )


@router.callback_query(F.data == "approve_delete_branch")
async def callback_approve_delete_branch(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession
):
    data = await state.get_data()
    branch_id = data.get(FormEnums.branch_id)
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_id = data.get(FormEnums.bot_uuid)

    await DeleteGreetingChainService().handle(
        greeting_chain_id=branch_id,
        bot_id=unique_bot_id,
        session=session
    )
    bot_greetings = await GetAllGreetingsByBotIdQuery().get_all_chains(
        bot_id=bot_id,
        session=session
    )
    await set_bot_greetings_cache(
        bot_id=unique_bot_id,
        greetings=bot_greetings,
        redis_storage=redis_storage
    )

    await state.update_data({FormEnums.main_menu_chain_id: None})
    await call.answer(text=BaseMessages.branch_success_deleted.value)

    await callback_additional_branches_menu(
        call=call,
        state=state,
        session=session
    )


@router.callback_query(F.data == "add_new_link_to_branch")
async def callback_add_new_link_to_branch(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    await state.set_state(Form.add_new_link_to_branch)

    await call.message.edit_text(
        text=BaseMessages.add_new_links_to_branch.value,
        reply_markup=back_to_markup("edit_branch_menu")
    )


@router.message(Form.add_new_link_to_branch, F.text)
async def message_add_new_link_to_branch(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    shared_session: AsyncSession,
    redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_id = data.get(FormEnums.bot_unique_bot_id)

    error = message.answer(
            text=BaseMessages.failed_links_for_branch.value,
            reply_markup=back_to_markup('edit_branch_menu')
        )

    error_max_count_links = message.answer(
        text=BaseMessages.max_count_branch_links.format(number=settings.MAX_LINKS_IN_BRANCH),
        reply_markup=back_to_markup('edit_branch_menu')
    )

    try:
        parsed_urls = message.text.split()
        pattern = r"https?://\S+"
        urls = []

        for url in parsed_urls:
            match = re.match(pattern, url)
            if match:
                urls.append(url)

        if not urls:
            return await error

        if len(urls) > settings.MAX_LINKS_IN_BRANCH:
            return await error_max_count_links
    except:
        return await error

    branch_id = data.get(FormEnums.branch_id)

    branch = await GetGreetingChainByIdQuery().handle(
        id_=branch_id,
        session=session
    )

    new_links = branch.links.copy()
    for url in urls:
        new_links[url] = ""

    if len(new_links) > settings.MAX_LINKS_IN_BRANCH:
        return await error_max_count_links

    await UpdateGreetingChainService().update_specific_fields(
        id_=branch_id,
        data={"links": new_links},
        session=session
    )

    bot_greetings = await GetAllGreetingsByBotIdQuery().get_all_chains(
        bot_id=bot_id,
        session=session
    )
    await set_bot_greetings_cache(
        bot_id=bot_unique_id,
        greetings=bot_greetings,
        redis_storage=redis_storage
    )

    await state.set_state(None)
    await callback_edit_branch_menu(
        call=message,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "change_branch_links")
async def callback_change_branch_links(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    await state.set_state(Form.change_all_links_branch)

    await call.message.edit_text(
        text=BaseMessages.change_all_links_branch.value,
        reply_markup=back_to_markup("edit_branch_menu")
    )


@router.message(Form.change_all_links_branch, F.text)
async def message_change_all_links_branch(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    shared_session: AsyncSession,
    redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_id = data.get(FormEnums.bot_unique_bot_id)

    error = message.answer(
            text=BaseMessages.failed_links_for_branch.value,
            reply_markup=back_to_markup('edit_branch_menu')
        )

    error_max_count_links = message.answer(
                text=BaseMessages.max_count_branch_links.format(number=settings.MAX_LINKS_IN_BRANCH),
                reply_markup=back_to_markup('edit_branch_menu')
            )

    try:
        parsed_urls = message.text.split()
        pattern = r"https?://\S+"
        urls = []

        for url in parsed_urls:
            match = re.match(pattern, url)
            if match:
                urls.append(url)

        if not urls:
            return await error

        if len(urls) > settings.MAX_LINKS_IN_BRANCH:
            return await error_max_count_links

        new_links = {url: "" for url in urls}
    except:
        return await error

    branch_id = data.get(FormEnums.branch_id)

    await UpdateGreetingChainService().update_specific_fields(
        id_=branch_id,
        data={"links": new_links},
        session=session
    )
    bot_greetings = await GetAllGreetingsByBotIdQuery().get_all_chains(
        bot_id=bot_id,
        session=session
    )
    await set_bot_greetings_cache(
        bot_id=bot_unique_id,
        greetings=bot_greetings,
        redis_storage=redis_storage
    )

    await state.set_state(None)
    await callback_edit_branch_menu(
        call=message,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "offer_delete_all_links")
async def callback_offer_delete_all_links(call: CallbackQuery):
    await call.message.edit_text(
        text=BaseMessages.offer_delete_all_links.value,
        reply_markup=offer_delete_links_markup()
    )


@router.callback_query(F.data == "approve_delete_all_links")
async def callback_approve_delete_all_links(
    call: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    shared_session: AsyncSession,
    redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    branch_id = data.get(FormEnums.branch_id)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_id = data.get(FormEnums.bot_unique_bot_id)

    await UpdateGreetingChainService().update_specific_fields(
        id_=branch_id,
        data={"links": {}},
        session=session
    )
    bot_greetings = await GetAllGreetingsByBotIdQuery().get_all_chains(
        bot_id=bot_id,
        session=session
    )
    await set_bot_greetings_cache(
        bot_id=bot_unique_id,
        greetings=bot_greetings,
        redis_storage=redis_storage
    )

    await call.answer(text=BaseMessages.links_success_deleted.value)

    await callback_edit_branch_menu(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(F.data == "full_change_branch")
async def callback_full_change_branch(
        call: CallbackQuery,
        bot: Bot,
        state: FSMContext,
        session: AsyncSession
):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    f_post_msg_id = data.get(FormEnums.f_post_msg_id)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await state.set_state(Form.change_greeting_name)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=f_post_msg_id,
        post_system_id=media_group_post_system_id
    )

    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    branches = await GetAllGreetingsChainsByBotIdQuery().handle(
        bot_id=str(unique_bot_id),
        session=session
    )

    await call.message.edit_text(
        text=BaseMessages.full_change_branch.value,
        reply_markup=build_change_branch_for_greeting(
            branches=branches,
            back_action="greeting_edit_menu",
            action=BotAction.CHANGE_BRANCH_STRAIGHT,
            chain_id=post.chain_id
        )
    )


@router.callback_query(F.data == "change_branch_for_greeting")
async def callback_change_branch_for_greeting(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession
):
    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    branches = await GetAllGreetingsChainsByBotIdQuery().handle(
        bot_id=str(unique_bot_id),
        session=session
    )

    await call.message.edit_text(
        text=BaseMessages.full_change_branch.value,
        reply_markup=build_change_branch_for_greeting(
            branches=branches,
            back_action="back_to_greeting_post",
            action=BotAction.CHANGE_BRANCH_IN_POST,
            chain_id=post.chain_id
        )
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHANGE_BRANCH_STRAIGHT))
async def callback_change_branch_straight(
        call: CallbackQuery,
        state: FSMContext,
        bot: Bot,
        redis_storage: RedisCacheRepository,
        callback_data: AutoAcceptableCD,
        session: AsyncSession
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_name = data.get(FormEnums.bot_name)

    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    callback_data.index = None if callback_data.index == 'MAIN' else callback_data.index

    if post.chain_id == callback_data.index:
        return await call.answer(cache_time=0)
    else:
        old_chain = post.chain_id
        greeting_type = post.greeting_type
        records = await GetAllGreetingsByBotIdQuery().get_current_bot_greetings_by_type(
            bot_id=bot_id,
            session=session,
            chain_id=old_chain,
            greeting_type=greeting_type,
            with_lock=True
        )
        target_records = await GetAllGreetingsByBotIdQuery().get_current_bot_greetings(
            bot_id=bot_id,
            session=session,
            chain_id=callback_data.index,
            with_lock=True
        )
        records_count = len(target_records)
        if records_count >= settings.MAX_GREETINGS:
            return await call.answer(text=BaseMessages.greeting_limit_reached.format(
                bot_name=bot_name,
                allowed_num=settings.MAX_GREETINGS
            ), show_alert=True)

        records = [record for record in records if str(record.id) != str(post.id)]
        for idx, record in enumerate(records, start=1):
            record.order_id = idx

        post.chain_id = callback_data.index
        branch = await GetGreetingChainByIdQuery().handle(
            id_=post.chain_id,
            session=session
        )
        post.chain_name = None if branch is None else branch.name
        await UpdateGreetingPostService().update_into_order_chain(
            _id=post.id,
            bot_id=bot_id,
            session=session,
            post_data=post
        )
        await UpdateGreetingPostService().bulk_update_order(
            bot_id=bot_id,
            greeting_type=greeting_type,
            session=session,
            chain_id=old_chain,
            items=records
        )
        bot_greetings = await GetAllGreetingsByBotIdQuery().get_all_chains(
            bot_id=bot_id,
            session=session
        )
        await set_bot_greetings_cache(
            bot_id=bot_unique_bot_id,
            greetings=bot_greetings,
            redis_storage=redis_storage
        )
        await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})

    await callback_full_change_branch(
        call=call,
        bot=bot,
        state=state,
        session=session
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHANGE_BRANCH_IN_POST))
async def callback_change_branch_in_post(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD,
        session: AsyncSession
):
    data = await state.get_data()

    bot_id = data.get(FormEnums.bot_uuid)
    bot_name = data.get(FormEnums.bot_name)
    post_data = data.get(FormEnums.greeting_post)
    post = GreetingPost.from_json_dump(post_data)

    callback_data.index = None if callback_data.index == 'MAIN' else callback_data.index

    target_records = await GetAllGreetingsByBotIdQuery().get_current_bot_greetings(
        bot_id=bot_id,
        session=session,
        chain_id=callback_data.index,
        with_lock=True
    )
    records_count = len(target_records)
    if records_count >= settings.MAX_GREETINGS:
        return await call.answer(text=BaseMessages.greeting_limit_reached.format(
            bot_name=bot_name,
            allowed_num=settings.MAX_GREETINGS
        ), show_alert=True)

    if post.chain_id == callback_data.index:
        return await call.answer(cache_time=0)
    else:
        post.chain_id = callback_data.index
        branch = await GetGreetingChainByIdQuery().handle(
            id_=post.chain_id,
            session=session
        )
        post.chain_name = None if branch is None else branch.name

        await state.update_data({FormEnums.greeting_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})

    await callback_change_branch_for_greeting(
        call=call,
        state=state,
        session=session
    )


def switch_branch(main_menu_chain_id: str, branches: tuple[BaseGreetingChain, ...], direction: str):
    if len(branches) <= 0:
        return None

    current_index = None
    for index, branch in enumerate(branches):
        if str(branch.id) == main_menu_chain_id:
            current_index = index
            break

    if current_index is None:
        if direction == 'LEFT':
            return str(branches[len(branches) - 1].id)
        else:
            return str(branches[0].id)

    total_branches = len(branches)

    if direction == 'LEFT':
        next_index = current_index - 1
        if next_index < 0:
            return None
    else:
        next_index = current_index + 1
        if next_index >= total_branches:
            return None

    return str(branches[next_index].id)


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SELECT_BRANCH_FOR_GREETING_MENU))
async def callback_select_branch_for_greeting_menu(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD,
        session: AsyncSession
):
    if callback_data.index == "SKIP":
        return await call.answer(cache_time=0)

    data = await state.get_data()
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    main_menu_chain_id = data.get(FormEnums.main_menu_chain_id)

    branches = await GetAllGreetingsChainsByBotIdQuery().handle(
        bot_id=str(unique_bot_id),
        session=session
    )
    if len(branches) <= 0:
        return await call.answer(
            text=BaseMessages.only_main_branch.value
        )

    main_menu_chain_id = switch_branch(
        main_menu_chain_id=main_menu_chain_id,
        branches=branches,
        direction=callback_data.index
    )
    await state.update_data({FormEnums.main_menu_chain_id: main_menu_chain_id})

    await callback_main_greeting_window(call=call, state=state, session=session)


@router.callback_query(F.data == "choice_branch_for_greeting_menu")
async def callback_choice_branch_for_greeting_menu(
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession
):
    data = await state.get_data()
    main_menu_chain_id = data.get(FormEnums.main_menu_chain_id)
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)

    branches = await GetAllGreetingsChainsByBotIdQuery().handle(
        bot_id=str(unique_bot_id),
        session=session
    )

    await call.message.edit_text(
        text=BaseMessages.choice_current_branch.value,
        reply_markup=build_change_branch_for_greeting(
            branches=branches,
            back_action="main_greeting_window",
            action=BotAction.SELECT_BRANCH_FOR_MAIN_GREETING_MENU,
            chain_id=None if main_menu_chain_id is None or main_menu_chain_id == "MAIN" else main_menu_chain_id
        )
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SELECT_BRANCH_FOR_MAIN_GREETING_MENU))
async def callback_select_branch_for_main_greeting_menu(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: AutoAcceptableCD,
        session: AsyncSession
):
    callback_data.index = None if callback_data.index == 'MAIN' else callback_data.index
    await state.update_data({FormEnums.main_menu_chain_id: callback_data.index})

    await callback_main_greeting_window(call=call, state=state, session=session)
