import copy
import datetime
import itertools
import json
import re
import typing
import uuid
from collections import defaultdict
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from zoneinfo import available_timezones, ZoneInfo

import xxhash
from aiogram import types, Bot
from aiogram.enums import ParseMode, InputMediaType, MessageOriginType
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, Message, BufferedInputFile, Chat
from aiogram.utils.chat_action import ChatActionSender
from aiogram.utils.i18n import lazy_gettext as _
from aiogram.utils.media_group import MediaGroupBuilder
from babel.core import Locale
from babel.dates import format_datetime
from bs4 import Tag, BeautifulSoup
from markdown_it import MarkdownIt

from core.main.message_bank import BaseMessages
from core_settings import settings
from domain.bulk_requests import BulkRequestStatusChoices, RequestsHandleTypeChoices, BaseBulkRequest
from domain.captcha_posts.enums import CaptchaEnums  # noqa
from domain.cleaning import CleaningStatusChoices, CleaningEnums, RegularCleaningEnums, BaseCleaning  # noqa
from domain.greetings import BaseGreeting, GreetingEnums, BaseGreetingWithChain  # noqa
from domain.mailings import MailingStatusChoices, BaseMailing
from domain.settings.enums import BotSubscriptionTypes, AutoAcceptEnums, NotificationEnums  # noqa
from domain.users_state.enums import UsersStateActions
from infrastructure.services.redis_cache import RedisCacheRepository, RedisCacheKeys, PostingRedisCacheKeys, \
    StoreRedisCacheKeys
from infrastructure.services.storage import upload_media_from_bot


_GREETING_DEFAULT_OBJ = 'default'


class FormEnums(StrEnum):
    bot_uuid = "bot_uuid"
    bot_index = "bot_index"
    bot_name = "bot_name"
    bot_token = "bot_token"
    bot_unique_bot_id = "bot_unique_bot_id"
    created_at = "created_at"
    owner_id = "owner_id"
    owner_name = "owner_name"
    name_creative = "name_creative"
    name_greeting = "name_greeting"
    name_mailing = "name_mailing"
    creative_post = "creative_post"
    greeting_post = "greeting_post"
    captcha_post = "captcha_post"
    mailing_post = "mailing_post"
    revealing_message = "revealing_message"
    f_post_msg_id = "f_post_msg_id"
    media_group_post_system_id = "media_group_post_system_id"
    creative_id = "creative_id"
    edit_creative = "edit_creative"
    edit_greeting = "edit_greeting"
    add_channel_id_key = "add_channel_id_key"
    retry_strategy = "retry_strategy"
    type_cleaning = "type_cleaning"
    regular_cleaning = "regular_cleaning"
    channel_settings_internal_channel_id = "channel_settings_internal_channel_id"
    channel_settings_tg_channel_id = "channel_settings_tg_channel_id"
    channel_settings_internal_channel_title = "channel_settings_internal_channel_title"
    channel_settings_invite_link = "channel_settings_invite_link"
    channel_settings_id = "channel_settings_id"
    channel_settings = "channel_settings"
    bot_active_in_channel = "bot_active_in_channel"
    channel_count_subscriptions = "channel_count_subscriptions"
    approve_business_hours = "approve_business_hours"
    delay_approve_request = "delay_approve_request"
    regular_weekday = "regular_weekday"
    represent_date = "represent_date"
    groupby_greetings = "groupby_greetings"
    cache_groupby_greetings = "cache_groupby_greetings"
    greeting_type_choosen = "greeting_type_choosen"
    greeting_selected = "greeting_selected"
    schedule_weekday = "schedule_weekday"
    schedule_time_type = "schedule_time_type"
    regular_dict = "regular_dict"
    schedule_dict = "schedule_dict"
    interval_time_first_step = "interval_time_first_step"
    interval_time_second_step = "interval_time_second_step"
    sublist_read_part = "sublist_read_part"
    schedule_day_index = "schedule_day_index"
    schedule_date = "schedule_date"
    temporary_date = "temporary_date"
    expand_calendar = "expand_calendar"
    content_plan_type = "content_plan_type"
    channel_ids = "channel_ids"
    content_plan_cleaning = "content_plan_cleaning"
    content_plan_mailing = "content_plan_mailing"
    content_plan_bulk_request = "content_plan_bulk_request"
    content_plan_channel_names = "content_plan_channel_names"
    content_plan_channel_name = "content_plan_channel_name"
    content_plan_channel_choosen_name = "content_plan_channel_choosen_name"
    bot_copy_ids = "bot_copy_ids"
    current_bot_ids = "current_bot_ids"
    choosen_subscription = "choosen_subscription"
    choosen_subscription_days = "choosen_subscription_days"
    user_bonus_balance = "user_bonus_balance"
    name_for_branch = "name_for_branch"
    branch_id = "branch_id"
    main_menu_chain_id = "main_menu_chain_id"
    after_greeting_number = "after_greeting_number"
    choosen_period_statistics = "choosen_period_statistics"
    choosen_date_statistics = "choosen_date_statistics"


class KeyboardEnums(StrEnum):
    greeting = "greeting"
    mailing = "mailing"
    captcha = "captcha"
    cleaning = "cleaning"
    channels = "channels"
    purchase = "purchase"
    content_plan = "content_plan"
    creatives = "creatives"
    settings = "settings"


class ScheduleTimeEnums(StrEnum):
    mailing = "mailing"
    cleaning = "cleaning"
    pending_requests = "pending_requests"


@dataclass
class IndexKeyboardMapper:
    index_from_db_names = {
        KeyboardEnums.greeting: _("Приветствие"),
        KeyboardEnums.mailing: _("Рассылка"),
        KeyboardEnums.captcha: _("Капча"),
        KeyboardEnums.cleaning: _("Чистка"),
        KeyboardEnums.channels: _("Каналы"),
        KeyboardEnums.purchase: _("Закуп"),
        KeyboardEnums.content_plan: _("Контент-план"),
        KeyboardEnums.creatives: _("Креативы"),
        KeyboardEnums.settings: _("Настройки"),
    }


class MediaFormat(StrEnum):
    photo = "photo"
    video = "video"
    animation = "animation"
    voice = "voice"
    audio = "audio"
    sticker = "sticker"
    document = "document"
    poll = "poll"
    text = "text"
    contact = "contact"
    undefined = "undefined"
    media_group = "media_group"


@dataclass
class Media:
    text: str = ""
    format: MediaFormat = ""
    file_id: str = ""
    file_unique_id: str = ""
    buttons_url: str = ""
    media_group_data: typing.Optional[list[dict]] = None
    options: list[str] = field(default_factory=list)
    first_name: str = ""
    last_name: str = ""
    phone_number: str = ""
    vcard: str = ""


class DefaultKeyboard:
    keyboard_dict = {
        KeyboardEnums.greeting: True,
        KeyboardEnums.mailing: True,
        KeyboardEnums.captcha: False,
        KeyboardEnums.cleaning: True,
        KeyboardEnums.channels: False,
        KeyboardEnums.purchase: False,
        KeyboardEnums.content_plan: False,
        KeyboardEnums.creatives: True,
        KeyboardEnums.settings: False
    }


class PostBaseMixin:
    @classmethod
    def from_json_dump(cls, json_str):
        return cls(**json.loads(json_str))


class PostEditMediaGroupMixin:
    def is_media_format(self):
        return self.format in [MediaFormat.photo.value, MediaFormat.video.value, MediaFormat.animation.value]

    def is_media_group(self):
        return (self.format == MediaFormat.media_group) and self.media_group_data

    def is_media_group_document(self):
        is_media_group_document = False
        media_group_data = self.media_group_data or []
        for media_group in media_group_data:
            if media_group.get("content_type") == MediaFormat.document.value:
                is_media_group_document = True
                break
        return is_media_group_document

    def is_media_group_allow_extend(self, to_check_media_group):
        content_types_to_check = [media_group.get("content_type") for media_group in to_check_media_group]
        is_media_group_document = False
        media_group_data = self.media_group_data or []
        for media_group in media_group_data:
            if media_group.get("content_type") == MediaFormat.document.value:
                is_media_group_document = True
                break
        if is_media_group_document and not all(_ == MediaFormat.document.value for _ in content_types_to_check):
            return False, BaseMessages.send_bot_new_document_or_album.value
        if not is_media_group_document and not all(
                _ in [MediaFormat.photo.value, MediaFormat.video.value]
                for _ in content_types_to_check
        ):
            return False, BaseMessages.send_bot_new_media_or_album.value
        return True, ""

    async def validate_media_file_size(self, bot, callback):
        results = []
        if self.format == MediaFormat.media_group:
            for media_group in self.media_group_data:
                mg_data = MediaGroupDTO(**media_group)
                results.append((await callback(bot, mg_data.file_id)))
        elif self.is_media_format():
            results.append((await callback(bot, self.file_id)))
        return all(results)

    def get_first_media(self):
        if self.is_media_group():
            file = self.media_group_data[0]
            return MediaGroupDTO(**file)
        return MediaGroupDTO(
            file_id=self.file_id,
            content_type=self.format,
            initial_file_id=self.initial_file_id,
            file_unique_id=self.file_unique_id,
            initial_file_unique_id=self.file_unique_id,
            has_spoiler=self.has_spoiler,
            water_mark_data=self.water_mark_data,
            text=self.text
        )

    def get_all_media(self):
        if self.is_media_group():
            return [MediaGroupDTO(**file) for file in self.media_group_data]
        return [MediaGroupDTO(
            file_id=self.file_id,
            content_type=self.format,
            initial_file_id=self.initial_file_id,
            file_unique_id=self.file_unique_id,
            initial_file_unique_id=self.file_unique_id,
            has_spoiler=self.has_spoiler,
            text=self.text
        )]

    def set_new_media(self, new_media: list[dict]):
        if self.is_media_group():
            self.media_group_data = new_media
        else:
            md_group = MediaGroupDTO(**new_media[0])
            self.format = md_group.content_type
            self.file_unique_id = md_group.file_unique_id
            self.file_id = md_group.file_id
            self.has_spoiler = md_group.has_spoiler


