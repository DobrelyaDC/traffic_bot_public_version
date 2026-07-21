import copy
import json
import re
import typing
from collections import defaultdict
from contextlib import suppress
from itertools import chain

from aiogram import Router, F, Bot
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, URLInputFile
from aiogram.utils.markdown import hide_link
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.command.creatives.create_creative import CreateCreativeService
from application.services.command.creatives.delete_creative import DeleteCreativeService
from application.services.command.creatives.update_creative import UpdateCreativePostService
from application.services.query.bots.get_bots_by_id import GetAllBotsByUserIdQuery
from application.services.query.creatives.get_creatives import GetAllCreativesByBotIdQuery, GetCreativeByIdQuery
from core.child.tools import DateTimeEncoder
from core.main.buttons import ButtonCreativeMainMenu, ButtonUrlButtons
from core.main.callback_buttons import back_to_markup, EditPostLinkCD, BotAction, EditPostLinks, AutoAcceptableCD
from core.main.callback_buttons_creative import creative_main_menu_markup, edit_post_markup, \
    build_edit_creative_links_many, build_edit_creative_links_nested_markup, buttons_url_markup, choice_creative_markup, \
    creative_in_action_markup, creative_copy_to_bots_markup
from core.main.forms import Form
from core.main.media_group import media_group_handler
from core.main.message_bank import BaseMessages
from core.main.tools import convert_message_to_class, MediaFormat, FormEnums, CreativePost, collect_media_group, \
    custom_answer_message, clear_media_group_or_default_message, md_hidden_link, find_urls, search_link, get_link_name, \
    validate_url_buttons, media_spoiler_handler, GreetingPost, MailingPost
from core_settings import settings
from infrastructure.services.storage import upload_media

router = Router(name="router_creative")


async def _render_main_creative_window(send, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    creatives = await GetAllCreativesByBotIdQuery().handle(bot_id=str(bot_id), session=session)
    await send(
        text=ButtonCreativeMainMenu.reply_text.render(
            count_creatives=len(creatives)
        ),
        reply_markup=creative_main_menu_markup(creatives=creatives)
    )

    await state.update_data({
        FormEnums.edit_creative: False,
        FormEnums.name_greeting: None,
        FormEnums.name_mailing: None
    })


@router.callback_query(F.data == "main_creative_window")
async def callback_main_creative_window(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    await _render_main_creative_window(call.message.edit_text, state=state, session=session)


async def message_main_creative_window(message: Message, state: FSMContext, session: AsyncSession):
    await _render_main_creative_window(message.answer, state=state, session=session)


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHOICE_CREATIVE))
async def callback_choice_creative(call: CallbackQuery, state: FSMContext,
                                   callback_data: AutoAcceptableCD, session: AsyncSession, bot: Bot):
    creative_from_db = await GetCreativeByIdQuery().handle(
        id_=callback_data.index,
        session=session
    )
    post_dict = creative_from_db.to_post()
    post = CreativePost(**post_dict)
    msg: Message = await custom_answer_message(
        bot=bot,
        state=state,
        message=call.message,
        post=post,
        reply_markup=buttons_url_markup(post),
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode,
        skip_album=True
    )
    await call.message.delete()
    await state.update_data(
        {
            FormEnums.media_group_post_system_id: post.system_id,
            FormEnums.f_post_msg_id: msg.message_id if msg else None,
            FormEnums.creative_id: callback_data.index,
            "bots_copy_creative": None
        }
    )

    await call.message.answer(
        text=BaseMessages.creative_above_this_message.value,
        reply_markup=choice_creative_markup()
    )


