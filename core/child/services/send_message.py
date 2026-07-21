import typing
from typing import Callable, Any

from aiogram import Bot
from aiogram.enums import ContentType
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import ReplyKeyboardBuilder, InlineKeyboardBuilder

from core.child.services.callback_builders import get_captcha_posts_buttons_markup
from core.main.callback_buttons_creative import get_buttons_markup
from core.main.tools import CaptchaPost, media_answer_builder, MediaFormat, GreetingPost


def build_captcha_post_markup(post: CaptchaPost) -> ReplyKeyboardBuilder:
    builder = ReplyKeyboardBuilder(get_captcha_posts_buttons_markup(post.buttons_url))
    return builder


def build_markup(post: GreetingPost) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    for button in get_buttons_markup(post.buttons_url):
        builder.row(*button)
    return builder


class SendMessageService:
    async def send_media_group_post(
            self,
            bot: Bot,
            channel_id: str,
            post,
            markup_builder_compiled: InlineKeyboardMarkup
    ) -> tuple[Any, Any]:
        media = media_answer_builder(post=post, parse_mode=post.parse_mode)
        messages = await bot.send_media_group(
            chat_id=channel_id,
            media=media.build(),
            disable_notification=post.disable_notification,
            reply_to_message_id=post.reply_message_id if hasattr(post, 'reply_message_id') else None,
            allow_sending_without_reply=True
        )
        message = messages[0]
        return message, [message.message_id for message in messages]

    async def send_photo_post(
            self,
            bot: Bot,
            channel_id: str,
            post,
            markup_builder_compiled: InlineKeyboardMarkup
    ) -> tuple[Any, Any]:
        message = await bot.send_photo(
            chat_id=channel_id,
            photo=post.file_id,
            caption=post.text,
            reply_markup=markup_builder_compiled,
            parse_mode=post.parse_mode,
            disable_notification=post.disable_notification,
            reply_to_message_id=post.reply_message_id if hasattr(post, 'reply_message_id') else None,
            has_spoiler=post.has_spoiler,
            allow_sending_without_reply=True
        )
        return message, [message.message_id]

    async def send_video_post(
            self,
            bot: Bot,
            channel_id: str,
            post,
            markup_builder_compiled: InlineKeyboardMarkup
    ) -> tuple[Any, Any]:
        message = await bot.send_video(
            chat_id=channel_id,
            video=post.file_id,
            caption=post.text,
            reply_markup=markup_builder_compiled,
            parse_mode=post.parse_mode,
            disable_notification=post.disable_notification,
            reply_to_message_id=post.reply_message_id if hasattr(post, 'reply_message_id') else None,
            has_spoiler=post.has_spoiler,
            allow_sending_without_reply=True
        )
        return message, [message.message_id]

    async def send_animation_post(
            self,
            bot: Bot,
            channel_id: str,
            post,
            markup_builder_compiled: InlineKeyboardMarkup
    ) -> tuple[Any, Any]:
        message = await bot.send_animation(
            chat_id=channel_id,
            animation=post.file_id,
            caption=post.text,
            reply_markup=markup_builder_compiled,
            parse_mode=post.parse_mode,
            disable_notification=post.disable_notification,
            reply_to_message_id=post.reply_message_id if hasattr(post, 'reply_message_id') else None,
            has_spoiler=post.has_spoiler,
            allow_sending_without_reply=True
        )
        return message, [message.message_id]

    async def send_voice_post(
            self,
            bot: Bot,
            channel_id: str,
            post,
            markup_builder_compiled: InlineKeyboardMarkup
    ) -> tuple[Any, Any]:
        message = await bot.send_voice(
            chat_id=channel_id,
            voice=post.file_id,
            caption=post.text,
            reply_markup=markup_builder_compiled,
            parse_mode=post.parse_mode,
            disable_notification=post.disable_notification,
            reply_to_message_id=post.reply_message_id if hasattr(post, 'reply_message_id') else None,
            allow_sending_without_reply=True
        )
        return message, [message.message_id]

    async def send_audio_post(
            self,
            bot: Bot,
            channel_id: str,
            post,
            markup_builder_compiled: InlineKeyboardMarkup
    ) -> tuple[Any, Any]:
        message = await bot.send_audio(
            chat_id=channel_id,
            audio=post.file_id,
            caption=post.text,
            reply_markup=markup_builder_compiled,
            parse_mode=post.parse_mode,
            disable_notification=post.disable_notification,
            reply_to_message_id=post.reply_message_id if hasattr(post, 'reply_message_id') else None,
            allow_sending_without_reply=True
        )
        return message, [message.message_id]

    async def send_sticker_post(
            self,
            bot: Bot,
            channel_id: str,
            post,
            markup_builder_compiled: InlineKeyboardMarkup
    ) -> tuple[Any, Any]:
        message = await bot.send_sticker(
            chat_id=channel_id,
            sticker=post.file_id,
            reply_markup=markup_builder_compiled,
            disable_notification=post.disable_notification,
            reply_to_message_id=post.reply_message_id if hasattr(post, 'reply_message_id') else None,
            allow_sending_without_reply=True
        )
        return message, [message.message_id]

    async def send_document_post(
            self,
            bot: Bot,
            channel_id: str,
            post,
            markup_builder_compiled: InlineKeyboardMarkup
    ) -> tuple[Any, Any]:
        message = await bot.send_document(
            chat_id=channel_id,
            document=post.file_id,
            caption=post.text,
            reply_markup=markup_builder_compiled,
            parse_mode=post.parse_mode,
            disable_notification=post.disable_notification,
            reply_to_message_id=post.reply_message_id if hasattr(post, 'reply_message_id') else None,
            allow_sending_without_reply=True
        )
        return message, [message.message_id]

    async def send_poll_post(
            self,
            bot: Bot,
            channel_id: str,
            post,
            markup_builder_compiled: InlineKeyboardMarkup
    ) -> tuple[Any, Any]:
        message = await bot.send_poll(
            chat_id=channel_id,
            question=post.text,
            options=post.options,
            reply_markup=markup_builder_compiled,
            disable_notification=post.disable_notification,
            reply_to_message_id=post.reply_message_id if hasattr(post, 'reply_message_id') else None,
            allow_sending_without_reply=True
        )
        return message, [message.message_id]

    async def send_contact_post(
            self,
            bot: Bot,
            channel_id: str,
            post,
            markup_builder_compiled: InlineKeyboardMarkup
    ) -> tuple[Any, Any]:
        message = await bot.send_contact(
            chat_id=channel_id,
            phone_number=post.phone_number,
            first_name=post.first_name,
            last_name=post.last_name,
            vcard=post.vcard,
            reply_markup=markup_builder_compiled,
            disable_notification=post.disable_notification,
            reply_to_message_id=post.reply_message_id if hasattr(post, 'reply_message_id') else None,
            allow_sending_without_reply=True
        )
        return message, [message.message_id]

    async def send_text_post(
            self,
            bot: Bot,
            channel_id: str,
            post,
            markup_builder_compiled: InlineKeyboardMarkup
    ) -> tuple[Any, Any]:
        message = await bot.send_message(
            chat_id=channel_id,
            text=post.text,
            reply_markup=markup_builder_compiled,
            disable_web_page_preview=post.preview,
            parse_mode=post.parse_mode,
            disable_notification=post.disable_notification,
            reply_to_message_id=post.reply_message_id if hasattr(post, 'reply_message_id') else None,
            allow_sending_without_reply=True
        )
        return message, [message.message_id]

    async def send_unknown_post(
            self,
            bot: Bot,
            channel_id: str,
            post
    ) -> tuple[Any, Any]:
        message = await bot.send_message(
            chat_id=channel_id,
            text=ContentType.UNKNOWN.value,
            reply_markup=None,
            disable_web_page_preview=post.preview,
            parse_mode=post.parse_mode,
            disable_notification=post.disable_notification,
            reply_to_message_id=post.reply_message_id if hasattr(post, 'reply_message_id') else None,
            allow_sending_without_reply=True
        )
        return message, [message.message_id]

    def get_post_type_method(self, post_content_type: str) -> Callable:
        return {
            ContentType.PHOTO.value: self.send_photo_post,
            ContentType.VIDEO.value: self.send_video_post,
            ContentType.ANIMATION.value: self.send_animation_post,
            ContentType.VOICE.value: self.send_voice_post,
            ContentType.AUDIO.value: self.send_audio_post,
            ContentType.STICKER.value: self.send_sticker_post,
            ContentType.DOCUMENT.value: self.send_document_post,
            ContentType.POLL.value: self.send_poll_post,
            ContentType.CONTACT.value: self.send_contact_post,
            ContentType.TEXT.value: self.send_text_post,
            ContentType.UNKNOWN.value: self.send_unknown_post,
            MediaFormat.media_group: self.send_media_group_post
        }.get(post_content_type, self.send_unknown_post)


async def send_captcha_post_message(
        post,
        channel_id: str,
        bot: Bot,
        message_service_cls: typing.Type[SendMessageService] = SendMessageService,
) -> tuple[Any, Any]:
    message_service = message_service_cls()
    markup_builder = build_captcha_post_markup(post)
    markup_builder_compiled = markup_builder.as_markup(resize_keyboard=post.resize_buttons,  one_time_keyboard=True)
    post_type_handler = message_service.get_post_type_method(post_content_type=post.format)
    message, message_ids = await post_type_handler(bot, channel_id, post, markup_builder_compiled)
    return message, message_ids


async def send_default_greeting_message(
    post,
    channel_id: str,
    bot: Bot,
    message_service_cls: typing.Type[SendMessageService] = SendMessageService,
) -> tuple[Any, Any]:
    message_service = message_service_cls()
    markup_builder = build_markup(post)
    markup_builder_compiled = markup_builder.as_markup()
    post_type_handler = message_service.get_post_type_method(post_content_type=post.format)
    message, message_ids = await post_type_handler(bot, channel_id, post, markup_builder_compiled)
    return message, message_ids
