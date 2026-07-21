import copy
import datetime
import json
import re
import typing
from collections import defaultdict
from contextlib import suppress
from itertools import chain
from zoneinfo import ZoneInfo

from aiogram import Router, F, Bot
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, URLInputFile
from aiogram.utils.markdown import hide_link
from asgiref.sync import sync_to_async
from babel.core import Locale
from babel.dates import format_datetime
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.command.mailing.create_mailing import CreateMailingService
from application.services.command.tasks.create_task import CreateTaskService
from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.bots.get_bots_by_id import GetAllBotsByUserIdQuery
from application.services.query.creatives.get_creatives import GetAllCreativesByBotIdQuery
from application.services.query.mailings.get_mailings import GetAllMailingByBotIdQuery
from application.services.query.users.get_user import GetUserByUserIdQuery
from core.child.tasks import process_tasks
from core.child.tools import get_user_locale, clear_bot_active_global_task_state, DateTimeEncoder, \
    get_bot_subscription_status
from core.main.actions_messages import mailing_error_message
from core.main.buttons import ButtonMailingMainMenu, ButtonUrlButtons, ButtonMessageSchedule
from core.main.callback_buttons import back_to_markup, BotAction, BotCD, EditPostLinkCD, EditPostLinks, \
    AutoAcceptableCD, TemporaryDate, CalendarCD, ApprovePostCD, close_button
from core.main.callback_buttons_mailing import mailing_main_menu_markup, creative_choice_for_mailing_markup, \
    offer_send_new_mailing_markup, edit_post_markup, mailing_set_cleaning_markup, build_edit_mailing_links_many, \
    build_edit_mailing_links_nested_markup, mailing_copy_to_bots_markup, pre_build_mailing_markup, mailing_ready_markup, \
    post_scheduled_markup, mailing_scheduled_ready_markup
from core.main.forms import Form
from core.main.media_group import media_group_handler
from core.main.message_bank import BaseMessages
from core.main.services import update_bot_global_actions_settings
from core.main.tools import FormEnums, collect_media_group, convert_message_to_class, custom_answer_message, \
    MailingPost, MediaFormat, find_urls, md_hidden_link, media_spoiler_handler, validate_url_buttons, validate_time, \
    clear_media_group_or_default_message, search_link, get_link_name, get_dates_posts, get_mailing_history, \
    handle_file_id_proxy, get_closest_date, ScheduleTimeEnums
from core_settings import settings
from domain.users_state.enums import UsersStateActions
from huey_app import huey_app
from infrastructure.services.redis_cache import RedisCacheRepository
from infrastructure.services.storage import upload_media

router = Router(name="router_mailing")


async def _build_main_mailing_window(state, redis_storage, session, shared_session):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    utc_now = datetime.datetime.now(ZoneInfo(bot_settings.timezone))
    start_date, end_date = get_dates_posts(date=utc_now, timezone=bot_settings.timezone)

    mailings = await GetAllMailingByBotIdQuery().get_all_mailings_by_date_and_ids(
        bot_ids=[bot_id],
        start_date=start_date,
        end_date=end_date,
        session=session,
        limit=40
    )
    mailings_text = get_mailing_history(mailings=mailings, tz_info=bot_settings.timezone)

    text = ButtonMailingMainMenu.reply_text.render(
        has_history=len(mailings) > 0,
        represent_history=mailings_text
    )
    markup = mailing_main_menu_markup(mailing_in_process=bool(
        bot_settings.global_bot_task_action_id
        and bot_settings.bot_task_action_type == UsersStateActions.MAILING
    ))
    return text, markup


@router.callback_query(F.data == "main_mailing_window")
async def callback_main_mailing_window(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    text, markup = await _build_main_mailing_window(state, redis_storage, session, shared_session)
    await call.message.edit_text(text=text, reply_markup=markup)


async def message_main_mailing_window(message: Message, state: FSMContext,
                                      redis_storage: RedisCacheRepository,
                                      session: AsyncSession,
                                      shared_session: AsyncSession):
    text, markup = await _build_main_mailing_window(state, redis_storage, session, shared_session)
    await message.answer(text=text, reply_markup=markup)


@router.callback_query(F.data == "mailing_choice_creatives")
async def callback_mailing_choice_creatives(call: CallbackQuery, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    creatives = await GetAllCreativesByBotIdQuery().handle(bot_id=str(bot_id), session=session)
    if len(creatives) <= 0:
        return await call.answer(BaseMessages.no_one_creative_created.value)

    await state.update_data({FormEnums.name_mailing: 'mailing'})
    await call.message.edit_text(
        text=BaseMessages.offer_choice_creative_for_mailing.value,
        reply_markup=creative_choice_for_mailing_markup(creatives=creatives)
    )


@router.callback_query(F.data == "offer_send_new_mailing_post")
async def callback_offer_send_new_mailing_post(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_new_mailing_post)
    await call.message.edit_text(
        text=BaseMessages.offer_send_new_mailing.value,
        reply_markup=offer_send_new_mailing_markup()
    )


@router.message(Form.add_new_mailing_post)
@media_group_handler(only_album=False)
async def message_add_new_mailing_post(messages: typing.List[Message], state: FSMContext, bot: Bot):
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

    post = MailingPost(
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
        FormEnums.mailing_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id,
        "bots_copy_mailing": None
    })


@router.callback_query(F.data == "mailing_change_description")
async def callback_mailing_change_description(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_mailing_description)
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)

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
        reply_markup=back_to_markup("back_to_mailing_post")
    )