class PostEditLinksMixin:
    def _parse_html(self, target, all_links, run_check: bool = False):
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(target, 'html.parser')
        for content in soup.contents:
            if isinstance(content, Tag):
                if content.name == 'a':
                    href = content.attrs.get('href')
                    if href and href != self.media_url and not href.startswith("tg://emoji"):
                        text = content.getText()
                        if run_check:
                            if (text.strip(), href) not in all_links:
                                all_links.append((text.strip(), href))
                        else:
                            all_links.append((text.strip(), href))
            else:
                links = re.findall(
                    r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F])|\#)+',
                    content.getText())
                for link in links:
                    link = link.replace('\\', '')
                    if not link.startswith("tg://emoji"):
                        if run_check:
                            if ("", link) not in all_links:
                                all_links.append(("", link))
                        else:
                            all_links.append(("", link))

    def _parse_md(self, target, all_links):
        md = MarkdownIt()
        md_html = md.render(target)
        self._parse_html(md_html, all_links, run_check=True)

    def _get_buttons_links(self) -> list[tuple[bool, typing.Any, typing.Any]]:
        list_buttons = wrapper_buttons(self.buttons_url)
        buttons = []
        for button_text in list_buttons:
            parts = button_text.split(" | ")
            button_instances = []
            for part in parts:
                name, url = part.split(" - ")
                buttons.append((name, url))
                # button_instances.append((name, url))
            # buttons.append(button_instances)
        return buttons

    def collect_post_links(self):
        all_links = []
        self._parse_html(self.html_text, all_links)
        self._parse_md(self.md_text, all_links)
        all_buttons_links = self._get_buttons_links()
        links = defaultdict(list)
        text_links_idx = defaultdict(int)
        buttons_links_idx = defaultdict(int)
        for idx, (name, link) in enumerate(all_links):
            # is_button, idx, text_idx, name, link, is chosen
            text_links_idx[link] += 1
            links[link].append((False, len(links[link]), text_links_idx[link], name, link, True))

        for idx, (name, link) in enumerate(all_buttons_links):
            # is_button, idx, button_idx, name, link, is chosen
            buttons_links_idx[link] += 1
            links[link].append((True, len(links[link]), buttons_links_idx[link], name, link, True))

        return links

    def replace_nth_occurrence(self, input_string, old_link, new_link, n):
        escaped_old_link = re.escape(old_link)
        link_pattern = rf'(?<!\w){escaped_old_link}(?!\w)'
        occurrences = [m.start() for m in re.finditer(link_pattern, input_string)]
        if n <= len(occurrences):
            start_index = occurrences[n - 1]
            end_index = start_index + len(old_link)
            modified_string = input_string[:start_index] + new_link + input_string[end_index:]
            return modified_string
        else:
            return input_string

    def change_post_link_in_buttons(self, to_replace, target_url, n: int = 1, change_all: bool = False):
        if change_all:
            self.buttons_url = re.sub(rf'(?<!\w){re.escape(to_replace)}(?!\w)', target_url, self.buttons_url)
        else:
            self.buttons_url = self.replace_nth_occurrence(self.buttons_url, to_replace, target_url, n)

    def change_post_link_in_text(self, to_replace, target_url, n: int = 1, change_all: bool = False):
        if change_all:
            new_html_text = re.sub(rf'(?<!\w){re.escape(to_replace)}(?!\w)', target_url, self.html_text)
        else:
            new_html_text = self.replace_nth_occurrence(self.html_text, to_replace, target_url, n)
        if self.parse_mode == ParseMode.HTML.value:
            self.text = self.text.replace(self.html_text, new_html_text)
        self.html_text = new_html_text

    async def change_post_link_for_md(self, bot: Bot, chat_id):
        msg = await bot.send_message(
            text=self.html_text,
            parse_mode=ParseMode.HTML.value,
            chat_id=chat_id
        )
        if not msg:
            raise ValueError

        with suppress(Exception):
            await msg.delete()

        new_md = msg.md_text
        if self.parse_mode == ParseMode.MARKDOWN_V2.value:
            self.text = self.text.replace(self.md_text, new_md)
        self.md_text = new_md


class CreativePost(PostEditLinksMixin, PostBaseMixin):
    def __init__(
            self,
            name: typing.Optional[str] = "",
            text: typing.Optional[str] = "",
            html_text: typing.Optional[str] = "",
            md_text: typing.Optional[str] = "",
            media_url: typing.Optional[str] = "",
            file_id: typing.Optional[str] = None,
            format: typing.Optional[str] = None,
            options: typing.Optional[list[str]] = None,
            first_name: typing.Optional[str] = None,
            last_name: typing.Optional[str] = None,
            phone_number: typing.Optional[str] = None,
            vcard: typing.Optional[str] = None,
            buttons_url: typing.Optional[str] = "",
            preview: typing.Optional[bool] = None,
            parse_mode: typing.Optional[str] = None,
            edit: typing.Optional[bool] = False,
            has_spoiler: typing.Optional[bool] = False,
            system_id: typing.Optional[str] = None,
            media_group_data: typing.Optional[list[dict]] = None,
            created_at: typing.Optional[datetime] = None,
            updated_at: typing.Optional[datetime] = None,
            deleted: typing.Optional[bool] = False,
            **kwargs
    ):
        self.name = name
        self.text = text
        self.html_text = html_text
        self.md_text = md_text
        self.media_url = media_url
        self.file_id = file_id
        self.format = format
        self.options = options
        self.first_name = first_name
        self.last_name = last_name
        self.phone_number = phone_number
        self.vcard = vcard
        self.buttons_url = buttons_url
        self.preview = preview
        self.parse_mode = parse_mode
        self.edit = edit
        self.media_group_data = media_group_data
        self.system_id = system_id or str(uuid.uuid4())
        self.has_spoiler = has_spoiler
        self.created_at = created_at
        self.updated_at = updated_at
        self.deleted = deleted

        if self.media_group_data and check_media_group_data_exists(self):
            self.format = MediaFormat.media_group
        else:
            self.format = format

    def to_dict(self) -> dict:
        current_dict = self.__dict__
        return current_dict


class CaptchaPost(PostEditLinksMixin, PostEditMediaGroupMixin, PostBaseMixin):
    def __init__(
            self,
            id: typing.Optional[str] = None,
            name: typing.Optional[str] = "",
            text: typing.Optional[str] = "",
            html_text: typing.Optional[str] = "",
            md_text: typing.Optional[str] = "",
            media_url: typing.Optional[str] = "",
            file_id: typing.Optional[str] = None,
            format: typing.Optional[str | MediaFormat] = None,
            options: typing.Optional[list[str]] = None,
            first_name: typing.Optional[str] = None,
            last_name: typing.Optional[str] = None,
            phone_number: typing.Optional[str] = None,
            vcard: typing.Optional[str] = None,
            buttons_url: typing.Optional[str] = "",
            preview: typing.Optional[bool] = None,
            parse_mode: typing.Optional[str] = ParseMode.HTML.value,
            edit: typing.Optional[bool] = False,
            system_id: typing.Optional[str] = None,
            bot_id: typing.Optional[str] = None,
            media_group_data: typing.Optional[list[dict]] = None,
            disable_notification: typing.Optional[bool] = False,
            resize_buttons: typing.Optional[bool] = True,
            created_at: typing.Optional[datetime] = None,
            updated_at: typing.Optional[datetime] = None,
            deleted: typing.Optional[bool] = False,
            send_after_message_num: typing.Optional[int] = None,
            has_spoiler: typing.Optional[bool] = False,
            status: CaptchaEnums = CaptchaEnums.before_greeting.value,
            is_optional: bool = False,
            buttons_stats: typing.Optional[dict] = None,
            **kwargs
    ):
        self.id = str(id or uuid.uuid4())
        self.name = name
        self.text = text
        self.html_text = html_text
        self.md_text = md_text
        self.media_url = media_url
        self.file_id = file_id
        self.format = format
        self.options = options
        self.first_name = first_name
        self.last_name = last_name
        self.phone_number = phone_number
        self.vcard = vcard
        self.buttons_url = buttons_url
        self.preview = preview
        self.parse_mode = parse_mode
        self.edit = edit
        self.media_group_data = media_group_data
        self.system_id = system_id or str(uuid.uuid4())
        self.bot_id = bot_id
        self.send_after_message_num = send_after_message_num
        self.has_spoiler = has_spoiler
        self.status = status
        self.is_optional = is_optional

        if self.media_group_data and check_media_group_data_exists(self):
            self.format = MediaFormat.media_group
        else:
            self.format = format
        self.disable_notification = disable_notification
        self.resize_buttons = resize_buttons
        self.created_at = created_at
        self.updated_at = updated_at
        self.deleted = deleted
        self.buttons_stats = buttons_stats

    def to_dict(self) -> dict:
        current_dict = self.__dict__
        return current_dict

    def is_active(self):
        return self.status != CaptchaEnums.off.value

    def is_active_with_sub(self, sub_allowance):
        allowed = (self.status != CaptchaEnums.off.value) or (self.is_off() and sub_allowance.off_captcha is False)
        return allowed

    def is_off(self):
        return self.status == CaptchaEnums.off.value


