import asyncio
import json
import typing
from functools import wraps
from typing import Any, List, Literal, Optional, Union, overload
from unittest.mock import sentinel

import jsonpickle
from aiogram import types, Bot
from aiogram.enums import InputMediaType
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.redis import BaseStorage, RedisStorage
from aiogram.types import (
    InputFile,
    InputMedia,
    InputMediaAudio,
    InputMediaDocument,
    InputMediaPhoto,
    InputMediaVideo,
    MessageEntity, InputMediaAnimation, Message
)
from core.main.tools import (
    MediaFormat,
    MediaGroupDTO,
    CreativePost,
    CaptchaPost
)

MediaType = Union[
    InputMediaAudio,
    InputMediaPhoto,
    InputMediaVideo,
    InputMediaDocument,
]

MAX_MEDIA_GROUP_SIZE = 10
UNSET_PARSE_MODE: Any = sentinel.UNSET_PARSE_MODE


class MediaGroupRedisStorage:
    def __init__(self, bot: Bot, state: FSMContext, ttl: int):
        self.storage: RedisStorage | BaseStorage = state.storage
        self.bot = bot
        self.key = state.key
        self.ttl = ttl

    async def set_media_group_as_handled(self, media_group_id: str) -> bool:
        try:
            data = await self.storage.get_data(key=self.key)
            media_group = data[f"{media_group_id}_media_group"]  # noqa
            return False
        except KeyError:
            current_data = await self.storage.get_data(key=self.key)
            current_data.update({f"{media_group_id}_media_group": []})
            redis_key = self.storage.key_builder.build(self.key, "data")
            if not current_data:
                await self.delete_media_group(media_group_id)
                return True

            await self.storage.redis.set(
                redis_key,
                json.dumps(current_data),
                ex=self.ttl
            )
            return True

    async def append_message_to_media_group(
        self, media_group_id: str, message: types.Message
    ):
        data = await self.storage.get_data(key=self.key)
        media_group = data.get(f"{media_group_id}_media_group", [])
        media_group.append(message.model_dump_json())
        data.update({f"{media_group_id}_media_group": media_group})
        self.bot = message.bot
        redis_key = self.storage.key_builder.build(self.key, "data")
        await self.storage.redis.set(
            redis_key,
            json.dumps(data),
            ex=self.ttl
        )

    async def get_media_group_messages(
        self, media_group_id: str
    ) -> typing.List[types.Message]:
        data = await self.storage.get_data(key=self.key)
        media_group = [
            types.Message(
                **json.loads(message)).as_(self.bot) for message in data.get(f"{media_group_id}_media_group", [])
        ]
        media_group.sort(key=lambda m: m.message_id)
        return media_group

    async def delete_media_group(self, media_group_id: str):
        current_data = await self.storage.get_data(key=self.key)
        current_data.update({f"{media_group_id}_media_group": []})
        redis_key = self.storage.key_builder.build(self.key, "data")
        await self.storage.redis.set(
            redis_key,
            json.dumps(current_data),
            ex=self.ttl
        )


async def _on_media_group_received(
        media_group_id: str,
        storage: MediaGroupRedisStorage,
        callback,
        state,
        *args,
        **kwargs,
):
    messages = await storage.get_media_group_messages(media_group_id)
    await storage.delete_media_group(media_group_id)

    return await callback(messages, *args, state=state, **kwargs)


def media_group_handler(
        func: typing.Optional[typing.Callable] = None,
        only_album: bool = True,
        receive_timeout: float = 3,
        storage_driver: typing.Type[MediaGroupRedisStorage] = MediaGroupRedisStorage,
        loop=None
):
    def decorator(handler):
        @wraps(handler)
        async def wrapper(message: types.Message, *args, state: FSMContext = None, **kwargs):

            if only_album and message.media_group_id is None:
                raise ValueError("Not a media group message")
            elif message.media_group_id is None:
                return await handler([message], *args, state=state, **kwargs)

            event_loop = asyncio.get_running_loop() if loop is None else loop

            ttl = int(receive_timeout * 2)
            if ttl < 1:
                ttl = 1

            storage = storage_driver(bot=message.bot, state=state, ttl=ttl)
            if await storage.set_media_group_as_handled(message.media_group_id):
                event_loop.call_later(
                    receive_timeout,
                    asyncio.create_task,
                    _on_media_group_received(message.media_group_id, storage, handler, state, *args, **kwargs),
                )

            await storage.append_message_to_media_group(message.media_group_id, message)

        return wrapper

    if callable(func):
        return decorator(func)

    return decorator