@router.callback_query(F.data == "back_to_choice_creatives")
async def callback_back_to_choice_creatives(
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
    await callback_main_creative_window(call=call, state=state, session=session)


@router.callback_query(F.data == "back_to_creative_above")
async def callback_back_to_creative_above(call: CallbackQuery):
    await call.message.edit_text(
        text=BaseMessages.creative_above_this_message.value,
        reply_markup=choice_creative_markup()
    )


@router.callback_query(F.data == "copy_creative_and_back_to_creative_above")
async def callback_copy_creative_and_back_to_creative_above(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    bots_copy_creative_data = data.get("bots_copy_creative")
    creative_id = data.get(FormEnums.creative_id)
    bots_copy_creative = json.loads(bots_copy_creative_data) if bots_copy_creative_data else None

    if bots_copy_creative:
        for bot_id in bots_copy_creative:
            post = await GetCreativeByIdQuery().handle(
                id_=creative_id,
                session=session
            )
            new_creative = await CreateCreativeService().handle(
                bot_id=str(bot_id),
                session=session,
                **post.to_post()
            )
            await call.answer(text=BaseMessages.success_copy_creative.value)

    await state.update_data(bots_copy_creative=None)
    await callback_back_to_creative_above(call=call)


@router.callback_query(F.data == "full_remove_creative")
async def callback_full_remove_creative(
        call: CallbackQuery,
        bot: Bot,
        state: FSMContext,
        session: AsyncSession
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    f_post_msg_id = data.get(FormEnums.f_post_msg_id)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)
    creative_id = data.get(FormEnums.creative_id)

    await DeleteCreativeService().handle(
        session=session,
        creative_id=creative_id,
        bot_id=str(bot_id)
    )
    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=f_post_msg_id,
        post_system_id=media_group_post_system_id
    )
    await call.answer(text=BaseMessages.creative_deleted.value)
    await state.update_data(
        {
            FormEnums.name_creative: None,
            FormEnums.edit_creative: None,
            FormEnums.creative_post: None,
            FormEnums.creative_id: None,
            FormEnums.media_group_post_system_id: None
        }
    )

    await callback_main_creative_window(call=call, state=state, session=session)


@router.callback_query(F.data == "edit_creative_name")
async def callback_edit_creative_name(call: CallbackQuery, bot: Bot, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    creative_id = data.get(FormEnums.creative_id)
    f_post_msg_id = data.get(FormEnums.f_post_msg_id)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    if creative_id:
        creative_from_db = await GetCreativeByIdQuery().handle(
            id_=creative_id,
            session=session
        )
        post_dict = creative_from_db.to_post()

        post = CreativePost(**post_dict)

        await state.update_data({FormEnums.creative_post: json.dumps(post.to_dict(), cls=DateTimeEncoder)})

    await state.set_state(Form.change_creative_name)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=f_post_msg_id,
        post_system_id=media_group_post_system_id
    )

    await call.message.edit_text(
        text=BaseMessages.choice_new_name_creative.value,
        reply_markup=back_to_markup(AutoAcceptableCD(
            action=BotAction.CHOICE_CREATIVE,
            index=str(creative_id)
        ).pack())
    )


@router.message(Form.change_creative_name, F.text)
async def callback_change_creative_name(message: Message, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    creative_id = data.get(FormEnums.creative_id)
    bot_id = data.get(FormEnums.bot_uuid)
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)

    if creative_id:
        post.name = message.text
        await UpdateCreativePostService().update(
            bot_id=str(bot_id),
            _id=str(creative_id),
            session=session,
            post_data=post
        )
    await message.answer(
        text=BaseMessages.name_creative_changed.value
    )

    await message_main_creative_window(message=message, state=state, session=session)


@router.callback_query(F.data == "full_edit_creative_post")
async def callback_full_edit_creative_post(call: CallbackQuery, bot: Bot, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    creative_id = data.get(FormEnums.creative_id)
    f_post_msg_id = data.get(FormEnums.f_post_msg_id)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=f_post_msg_id,
        post_system_id=media_group_post_system_id
    )

    if creative_id:
        creative_from_db = await GetCreativeByIdQuery().handle(
            id_=creative_id,
            session=session
        )
        post_dict = creative_from_db.to_post()

        post = CreativePost(**post_dict)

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

        await state.update_data({
            FormEnums.creative_post: json.dumps(post.to_dict(), cls=DateTimeEncoder),
            FormEnums.edit_creative: True
        })


@router.callback_query(F.data == "creative_using_for_mailing")
async def callback_creative_using_for_mailing(call: CallbackQuery, state: FSMContext, bot: Bot, session: AsyncSession):
    data = await state.get_data()
    creative_id = data.get(FormEnums.creative_id)

    await send_mailing_post(
        call=call,
        bot=bot,
        data=data,
        creative_id=creative_id,
        session=session,
        state=state
    )


@router.callback_query(F.data == "creative_offer_create_name_for_greeting")
async def callback_creative_offer_create_name_for_greeting(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.creative_add_new_greeting_name)
    await call.message.edit_text(
        text=BaseMessages.add_new_greeting.value,
        reply_markup=back_to_markup("back_to_choice_action")
    )


@router.message(Form.creative_add_new_greeting_name, F.text)
async def message_creative_add_new_greeting_name(message: Message, state: FSMContext, session: AsyncSession, bot: Bot):
    data = await state.get_data()
    creative_id = data.get(FormEnums.creative_id)

    await send_greeting_post(
        call=None,
        message=message,
        bot=bot,
        data=data,
        creative_id=creative_id,
        session=session,
        state=state,
        name_greeting=message.text
    )

    await state.set_state(None)


@router.callback_query(F.data == "back_to_choice_action")
async def callback_back_to_choice_action(call: CallbackQuery, state: FSMContext):
    await state.set_state(None)
    await call.message.edit_text(
        text=BaseMessages.creative_above_this_message.value,
        reply_markup=creative_in_action_markup()
    )


@router.callback_query(F.data == "creative_using_in_action")
async def callback_creative_using_in_action(call: CallbackQuery, state: FSMContext, bot: Bot, session: AsyncSession):
    data = await state.get_data()
    creative_id = data.get(FormEnums.creative_id)
    name_greeting = data.get(FormEnums.name_greeting)
    name_mailing = data.get(FormEnums.name_mailing)
    if name_greeting:
        await send_greeting_post(
            call=call,
            bot=bot,
            data=data,
            creative_id=creative_id,
            session=session,
            state=state,
            name_greeting=name_greeting
        )
    elif name_mailing:
        await send_mailing_post(
            call=call,
            bot=bot,
            data=data,
            creative_id=creative_id,
            session=session,
            state=state
        )
    else:
        await call.message.edit_reply_markup(
            text=BaseMessages.creative_waiting_for_name.value,
            reply_markup=creative_in_action_markup()
        )


async def send_greeting_post(
        call: CallbackQuery,
        bot: Bot,
        data: dict,
        creative_id: str,
        session: AsyncSession,
        state: FSMContext,
        name_greeting: str,
        message: Message = None
):
    f_post_msg_id = data.get(FormEnums.f_post_msg_id)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)
    chat_id = call.message.chat.id if call is not None else message.chat.id
    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=chat_id,
        msg_id=f_post_msg_id,
        post_system_id=media_group_post_system_id
    )
    creative_post = await GetCreativeByIdQuery().handle(id_=creative_id, session=session)

    post = GreetingPost(
        name=name_greeting,
        text=creative_post.text,
        html_text=creative_post.html_text,
        md_text=creative_post.md_text,
        media_url=creative_post.media_url,
        file_id=creative_post.file_id,
        format=creative_post.format,
        options=creative_post.options,
        first_name=creative_post.first_name,
        last_name=creative_post.last_name,
        phone_number=creative_post.phone_number,
        vcard=creative_post.vcard,
        buttons_url=creative_post.buttons_url,
        preview=creative_post.preview,
        media_group_data=creative_post.media_group_data,
        parse_mode=ParseMode.HTML.value
    )
    from core.main.callback_buttons_greeting import edit_post_markup as edit_markup

    if call:
        await call.message.delete()
        msg_type = call.message
    else:
        msg_type = message

    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=msg_type,
        reply_markup=edit_markup(
            post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode
    )
    await state.update_data({
        FormEnums.greeting_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id
    })