class GreetingPost(PostEditLinksMixin, PostEditMediaGroupMixin, PostBaseMixin):
    def __init__(
            self,
            id: str = None,
            name: typing.Optional[str] = "",
            text: typing.Optional[str] = "",
            html_text: typing.Optional[str] = "",
            md_text: typing.Optional[str] = "",
            media_url: typing.Optional[str] = "",
            file_id: typing.Optional[str] = None,
            format: typing.Optional[str] = None,
            options: typing.Optional[list[str]] = None,
            first_name: typing.Optional[str] = None,
            last_name: typing.Optional[str] = None,
            phone_number: typing.Optional[str] = None,
            vcard: typing.Optional[str] = None,
            buttons_url: typing.Optional[str] = "",
            preview: typing.Optional[bool] = None,
            parse_mode: typing.Optional[str] = None,
            edit: typing.Optional[bool] = False,
            greeting_type: typing.Optional[GreetingEnums] = GreetingEnums.after_request,
            delay: typing.Optional[int] = 0,
            cleaning: typing.Optional[int] = 0,
            repeat_joined: typing.Optional[int] = 1800,
            has_spoiler: typing.Optional[bool] = False,
            system_id: typing.Optional[str] = None,
            media_group_data: typing.Optional[list[dict]] = None,
            disable_notification: typing.Optional[bool] = False,
            created_at: typing.Optional[datetime] = None,
            updated_at: typing.Optional[datetime] = None,
            deleted: typing.Optional[bool] = False,
            order_id: typing.Optional[int] = 0,
            chain_id: typing.Optional[str] = None,
            chain_name: typing.Optional[str] = None,
            **kwargs
    ):
        self.id = str(id or uuid.uuid4())
        self.name = name
        self.text = text
        self.html_text = html_text
        self.md_text = md_text
        self.media_url = media_url
        self.file_id = file_id
        self.format = format
        self.options = options
        self.first_name = first_name
        self.last_name = last_name
        self.phone_number = phone_number
        self.vcard = vcard
        self.buttons_url = buttons_url
        self.preview = preview
        self.parse_mode = parse_mode
        self.edit = edit
        self.greeting_type = greeting_type
        self.delay = delay
        self.cleaning = cleaning
        self.repeat_joined = repeat_joined
        self.media_group_data = media_group_data
        self.system_id = system_id or str(uuid.uuid4())
        self.has_spoiler = has_spoiler
        self.created_at = created_at
        self.updated_at = updated_at
        self.deleted = deleted
        self.order_id = order_id
        self.chain_id = chain_id
        self.chain_name = chain_name

        if self.media_group_data and check_media_group_data_exists(self):
            self.format = MediaFormat.media_group
        else:
            self.format = format
        self.disable_notification = disable_notification

    def to_dict(self) -> dict:
        current_dict = self.__dict__
        return current_dict


class MailingPost(PostEditLinksMixin, PostEditMediaGroupMixin, PostBaseMixin):
    def __init__(
            self,
            id: str = None,
            text: typing.Optional[str] = "",
            html_text: typing.Optional[str] = "",
            md_text: typing.Optional[str] = "",
            media_url: typing.Optional[str] = "",
            file_id: typing.Optional[str] = None,
            format: typing.Optional[str] = None,
            options: typing.Optional[list[str]] = None,
            first_name: typing.Optional[str] = None,
            last_name: typing.Optional[str] = None,
            phone_number: typing.Optional[str] = None,
            vcard: typing.Optional[str] = None,
            buttons_url: typing.Optional[str] = "",
            preview: typing.Optional[bool] = None,
            parse_mode: typing.Optional[str] = None,
            edit: typing.Optional[bool] = False,
            cleaning: typing.Optional[int] = 0,
            has_spoiler: typing.Optional[bool] = False,
            system_id: typing.Optional[str] = None,
            media_group_data: typing.Optional[list[dict]] = None,
            disable_notification: typing.Optional[bool] = False,
            created_at: typing.Optional[datetime] = None,
            updated_at: typing.Optional[datetime] = None,
            deleted: typing.Optional[bool] = False,
            status: typing.Optional[MailingStatusChoices] = MailingStatusChoices.SCHEDULED,
            schedule_task_id: typing.Optional[str] = None,
            copy_mailing_bot_ids: typing.Optional[typing.List[str]] = None,
            scheduled_at: typing.Optional[datetime] = None,
            finished_at: typing.Optional[datetime] = None,
            **kwargs
    ):
        self.id = str(id or uuid.uuid4())
        self.text = text
        self.html_text = html_text
        self.md_text = md_text
        self.media_url = media_url
        self.file_id = file_id
        self.format = format
        self.options = options
        self.first_name = first_name
        self.last_name = last_name
        self.phone_number = phone_number
        self.vcard = vcard
        self.buttons_url = buttons_url
        self.preview = preview
        self.parse_mode = parse_mode
        self.edit = edit
        self.cleaning = cleaning
        self.copy_mailing_bot_ids = copy_mailing_bot_ids
        self.media_group_data = media_group_data
        self.system_id = system_id or str(uuid.uuid4())
        self.has_spoiler = has_spoiler
        self.created_at = created_at
        self.updated_at = updated_at
        self.deleted = deleted
        self.status = status
        self.schedule_task_id = schedule_task_id
        self.scheduled_at = scheduled_at
        self.finished_at = finished_at

        if self.media_group_data and check_media_group_data_exists(self):
            self.format = MediaFormat.media_group
        else:
            self.format = format
        self.disable_notification = disable_notification

    def to_dict(self) -> dict:
        current_dict = self.__dict__
        return current_dict

    def generate_schedule_task_id(self, force: bool = False):
        if force or (self.scheduled_at and not self.schedule_task_id):
            self.schedule_task_id = str(uuid.uuid4())

    def create_copy(self):
        new_item = copy.deepcopy(self)
        new_item.id = str(uuid.uuid4())
        new_item.schedule_task_id = str(uuid.uuid4())
        new_item.status = MailingStatusChoices.SCHEDULED
        new_item.finished_at = None
        new_item.copy_mailing_bot_ids = None
        new_item.system_id = str(uuid.uuid4())
        new_item.created_at = None
        new_item.updated_at = None
        return new_item

    def set_scheduled(self, date: typing.Optional[datetime.datetime] = None) -> dict:
        self.scheduled_at = date or datetime.datetime.now(ZoneInfo('UTC'))
        self.status = MailingStatusChoices.SCHEDULED
        self.finished_at = None
        return {
            "status": self.status,
            "scheduled_at": self.scheduled_at,
            "finished_at": self.finished_at
        }


class Cleaning:
    def __init__(
            self,
            id: typing.Optional[str] = None,
            bot_id: typing.Optional[str] = None,
            cleaning_type: typing.Optional[CleaningEnums] = CleaningEnums.global_cleaning,
            status: typing.Optional[CleaningStatusChoices] = CleaningStatusChoices.SCHEDULED,
            schedule_task_id: typing.Optional[str] = None,
            copy_cleaning_bot_ids: typing.Optional[typing.List[str]] = None,
            scheduled_at: typing.Optional[datetime] = None,
            finished_at: typing.Optional[datetime] = None,
            created_at: typing. Optional[datetime] = None,
            updated_at: typing.Optional[datetime] = None,
            deleted: typing.Optional[bool] = False,
            is_regular: typing.Optional[bool] = False,
            **kwargs
    ):
        self.id = str(id or uuid.uuid4())
        self.bot_id = bot_id
        self.cleaning_type = cleaning_type
        self.status = status
        self.schedule_task_id = schedule_task_id
        self.copy_cleaning_bot_ids = copy_cleaning_bot_ids
        self.scheduled_at = scheduled_at
        self.finished_at = finished_at
        self.created_at = created_at
        self.updated_at = updated_at
        self.deleted = deleted
        self.is_regular = is_regular

    def to_dict(self) -> dict:
        return self.__dict__

    def generate_schedule_task_id(self, force: bool = False):
        if force or (self.scheduled_at and not self.schedule_task_id):
            self.schedule_task_id = str(uuid.uuid4())

    def set_scheduled(self, date: typing.Optional[datetime.datetime] = None) -> dict:
        self.scheduled_at = date or datetime.datetime.now(ZoneInfo('UTC'))
        self.status = BulkRequestStatusChoices.SCHEDULED
        self.finished_at = None
        return {
            "status": self.status,
            "scheduled_at": self.scheduled_at,
            "finished_at": self.finished_at
        }

    def create_copy(self, bot_id: str):
        new_item = copy.deepcopy(self)
        new_item.id = str(uuid.uuid4())
        new_item.bot_id = str(bot_id)
        new_item.schedule_task_id = str(uuid.uuid4())
        new_item.status = CleaningStatusChoices.SCHEDULED
        new_item.copy_cleaning_bot_ids = None
        new_item.finished_at = None
        new_item.created_at = None
        new_item.updated_at = None
        return new_item


class BulkRequest:
    def __init__(
            self,
            id: str = None,
            request_handle_type: typing.Optional[RequestsHandleTypeChoices] = RequestsHandleTypeChoices.APPROVE_ALL,
            channel_id: typing.Optional[str] = None,
            tg_channel_id: typing.Optional[str] = None,
            status: BulkRequestStatusChoices = BulkRequestStatusChoices.SCHEDULED,
            schedule_task_id: typing.Optional[str] = None,
            scheduled_at: typing.Optional[datetime] = None,
            finished_at: typing.Optional[datetime] = None,
            is_regular: typing.Optional[bool] = False,
            total_accepted: typing.Optional[int] = 0,
            limit_subscription_approve: typing.Optional[int] = None,
            created_at: typing. Optional[datetime] = None,
            updated_at: typing.Optional[datetime] = None,
            deleted: typing.Optional[bool] = False,
            **kwargs
    ):
        self.id = str(id or uuid.uuid4())
        self.request_handle_type = request_handle_type
        self.channel_id = channel_id
        self.tg_channel_id = tg_channel_id
        self.status = status
        self.schedule_task_id = schedule_task_id
        self.scheduled_at = scheduled_at
        self.finished_at = finished_at
        self.created_at = created_at
        self.updated_at = updated_at
        self.deleted = deleted
        self.is_regular = is_regular
        self.total_accepted = total_accepted
        self.limit_subscription_approve = limit_subscription_approve

    def to_dict(self) -> dict:
        return self.__dict__

    def generate_schedule_task_id(self, force: bool = False):
        if force or (self.scheduled_at and not self.schedule_task_id):
            self.schedule_task_id = str(uuid.uuid4())

    def set_scheduled(self, date: typing.Optional[datetime.datetime] = None) -> dict:
        self.scheduled_at = date or datetime.datetime.now(ZoneInfo('UTC'))
        self.status = BulkRequestStatusChoices.SCHEDULED
        self.finished_at = None
        return {
            "status": self.status,
            "scheduled_at": self.scheduled_at,
            "finished_at": self.finished_at
        }