class MediaGroupBuilder:
    # Animated media is not supported yet in Bot API to send as a media group

    def __init__(
        self,
        media: Optional[List[MediaType]] = None,
        caption: Optional[str] = None,
        caption_entities: Optional[List[MessageEntity]] = None,
    ) -> None:
        """
        Helper class for building media groups.

        :param media: A list of media elements to add to the media group. (optional)
        :param caption: Caption for the media group. (optional)
        :param caption_entities: List of special entities in the caption,
            like usernames, URLs, etc. (optional)
        """
        self._media: List[MediaType] = []
        self.caption = caption
        self.caption_entities = caption_entities

        self._extend(media or [])

    def _add(self, media: MediaType) -> None:
        if not isinstance(media, InputMedia):
            raise ValueError("Media must be instance of InputMedia")

        if len(self._media) >= MAX_MEDIA_GROUP_SIZE:
            raise ValueError("Media group can't contain more than 10 elements")

        self._media.append(media)

    def _extend(self, media: List[MediaType]) -> None:
        for m in media:
            self._add(m)

    @overload
    def add(
        self,
        *,
        type: Literal[InputMediaType.AUDIO],
        media: Union[str, InputFile],
        caption: Optional[str] = None,
        parse_mode: Optional[str] = UNSET_PARSE_MODE,
        caption_entities: Optional[List[MessageEntity]] = None,
        duration: Optional[int] = None,
        performer: Optional[str] = None,
        title: Optional[str] = None,
        **kwargs: Any,
    ) -> None:
        pass

    @overload
    def add(
        self,
        *,
        type: Literal[InputMediaType.PHOTO],
        media: Union[str, InputFile],
        caption: Optional[str] = None,
        parse_mode: Optional[str] = UNSET_PARSE_MODE,
        caption_entities: Optional[List[MessageEntity]] = None,
        has_spoiler: Optional[bool] = None,
        **kwargs: Any,
    ) -> None:
        pass

    @overload
    def add(
        self,
        *,
        type: Literal[InputMediaType.VIDEO],
        media: Union[str, InputFile],
        thumbnail: Optional[Union[InputFile, str]] = None,
        caption: Optional[str] = None,
        parse_mode: Optional[str] = UNSET_PARSE_MODE,
        caption_entities: Optional[List[MessageEntity]] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        duration: Optional[int] = None,
        supports_streaming: Optional[bool] = None,
        has_spoiler: Optional[bool] = None,
        **kwargs: Any,
    ) -> None:
        pass

    @overload
    def add(
        self,
        *,
        type: Literal[InputMediaType.DOCUMENT],
        media: Union[str, InputFile],
        thumbnail: Optional[Union[InputFile, str]] = None,
        caption: Optional[str] = None,
        parse_mode: Optional[str] = UNSET_PARSE_MODE,
        caption_entities: Optional[List[MessageEntity]] = None,
        disable_content_type_detection: Optional[bool] = None,
        **kwargs: Any,
    ) -> None:
        pass

    def add(self, **kwargs: Any) -> None:
        """
        Add a media object to the media group.

        :param kwargs: Keyword arguments for the media object.
                The available keyword arguments depend on the media type.
        :return: None
        """
        type_ = kwargs.pop("type", None)
        if type_ == InputMediaType.PHOTO:
            self.add_photo(**kwargs)
        elif type_ == InputMediaType.VIDEO:
            self.add_video(**kwargs)
        elif type_ == InputMediaType.DOCUMENT:
            self.add_document(**kwargs)
        else:
            raise ValueError(f"Unknown media type: {type_!r}")

    def add_audio(
        self,
        media: Union[str, InputFile],
        thumbnail: Optional[Union[InputFile, str]] = None,
        caption: Optional[str] = None,
        parse_mode: Optional[str] = UNSET_PARSE_MODE,
        caption_entities: Optional[List[MessageEntity]] = None,
        duration: Optional[int] = None,
        performer: Optional[str] = None,
        title: Optional[str] = None,
        **kwargs: Any,
    ) -> None:
        """
        Add an audio file to the media group.

        :param media: File to send. Pass a file_id to send a file that exists on the
            Telegram servers (recommended), pass an HTTP URL for Telegram to get a file from
            the Internet, or pass 'attach://<file_attach_name>' to upload a new one using
            multipart/form-data under <file_attach_name> name.
             :ref:`More information on Sending Files » <sending-files>`
        :param thumbnail: *Optional*. Thumbnail of the file sent; can be ignored if
            thumbnail generation for the file is supported server-side. The thumbnail should
            be in JPEG format and less than 200 kB in size. A thumbnail's width and height
            should not exceed 320.
        :param caption: *Optional*. Caption of the audio to be sent, 0-1024 characters
            after entities parsing
        :param parse_mode: *Optional*. Mode for parsing entities in the audio caption.
            See `formatting options <https://core.telegram.org/bots/api#formatting-options>`_
            for more details.
        :param caption_entities: *Optional*. List of special entities that appear in the caption,
            which can be specified instead of *parse_mode*
        :param duration: *Optional*. Duration of the audio in seconds
        :param performer: *Optional*. Performer of the audio
        :param title: *Optional*. Title of the audio
        :return: None
        """
        self._add(
            InputMediaAudio(
                media=media,
                thumbnail=thumbnail,
                caption=caption,
                parse_mode=parse_mode,
                caption_entities=caption_entities,
                duration=duration,
                performer=performer,
                title=title,
                **kwargs,
            )
        )

    def add_photo(
        self,
        media: Union[str, InputFile],
        caption: Optional[str] = None,
        parse_mode: Optional[str] = UNSET_PARSE_MODE,
        caption_entities: Optional[List[MessageEntity]] = None,
        has_spoiler: Optional[bool] = None,
        **kwargs: Any,
    ) -> None:
        """
        Add a photo to the media group.

        :param media: File to send. Pass a file_id to send a file that exists on the
            Telegram servers (recommended), pass an HTTP URL for Telegram to get a file
            from the Internet, or pass 'attach://<file_attach_name>' to upload a new
            one using multipart/form-data under <file_attach_name> name.
             :ref:`More information on Sending Files » <sending-files>`
        :param caption: *Optional*. Caption of the photo to be sent, 0-1024 characters
            after entities parsing
        :param parse_mode: *Optional*. Mode for parsing entities in the photo caption.
            See `formatting options <https://core.telegram.org/bots/api#formatting-options>`_
            for more details.
        :param caption_entities: *Optional*. List of special entities that appear in the caption,
            which can be specified instead of *parse_mode*
        :param has_spoiler: *Optional*. Pass :code:`True` if the photo needs to be covered
            with a spoiler animation
        :return: None
        """
        self._add(
            InputMediaPhoto(
                media=media,
                caption=caption,
                parse_mode=parse_mode,
                caption_entities=caption_entities,
                has_spoiler=has_spoiler,
                **kwargs,
            )
        )

    def add_video(
        self,
        media: Union[str, InputFile],
        thumbnail: Optional[Union[InputFile, str]] = None,
        caption: Optional[str] = None,
        parse_mode: Optional[str] = UNSET_PARSE_MODE,
        caption_entities: Optional[List[MessageEntity]] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        duration: Optional[int] = None,
        supports_streaming: Optional[bool] = None,
        has_spoiler: Optional[bool] = None,
        **kwargs: Any,
    ) -> None:
        """
        Add a video to the media group.

        :param media: File to send. Pass a file_id to send a file that exists on the
            Telegram servers (recommended), pass an HTTP URL for Telegram to get a file
            from the Internet, or pass 'attach://<file_attach_name>' to upload a new one
            using multipart/form-data under <file_attach_name> name.
            :ref:`More information on Sending Files » <sending-files>`
        :param thumbnail: *Optional*. Thumbnail of the file sent; can be ignored if thumbnail
            generation for the file is supported server-side. The thumbnail should be in JPEG
            format and less than 200 kB in size. A thumbnail's width and height should
            not exceed 320. Ignored if the file is not uploaded using multipart/form-data.
            Thumbnails can't be reused and can be only uploaded as a new file, so you
            can pass 'attach://<file_attach_name>' if the thumbnail was uploaded using
            multipart/form-data under <file_attach_name>.
            :ref:`More information on Sending Files » <sending-files>`
        :param caption: *Optional*. Caption of the video to be sent,
            0-1024 characters after entities parsing
        :param parse_mode: *Optional*. Mode for parsing entities in the video caption.
            See `formatting options <https://core.telegram.org/bots/api#formatting-options>`_
            for more details.
        :param caption_entities: *Optional*. List of special entities that appear in the caption,
            which can be specified instead of *parse_mode*
        :param width: *Optional*. Video width
        :param height: *Optional*. Video height
        :param duration: *Optional*. Video duration in seconds
        :param supports_streaming: *Optional*. Pass :code:`True` if the uploaded video is
            suitable for streaming
        :param has_spoiler: *Optional*. Pass :code:`True` if the video needs to be covered
            with a spoiler animation
        :return: None
        """
        self._add(
            InputMediaVideo(
                media=media,
                thumbnail=thumbnail,
                caption=caption,
                parse_mode=parse_mode,
                caption_entities=caption_entities,
                width=width,
                height=height,
                duration=duration,
                supports_streaming=supports_streaming,
                has_spoiler=has_spoiler,
                **kwargs,
            )
        )

    def add_document(
        self,
        media: Union[str, InputFile],
        thumbnail: Optional[Union[InputFile, str]] = None,
        caption: Optional[str] = None,
        parse_mode: Optional[str] = UNSET_PARSE_MODE,
        caption_entities: Optional[List[MessageEntity]] = None,
        disable_content_type_detection: Optional[bool] = None,
        **kwargs: Any,
    ) -> None:
        """
        Add a document to the media group.

        :param media: File to send. Pass a file_id to send a file that exists on the
            Telegram servers (recommended), pass an HTTP URL for Telegram to get a file
            from the Internet, or pass 'attach://<file_attach_name>' to upload a new one using
            multipart/form-data under <file_attach_name> name.
            :ref:`More information on Sending Files » <sending-files>`
        :param thumbnail: *Optional*. Thumbnail of the file sent; can be ignored
            if thumbnail generation for the file is supported server-side.
            The thumbnail should be in JPEG format and less than 200 kB in size.
            A thumbnail's width and height should not exceed 320.
            Ignored if the file is not uploaded using multipart/form-data.
            Thumbnails can't be reused and can be only uploaded as a new file,
            so you can pass 'attach://<file_attach_name>' if the thumbnail was uploaded
            using multipart/form-data under <file_attach_name>.
            :ref:`More information on Sending Files » <sending-files>`
        :param caption: *Optional*. Caption of the document to be sent,
            0-1024 characters after entities parsing
        :param parse_mode: *Optional*. Mode for parsing entities in the document caption.
            See `formatting options <https://core.telegram.org/bots/api#formatting-options>`_
            for more details.
        :param caption_entities: *Optional*. List of special entities that appear
            in the caption, which can be specified instead of *parse_mode*
        :param disable_content_type_detection: *Optional*. Disables automatic server-side
            content type detection for files uploaded using multipart/form-data.
            Always :code:`True`, if the document is sent as part of an album.
        :return: None

        """
        self._add(
            InputMediaDocument(
                media=media,
                thumbnail=thumbnail,
                caption=caption,
                parse_mode=parse_mode,
                caption_entities=caption_entities,
                disable_content_type_detection=disable_content_type_detection,
                **kwargs,
            )
        )

    def build(self) -> List[MediaType]:
        """
        Builds a list of media objects for a media group.

        Adds the caption to the first media object if it is present.

        :return: List of media objects.
        """
        def model_copy(media):
            media.caption = self.caption
            if self.caption_entities is not None:
                media.caption_entities = self.caption_entities
                media.parse_mode = None
            return media

        return [
            model_copy(media)
            if index == 0 and self.caption is not None
            else media
            for index, media in enumerate(self._media)
        ]


