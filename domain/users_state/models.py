import dataclasses
import datetime
import inspect
import typing
import uuid
from zoneinfo import ZoneInfo

import xxhash
from dateutil.parser import parse

from core.main.utils import human_format
from .enums import UserStatsStatusChoices


@dataclasses.dataclass
class UserStatsData:
    id: int
    is_bot: bool
    first_name: str
    last_name: typing.Optional[str] = None
    username: typing.Optional[str] = None
    language_code: typing.Optional[str] = None
    is_premium: typing.Optional[bool] = None
    added_to_attachment_menu: typing.Optional[bool] = None
    can_join_groups: typing.Optional[bool] = None
    can_read_all_group_messages: typing.Optional[bool] = None
    supports_inline_queries: typing.Optional[bool] = None

    @classmethod
    def generate_dto(cls, data: dict):
        return cls(
            id=data.get('id'),
            is_bot=data.get('is_bot', False),
            first_name=data.get('first_name'),
            last_name=data.get('last_name'),
            username=data.get('username'),
            language_code=data.get('language_code'),
            is_premium=data.get('is_premium'),
            added_to_attachment_menu=data.get('added_to_attachment_menu'),
            can_join_groups=data.get('can_join_groups'),
            can_read_all_group_messages=data.get('can_read_all_group_messages'),
            supports_inline_queries=data.get('supports_inline_queries')
        )


@dataclasses.dataclass
class UsersState:
    auto_action_id: typing.Optional[str | None] = None
    chat_id: str = ""
    bot_id: str = ""
    channel_username: str = ""
    channel_title: str = ""
    user_id: str = ""
    internal_id: str = ""
    processed_at: typing.Optional[datetime.datetime] = None
    exc_info: typing.Optional[str] = None
    action_exc_info: typing.Optional[str] = None
    status: typing.Optional[UserStatsStatusChoices] = None
    is_active: bool = True
    is_captcha_passed: bool = False
    user_data: typing.Optional[UserStatsData | dict] = None
    greetings_msg_ids: typing.List[int] = dataclasses.field(default_factory=list)
    mailing_msg_ids: typing.List[int] = dataclasses.field(default_factory=list)
    created_at: typing.Optional[datetime.datetime] = None
    is_mailing_not_active_user: bool = False

    @classmethod
    def from_dict(cls, env):
        result = {}
        for k, v in env.items():
            if k in inspect.signature(cls).parameters:
                if k == 'processed_at':
                    result[k] = parse(v) if isinstance(v, str) else v
                elif k == 'created_at':
                    result[k] = parse(v) if isinstance(v, str) else v
                elif k == 'user_data':
                    allowed_fields = {field.name: v[field.name] for field in dataclasses.fields(UserStatsData) if
                                      field.name in v}
                    result[k] = UserStatsData(**allowed_fields)
                else:
                    result[k] = v
        return cls(**result)

    def build_internal_id(self):
        self.internal_id = xxhash.xxh64(
            xxhash.xxh64(
                str(self.chat_id or uuid.uuid4().hex)
                + str(self.user_id or uuid.uuid4().hex)
            ).hexdigest()
            + str(self.bot_id or uuid.uuid4().hex)
        ).hexdigest()

    def set_progress(self):
        self.status = UserStatsStatusChoices.REQUESTED

    def set_success(self):
        self.status = UserStatsStatusChoices.SUCCESS

    def set_declined(self):
        self.status = UserStatsStatusChoices.DECLINED

    def set_failed(self, exc_info: typing.Optional[dict | str] = None):
        self.auto_action_id = None
        exc_info = self.exc_info if not self.exc_info else f"{self.exc_info} | {exc_info}"
        self.exc_info = exc_info

    def set_skipped(self):
        self.status = UserStatsStatusChoices.SKIPPED

    def set_expired(self):
        self.status = UserStatsStatusChoices.EXPIRED

    def set_is_active(self, is_active: bool = True) -> dict:
        self.is_active = is_active

    def set_is_captcha_passed(self, is_captcha_passed: bool = False):
        self.is_captcha_passed = is_captcha_passed

    def get_failed_data(self) -> dict:
        return {
            "auto_action_id": self.auto_action_id,
            "exc_info": self.exc_info
        }

    def get_success_data(self) -> dict:
        return {
            "auto_action_id": self.auto_action_id,
            "status": self.status,
        }

    def set_auto_action_id(self):
        self.auto_action_id = str(uuid.uuid4().hex)

    def is_success(self):
        return self.status in [UserStatsStatusChoices.SUCCESS, UserStatsStatusChoices.DECLINED]

    def is_failed(self):
        return self.status == UserStatsStatusChoices.FAILED

    def to_dict(self):
        data = dataclasses.asdict(self)
        if data["processed_at"] is not None and isinstance(data['processed_at'], str):
            data["processed_at"] = parse(data["processed_at"])
        if data["created_at"] is not None and isinstance(data['created_at'], str):
            data["created_at"] = parse(data["created_at"])
        return data


@dataclasses.dataclass
class UserStatsResult:
    all_users: str = '0'
    active_users: str = '0'
    percent_active_users: str = '0.0'
    inactive_users: str = '0'
    percent_inactive_users: str = '0.0'
    today_users: str = '0'
    yesterday_users: str = '0'
    week_users: str = '0'
    ua_users: str = '0'
    percent_ua_users: str = '0.0'
    ru_users: str = '0'
    percent_ru_users: str = '0.0'
    en_users: str = '0'
    percent_en_users: str = '0.0'
    other_users: str = '0'
    percent_other_users: str = '0.0'

    @classmethod
    def format_users(cls, value: str) -> str:
        try:
            number = int(value)
        except ValueError:
            return str(value)
        return human_format(number)