async def send_mailing_post(
        call: CallbackQuery,
        bot: Bot,
        data: dict,
        creative_id: str,
        session: AsyncSession,
        state: FSMContext
):
    f_post_msg_id = data.get(FormEnums.f_post_msg_id)
    media_group_post_system_id = data.get(FormEnums.media_group_post_system_id)

    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        chat_id=call.message.chat.id,
        msg_id=f_post_msg_id,
        post_system_id=media_group_post_system_id
    )
    creative_post = await GetCreativeByIdQuery().handle(id_=creative_id, session=session)

    post = MailingPost(
        text=creative_post.text,
        html_text=creative_post.html_text,
        md_text=creative_post.md_text,
        media_url=creative_post.media_url,
        file_id=creative_post.file_id,
        format=creative_post.format,
        options=creative_post.options,
        first_name=creative_post.first_name,
        last_name=creative_post.last_name,
        phone_number=creative_post.phone_number,
        vcard=creative_post.vcard,
        buttons_url=creative_post.buttons_url,
        preview=creative_post.preview,
        media_group_data=creative_post.media_group_data,
        parse_mode=ParseMode.HTML.value
    )
    from core.main.callback_buttons_mailing import edit_post_markup as edit_markup
    await call.message.delete()
    msg = await custom_answer_message(
        bot=bot,
        state=state,
        message=call.message,
        reply_markup=edit_markup(
            post=post
        ),
        post=post,
        disable_web_preview=post.preview,
        parse_mode=post.parse_mode
    )
    await state.update_data({
        FormEnums.mailing_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(F.data == "add_new_creative")
async def callback_add_new_creative(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_new_creative_name)
    await call.message.edit_text(
        text=BaseMessages.creative_waiting_for_name.value,
        reply_markup=back_to_markup("main_creative_window")
    )


@router.message(Form.add_new_creative_name)
async def message_add_new_creative_name(message: Message, state: FSMContext):
    c_message = convert_message_to_class(message=message)
    if c_message.format != MediaFormat.text or not message.text:
        return await message.answer(
            text=BaseMessages.send_text_name_for_creative.value,
            reply_markup=back_to_markup("main_creative_window")
        )
    await state.set_state(Form.add_new_creative_post)
    await state.update_data({FormEnums.name_creative: message.text[:64]})
    await message.answer(
        text=BaseMessages.creative_waiting_for_post.value,
        reply_markup=back_to_markup("add_new_creative")
    )


async def clear_media_and_go_main(
        post: CreativePost,
        bot: Bot,
        data: dict,
        call: CallbackQuery,
        state: FSMContext,
        session: AsyncSession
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
        await message_main_creative_window(message=call.message, state=state, session=session)
    else:
        await callback_main_creative_window(call=call, state=state, session=session)


@router.callback_query(F.data == "cancel_edit_creative")
async def callback_creative_handler(call: CallbackQuery, bot: Bot, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)
    await call.answer(text=BaseMessages.creating_creative_canceled.value)
    await clear_media_and_go_main(post=post, bot=bot, data=data, call=call, state=state, session=session)


@router.callback_query(F.data == "ready_creative")
async def callback_creative_handler(call: CallbackQuery, bot: Bot, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    bot_name = data.get(FormEnums.bot_name)
    bot_id = data.get(FormEnums.bot_uuid)
    creative_id = data.get(FormEnums.creative_id)
    edit_creative = data.get(FormEnums.edit_creative)
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)

    if edit_creative:
        await UpdateCreativePostService().update(
            bot_id=str(bot_id),
            _id=str(creative_id),
            session=session,
            post_data=post
        )
    else:
        new_creative = await CreateCreativeService().handle(
            bot_id=str(bot_id),
            session=session,
            **post.to_dict()
        )

    await clear_media_and_go_main(post=post, bot=bot, data=data, call=call, state=state, session=session)
    await call.answer(text=BaseMessages.creative_succesfully_saved.format(bot_name=bot_name))


@router.callback_query(F.data == "change_description")
async def callback_change_description(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_creative_description)
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)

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
        reply_markup=back_to_markup("back_to_creative_post")
    )


@router.message(Form.add_creative_description)
async def message_add_creative_description(message: Message, state: FSMContext, bot: Bot):
    c_message = convert_message_to_class(message=message)
    if c_message.format != MediaFormat.text:
        return await message.answer(
            text=BaseMessages.send_description_text_style.value,
            reply_markup=back_to_markup("back_to_creative_post")
        )

    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)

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
        FormEnums.creative_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(F.data == "remove_media")
async def callback_remove_media(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)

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

    await state.update_data({FormEnums.creative_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "attach_media")
async def callback_attach_media(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_creative_media)

    await call.message.edit_text(
        text=BaseMessages.send_media_for_preview.value,
        reply_markup=back_to_markup("back_to_creative_post")
    )


@router.callback_query(F.data == "back_to_creative_post")
async def callback_back_to_creative_post(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    if post_data:
        post = CreativePost.from_json_dump(post_data)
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


@router.message(Form.add_creative_media)
async def message_add_creative_media(message: Message, bot: Bot, state: FSMContext):
    c_message = convert_message_to_class(message=message)
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)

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
            reply_markup=back_to_markup("back_to_creative_post")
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
        FormEnums.creative_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(F.data == "toggle_preview")
async def callback_toggle_preview(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)

    post.preview = not post.preview

    if post.format == MediaFormat.text:
        await call.message.edit_text(
            text=post.text,
            disable_web_page_preview=post.preview,
            reply_markup=edit_post_markup(post=post),
            parse_mode=post.parse_mode
        )

    await state.update_data({FormEnums.creative_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "change_creative_links")
async def callback_change_creative_links(call: CallbackQuery, state: FSMContext, session: AsyncSession, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)
    links = post.collect_post_links()

    if not links:
        return await call.answer(
            text=BaseMessages.edit_post_link_empty.value
        )

    await state.update_data({f"change_creative_links:{post.system_id}": links})
    await call.message.delete()
    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        post_system_id=post.system_id,
        chat_id=call.from_user.id
    )
    return await call.message.answer(
        text=BaseMessages.edit_post_link_many.value,
        reply_markup=build_edit_creative_links_many(links)
    )


@router.callback_query(EditPostLinkCD.filter(F.action == BotAction.CHANGE_CREATIVE_LINK_CLICK))
async def callback_change_creative_link(call: CallbackQuery, callback_data: EditPostLinkCD, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)
    links = data.get(f"change_creative_links:{post.system_id}", []) or post.collect_post_links()

    link, nested_links = search_link(links, callback_data.index)
    text = get_link_name(link, nested_links)

    original_nested_links = copy.deepcopy(nested_links)
    total_items = len(original_nested_links)
    current_page = callback_data.current_page
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    await state.set_state(Form.change_creative_single_link)
    await state.update_data(
        {
            f"change_creative_link:idx:{post.system_id}": callback_data.index,
            f"change_creative_link:total_items:{post.system_id}": total_items,
            f"change_creative_link:current_page:{post.system_id}": current_page
        }
    )

    if len(original_nested_links) > 1:
        return await call.message.edit_text(
            text=BaseMessages.edit_post_link_specific.value.format(link_name=text, link=link),
            reply_markup=build_edit_creative_links_nested_markup(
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
            reply_markup=build_edit_creative_links_nested_markup(link, nested_links, full=False, total_items=1)
        )


@router.callback_query(EditPostLinks.filter(F.action == BotAction.SELECT_CREATIVE_LINK_CLICK))
async def callback_change_creative_nested_link(call: CallbackQuery, callback_data: EditPostLinks, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)
    links = data.get(f"change_creative_links:{post.system_id}", []) or post.collect_post_links()

    link, nested_links = search_link(links, callback_data.index)

    for nidx, nested_link in enumerate(nested_links):
        is_button, idx, nested_idx, name, link, is_marked = nested_link
        if is_button is bool(callback_data.is_button) and idx == int(callback_data.nested_index):
            nested_links[nidx] = (is_button, idx, nested_idx, name, link, not is_marked)
            break
    original_nested_links = copy.deepcopy(nested_links)
    text = get_link_name(link, original_nested_links)
    total_items = data.get(f"change_creative_link:total_items:{post.system_id}", 0) or 0
    current_page = data.get(f"change_creative_link:current_page:{post.system_id}", 0) or 0
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    await state.update_data({f"change_creative_links:{post.system_id}": links})
    await state.set_state(Form.change_creative_single_link)
    return await call.message.edit_text(
        text=BaseMessages.edit_post_link_specific.value.format(link_name=text, link=link),
        reply_markup=build_edit_creative_links_nested_markup(
                link,
                nested_links,
                total_items,
                current_page,
                start_index,
                end_index
        )
    )


@router.callback_query(F.data == "change_creative_link_toggle_deselect_all")
async def callback_change_creative_link_toggle_deselect_all(
        call: CallbackQuery,
        state: FSMContext,
):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)
    links = data.get(f"change_creative_links:{post.system_id}", []) or post.collect_post_links()
    link_index = data.get(f"change_creative_link:idx:{post.system_id}", None)

    link, nested_links = search_link(links, link_index)
    for nidx, nested_link in enumerate(nested_links):
        is_button, idx, nested_idx, name, link, is_marked = nested_link
        nested_links[nidx] = (is_button, idx, nested_idx, name, link, False)

    text = get_link_name(link, nested_links)
    original_nested_links = copy.deepcopy(nested_links)
    total_items = data.get(f"change_creative_link:total_items:{post.system_id}", 0) or 0
    current_page = data.get(f"change_creative_link:current_page:{post.system_id}", 0) or 0
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    await state.update_data({f"change_creative_links:{post.system_id}": links})
    await state.set_state(Form.change_creative_single_link)
    return await call.message.edit_text(
        text=BaseMessages.edit_post_link_specific.value.format(link_name=text, link=link),
        reply_markup=build_edit_creative_links_nested_markup(
                link,
                nested_links,
                total_items,
                current_page,
                start_index,
                end_index
        )
    )


@router.callback_query(F.data == "change_creative_links_all")
async def callback_change_creative_links_all(call: CallbackQuery, state: FSMContext, session: AsyncSession, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)
    links = data.get(f"change_creative_links:{post.system_id}", []) or post.collect_post_links()
    total_items = data.get(f"change_creative_link:total_items:{post.system_id}", 0) or 0
    await state.update_data({f"change_creative_links:{post.system_id}": links})
    await state.update_data({f"change_creative_link:idx:{post.system_id}": "all"})
    await state.set_state(Form.change_creative_single_link)
    return await call.message.edit_text(
        text=BaseMessages.edit_post_link_all.value,
        reply_markup=build_edit_creative_links_nested_markup(None, {}, full=False, total_items=total_items)
    )


@router.callback_query(F.data == "change_creative_link_toggle_select_all")
async def callback_change_creative_link_toggle_select_all(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)
    links = data.get(f"change_creative_links:{post.system_id}", []) or post.collect_post_links()
    link_index = data.get(f"change_creative_link:idx:{post.system_id}", None)

    link, nested_links = search_link(links, link_index)
    for nidx, nested_link in enumerate(nested_links):
        is_button, idx, nested_idx, name, link, is_marked = nested_link
        nested_links[nidx] = (is_button, idx, nested_idx, name, link, True)

    text = get_link_name(link, nested_links)
    original_nested_links = copy.deepcopy(nested_links)
    total_items = data.get(f"change_creative_link:total_items:{post.system_id}", 0) or 0
    current_page = data.get(f"change_creative_link:current_page:{post.system_id}", 0) or 0
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    await state.update_data({f"change_creative_links:{post.system_id}": links})
    await state.set_state(Form.change_creative_single_link)
    return await call.message.edit_text(
        text=BaseMessages.edit_post_link_specific.value.format(link_name=text, link=link),
        reply_markup=build_edit_creative_links_nested_markup(
                link,
                nested_links,
                total_items,
                current_page,
                start_index,
                end_index
        )
    )


@router.message(Form.change_creative_single_link)
async def callback_change_creative_single_link(message: Message, bot: Bot, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)
    links = data.get(f"change_creative_links:{post.system_id}", []) or post.collect_post_links()
    link_index = data.get(f"change_creative_link:idx:{post.system_id}", None)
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
    total_items = data.get(f"change_creative_link:total_items:{post.system_id}", 0) or 0
    current_page = data.get(f"change_creative_link:current_page:{post.system_id}", 0) or 0
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    c_message = convert_message_to_class(message)
    if c_message.format != MediaFormat.text:
        msg = await message.answer(
            text=BaseMessages.invalid_input_url.value,
            reply_markup=back_to_markup("change_creative_links")
        )
        validation_messages_pool.append(msg.message_id)
        await state.update_data({f"validation_messages_pool:{post.system_id}": validation_messages_pool})
        return

    pattern = r"https?://\S+"
    match = re.match(pattern, c_message.text)
    if not match:
        msg = await message.answer(
            text=BaseMessages.invalid_input_url.value,
            reply_markup=back_to_markup("change_creative_links")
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
        FormEnums.creative_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id,
        f"validation_messages_pool:{post.system_id}": []
    })