def rebuild_media_from_data(
        media_data: MediaGroupDTO,
        parse_mode
) -> typing.Optional[InputMedia]:
    media = None
    if media_data.content_type == MediaFormat.photo:
        media = InputMediaPhoto(
            media=media_data.file_id,
            caption=media_data.text,
            has_spoiler=media_data.has_spoiler,
            parse_mode=parse_mode
        )
    elif media_data.content_type == MediaFormat.video:
        media = InputMediaVideo(
            media=media_data.file_id,
            caption=media_data.text,
            has_spoiler=media_data.has_spoiler,
            parse_mode=parse_mode
        )
    elif media_data.content_type == MediaFormat.animation:
        media = InputMediaAnimation(
            media=media_data.file_id,
            caption=media_data.text,
            has_spoiler=media_data.has_spoiler,
            parse_mode=parse_mode
        )
    elif media_data.content_type == MediaFormat.document:
        media = InputMediaDocument(
            media=media_data.file_id,
            caption=media_data.text,
            parse_mode=parse_mode
        )
    elif media_data.content_type == MediaFormat.audio:
        media = InputMediaAudio(
            media=media_data.file_id,
            caption=media_data.text,
            parse_mode=parse_mode
        )
    return media


def rebuild_media_from_message(message: Message, post: CreativePost | CaptchaPost) -> typing.Optional[InputMedia]:
    media = None
    if message.photo is not None:
        media = InputMediaPhoto(
            caption=post.text,
            media=message.photo[-1].file_id,
            has_spoiler=post.has_spoiler,
            parse_mode=post.parse_mode
        )
    elif message.video is not None:
        media = InputMediaVideo(
            caption=post.text,
            media=message.video.file_id,
            has_spoiler=post.has_spoiler,
            parse_mode=post.parse_mode
        )
    elif message.animation is not None:
        media = InputMediaAnimation(
            caption=post.text,
            media=message.animation.file_id,
            has_spoiler=post.has_spoiler,
            parse_mode=post.parse_mode
        )
    elif message.document is not None:
        media = InputMediaDocument(
            caption=post.text,
            media=message.document.file_id,
            parse_mode=post.parse_mode
        )
    return media