def check_media_group_data_exists(message: Message | CreativePost | GreetingPost | CaptchaPost | MailingPost) -> bool:
    return getattr(message, "media_group_data", None) and len(message.media_group_data) > 1


def convert_message_to_class(
        message: types.Message
) -> Media:
    # ToDo refactor to separate methods
    if message.media_group_id is not None and (media_group_data := getattr(message, "media_group_data", False)):
        media = Media()
        media.media_group_data = [asdict(_) for _ in media_group_data]
        # first media stored in file id also
        media.file_id = media_group_data[0].file_id
        media.file_unique_id = media_group_data[0].file_unique_id
        media.format = MediaFormat.media_group
        media.text = message.md_text
        return media
    elif message.photo is not None:
        media = Media()
        media.file_id = message.photo[-1].file_id
        media.file_unique_id = message.photo[-1].file_unique_id
        media.format = MediaFormat.photo
        media.text = message.md_text
        media.buttons_url = builder_buttons_url(message.reply_markup)
        return media
    elif message.video is not None:
        media = Media()
        media.file_id = message.video.file_id
        media.file_unique_id = message.video.file_unique_id
        media.format = MediaFormat.video
        media.text = message.md_text
        media.buttons_url = builder_buttons_url(message.reply_markup)
        return media
    elif message.animation is not None:
        media = Media()
        media.file_id = message.animation.file_id
        media.file_unique_id = message.animation.file_unique_id
        media.format = MediaFormat.animation
        media.text = message.md_text
        media.buttons_url = builder_buttons_url(message.reply_markup)
        return media
    elif message.voice is not None:
        media = Media()
        media.file_id = message.voice.file_id
        media.file_unique_id = message.voice.file_unique_id
        media.format = MediaFormat.voice
        media.text = message.md_text
        return media
    elif message.audio is not None:
        media = Media()
        media.file_id = message.audio.file_id
        media.file_unique_id = message.audio.file_unique_id
        media.format = MediaFormat.audio
        media.text = message.md_text
        return media
    elif message.sticker is not None:
        media = Media()
        media.file_id = message.sticker.file_id
        media.file_unique_id = message.sticker.file_unique_id
        media.format = MediaFormat.sticker
        media.text = message.md_text
        media.buttons_url = builder_buttons_url(message.reply_markup)
        return media
    elif message.document is not None:
        media = Media()
        media.file_id = message.document.file_id
        media.file_unique_id = message.document.file_unique_id
        media.format = MediaFormat.document
        media.text = message.md_text
        return media
    elif message.poll is not None:
        poll = Media()
        poll.text = message.poll.question
        poll.format = MediaFormat.poll
        poll.options = [item.text for item in message.poll.options]
        return poll
    elif message.text is not None:
        msg = Media()
        msg.format = MediaFormat.text
        msg.text = message.md_text
        msg.buttons_url = builder_buttons_url(message.reply_markup)
        return msg
    elif message.contact is not None:
        con = Media()
        con.format = MediaFormat.contact
        con.first_name = message.contact.first_name
        con.last_name = message.contact.last_name
        con.phone_number = message.contact.phone_number
        con.vcard = message.contact.vcard
        return con
    else:
        msg = Media()
        msg.format = MediaFormat.undefined
        return msg


@dataclass
class MediaGroupDTO:
    content_type: str
    file_id: str
    file_unique_id: str
    initial_file_id: str = None
    initial_file_unique_id: str = None
    has_spoiler: bool = False
    text: str = None
    water_mark_data: typing.Optional[dict] = None

    def reset_to_initial(self):
        self.file_id = self.initial_file_id
        self.file_unique_id = self.file_unique_id
        self.water_mark_data = None


def builder_buttons_url(reply_markup: InlineKeyboardMarkup):
    data_buttons = []
    if reply_markup:
        for buttons in reply_markup.inline_keyboard:
            data_buttons.append([f'{item.text} - {item.url}' for item in buttons])

        inner_strings = [' | '.join(inner_list) for inner_list in data_buttons]
        data = ';'.join(inner_strings)
        return data
    else:
        return ""


def get_timezones_by_offset(offset):
    timezones = []
    for tz_name in available_timezones():
        tz = ZoneInfo(tz_name)
        current_offset = tz.utcoffset(datetime.datetime.now(settings.DEFAULT_TIMEZONE)).total_seconds() / 3600
        if current_offset == offset:
            timezones.append(tz_name)

    timezones = [s for s in timezones if "/" in s]
    timezones = [s for s in timezones if not s.startswith("Etc")]
    timezones = [s for s in timezones if not s.startswith("Europe/Kyiv")]
    return timezones[:45]


def wrapper_buttons(buttons: str) -> list[str] | str:
    with suppress(Exception):
        if len(buttons) > 0:
            json_buttons = buttons
            data = json_buttons.split(';')
            return data
        else:
            return ''
    return ''


def collect_media_group(messages: typing.List[Message]) -> Message:
    core_message = messages[0]
    # Allow custom assign
    core_message.model_config["frozen"] = False
    media_group_data = []
    if len(messages) > 1:
        for message in messages:
            file_id, file_unique_id = collect_file_id(message)
            media_group_data.append(MediaGroupDTO(content_type=message.content_type,
                                                  file_id=file_id, initial_file_id=file_id,
                                                  file_unique_id=file_unique_id, initial_file_unique_id=file_unique_id,
                                                  has_spoiler=False))
    core_message.media_group_data = media_group_data
    return core_message


def collect_file_id(message: Message) -> typing.Tuple[str, str]:
    file_id, file_unique_id = "", ""
    if message.content_type == InputMediaType.AUDIO:
        file_id, file_unique_id = message.audio.file_id, message.audio.file_unique_id
    elif message.content_type == InputMediaType.PHOTO:
        file_id, file_unique_id = message.photo[-1].file_id, message.photo[-1].file_unique_id
    elif message.content_type == InputMediaType.VIDEO:
        file_id, file_unique_id = message.video.file_id, message.video.file_unique_id
    elif message.content_type == InputMediaType.DOCUMENT:
        file_id, file_unique_id = message.document.file_id, message.document.file_unique_id
    elif message.content_type == InputMediaType.ANIMATION:
        file_id, file_unique_id = message.animation.file_id, message.animation.file_unique_id
    return file_id, file_unique_id


async def custom_answer_message(
        bot: Bot,
        state: FSMContext,
        message: types.Message,
        reply_markup: InlineKeyboardMarkup,
        post: CreativePost | CaptchaPost | GreetingPost | MailingPost = None,
        disable_web_preview: bool = False,
        parse_mode: str = ParseMode.HTML.value,
        skip_album: bool = False
):
    # allow assign
    c_message = convert_message_to_class(message) if post is None else post

    if c_message.media_group_data and check_media_group_data_exists(c_message):
        await answer_media_group_handler(
            bot=bot,
            state=state,
            message=message,
            post=post,
            parse_mode=parse_mode
        )
        if skip_album:
            return
        return await message.answer(
            text=BaseMessages.what_to_do_with_album.value,
            reply_markup=reply_markup,
            disable_web_page_preview=disable_web_preview,
            parse_mode=parse_mode,
        )
    elif c_message.format == MediaFormat.photo:
        return await message.answer_photo(
            photo=c_message.file_id,
            caption=c_message.text,
            reply_markup=reply_markup,
            has_spoiler=post.has_spoiler,
            parse_mode=parse_mode
        )
    elif c_message.format == MediaFormat.video:
        return await message.answer_video(
            video=c_message.file_id,
            caption=c_message.text,
            reply_markup=reply_markup,
            has_spoiler=post.has_spoiler,
            parse_mode=parse_mode
        )
    elif c_message.format == MediaFormat.animation:
        return await message.answer_animation(
            animation=c_message.file_id,
            caption=c_message.text,
            reply_markup=reply_markup,
            has_spoiler=post.has_spoiler,
            parse_mode=parse_mode
        )
    elif c_message.format == MediaFormat.voice:
        return await message.answer_voice(
            voice=c_message.file_id,
            caption=c_message.text,
            reply_markup=reply_markup,
            parse_mode=parse_mode
        )
    elif c_message.format == MediaFormat.audio:
        return await message.answer_audio(
            audio=c_message.file_id,
            caption=c_message.text,
            reply_markup=reply_markup,
            parse_mode=parse_mode
        )
    elif c_message.format == MediaFormat.sticker:
        return await message.answer_sticker(
            sticker=c_message.file_id,
            caption=c_message.text,
            reply_markup=reply_markup,
            parse_mode=parse_mode
        )
    elif c_message.format == MediaFormat.document:
        return await message.answer_document(
            document=c_message.file_id,
            caption=c_message.text,
            reply_markup=reply_markup,
            parse_mode=parse_mode
        )
    elif c_message.format == MediaFormat.poll:
        return await message.answer_poll(
            question=c_message.text,
            options=c_message.options,
            reply_markup=reply_markup,
            parse_mode=parse_mode
        )
    elif c_message.format == MediaFormat.contact:
        return await message.answer_contact(
            phone_number=c_message.phone_number,
            first_name=c_message.first_name,
            last_name=c_message.last_name,
            vcard=c_message.vcard,
            reply_markup=reply_markup,
            disable_web_page_preview=True,
            parse_mode=parse_mode
        )
    elif c_message.format == MediaFormat.text:
        return await message.answer(
            text=c_message.text,
            reply_markup=reply_markup,
            disable_web_page_preview=disable_web_preview,
            parse_mode=parse_mode,
        )
    else:
        return await message.answer(
            text=MediaFormat.undefined,
            reply_markup=None,
            disable_web_page_preview=True,
            parse_mode=parse_mode
        )


async def answer_media_group_handler(
        bot: Bot,
        state: FSMContext,
        message: types.Message,
        post: CreativePost = None,
        parse_mode: str = ParseMode.HTML.value,
        keep_in_state: bool = True
) -> dict[typing.Any, tuple[tuple[str, str], str]] | list[tuple[tuple[str, str], str]]:
    media_group_messages_ids = {}
    if post.media_group_data and check_media_group_data_exists(post) and post.format == MediaFormat.media_group:
        async with ChatActionSender.upload_photo(bot=bot, chat_id=message.chat.id):
            media = media_answer_builder(post=post, parse_mode=parse_mode)
            media_group_messages = await message.answer_media_group(media=media.build())

            # assign media_group_messages_ids attribute
            media_group_messages_ids = {}
            for idx, media_group_message in enumerate(media_group_messages):
                file_id = post.media_group_data[idx].get("file_id", "")
                file_id = file_id if not isinstance(file_id, BufferedInputFile) else ""
                # file_id, file_unique_id, file_id_initial
                media_group_messages_ids[media_group_message.message_id] = (
                    *collect_file_id(media_group_message),
                    file_id
                )
            if keep_in_state:
                await state.update_data(
                    {
                        f"{post.system_id}_media_group_messages_ids": media_group_messages_ids,
                        "revealing_message": list(media_group_messages_ids.keys())
                    }
                )
    return media_group_messages_ids


def media_answer_builder(post: CreativePost, parse_mode) -> MediaGroupBuilder:
    params = {}
    if post.text:
        params["caption"] = post.text
    media = MediaGroupBuilder(**params)
    media_group_data: typing.List[dict] = post.media_group_data
    for idx, item in enumerate(media_group_data):
        item = MediaGroupDTO(**item)
        if idx == 0 and item.text:
            media.caption = item.text
        if item.file_id:
            media.add(
                type=item.content_type,
                media=item.file_id,
                parse_mode=parse_mode,
                caption=item.text,
                has_spoiler=item.has_spoiler
            )
    return media


async def clear_media_group_or_default_message(
        bot: Bot,
        data: dict,
        post_system_id: str = None,
        msg_id: str | int = None,
        chat_id: str | int = None
):
    if msg_id is None and post_system_id:
        media_group_messages_ids = data.get(f"{post_system_id}_media_group_messages_ids", {})
        with suppress(Exception):
            if media_group_messages_ids.keys():
                await bot.delete_messages(chat_id=chat_id, message_ids=list(media_group_messages_ids.keys()))
    elif isinstance(msg_id, list):
        if msg_id:
            with suppress(Exception):
                await bot.delete_messages(chat_id=chat_id, message_ids=msg_id)
    else:
        with suppress(Exception):
            await bot.delete_message(chat_id=chat_id, message_id=msg_id)


def md_hidden_link(image_url) -> str:
    return "[​]({url})".format(url=image_url)


def get_link_name(link, names):
    # first item only
    name = names[0][3] if names else ""
    text = f"[{len(names)}] {name}({link})"[:100] if name else f"[{len(names)}] {link[:100]}"
    return text


def find_urls(input_string):
    url_pattern = r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+'
    return re.findall(url_pattern, input_string)


def search_link(links, target):
    link = None
    names = None
    for k, v in links.items():
        if str(xxhash.xxh64(k).hexdigest()) == target:
            link = k
            names = v
            break
    return link, names


def validate_url_buttons(data: str):
    pattern = r"(.+?)\s{1,}-\s{1,}(https?:[\/][\/]\S+)"
    matches = re.findall(pattern, data)
    data_buttons = []

    if matches:
        for text, link in matches:
            link = link.replace('\\', '')
            if text.startswith(" |"):
                data_buttons[len(data_buttons) - 1] += f"{text} - {link}"
            else:
                data_buttons.append(f"{text.strip()} - {link}")
    else:
        raise ValueError('Error')
    return data_buttons


def validate_keyboard(data: str):
    pattern = r".+?(?=\n|$)"
    matches = re.findall(pattern, data)
    data_buttons = []

    if matches:
        for text in matches:
            if text.startswith(" |"):
                data_buttons[len(data_buttons) - 1] += f"{text}"
            else:
                data_buttons.append(f"{text.strip()}")
    else:
        raise ValueError('Error')
    return data_buttons


def get_id_or_channel_name_from_message(message: Message) -> tuple[int, bool] | tuple[tuple[int, bool] | str, bool]:
    """Get id from forwarder message or return channel name from text."""
    channel_name = None
    if message.forward_origin:
        if message.forward_origin.type == MessageOriginType.CHANNEL:
            return message.forward_origin.chat.id, True
        elif message.forward_origin.type == MessageOriginType.CHAT:
            return message.forward_origin.sender_chat.id, True
    else:
        channel_name = detect_username(text=message.text)
    return channel_name, False


async def get_chat_from_bot(bot, channel_id) -> typing.Optional[Chat]:
    try:
        chat = await bot.get_chat(channel_id)
        return chat
    except Exception as e:
        print(e)
        return None


def detect_username(text: str) -> str:
    pattern = r'(?:(?:https?://)?(?:t(?:elegram)?\.me|telegram\.me)/)?([\+\-\w]{4,})$'
    match = re.search(pattern, text)
    username = ""
    if match:
        username = match.group(1)
    return username


async def media_spoiler_handler(bot, data, message, chat_id, post, reply_markup):
    if post.format != MediaFormat.media_group:
        from core.main.media_group import rebuild_media_from_message
        new_media = rebuild_media_from_message(message=message, post=post)
        with suppress(Exception):
            await message.edit_media(
                media=new_media,
                reply_markup=reply_markup
            )
    else:
        updated_data = []
        media_group_messages_ids = list(data.get(f"{post.system_id}_media_group_messages_ids", {}).keys())
        media_group_messages_ids.sort()
        for idx, media_group in enumerate(post.media_group_data):
            media_group = MediaGroupDTO(**media_group)
            media_group.has_spoiler = post.has_spoiler
            updated_data.append(asdict(media_group))
            message_id = media_group_messages_ids[idx]
            if message_id:
                from core.main.media_group import rebuild_media_from_data
                new_media = rebuild_media_from_data(
                    media_group,
                    post.parse_mode
                )
                if idx == 0 and not media_group.text:
                    new_media.caption = post.text
                with suppress(Exception):
                    await bot.edit_message_media(
                        media=new_media,
                        message_id=message_id,
                        chat_id=chat_id
                    )
        await message.edit_reply_markup(
            reply_markup=reply_markup
        )
        post.initial_media_group_data = updated_data
        post.media_group_data = updated_data
    return post


def convert_time_human_readable(seconds: int):
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    remaining_seconds = seconds % 60
    if hours > 0:
        if minutes > 0:
            return str(hours) + BaseMessages.mini_h.value + ' ' + str(minutes) + BaseMessages.mini_m.value
        return str(hours) + BaseMessages.mini_h.value
    if minutes > 0:
        if remaining_seconds > 0:
            return str(minutes) + BaseMessages.mini_m.value + ' ' + str(remaining_seconds) + BaseMessages.mini_s.value
        return str(minutes) + BaseMessages.mini_m.value
    if seconds <= 0:
        return '➖'

    return str(seconds) + BaseMessages.mini_s.value


def schedule_validate_time(text: str) -> str:
    pattern = re.compile(r'(\d{1,2}[!#]?)(?:[:. ]?(\d{1,2}[!#]?))?')

    match = pattern.match(text)
    if match:
        groups = match.groups()
        time_str = f"{groups[0].zfill(2)}:{groups[1].zfill(2)}" if groups[1] else f"{groups[0].zfill(2)}:00"

        index_cleaning = time_str.find("!")
        index_pending_requests = time_str.find("#")

        if index_cleaning != -1:
            modified_string = time_str[:index_cleaning] + time_str[index_cleaning + 1:] + '!'
        elif index_pending_requests != -1:
            modified_string = time_str[:index_pending_requests] + time_str[index_pending_requests + 1:] + '#'
        else:
            modified_string = time_str

        datetime_str = f"{modified_string}"
        check_str = datetime_str
        check_str = check_str.replace('!', '')
        check_str = check_str.replace('#', '')

        datetime.datetime.strptime(check_str, '%H:%M')

        return datetime_str
    else:
        raise Exception()


def validate_time(input_time: str):
    pattern = re.compile(r'(\d+)\s*([smhсмчхг]*)')

    matches = re.findall(pattern, input_time)
    seconds = 0
    minutes = 0
    hours = 0
    if matches:
        for v, w in matches:
            v = int(v.strip())
            w = w.strip()
            if w == 'h' or w == 'ч' or w == 'г':
                hours += v
            elif w == 'm' or w == 'м' or w == 'х':
                minutes += v
            else:
                seconds += v

    total_seconds = (hours * 3600) + (minutes * 60) + seconds

    return total_seconds


def convert_schedule_to_buttons(action, schedule: str) -> list[types.InlineKeyboardButton]:
    splits_times = schedule.split(', ')
    time_buttons = []
    for i, time in enumerate(splits_times):
        if len(time) > 0:
            index_cleaning = time.find("!")
            index_pending_requests = time.find("#")

            if index_cleaning != -1:
                modified_string = time.replace('!', '')
                modified_string = '🧹 ' + modified_string
            elif index_pending_requests != -1:
                modified_string = time.replace('#', '')
                modified_string = '🔖 ' + modified_string
            else:
                modified_string = '📢 ' + time

            from core.main.callback_buttons import BotCD
            time_buttons.append(types.InlineKeyboardButton(text=modified_string, callback_data=BotCD(
                action=action,
                index=i
            ).pack()))

    return time_buttons


def get_validate_schedule(data: dict, value: str) -> str:
    if data is None:
        return ''

    return data.get(str(value), '')


def convert_to_time(time_string):
    time_string = time_string.replace('!', '')
    time_string = time_string.replace('#', '')
    return datetime.datetime.strptime(time_string, '%H:%M').time()


def convert_to_time_str(time_str):
    pattern = re.compile(r'(\d{2}:\d{2})')
    match = pattern.search(time_str)
    return match.group() if match else ''


def set_new_sort_time_schedule(schedule_text: dict, weekday: int, new_time: list[str]) -> dict:
    if schedule_text is None:
        schedule_text = {}

    existing_times = schedule_text.get(str(weekday), '')
    old_list = existing_times.split(', ') if len(existing_times) > 0 else []
    times_list = old_list + new_time
    sorted_times = sorted(times_list, key=convert_to_time)
    schedule_text[str(weekday)] = ', '.join(sorted_times)
    return schedule_text


def convert_to_human_readable(schedule_text: dict):
    schedule_text = dict(sorted(schedule_text.items()))
    schedule_str = "\n".join(
        f"{HumanReadableAbbrData().days[int(key)].value}: {value}" for key, value in schedule_text.items())

    return schedule_str


@dataclass
class IndexGreetingTypeMapper:
    index_from_db_names = {
        GreetingEnums.after_request: _("После подачи"),
        GreetingEnums.repeat_request: _("Повторная подача"),
        GreetingEnums.after_joined: _("После вступления"),
        GreetingEnums.goodbye: _("Прощание"),
        GreetingEnums.auto_answer: _("Автоответ")
    }
    index_from_db_smiles = {
        GreetingEnums.after_request: "▶️",
        GreetingEnums.repeat_request: "⏩️",
        GreetingEnums.after_joined: "⏺️",
        GreetingEnums.goodbye: "⏹️",
        GreetingEnums.auto_answer: "🈁"
    }
    index_greeting_type_from_db = {
        GreetingEnums.after_request: 0,
        GreetingEnums.repeat_request: 1,
        GreetingEnums.after_joined: 2,
        GreetingEnums.goodbye: 3,
        GreetingEnums.auto_answer: 4
    }
    index_greeting_type_to_db = {v: k for k, v in index_greeting_type_from_db.items()}


@dataclass
class IndexCleaningStatusMapper:
    index_from_db_smiles = {
        CleaningStatusChoices.SUCCESS: "☑️",
        CleaningStatusChoices.RUNNING: "🔸",
        CleaningStatusChoices.SCHEDULED: "🔘",
        CleaningStatusChoices.STOPPED: "♦️",
        CleaningStatusChoices.FAILED: "⚠️",
    }
    index_cleaning_type_from_db = {
        CleaningStatusChoices.SUCCESS: 0,
        CleaningStatusChoices.RUNNING: 1,
        CleaningStatusChoices.SCHEDULED: 2,
        CleaningStatusChoices.STOPPED: 3,
        CleaningStatusChoices.FAILED: 4,
    }


@dataclass
class IndexMailingStatusMapper:
    index_from_db_smiles = {
        MailingStatusChoices.SUCCESS: "☑️",
        MailingStatusChoices.RUNNING: "🔸",
        MailingStatusChoices.SCHEDULED: "🔘",
        MailingStatusChoices.STOPPED: "♦️",
        MailingStatusChoices.FAILED: "⚠️"
    }
    index_mailing_type_from_db = {
        MailingStatusChoices.SUCCESS: 0,
        MailingStatusChoices.RUNNING: 1,
        MailingStatusChoices.SCHEDULED: 2,
        MailingStatusChoices.STOPPED: 3,
        MailingStatusChoices.FAILED: 4
    }


@dataclass
class IndexMediaFormatMapper:
    index_from_db_smiles = {
        MediaFormat.photo: "🖼",
        MediaFormat.video: "🎥",
        MediaFormat.text: "✉️",
        MediaFormat.media_group: "📒"
    }
    index_mailing_type_from_db = {
        MediaFormat.photo: 0,
        MediaFormat.video: 1,
        MediaFormat.text: 2,
        MediaFormat.media_group: 3
    }


@dataclass
class IndexCleaningTypeMapper:
    index_from_db_smiles = {
        CleaningEnums.global_cleaning: _("Глобальная"),
        CleaningEnums.only_mailings: _("Только рассылка"),
        CleaningEnums.only_greetings: _("Только приветствия")
    }
    index_cleaning_type_from_db = {
        CleaningEnums.global_cleaning: 0,
        CleaningEnums.only_mailings: 1,
        CleaningEnums.only_greetings: 2
    }


@dataclass
class IndexScheduleTimeTypeMapper:
    index_from_db_names = {
        ScheduleTimeEnums.mailing: _("Рассылка"),
        ScheduleTimeEnums.cleaning: _("Чистка"),
        ScheduleTimeEnums.pending_requests: _("Прием заявок")
    }

    index_schedule_time_type_from_db = {
        ScheduleTimeEnums.mailing: 0,
        ScheduleTimeEnums.cleaning: 1,
        ScheduleTimeEnums.pending_requests: 2
    }


@dataclass
class IndexAutoAcceptTypeMapper:
    index_from_db_names = {
        AutoAcceptEnums.off: _("Выключен"),
        AutoAcceptEnums.after_request: _("После заявки"),
        AutoAcceptEnums.after_captcha: _("После капчи"),
        AutoAcceptEnums.delay: _("С задержкой"),
        AutoAcceptEnums.decline_all: _("Отклонять всех")
    }
    index_auto_accept_type_from_db = {
        AutoAcceptEnums.off: 0,
        AutoAcceptEnums.after_request: 1,
        AutoAcceptEnums.after_captcha: 2,
        AutoAcceptEnums.delay: 3,
        AutoAcceptEnums.decline_all: 4
    }
    index_auto_accept_type_to_db = {v: k for k, v in index_auto_accept_type_from_db.items()}


class HumanReadableAbbrData:
    days = [_("Пн"), _("Вт"), _("Ср"), _("Чт"), _("Пт"), _("Сб"), _("Вс")]


class HumanReadableData:
    days = [_("Понедельник"), _("Вторник"), _("Среда"), _("Четверг"), _("Пятница"), _("Суббота"), _("Воскресенье")]


class HumanReadableDeclensionData:
    days = [_("Понедельник"), _("Вторник"), _("Среду"), _("Четверг"), _("Пятницу"), _("Субботу"), _("Воскресенье")]


def get_count_regular_accept_tasks(regular_accept_task_times: dict):
    if regular_accept_task_times is None or not regular_accept_task_times:
        return 0

    count_task_times = 0
    for key, value in regular_accept_task_times.items():
        split_times = value.split(', ')
        count_task_times += len(split_times)

    return count_task_times


def get_regular_accept_task_dates(regular_accept_task_times: dict) -> str:
    if regular_accept_task_times is None or not regular_accept_task_times:
        return '➖'

    result = ''
    sorted_dict = dict(sorted(regular_accept_task_times.items(), key=lambda x: int(x[0])))
    for key, value in sorted_dict.items():
        day_text = HumanReadableData().days[int(key)].lower()
        result += '\n' + '<b>' + day_text + ', ' + value + '</b>'

    return result


def exist_time_regular_accept_task(
        regular_accept_task_times: dict,
        new_time: datetime.datetime,
        regular_weekday: int
) -> bool:
    if regular_accept_task_times is None or not regular_accept_task_times:
        return False

    day_times = regular_accept_task_times.get(str(regular_weekday), '')

    if not day_times:
        return False

    split_times = day_times.split(', ')
    for time in split_times:
        current_datetime = datetime.datetime.strptime(time, '%H:%M')
        if current_datetime == new_time:
            return True

    return False


async def handle_file_id_proxy(post, exists_post, bot: Bot):
    if post.file_id:
        substring_to_check = "digitaloceanspaces"
        if substring_to_check in post.file_id:
            return

    if post.file_id and (not exists_post or exists_post.file_id != post.file_id):
        new_path = await upload_media_from_bot(
            bot=bot,
            file_id=post.file_id
        )
        post.file_id = new_path

    if post.media_group_data and (not exists_post or exists_post.media_group_data != post.media_group_data):
        new_data = []
        for media_group_data in post.media_group_data:
            mg_dto = MediaGroupDTO(**media_group_data) if isinstance(media_group_data, dict) else media_group_data
            new_path = await upload_media_from_bot(
                bot=bot,
                file_id=mg_dto.file_id
            )
            mg_dto.file_id = new_path
            new_data.append(asdict(mg_dto))
        post.media_group_data = new_data


def init_bot_greetings_from_dict(greetings) -> dict[str, list]:
    for key, values in greetings.items():
        greetings[key] = [GreetingPost(**value) for value in values]
    return greetings


async def set_bot_greetings_cache(
    bot_id,
    greetings: list[BaseGreeting | BaseGreetingWithChain] | tuple[BaseGreeting | BaseGreetingWithChain],
    redis_storage: RedisCacheRepository
) -> dict:
    from core.child.tools import DateTimeEncoder

    if not greetings:
        await redis_storage.delete(RedisCacheKeys.bot_greetings.format(bot_id=bot_id))
        return {}

    groupby_greetings = defaultdict(lambda: defaultdict(list))
    already_seen = {}
    for greeting in greetings:
        chain_link = _GREETING_DEFAULT_OBJ
        if isinstance(greeting, BaseGreetingWithChain) and greeting.chain is not None:
            if not greeting.chain.links:
                continue
            chain_link = '|||'.join(greeting.chain.links)
        if already_seen.get(chain_link) is None or already_seen.get(chain_link) == greeting.chain_id:
            groupby_greetings[chain_link][greeting.greeting_type].append(greeting.model_dump())
            already_seen[chain_link] = greeting.chain_id

    # Sorting and reshaping the data in the Python dictionary
    redis_data = {}
    for chain_link, greeting_types in groupby_greetings.items():
        sorted_greetings = {}
        for greeting_type, greeting_list in greeting_types.items():
            sorted_greetings[greeting_type] = sorted(greeting_list, key=lambda x: x["order_id"])
        groupby_greetings[chain_link] = sorted_greetings
        redis_data[chain_link] = json.dumps(sorted_greetings, cls=DateTimeEncoder)

    if redis_data:
        pipe = await redis_storage.get_async_pipeline()
        await pipe.delete(RedisCacheKeys.bot_greetings.format(bot_id=bot_id))
        await pipe.hset(name=RedisCacheKeys.bot_greetings.format(bot_id=bot_id), mapping=redis_data)
        await pipe.execute()

    return groupby_greetings


@dataclass
class BotActionTypeMapper:
    actions_names = {
        UsersStateActions.ANALYZE: _("Анализ"),
        UsersStateActions.CLEANING: _("Чистка"),
        UsersStateActions.MAILING: _("Рассылка"),
        UsersStateActions.ADMIN_MAILING: _("Рассылка"),
        UsersStateActions.BULK_ACCEPT: _("Массовый прием заявок"),
        UsersStateActions.BULK_DECLINE: _("Массовое отклонение заявок"),
        UsersStateActions.BULK_EXPIRE: _("Обнуление показателий заявок"),
        UsersStateActions.BULK_COLLECT_STATS: _("Проверка вступивших"),
    }
    cleaning_names = {
        CleaningEnums.global_cleaning: _("Глобальная"),
        CleaningEnums.only_greetings: _("Только приветствия"),
        CleaningEnums.only_mailings: _("Только рассылку"),
    }
    bulk_request_names = {
        RequestsHandleTypeChoices.APPROVE_ALL: _("Принять всех"),
        RequestsHandleTypeChoices.DECLINE_ALL: _("Отклонить всех"),
        RequestsHandleTypeChoices.COLLECT_STATS: _("Проверить вступивших"),
        RequestsHandleTypeChoices.EXPIRE: _("Обнулить показатели")
    }
    regular_cleaning_names = {
        True: _("Регулярный"),
        False: _("Обычный"),
    }
    bot_sub_types = {
        BotSubscriptionTypes.FREE: "Free",
        BotSubscriptionTypes.PRIME: "🔸Prime",
        BotSubscriptionTypes.PRIME_PRO: "🔸Prime.Pro",
        BotSubscriptionTypes.PRIME_BUSINESS: "🔸Prime.Business",
    }


def get_count_greetings(json_greetings: str):
    greetings_list = [GreetingPost(**json.loads(json_str)) for json_str in json_greetings]

    return len(greetings_list)


def get_dates_posts(date: datetime.datetime, timezone='Europe/Kyiv'):
    start_date = date.replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
        tzinfo=ZoneInfo(timezone)
    )
    end_date = start_date + datetime.timedelta(days=1)

    start_date = start_date.astimezone(ZoneInfo('UTC'))
    end_date = end_date.astimezone(ZoneInfo('UTC'))

    return start_date, end_date


def get_cleaning_history(cleanings: tuple[BaseCleaning, ...], tz_info: str) -> str:
    if len(cleanings) <= 0:
        return ''

    cleanings_text = ''

    for cleaning in cleanings:
        represent_date = cleaning.scheduled_at.replace(tzinfo=ZoneInfo('UTC')).astimezone(
            ZoneInfo(tz_info)
        ).strftime('%H:%M')
        pic_status = IndexCleaningStatusMapper.index_from_db_smiles.get(
                cleaning.status,
                IndexCleaningStatusMapper.index_from_db_smiles[CleaningStatusChoices.SCHEDULED]
            )
        pic_cleaning_type = IndexCleaningTypeMapper.index_from_db_smiles.get(
                cleaning.cleaning_type,
                IndexCleaningTypeMapper.index_from_db_smiles[CleaningEnums.global_cleaning].lower()
            ).lower()
        cleanings_text += '\n' + pic_status + ' ' + represent_date + ' | ' + pic_cleaning_type

    return cleanings_text


def get_mailing_history(mailings: tuple[BaseMailing, ...], tz_info: str) -> str:
    if len(mailings) <= 0:
        return ''

    mailings_text = ''

    for mailing in mailings:
        represent_date = mailing.scheduled_at.replace(tzinfo=ZoneInfo('UTC')).astimezone(
            ZoneInfo(tz_info)
        ).strftime('%H:%M')

        pic_status = IndexMailingStatusMapper.index_from_db_smiles.get(
            mailing.status,
            IndexMailingStatusMapper.index_from_db_smiles[MailingStatusChoices.SCHEDULED]
        )
        pic_format = IndexMediaFormatMapper.index_from_db_smiles.get(
            mailing.format,
            IndexMediaFormatMapper.index_from_db_smiles[MediaFormat.photo]
        )
        text_modified = mailing.text
        if len(text_modified) > 0:
            soup = BeautifulSoup(text_modified, 'html.parser')
            text_modified = soup.get_text()
            text_modified = text_modified.replace("\u200b", "")

        pic_text = ' | ' + text_modified[:15] if len(text_modified) > 0 else ''

        mailings_text += '\n' + pic_status + ' ' + represent_date + ' | ' + pic_format + pic_text

    return mailings_text


def get_mailing_scheduled_buttons(
        mailings: tuple[BaseMailing, ...],
        tz_info: str,
        user_locale: str,
        format_time: str = 'HH:mm'
) -> dict:
    if len(mailings) <= 0:
        return {}

    mailings_dict = {}

    for mailing in mailings:
        represent_date = mailing.scheduled_at.replace(tzinfo=ZoneInfo('UTC')).astimezone(
            ZoneInfo(tz_info)
        )

        represent_date = f"{format_datetime(represent_date, format=format_time, locale=Locale(user_locale))}"
        pic_status = IndexMailingStatusMapper.index_from_db_smiles.get(
            mailing.status,
            IndexMailingStatusMapper.index_from_db_smiles[MailingStatusChoices.SCHEDULED]
        )
        pic_format = IndexMediaFormatMapper.index_from_db_smiles.get(
            mailing.format,
            IndexMediaFormatMapper.index_from_db_smiles[MediaFormat.photo]
        )
        text_modified = mailing.text
        if len(text_modified) > 0:
            soup = BeautifulSoup(text_modified, 'html.parser')
            text_modified = soup.get_text()
            text_modified = text_modified.replace("\u200b", "")

        pic_text = ' | ' + text_modified[:15] if len(text_modified) > 0 else ''

        mailings_dict[str(mailing.id)] = pic_status + ' ' + represent_date + ' | ' + pic_format + pic_text

    return mailings_dict


def get_cleaning_scheduled_buttons(
        cleanings: tuple[BaseCleaning, ...],
        tz_info: str,
        user_locale: str,
        format_time: str = 'HH:mm'
) -> dict:
    if len(cleanings) <= 0:
        return {}

    cleanings_dict = {}

    for cleaning in cleanings:
        represent_date = cleaning.scheduled_at.replace(tzinfo=ZoneInfo('UTC')).astimezone(
            ZoneInfo(tz_info)
        )
        represent_date = f"{format_datetime(represent_date, format=format_time, locale=Locale(user_locale))}"
        pic_status = IndexCleaningStatusMapper.index_from_db_smiles.get(
                cleaning.status,
                IndexCleaningStatusMapper.index_from_db_smiles[CleaningStatusChoices.SCHEDULED]
            )
        pic_cleaning_type = IndexCleaningTypeMapper.index_from_db_smiles.get(
                cleaning.cleaning_type,
                IndexCleaningTypeMapper.index_from_db_smiles[CleaningEnums.global_cleaning].lower()
            ).lower()
        cleanings_dict[str(cleaning.id)] = pic_status + ' ' + represent_date + ' | ' + pic_cleaning_type

    return cleanings_dict


def get_bulk_request_scheduled_buttons(
        bulk_requests: tuple[BaseBulkRequest, ...],
        tz_info: str,
        user_locale: str,
        format_time: str = 'HH:mm'
) -> dict:
    if len(bulk_requests) <= 0:
        return {}

    bulk_requests_dict = {}

    for bulk_request in bulk_requests:
        represent_date = bulk_request.scheduled_at.replace(tzinfo=ZoneInfo('UTC')).astimezone(
            ZoneInfo(tz_info)
        )
        represent_date = f"{format_datetime(represent_date, format=format_time, locale=Locale(user_locale))}"
        pic_status = IndexCleaningStatusMapper.index_from_db_smiles.get(
                bulk_request.status,
                IndexCleaningStatusMapper.index_from_db_smiles[CleaningStatusChoices.SCHEDULED]
            )
        bulk_requests_dict[str(bulk_request.id)] = pic_status + ' ' + represent_date

    return bulk_requests_dict


def chunkify(
    in_list: typing.Union[typing.List[str], typing.Set[str]],
    chunk_size: int
) -> typing.Iterator[list[str | int]]:
    in_list = iter(in_list)
    return iter(lambda: list(itertools.islice(in_list, chunk_size)), [])


class TimeConverterBuilder:
    def __init__(self, time_dict, default_timezone, target_timezone):
        self.time_dict = time_dict
        self.default_timezone = default_timezone
        self.target_timezone = target_timezone

    def convert_time(self, weekday, time_str) -> tuple[int, str]:
        try:
            converted_time = datetime.datetime.strptime(time_str, '%H:%M')
            current_datetime = datetime.datetime.now(tz=self.default_timezone).replace(
                hour=converted_time.hour,
                minute=converted_time.minute,
                second=0,
                microsecond=0
            )
            days_until_target = (weekday - current_datetime.weekday() + 7) % 7
            next_occurrence = current_datetime + datetime.timedelta(days=days_until_target)
            next_occurrence_tz = next_occurrence.astimezone(tz=self.target_timezone)

            return next_occurrence_tz.weekday(), next_occurrence_tz.strftime('%H:%M')

        except ValueError:
            return "Invalid time format"

    def build(self):
        converted_times = {}
        if self.time_dict:
            for weekday, time_str in self.time_dict.items():
                time_split = time_str.split(', ')
                for time_ in time_split:
                    index_cleaning = time_.find("!")
                    index_pending_requests = time_.find("#")

                    if index_cleaning != -1:
                        extra = '!'
                    elif index_pending_requests != -1:
                        extra = '#'
                    else:
                        extra = ''

                    time_ = time_.replace('!', '')
                    time_ = time_.replace('#', '')

                    new_weekday, converted_time = self.convert_time(int(weekday), time_)
                    if len(converted_times.get(str(new_weekday), '')) > 0:
                        converted_times[str(new_weekday)] += ', ' + converted_time + extra
                    else:
                        converted_times[str(new_weekday)] = converted_time + extra

        return converted_times


def remove_line_schedule(schedule_text: dict, weekday: str) -> dict:
    schedule_text.pop(str(weekday))
    return schedule_text


def get_closest_regular_date_from_dict(data: dict) -> datetime.datetime:
    weekday_times = {int(k): [tuple(map(int, v_time.split(":"))) for v_time in v.split(", ")] for k, v in data.items()}
    now = datetime.datetime.now(ZoneInfo('UTC'))
    next_closest_time = None
    for weekday, times in weekday_times.items():
        for i in range(2):  # Check for this week and next week
            for time in times:
                days_to_wait = (weekday - now.weekday() + 7) % 7  # Add 7 to avoid negative numbers
                if i == 1 or (i == 0 and time < (now.hour, now.minute) and days_to_wait == 0):
                    days_to_wait += 7
                dt = now + datetime.timedelta(days=days_to_wait)
                dt = dt.replace(hour=time[0], minute=time[1], second=0, microsecond=0)

                if dt >= now:
                    next_closest_time = min(next_closest_time, dt) if next_closest_time else dt
    return next_closest_time


async def get_closest_date(
        schedule_dict: dict,
        schedule_time_type: ScheduleTimeEnums,
        bot_id: str,
        session,
        fields: list,
        datenow: datetime.datetime,
        timezone: str
) -> datetime:
    builder = TimeConverterBuilder(
        schedule_dict,
        default_timezone=ZoneInfo('UTC'),
        target_timezone=ZoneInfo(timezone)
    )
    schedule_dict = builder.build()
    from application.services.query.cleaning.get_cleaning import GetAllCleaningByBotIdQuery
    cleanings = await GetAllCleaningByBotIdQuery().get_all_scheduled_specific_fields(
        bot_id=str(bot_id),
        session=session,
        fields=fields
    )
    from application.services.query.mailings.get_mailings import GetAllMailingByBotIdQuery
    mailings = await GetAllMailingByBotIdQuery().get_all_scheduled_specific_fields(
        bot_id=str(bot_id),
        session=session,
        fields=fields
    )
    from application.services.query.bulk_requests.get_bulk_requests import GetAllBulkRequestsByBotIdQuery
    bulk_requests = await GetAllBulkRequestsByBotIdQuery().get_all_scheduled_specific_fields(
        bot_id=str(bot_id),
        session=session,
        fields=fields
    )

    cleanings_times = [cleaning.scheduled_at.astimezone(ZoneInfo(timezone)) for cleaning in cleanings]
    mailings_times = [mailing.scheduled_at.astimezone(ZoneInfo(timezone)) for mailing in mailings]
    bulk_requests_times = [bulk_request.scheduled_at.astimezone(ZoneInfo(timezone)) for bulk_request in bulk_requests]

    common_times = cleanings_times + mailings_times + bulk_requests_times

    schedule_text = get_clean_time_schedule(all_drafted_times=common_times, schedule_text=schedule_dict)
    schedule_text = get_current_schedule_time_type(schedule_text=schedule_text, schedule_time_type=schedule_time_type)
    closest_datetime = find_closest_date(schedule_text=schedule_text, now=datenow)
    if closest_datetime is None:
        return None

    closest_datetime = closest_datetime.replace(second=0, microsecond=0)
    return closest_datetime


def get_current_schedule_time_type(schedule_text: dict, schedule_time_type: ScheduleTimeEnums) -> dict:
    if schedule_text is None:
        return {}

    if schedule_time_type == ScheduleTimeEnums.cleaning:
        extra_symbol = '!'
    elif schedule_time_type == ScheduleTimeEnums.pending_requests:
        extra_symbol = '#'
    else:
        extra_symbol = ''

    new_schedule = {}
    for key, value in schedule_text.items():
        time_split = value.split(', ')
        times = []
        for time_ in time_split:
            if extra_symbol in time_:
                times.append(time_)

        if len(times) > 0:
            new_schedule[str(key)] = ', '.join(times)

    return new_schedule


def get_clean_time_schedule(all_drafted_times: list[datetime.datetime], schedule_text: dict) -> dict:
    if schedule_text is None:
        return None

    for drafted_time in all_drafted_times:
        current_time = drafted_time.time()
        current_time = current_time.replace(second=0, microsecond=0)
        current_weekday = drafted_time.weekday()
        schedule = schedule_text.get(str(current_weekday), '')
        if len(schedule) > 0:
            times = schedule.split(', ')
            times = sorted(times, key=convert_to_time_str)
            times = [time for time in times if
                     datetime.datetime.strptime(time.replace('!', '').replace('#', ''), "%H:%M").time() != current_time]

            if len(times) > 0:
                schedule_text[str(current_weekday)] = ', '.join(times)
            else:
                schedule_text.pop(str(current_weekday))

    return schedule_text


def find_closest_date(schedule_text: dict, now: datetime.datetime) -> datetime.datetime:
    if schedule_text is None:
        return None

    current_time = now.time()
    current_weekday = now.weekday()
    closest = None
    keys = list(schedule_text.keys())
    min_difference = float('inf')

    schedule = schedule_text.get(str(current_weekday), '')
    if len(schedule) > 0:
        times = schedule.split(', ')
        times = [element.replace('!', '').replace('#', '') for element in times]
        times = sorted(times, key=convert_to_time)
        times = [datetime.datetime.strptime(time_str, "%H:%M").time() for time_str in times]
        for time in times:
            if current_time < time:
                date = now.replace(hour=time.hour, minute=time.minute)
                return date

        keys = [x for x in keys if x != str(current_weekday)]

    for weekday in keys:
        difference = (int(weekday) - current_weekday) % 7
        if difference < min_difference:
            min_difference = difference
            closest = weekday

    if closest:
        times = schedule_text[str(closest)].split(', ')
        times = [element.replace('!', '').replace('#', '') for element in times]
        times = sorted(times, key=convert_to_time)
        times = [datetime.datetime.strptime(time_str, "%H:%M").time() for time_str in times]
        for time in times:
            date = now.replace(hour=time.hour, minute=time.minute)
            days_until_target = (int(closest) - current_weekday) % 7
            next_target_date = date + datetime.timedelta(days=days_until_target)
            return next_target_date

    if len(schedule) > 0:
        times = schedule.split(', ')
        times = [element.replace('!', '').replace('#', '') for element in times]
        times = sorted(times, key=convert_to_time)
        times = [datetime.datetime.strptime(time_str, "%H:%M").time() for time_str in times]
        for time in times:
            date = now.replace(hour=time.hour, minute=time.minute)
            next_target_date = date + datetime.timedelta(days=7)
            return next_target_date

    return None


async def delete_posting_bot_keys(bot_id, redis_storage):
    await redis_storage.delete_for_pattern(
        PostingRedisCacheKeys.settings.format(bot_id=bot_id, channel_id='*'),
    )
    await redis_storage.delete_for_pattern(
        PostingRedisCacheKeys.greeting.format(bot_id=bot_id, channel_id='*'),
    )
    await redis_storage.delete_for_pattern(
        PostingRedisCacheKeys.channel_stats.format(bot_id=bot_id, channel_id='*'),
    )


async def delete_store_bot_keys(bot_id, redis_storage):
    await redis_storage.delete_for_pattern(
        StoreRedisCacheKeys.settings.format(bot_id=bot_id, channel_id='*'),
    )
    await redis_storage.delete_for_pattern(
        StoreRedisCacheKeys.bot_stats.format(bot_id=bot_id),
    )
    await redis_storage.delete_for_pattern(
        StoreRedisCacheKeys.bot_stats_lock.format(bot_id=bot_id),
    )
    await redis_storage.delete_for_pattern(
        StoreRedisCacheKeys.bot_settings.format(bot_id=bot_id),
    )
    await redis_storage.delete_for_pattern(
        StoreRedisCacheKeys.bot_active_global_task_state.format(bot_id=bot_id, task_id='*'),
    )


def convert_progress_to_smile(current_task_state: dict) -> str:
    total_expected = current_task_state.get("total_expected", 0)
    total_processed = current_task_state.get("total_processed", 0)
    try:
        value = (int(total_processed) / int(total_expected)) * 100
    except Exception as e:
        value = 0
    s = '■'
    f = '□'
    result = ''
    counter = 10
    i = 0
    while i < 10:
        if counter <= value:
            result += s
        else:
            result += f

        counter += 10
        i += 1
    return result


def is_valid_email(email):
    pattern = r'^[\w.-]+@([\w-]+\.)+[\w-]{2,63}$'
    return re.match(pattern, email) is not None