@router.callback_query(F.data == "remove_description")
async def callback_remove_description(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)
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

    await state.update_data({FormEnums.creative_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "add_description")
async def callback_add_description(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_creative_description)

    await call.message.delete()
    await call.message.answer(
        text=BaseMessages.send_bot_description_to_media.value,
        reply_markup=back_to_markup("back_to_creative_post")
    )


@router.message(Form.add_buttons_creative_post)
async def message_add_buttons_creative_post(message: Message, state: FSMContext, bot: Bot):
    try:
        data_buttons = validate_url_buttons(message.text)
    except:  # noqa
        return await message.answer(
            text=BaseMessages.keyboard_like_this_cant_be_send.value,
            reply_markup=back_to_markup("back_to_creative_post")
        )

    buttons = ";".join(data_buttons)

    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)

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
            reply_markup=back_to_markup("back_to_creative_post")
        )

    await state.update_data({
        FormEnums.creative_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(F.data == "remove_buttons")
async def callback_remove_buttons(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)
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

    await state.update_data({FormEnums.creative_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "add_new_buttons")
async def callback_add_new_buttons(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_buttons_creative_post)

    await call.message.delete()
    await call.message.answer(
        text=ButtonUrlButtons.reply_text.render(),
        reply_markup=back_to_markup("back_to_creative_post"),
    )


@router.message(Form.add_buttons_creative_post)
async def message_add_buttons_creative_post(message: Message, state: FSMContext, bot: Bot):
    try:
        data_buttons = validate_url_buttons(message.text)
    except:  # noqa
        return await message.answer(
            text=BaseMessages.keyboard_like_this_cant_be_send.value,
            reply_markup=back_to_markup("back_to_creative_post")
        )

    buttons = ";".join(data_buttons)

    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)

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
            reply_markup=back_to_markup("back_to_creative_post")
        )

    await state.update_data({
        FormEnums.creative_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(F.data == "remove_buttons")
async def callback_remove_buttons(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)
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

    await state.update_data({FormEnums.creative_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "creative_edit_media")
async def message_creative_edit_media(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.edit_creative_media)

    await call.message.delete()
    media_edit_extend_message_id = await call.message.answer(
        text=BaseMessages.send_bot_new_media.value,
        reply_markup=back_to_markup("back_to_creative_post"),
    )
    await state.update_data({"media_edit_extend_message_id": [media_edit_extend_message_id.message_id]})


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHOICE_BOT_FOR_COPY_CREATIVE))
async def message_creative_copy_to_bots(
        call: CallbackQuery,
        state: FSMContext,
        shared_session: AsyncSession,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    bots_copy_creative_data = data.get("bots_copy_creative")
    bots_copy_creative = json.loads(bots_copy_creative_data) if bots_copy_creative_data else None

    bot_id = data.get(FormEnums.bot_uuid)
    bots = await GetAllBotsByUserIdQuery().handle(user_id=call.from_user.id, session=shared_session)
    bots = [bot for bot in bots if str(bot.id) != bot_id]
    if len(bots) <= 0:
        return await call.answer(text=BaseMessages.no_more_bots_added.value)

    if bots_copy_creative is not None:
        if len(callback_data.index) > 1:
            if callback_data.index in bots_copy_creative:
                bots_copy_creative.remove(callback_data.index)
            else:
                bots_copy_creative.append(callback_data.index)
    else:
        bots_copy_creative = [callback_data.index] if len(callback_data.index) > 1 else []

    await state.update_data(bots_copy_creative=json.dumps(bots_copy_creative))

    await call.message.edit_text(
        text=BaseMessages.choice_copy_creative_bots.value,
        reply_markup=creative_copy_to_bots_markup(bots=bots, bots_copy=bots_copy_creative)
    )


@router.message(Form.edit_creative_media)
async def message_creative_add_extra_media_handler(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)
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
            reply_markup=back_to_markup("back_to_creative_post"),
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

    await state.update_data({FormEnums.creative_post: json.dumps(post.to_dict())})


@router.message(Form.add_new_creative_post)
@media_group_handler(only_album=False)
async def message_add_new_creative_post(messages: typing.List[Message], state: FSMContext, bot: Bot):
    data = await state.get_data()
    name_creative = data.get(FormEnums.name_creative)
    if name_creative:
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

        post = CreativePost(
            name=name_creative,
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
            parse_mode=ParseMode.HTML.value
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
            FormEnums.creative_post: json.dumps(post.to_dict()),
            FormEnums.revealing_message: msg.message_id
        })


@router.callback_query(F.data == "creative_spoiler_post")
async def callback_creative_spoiler_post(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.creative_post)
    post = CreativePost.from_json_dump(post_data)

    post.has_spoiler = not post.has_spoiler
    post = await media_spoiler_handler(
        bot,
        data,
        call.message,
        call.from_user.id,
        post,
        edit_post_markup(post=post)
    )

    await state.update_data({FormEnums.creative_post: json.dumps(post.to_dict())})