@router.callback_query(F.data == "back_to_mailing_post")
async def callback_back_to_mailing_post(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    if post_data:
        post = MailingPost.from_json_dump(post_data)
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


@router.callback_query(F.data == "mailing_remove_media")
async def callback_mailing_remove_media(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)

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

    await state.update_data({FormEnums.mailing_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "mailing_attach_media")
async def callback_mailing_attach_media(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_mailing_media)

    await call.message.edit_text(
        text=BaseMessages.send_media_for_preview.value,
        reply_markup=back_to_markup("back_to_mailing_post")
    )


@router.message(Form.add_mailing_media)
async def message_add_mailing_media(message: Message, bot: Bot, state: FSMContext):
    c_message = convert_message_to_class(message=message)
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)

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
            reply_markup=back_to_markup("back_to_mailing_post")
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
        FormEnums.mailing_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(F.data == "mailing_toggle_preview")
async def callback_mailing_toggle_preview(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)

    post.preview = not post.preview

    if post.format == MediaFormat.text:
        await call.message.edit_text(
            text=post.text,
            disable_web_page_preview=post.preview,
            reply_markup=edit_post_markup(post=post),
            parse_mode=post.parse_mode
        )

    await state.update_data({FormEnums.mailing_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "mailing_remove_description")
async def callback_mailing_remove_description(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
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

    await state.update_data({FormEnums.mailing_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "mailing_add_description")
async def callback_mailing_add_description(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_mailing_description)

    await call.message.delete()
    await call.message.answer(
        text=BaseMessages.send_bot_description_to_media.value,
        reply_markup=back_to_markup("back_to_mailing_post")
    )


@router.message(Form.add_mailing_description)
async def message_add_mailing_description(message: Message, state: FSMContext, bot: Bot):
    c_message = convert_message_to_class(message=message)
    if c_message.format != MediaFormat.text:
        return await message.answer(
            text=BaseMessages.send_description_text_style.value,
            reply_markup=back_to_markup("back_to_mailing_post")
        )

    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)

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
        FormEnums.mailing_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(F.data == "mailing_edit_media")
async def message_mailing_edit_media(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.edit_mailing_media)

    await call.message.delete()
    media_edit_extend_message_id = await call.message.answer(
        text=BaseMessages.send_bot_new_media.value,
        reply_markup=back_to_markup("back_to_mailing_post"),
    )
    await state.update_data({"media_edit_extend_message_id": [media_edit_extend_message_id.message_id]})


@router.message(Form.edit_mailing_media)
async def message_edit_mailing_media(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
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
            reply_markup=back_to_markup("back_to_mailing_post"),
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

    await state.update_data({FormEnums.mailing_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "mailing_spoiler_post")
async def callback_mailing_spoiler_post(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)

    post.has_spoiler = not post.has_spoiler
    post = await media_spoiler_handler(
        bot,
        data,
        call.message,
        call.from_user.id,
        post,
        edit_post_markup(post=post)
    )

    await state.update_data({FormEnums.mailing_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "mailing_add_new_buttons")
async def callback_mailing_add_new_buttons(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_buttons_mailing_post)

    await call.message.delete()
    await call.message.answer(
        text=ButtonUrlButtons.reply_text.render(),
        reply_markup=back_to_markup("back_to_mailing_post"),
    )


@router.message(Form.add_buttons_mailing_post)
async def message_add_buttons_mailing_post(message: Message, state: FSMContext, bot: Bot):
    try:
        data_buttons = validate_url_buttons(message.text)
    except:  # noqa
        return await message.answer(
            text=BaseMessages.keyboard_like_this_cant_be_send.value,
            reply_markup=back_to_markup("back_to_mailing_post")
        )

    buttons = ";".join(data_buttons)

    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)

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
            reply_markup=back_to_markup("back_to_mailing_post")
        )

    await state.update_data({
        FormEnums.mailing_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(F.data == "mailing_remove_buttons")
async def callback_mailing_remove_buttons(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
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

    await state.update_data({FormEnums.mailing_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "mailing_toggle_notification")
async def callback_mailing_toggle_notification(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)

    post.disable_notification = not post.disable_notification

    await call.message.edit_reply_markup(
        reply_markup=edit_post_markup(post=post)
    )

    await state.update_data({FormEnums.mailing_post: json.dumps(post.to_dict())})


@router.callback_query(F.data == "mailing_set_cleaning")
async def callback_mailing_set_cleaning(call: CallbackQuery, state: FSMContext):
    await state.set_state(Form.add_new_mailing_cleaning)
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)

    await state.update_data(mailing_cleaning=post.cleaning)

    if call.message.content_type == MediaFormat.text:
        await call.message.edit_text(
            text=BaseMessages.choice_time_cleaning_mailing.value,
            reply_markup=mailing_set_cleaning_markup(cleaning=post.cleaning)
        )
    else:
        await call.message.delete()
        await call.message.answer(
            text=BaseMessages.choice_time_cleaning_mailing.value,
            reply_markup=mailing_set_cleaning_markup(cleaning=post.cleaning)
        )


@router.callback_query(BotCD.filter(F.action == BotAction.SELECT_CLEANING_MAILING_TIMER))
async def message_select_cleaning_mailing_timer(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: BotCD
):
    data = await state.get_data()
    mailing_cleaning = data.get("mailing_cleaning")

    if mailing_cleaning != callback_data.index:
        mailing_cleaning = callback_data.index

        await state.update_data(mailing_cleaning=mailing_cleaning)

        await call.message.edit_text(
            text=BaseMessages.choice_time_cleaning_mailing.value,
            reply_markup=mailing_set_cleaning_markup(cleaning=mailing_cleaning)
        )
    else:
        await call.answer(cache_time=0)


@router.callback_query(F.data == "mailing_apply_new_cleaning")
async def callback_mailing_apply_new_cleaning(call: CallbackQuery, state: FSMContext, bot: Bot):
    await state.set_state(None)
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
    mailing_cleaning = data.get("mailing_cleaning")

    if post.cleaning != mailing_cleaning:
        post.cleaning = mailing_cleaning
        await state.update_data({FormEnums.mailing_post: json.dumps(post.to_dict())})

    await callback_back_to_mailing_post(call=call, state=state, bot=bot)


@router.message(Form.add_new_mailing_cleaning, F.text)
async def callback_add_new_mailing_cleaning(message: Message, bot: Bot, state: FSMContext):
    try:
        new_cleaning = validate_time(message.text)

        hours = new_cleaning / 3600
        if hours > 24:
            return await message.answer(
                text=BaseMessages.limit_hours_for_greeting_action.value,
                reply_markup=back_to_markup('back_to_mailing_post')
            )
    except:
        return await message.answer(
            text=BaseMessages.invalid_input_time.value,
            reply_markup=back_to_markup('back_to_mailing_post')
        )
    await state.set_state(None)
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)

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
        FormEnums.mailing_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id
    })


@router.callback_query(F.data == "cancel_edit_mailing")
async def callback_cancel_edit_mailing(
        call: CallbackQuery,
        bot: Bot,
        state: FSMContext,
        session: AsyncSession,
        redis_storage: RedisCacheRepository,
        shared_session: AsyncSession
):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
    await call.answer(text=BaseMessages.creating_mailing_canceled.value)
    await clear_media_and_go_main(
        post=post,
        bot=bot,
        data=data,
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


async def clear_media_and_go_main(
        post: MailingPost,
        bot: Bot,
        data: dict,
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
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
        await message_main_mailing_window(
            message=call.message,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )
    else:
        await callback_main_mailing_window(
            call=call,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )


@router.callback_query(F.data == "change_mailing_links")
async def callback_change_mailing_links(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
    links = post.collect_post_links()

    if not links:
        return await call.answer(
            text=BaseMessages.edit_post_link_empty.value
        )

    await state.update_data({f"change_mailing_links:{post.system_id}": links})
    await call.message.delete()
    await clear_media_group_or_default_message(
        bot=bot,
        data=data,
        post_system_id=post.system_id,
        chat_id=call.from_user.id
    )
    return await call.message.answer(
        text=BaseMessages.edit_post_link_many.value,
        reply_markup=build_edit_mailing_links_many(links)
    )


@router.callback_query(F.data == "change_mailing_links_all")
async def callback_change_mailing_links_all(call: CallbackQuery, state: FSMContext, session: AsyncSession, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
    links = data.get(f"change_mailing_links:{post.system_id}", []) or post.collect_post_links()
    total_items = data.get(f"change_mailing_link:total_items:{post.system_id}", 0) or 0
    await state.update_data({f"change_mailing_links:{post.system_id}": links})
    await state.update_data({f"change_mailing_link:idx:{post.system_id}": "all"})
    await state.set_state(Form.change_mailing_single_link)
    return await call.message.edit_text(
        text=BaseMessages.edit_post_link_all.value,
        reply_markup=build_edit_mailing_links_nested_markup(None, {}, full=False, total_items=total_items)
    )


@router.callback_query(F.data == "change_mailing_link_toggle_select_all")
async def callback_change_mailing_link_toggle_select_all(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
    links = data.get(f"change_mailing_links:{post.system_id}", []) or post.collect_post_links()
    link_index = data.get(f"change_mailing_link:idx:{post.system_id}", None)

    link, nested_links = search_link(links, link_index)
    for nidx, nested_link in enumerate(nested_links):
        is_button, idx, nested_idx, name, link, is_marked = nested_link
        nested_links[nidx] = (is_button, idx, nested_idx, name, link, True)

    text = get_link_name(link, nested_links)
    original_nested_links = copy.deepcopy(nested_links)
    total_items = data.get(f"change_mailing_link:total_items:{post.system_id}", 0) or 0
    current_page = data.get(f"change_mailing_link:current_page:{post.system_id}", 0) or 0
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    await state.update_data({f"change_mailing_links:{post.system_id}": links})
    await state.set_state(Form.change_mailing_single_link)
    return await call.message.edit_text(
        text=BaseMessages.edit_post_link_specific.value.format(link_name=text, link=link),
        reply_markup=build_edit_mailing_links_nested_markup(
            link,
            nested_links,
            total_items,
            current_page,
            start_index,
            end_index
        )
    )


@router.message(Form.change_mailing_single_link)
async def callback_change_mailing_single_link(message: Message, bot: Bot, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
    links = data.get(f"change_mailing_links:{post.system_id}", []) or post.collect_post_links()
    link_index = data.get(f"change_mailing_link:idx:{post.system_id}", None)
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
    total_items = data.get(f"change_mailing_link:total_items:{post.system_id}", 0) or 0
    current_page = data.get(f"change_mailing_link:current_page:{post.system_id}", 0) or 0
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    c_message = convert_message_to_class(message)
    if c_message.format != MediaFormat.text:
        msg = await message.answer(
            text=BaseMessages.invalid_input_url.value,
            reply_markup=back_to_markup("change_mailing_links")
        )
        validation_messages_pool.append(msg.message_id)
        await state.update_data({f"validation_messages_pool:{post.system_id}": validation_messages_pool})
        return

    pattern = r"https?://\S+"
    match = re.match(pattern, c_message.text)
    if not match:
        msg = await message.answer(
            text=BaseMessages.invalid_input_url.value,
            reply_markup=back_to_markup("change_mailing_links")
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
        FormEnums.mailing_post: json.dumps(post.to_dict()),
        FormEnums.revealing_message: msg.message_id,
        f"validation_messages_pool:{post.system_id}": []
    })


@router.callback_query(EditPostLinkCD.filter(F.action == BotAction.CHANGE_MAILING_LINK_CLICK))
async def callback_change_mailing_link(call: CallbackQuery, callback_data: EditPostLinkCD, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
    links = data.get(f"change_mailing_links:{post.system_id}", []) or post.collect_post_links()

    link, nested_links = search_link(links, callback_data.index)
    text = get_link_name(link, nested_links)

    original_nested_links = copy.deepcopy(nested_links)
    total_items = len(original_nested_links)
    current_page = callback_data.current_page
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    await state.set_state(Form.change_mailing_single_link)
    await state.update_data(
        {
            f"change_mailing_link:idx:{post.system_id}": callback_data.index,
            f"change_mailing_link:total_items:{post.system_id}": total_items,
            f"change_mailing_link:current_page:{post.system_id}": current_page
        }
    )

    if len(original_nested_links) > 1:
        return await call.message.edit_text(
            text=BaseMessages.edit_post_link_specific.value.format(link_name=text, link=link),
            reply_markup=build_edit_mailing_links_nested_markup(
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
            reply_markup=build_edit_mailing_links_nested_markup(link, nested_links, full=False, total_items=1)
        )


@router.callback_query(EditPostLinks.filter(F.action == BotAction.SELECT_MAILING_LINK_CLICK))
async def callback_change_mailing_nested_link(call: CallbackQuery, callback_data: EditPostLinks, state: FSMContext):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
    links = data.get(f"change_mailing_links:{post.system_id}", []) or post.collect_post_links()

    link, nested_links = search_link(links, callback_data.index)

    for nidx, nested_link in enumerate(nested_links):
        is_button, idx, nested_idx, name, link, is_marked = nested_link
        if is_button is bool(callback_data.is_button) and idx == int(callback_data.nested_index):
            nested_links[nidx] = (is_button, idx, nested_idx, name, link, not is_marked)
            break
    original_nested_links = copy.deepcopy(nested_links)
    text = get_link_name(link, original_nested_links)
    total_items = data.get(f"change_mailing_link:total_items:{post.system_id}", 0) or 0
    current_page = data.get(f"change_mailing_link:current_page:{post.system_id}", 0) or 0
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    await state.update_data({f"change_mailing_links:{post.system_id}": links})
    await state.set_state(Form.change_mailing_single_link)
    return await call.message.edit_text(
        text=BaseMessages.edit_post_link_specific.value.format(link_name=text, link=link),
        reply_markup=build_edit_mailing_links_nested_markup(
            link,
            nested_links,
            total_items,
            current_page,
            start_index,
            end_index
        )
    )


@router.callback_query(F.data == "change_mailing_link_toggle_deselect_all")
async def callback_change_mailing_link_toggle_deselect_all(
        call: CallbackQuery,
        state: FSMContext,
):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
    links = data.get(f"change_mailing_links:{post.system_id}", []) or post.collect_post_links()
    link_index = data.get(f"change_mailing_link:idx:{post.system_id}", None)

    link, nested_links = search_link(links, link_index)
    for nidx, nested_link in enumerate(nested_links):
        is_button, idx, nested_idx, name, link, is_marked = nested_link
        nested_links[nidx] = (is_button, idx, nested_idx, name, link, False)

    text = get_link_name(link, nested_links)
    original_nested_links = copy.deepcopy(nested_links)
    total_items = data.get(f"change_mailing_link:total_items:{post.system_id}", 0) or 0
    current_page = data.get(f"change_mailing_link:current_page:{post.system_id}", 0) or 0
    start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
    end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, len(original_nested_links))
    nested_links = original_nested_links[start_index: end_index]

    await state.update_data({f"change_mailing_links:{post.system_id}": links})
    await state.set_state(Form.change_mailing_single_link)
    return await call.message.edit_text(
        text=BaseMessages.edit_post_link_specific.value.format(link_name=text, link=link),
        reply_markup=build_edit_mailing_links_nested_markup(
            link,
            nested_links,
            total_items,
            current_page,
            start_index,
            end_index
        )
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.CHOICE_BOT_FOR_COPY_MAILING))
async def message_mailing_copy_to_bots(
        call: CallbackQuery,
        state: FSMContext,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        callback_data: AutoAcceptableCD
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    if get_bot_subscription_status(bot_settings).copy_mailing is False:
        return await call.answer(
            text=BaseMessages.subscription_unavailable.value,
            show_alert=True
        )
    bots_copy_mailing_data = data.get("bots_copy_mailing")
    bots_copy_mailing = json.loads(bots_copy_mailing_data) if bots_copy_mailing_data else None

    bot_id = data.get(FormEnums.bot_uuid)
    bots = await GetAllBotsByUserIdQuery().handle(user_id=call.from_user.id, session=shared_session)
    bots = [bot for bot in bots if str(bot.id) != bot_id]
    bot_ids = [str(bot.id) for bot in bots]
    bot_settings = await GetBotSettingsByIdQuery(None).get_all_by_ids(
        ids_=bot_ids,
        session=session
    )
    bot_settings_bank = {str(bot_setting.bot_id): bot_setting for bot_setting in bot_settings}
    bots = [bot for bot in bots if get_bot_subscription_status(bot_settings_bank[str(bot.id)]).copy_mailing]
    if len(bots) <= 0:
        return await call.answer(text=BaseMessages.no_more_bots_added_with_subscription.value)

    if bots_copy_mailing is not None:
        if len(callback_data.index) > 1:
            if callback_data.index in bots_copy_mailing:
                bots_copy_mailing.remove(callback_data.index)
            else:
                bots_copy_mailing.append(callback_data.index)
    else:
        bots_copy_mailing = [callback_data.index] if len(callback_data.index) > 1 else []

    await state.update_data(bots_copy_mailing=json.dumps(bots_copy_mailing))

    if call.message.content_type == MediaFormat.text:
        await call.message.edit_text(
            text=BaseMessages.choice_copy_mailing_bots.value,
            reply_markup=mailing_copy_to_bots_markup(bots=bots, bots_copy=bots_copy_mailing)
        )
    else:
        await call.message.delete()
        await call.message.answer(
            text=BaseMessages.choice_copy_mailing_bots.value,
            reply_markup=mailing_copy_to_bots_markup(bots=bots, bots_copy=bots_copy_mailing)
        )


@router.callback_query(F.data == "copy_mailing_and_back_to_mailing_post")
async def callback_copy_mailing_and_back_to_mailing_post(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
    bots_copy_mailing_data = data.get("bots_copy_mailing")
    bots_copy_mailing = json.loads(bots_copy_mailing_data) if bots_copy_mailing_data else None

    if bots_copy_mailing:
        post.copy_mailing_bot_ids = bots_copy_mailing
        await call.answer(text=BaseMessages.success_copy_mailing.value)
        await state.update_data(
            {
                FormEnums.mailing_post: json.dumps(post.to_dict(), cls=DateTimeEncoder),
            }
        )

    await state.update_data(bots_copy_mailing=None)
    await callback_back_to_mailing_post(call=call, state=state, bot=bot)


@router.callback_query(F.data == "ready_mailing")
async def callback_ready_mailing(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    is_admin_mailing = data.get("is_admin_mailing", False)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    user = await GetUserByUserIdQuery().handle(user_id=str(call.from_user.id), session=shared_session)

    user_locale = await get_user_locale(call.from_user.id)
    datenow = datetime.datetime.now(ZoneInfo(bot_settings.timezone))
    schedule_date = await get_closest_date(
        schedule_dict=bot_settings.schedule_data,
        schedule_time_type=ScheduleTimeEnums.mailing,
        bot_id=str(bot_id),
        session=session,
        fields=["id", "scheduled_at"],
        datenow=datenow,
        timezone=bot_settings.timezone
    )
    if schedule_date:
        schedule_pic = format_datetime(schedule_date, format='HH:mm, d MMMM (EE)', locale=Locale(user_locale))

        def datetime_serializer(dt):
            if isinstance(dt, datetime.datetime):
                return dt.strftime('%Y-%m-%d %H:%M')

        await state.update_data({FormEnums.schedule_date: json.dumps(schedule_date, default=datetime_serializer)})
    else:
        schedule_pic = ''
        await state.update_data({FormEnums.schedule_date: None})

    if call.message.content_type == MediaFormat.text:
        await call.message.edit_text(
            text=BaseMessages.launch_mailing_now_or_schedule.value,
            reply_markup=pre_build_mailing_markup(
                is_admin=user.admin,
                is_admin_mailing=is_admin_mailing,
                schedule_toggle=bot_settings.schedule,
                schedule_pic=schedule_pic
            )
        )
    else:
        await call.message.delete()
        await call.message.answer(
            text=BaseMessages.launch_mailing_now_or_schedule.value,
            reply_markup=pre_build_mailing_markup(
                is_admin=user.admin,
                is_admin_mailing=is_admin_mailing,
                schedule_toggle=bot_settings.schedule,
                schedule_pic=schedule_pic
            )
        )


@router.callback_query(F.data == "approve_mailing_ready")
async def callback_approve_mailing_ready(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                         shared_session: AsyncSession, redis_storage: RedisCacheRepository, bot: Bot):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    if bot_settings.safe_mode:
        await call.message.edit_text(
            text=BaseMessages.approve_launch_mailing.value,
            reply_markup=mailing_ready_markup()
        )
    else:
        await callback_launch_task_mailing(
            call=call,
            state=state,
            session=session,
            shared_session=shared_session,
            redis_storage=redis_storage,
            bot=bot
        )


@router.callback_query(F.data == "launch_task_mailing")
async def callback_launch_task_mailing(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                       shared_session: AsyncSession, redis_storage: RedisCacheRepository, bot: Bot):
    data = await state.get_data()
    user = await GetUserByUserIdQuery().handle(user_id=str(call.from_user.id), session=shared_session)
    is_admin_mailing = (data.get("is_admin_mailing", False) and user.admin)

    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_uuid = data.get(FormEnums.bot_uuid)
    bot_token = data.get(FormEnums.bot_token)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    bot_name = data.get(FormEnums.bot_name)
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
    user_locale = await get_user_locale(str(call.from_user.id))
    utc_now = datetime.datetime.now(ZoneInfo('UTC'))
    represent_date = format_datetime(
        datetime.datetime.now(ZoneInfo(bot_settings.timezone)),
        format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale)
    )

    if bot_settings.global_bot_task_action_id:
        await callback_main_mailing_window(
            call=call,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )
        await state.set_state(None)
        return await call.message.answer(
            text=mailing_error_message(
                id_=post.id,
                bot_name=bot_name,
                bot_task_action_type=bot_settings.bot_task_action_type,
                represent_date=represent_date
            ),
            reply_markup=close_button()
        )

    post.scheduled_at = utc_now
    post.generate_schedule_task_id()
    await handle_file_id_proxy(
        post,
        None,
        bot
    )
    mailing_service = CreateMailingService()
    is_created = await mailing_service.handle(
        **post.to_dict(),
        bot_id=str(bot_uuid),
        session=session
    )
    if is_created:
        await update_bot_global_actions_settings(
            post.schedule_task_id,
            UsersStateActions.MAILING,
            bot_unique_bot_id,
            session,
            shared_session,
            redis_storage
        )
        action = (
            UsersStateActions.ADMIN_MAILING.value if is_admin_mailing else UsersStateActions.MAILING.value
        )
        task = await CreateTaskService().handle(
            id_=str(post.schedule_task_id),
            task_type='global_bot_task_action',
            eta=utc_now,
            expire=utc_now + datetime.timedelta(days=5),
            submitted_kwargs={
                "mailing_id": str(post.id),
                "task_id": str(post.schedule_task_id),
                "bot_token": bot_token,
                "bot_id": str(bot_unique_bot_id),
                "user_id": call.from_user.id,
                "action": action,
                "bot_name": bot_name
            },
            session=session
        )
        if task:
            await process_tasks(str(post.schedule_task_id), str(post.schedule_task_id), session)
            await call.answer(
                text=BaseMessages.mailing_started_answer.value,
                show_alert=True
            )
            await callback_main_mailing_window(
                call=call,
                state=state,
                redis_storage=redis_storage,
                session=session,
                shared_session=shared_session
            )
            await state.set_state(None)
            await state.update_data(is_admin_mailing=False)


@router.callback_query(F.data == "mailing_schedule")
async def callback_mailing_schedule(call: CallbackQuery, state: FSMContext,
                                    redis_storage: RedisCacheRepository,
                                    session: AsyncSession,
                                    shared_session: AsyncSession):
    await state.set_state(Form.wait_mailing_schedule_time)
    data = await state.get_data()
    bot_name = data.get(FormEnums.bot_name)
    bot_id = data.get(FormEnums.bot_uuid)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    now = datetime.datetime.now(tz=ZoneInfo(bot_settings.timezone))
    user_locale = await get_user_locale(call.from_user.id)

    start_date, end_date = get_dates_posts(date=now, timezone=str(bot_settings.timezone))
    mailings = await GetAllMailingByBotIdQuery().get_scheduled_mailings_by_date_and_ids(
        bot_ids=[bot_id],
        start_date=start_date,
        end_date=end_date,
        session=session,
        limit=40
    )
    represent_date = format_datetime(now, format='d MMMM Y', locale=Locale(user_locale))
    times = [mailing.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).strftime("%H:%M")
             for mailing in mailings]
    await call.message.edit_text(
        text=ButtonMessageSchedule.reply_text.render(
            date=represent_date,
            bot_name=bot_name,
            has_scheduled_mailings=len(mailings) > 0,
            count_scheduled_mailings=len(mailings),
            times='\n'.join(times)
        ),
        reply_markup=post_scheduled_markup(
            year=now.year,
            month=now.month,
            day=now.day,
            action=BotAction.MAILING_CALENDAR,
            user_locale=user_locale
        )
    )

    temporary_date = TemporaryDate(year=now.year, month=now.month, day=now.day)
    await state.update_data(temporary_post_date=json.dumps(temporary_date.__dict__))


@router.callback_query(CalendarCD.filter(F.action == BotAction.MAILING_CALENDAR))
async def callback_mailing_calendar(
        call: CallbackQuery,
        state: FSMContext,
        callback_data: CalendarCD,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_id = data.get(FormEnums.bot_uuid)
    bot_name = data.get(FormEnums.bot_name)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    now = datetime.datetime.now(ZoneInfo(bot_settings.timezone))
    now = now.replace(hour=0, minute=0, second=0, microsecond=0)
    current_date = datetime.datetime(
        year=callback_data.year,
        month=callback_data.month,
        day=callback_data.day,
        tzinfo=ZoneInfo(bot_settings.timezone)
    )
    if now > current_date:
        return await call.answer(
            text=BaseMessages.mailing_cant_be_planned_on_past.value,
            show_alert=True
        )
    user_locale = await get_user_locale(call.from_user.id)

    if callback_data.act == "IGNORE":
        await call.answer(cache_time=0)

    if callback_data.act == "DAY":
        try:
            start_date, end_date = get_dates_posts(date=current_date, timezone=str(bot_settings.timezone))
            mailings = await GetAllMailingByBotIdQuery().get_scheduled_mailings_by_date_and_ids(
                bot_ids=[bot_id],
                start_date=start_date,
                end_date=end_date,
                session=session,
                limit=40
            )
            represent_date = format_datetime(current_date, format='d MMMM Y', locale=Locale(user_locale))
            times = [mailing.scheduled_at.astimezone(ZoneInfo(bot_settings.timezone)).strftime("%H:%M")
                     for mailing in mailings]

            await call.message.edit_text(
                text=ButtonMessageSchedule.reply_text.render(
                    date=represent_date,
                    bot_name=bot_name,
                    has_scheduled_mailings=len(mailings) > 0,
                    count_scheduled_mailings=len(mailings),
                    times='\n'.join(times)
                ),
                reply_markup=post_scheduled_markup(
                    year=callback_data.year,
                    month=callback_data.month,
                    day=callback_data.day,
                    action=BotAction.MAILING_CALENDAR,
                    expand=callback_data.expand,
                    user_locale=user_locale
                )
            )
        except:  # noqa
            await call.answer(cache_time=0)

    await state.update_data(temporary_post_date=json.dumps(
        TemporaryDate(year=callback_data.year, month=callback_data.month, day=callback_data.day).__dict__)
    )


@router.message(Form.wait_mailing_schedule_time)
async def message_post_wait_schedule_time(
        message: Message,
        state: FSMContext,
        session: AsyncSession,
        bot: Bot,
        redis_storage: RedisCacheRepository,
        shared_session: AsyncSession
):
    data = await state.get_data()
    temporary_post_date = data.get("temporary_post_date")
    post_date_dict = json.loads(temporary_post_date)
    date = TemporaryDate(**post_date_dict)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    user_locale = await get_user_locale(message.chat.id)

    def parse_date(input_str):
        """ Parse str date with defaults into datetime. Example:
            "18"
            "18 01"
            "18 01 16"
            "18 01 16 8"
            "18 01 16 8 2023"
            "18:01"
            "18:01 16"
            "18:01 16 8"
            "18:01 16 8 2023"
            "18:01 16."
            "18:01 16.8"
            "18:01 16.8.2023"
            "18 01 16."
            "18 01 16.8"
            "18 01 16.8.2023"
        """
        pattern = re.compile(r'(\d{1,2})(?:[:. ]?(\d{1,2}))?(?:[:. ]?(\d{1,2}))?(?:[ .] ?(\d{1,2}))?(?:[ .] ?(\d{4}))?')

        match = pattern.match(input_str)

        if match:
            groups = match.groups()
            time_str = f"{groups[0]}:{groups[1]}" if groups[1] else f"{groups[0]}:00"
            day = int(groups[2]) if groups[2] else date.day
            month = int(groups[3]) if groups[3] else date.month
            year = int(groups[4]) if groups[4] else date.year

            datetime_str = f"{day}.{month}.{year} {time_str}"
            now = datetime.datetime.now(ZoneInfo(bot_settings.timezone)).replace(tzinfo=None)
            current = datetime.datetime.strptime(datetime_str, '%d.%m.%Y %H:%M')
            if now >= current:
                error_message = "passed"
                error_code = format_datetime(current, format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale))
                raise ValueError(error_message, error_code)
            return datetime.datetime.strptime(datetime_str, '%d.%m.%Y %H:%M')
        raise ValueError('unparsed')

    try:
        parsed_datetime = parse_date(str(message.text))
        if parsed_datetime:
            represent_date = format_datetime(parsed_datetime, format='EEEE, d MMMM Y, HH:mm',
                                             locale=Locale(user_locale))

            if bot_settings.safe_mode:
                return await message.answer(
                    text=BaseMessages.mailing_offer_schedule.format(represent_date=represent_date),
                    reply_markup=mailing_scheduled_ready_markup(
                        hour=parsed_datetime.hour,
                        minute=parsed_datetime.minute,
                        second=parsed_datetime.second,
                        year=parsed_datetime.year,
                        month=parsed_datetime.month,
                        day=parsed_datetime.day
                    )
                )
            else:
                await approve_post_schedule(
                    call=message,
                    callback_data=ApprovePostCD(
                        action=BotAction.APPROVE_SCHEDULED_MAILING,
                        hour=parsed_datetime.hour,
                        minute=parsed_datetime.minute,
                        second=parsed_datetime.second,
                        year=parsed_datetime.year,
                        month=parsed_datetime.month,
                        day=parsed_datetime.day
                    ),
                    bot=bot,
                    state=state,
                    session=session,
                    shared_session=shared_session,
                    redis_storage=redis_storage
                )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_time.value,
                reply_markup=back_to_markup("ready_mailing")
            )
    except ValueError as e:
        if len(e.args) > 1:
            error_message, error_code = e.args

            if error_message == 'passed':
                now = datetime.datetime.now(ZoneInfo(bot_settings.timezone)).replace(tzinfo=None)
                represent_now = format_datetime(now, format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale))
                return message.answer(
                    text=BaseMessages.error_time_has_left.format(
                        error_code=error_code,
                        represent_now=represent_now
                    ),
                    reply_markup=back_to_markup("ready_mailing")
                )
        else:
            await message.answer(
                text=BaseMessages.error_offer_handle_time.value,
                reply_markup=back_to_markup("ready_mailing")
            )


@router.callback_query(ApprovePostCD.filter(F.action == BotAction.APPROVE_SCHEDULED_MAILING))
async def approve_post_schedule(
        call: CallbackQuery,
        callback_data: ApprovePostCD,
        bot: Bot,
        state: FSMContext,
        session: AsyncSession,
        shared_session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    user = await GetUserByUserIdQuery().handle(user_id=str(call.from_user.id), session=shared_session)
    is_admin_mailing = (data.get("is_admin_mailing", False) and user.admin)
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_token = data.get(FormEnums.bot_token)
    bot_uuid = data.get(FormEnums.bot_uuid)
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    bot_name = data.get(FormEnums.bot_name)
    post_data = data.get(FormEnums.mailing_post)
    post = MailingPost.from_json_dump(post_data)
    user_locale = await get_user_locale(str(call.from_user.id))
    target_time = datetime.datetime(
        hour=callback_data.hour,
        minute=callback_data.minute,
        second=callback_data.second,
        year=callback_data.year,
        month=callback_data.month,
        day=callback_data.day
    )
    target_time = target_time.replace(tzinfo=ZoneInfo(bot_settings.timezone))
    represent_date = format_datetime(target_time, format='EEEE, d MMMM Y, HH:mm', locale=Locale(user_locale))

    post.scheduled_at = target_time.astimezone(ZoneInfo('UTC')) + datetime.timedelta(seconds=1)
    post.generate_schedule_task_id()
    await handle_file_id_proxy(
        post,
        None,
        bot
    )
    mailing_service = CreateMailingService()
    is_created = await mailing_service.handle(
        **post.to_dict(),
        bot_id=str(bot_uuid),
        session=session
    )
    if is_created:
        action = (
            UsersStateActions.ADMIN_MAILING.value if is_admin_mailing else UsersStateActions.MAILING.value
        )
        task = await CreateTaskService().handle(
            id_=str(post.schedule_task_id),
            task_type='global_bot_task_action',
            eta=post.scheduled_at,
            expire=post.scheduled_at + datetime.timedelta(days=5),
            submitted_kwargs={
                "mailing_id": str(post.id),
                "task_id": str(post.schedule_task_id),
                "bot_token": bot_token,
                "bot_id": str(bot_unique_bot_id),
                "user_id": call.from_user.id,
                "action": action,
                "bot_name": bot_name
            },
            session=session
        )
        if task:
            if isinstance(call, CallbackQuery):
                await call.answer(
                    text=BaseMessages.mailing_scheduled_answer.format(
                        date=represent_date
                    ),
                    show_alert=True
                )
                await call.message.delete()
                await message_main_mailing_window(
                    message=call.message,
                    state=state,
                    redis_storage=redis_storage,
                    session=session,
                    shared_session=shared_session
                )
            else:
                await call.answer(
                    text=BaseMessages.mailing_scheduled_answer.format(
                        date=represent_date
                    ),
                    reply_markup=close_button()
                )
                await call.delete()
                await message_main_mailing_window(
                    message=call,
                    state=state,
                    redis_storage=redis_storage,
                    session=session,
                    shared_session=shared_session
                )
            await state.set_state(None)
            await state.update_data(is_admin_mailing=False)


@router.callback_query(F.data == "stop_task_mailing")
async def callback_stop_task_mailing(call: CallbackQuery, state: FSMContext, session: AsyncSession,
                                     shared_session: AsyncSession,
                                     redis_storage: RedisCacheRepository):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_id = data.get(FormEnums.bot_uuid)
    user = await GetUserByUserIdQuery().handle(user_id=str(call.from_user.id), session=shared_session)

    if await sync_to_async(huey_app.is_locked)(f'btsk:admin:{bot_unique_bot_id}'):
        return await call.answer(cache_time=0)

    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    await clear_bot_active_global_task_state(
        bot_id=bot_unique_bot_id,
        task_id=bot_settings.global_bot_task_action_id
    )
    await update_bot_global_actions_settings(
        None,
        None,
        bot_unique_bot_id,
        session,
        shared_session,
        redis_storage
    )
    await redis_storage.hdel(
        huey_app.storage.result_key,
        f'{huey_app.name}.lock.btsk:{bot_unique_bot_id}'
    )
    if user.admin:
        await redis_storage.hdel(
            huey_app.storage.result_key,
            f'{huey_app.name}.lock.btsk:admin:{bot_unique_bot_id}'
        )

    try:
        utc_now = datetime.datetime.now(ZoneInfo(bot_settings.timezone))
        start_date, end_date = get_dates_posts(date=utc_now, timezone=bot_settings.timezone)

        mailings = await GetAllMailingByBotIdQuery().get_all_mailings_by_date_and_ids(
            bot_ids=[bot_id],
            start_date=start_date,
            end_date=end_date,
            session=session,
            limit=40
        )
        mailings_text = get_mailing_history(mailings=mailings, tz_info=bot_settings.timezone)

        await call.message.edit_text(
            text=ButtonMailingMainMenu.reply_text.render(
                has_history=len(mailings) > 0,
                represent_history=mailings_text
            ),
            reply_markup=mailing_main_menu_markup(mailing_in_process=False)
        )
    except:  # noqa
        await call.answer(cache_time=0)


@router.callback_query(F.data == "mailing_schedule_calendar")
async def callback_mailing_schedule_calendar(
        call: CallbackQuery,
        state: FSMContext,
        bot: Bot,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    bot_unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    schedule_date = data.get(FormEnums.schedule_date)

    if schedule_date is None:
        return await call.answer(
            text=BaseMessages.begin_schedule.value,
            show_alert=True
        )
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )

    parsed_datetime = datetime.datetime.strptime(json.loads(schedule_date), "%Y-%m-%d %H:%M")

    if bot_settings.safe_mode:
        user_locale = await get_user_locale(call.from_user.id)
        represent_date = format_datetime(parsed_datetime, format='EEEE, d MMMM Y, HH:mm',
                                         locale=Locale(user_locale))
        return await call.message.edit_text(
            text=BaseMessages.mailing_offer_schedule.format(represent_date=represent_date),
            reply_markup=mailing_scheduled_ready_markup(
                hour=parsed_datetime.hour,
                minute=parsed_datetime.minute,
                second=parsed_datetime.second,
                year=parsed_datetime.year,
                month=parsed_datetime.month,
                day=parsed_datetime.day
            )
        )
    else:
        await approve_post_schedule(
            call=call,
            callback_data=ApprovePostCD(
                action=BotAction.APPROVE_SCHEDULED_MAILING,
                hour=parsed_datetime.hour,
                minute=parsed_datetime.minute,
                second=parsed_datetime.second,
                year=parsed_datetime.year,
                month=parsed_datetime.month,
                day=parsed_datetime.day
            ),
            bot=bot,
            state=state,
            session=session,
            shared_session=shared_session,
            redis_storage=redis_storage
        )


@router.callback_query(F.data == "toggle_admin_mailing")
async def callback_mailing_schedule_calendar(
        call: CallbackQuery,
        state: FSMContext,
        bot: Bot,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    data = await state.get_data()
    user = await GetUserByUserIdQuery().handle(user_id=str(call.from_user.id), session=shared_session)
    if not user.admin:
        return

    is_admin_mailing = data.get("is_admin_mailing", False)
    await state.update_data(is_admin_mailing=not is_admin_mailing)

    return await callback_ready_mailing(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )
