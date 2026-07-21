import json
import typing
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Type
from uuid import UUID
from zoneinfo import ZoneInfo

from babel import Locale
from babel.dates import format_datetime
from dateutil.parser import parse

from application.services.query.channels.get_channel_settings import GetSettingByIdQuery
from core.main.tools import NotificationEnums, AutoAcceptEnums, RegularCleaningEnums, CleaningEnums
from core_settings import settings
from domain.settings import BaseBotSettings, BotSubscriptionTypes, get_subscription_allowance, FreeSubscription, \
    PrimeSubscription, PrimeProSubscription, PrimeBusinessSubscription, SubscriptionType
from domain.users_state.enums import UsersStateActions
from infrastructure.services.redis_cache import RedisCacheRepository, RedisCacheKeys
from .base import ToDictMixin, get_redis_connection_storage, build_sql_all_sessions


@dataclass
class BotSettings(ToDictMixin):
    def __init__(
            self,
            id: str = None,
            bot_id: typing.Optional[UUID | str] = None,
            global_bot_task_action_id: typing.Optional[UUID | str] = None,
            bot_task_action_type: typing.Optional[UsersStateActions] = None,
            last_bot_analyze_action_date: typing.Optional[datetime] = None,
            created_at: typing.Optional[datetime] = None,
            deleted: typing.Optional[bool] = False,
            safe_mode: typing.Optional[bool] = True,
            timezone: typing.Optional[str] = "Europe/Kyiv",
            notification: typing.Optional[dict] = None,
            subscribe_until: typing.Optional[datetime] = None,
            first_subscribe: bool = True,
            subscription_type: typing.Optional[BotSubscriptionTypes] = BotSubscriptionTypes.FREE,
            regular_cleaning_hour: typing.Optional[str] = None,
            regular_cleaning_minute: typing.Optional[str] = None,
            regular_cleaning_type: typing.Optional[RegularCleaningEnums] = None,
            last_cleaning_datetime: typing.Optional[datetime] = None,
            cleaning_first_run_datetime: typing.Optional[datetime] = None,
            cleaning_type: typing.Optional[CleaningEnums] = CleaningEnums.global_cleaning,
            schedule: bool = True,
            schedule_data: typing.Optional[dict] = None,
            **kwargs
    ):
        self.id = str(id or uuid.uuid4())
        self.bot_id = bot_id
        self.global_bot_task_action_id = global_bot_task_action_id
        self.bot_task_action_type = bot_task_action_type
        self.last_bot_analyze_action_date = last_bot_analyze_action_date
        self.created_at = created_at or datetime.now(ZoneInfo('UTC'))
        self.deleted = deleted
        self.safe_mode = safe_mode
        self.timezone = timezone
        self.notification = notification or {
            NotificationEnums.last_mailing: True,
            NotificationEnums.last_cleaning: True,
            NotificationEnums.geo_lang: True,
            NotificationEnums.subscription: True,
            NotificationEnums.cleaning: True,
            NotificationEnums.end_purchase: True,
            NotificationEnums.count_greetings: True,
            NotificationEnums.count_creatives: True
        }
        self.subscribe_until = subscribe_until
        self.first_subscribe = first_subscribe
        self.subscription_type = subscription_type
        self.regular_cleaning_hour = regular_cleaning_hour
        self.regular_cleaning_minute = regular_cleaning_minute
        self.regular_cleaning_type = regular_cleaning_type
        self.cleaning_type = cleaning_type
        self.last_cleaning_datetime = last_cleaning_datetime
        self.cleaning_first_run_datetime = cleaning_first_run_datetime
        self.schedule = schedule
        self.schedule_data = schedule_data

    def toggle_variable(self, option_name):
        if hasattr(self, option_name):
            option = getattr(self, option_name)
            setattr(self, option_name, not option)
        else:
            print(f"Option {option_name} not found.")

    def set_bot_task_action(self, task_id, bot_task_action_type):
        self.global_bot_task_action_id = task_id
        self.bot_task_action_type = bot_task_action_type
        return {
            "global_bot_task_action_id": self.global_bot_task_action_id,
            "bot_task_action_type": self.bot_task_action_type
        }

    def set_bot_task_analyze_action_finished(self):
        self.global_bot_task_action_id = None
        self.bot_task_action_type = None
        self.last_bot_analyze_action_date = datetime.now(ZoneInfo('UTC'))
        return {
            "global_bot_task_action_id": self.global_bot_task_action_id,
            "last_bot_analyze_action_date": self.last_bot_analyze_action_date,
            "bot_task_action_type": self.bot_task_action_type
        }

    def set_bot_task_action_finished(self):
        self.global_bot_task_action_id = None
        self.bot_task_action_type = None
        return {
            "global_bot_task_action_id": self.global_bot_task_action_id,
            "bot_task_action_type": self.bot_task_action_type
        }

    def is_not_active_global_action(self, id_to_check: str):
        return not self.global_bot_task_action_id or (
            str(self.global_bot_task_action_id) != str(id_to_check)
        )


@dataclass
class ChannelSettings(ToDictMixin):
    def __init__(
            self,
            id: str = None,
            invite_link: typing.Optional[str] = "",
            count_subscription: typing.Optional[int] = 0,
            editors: typing.Optional[str] = "",
            limit_subscription_approve: typing.Optional[int] = 0,
            auto_accept_type: typing.Optional[AutoAcceptEnums] = AutoAcceptEnums.off,
            delay_approve_request: typing.Optional[int] = 0,
            approve_business_hours: typing.Optional[list[str]] = None,
            regular_accept_task_times: typing.Optional[dict] = None,
            **kwargs
    ):
        self.id = str(id or uuid.uuid4())
        self.invite_link = invite_link
        self.count_subscription = count_subscription
        self.editors = editors
        self.limit_subscription_approve = limit_subscription_approve
        self.auto_accept_type = auto_accept_type
        self.delay_approve_request = delay_approve_request
        self.approve_business_hours = approve_business_hours
        self.regular_accept_task_times = regular_accept_task_times

    @classmethod
    def from_json_dump(cls, json_str):
        return cls(**json.loads(json_str))

    def handle_user_request_is_off(self) -> bool:
        return self.auto_accept_type == AutoAcceptEnums.off


async def get_bot_settings_with_connections(bot_id, is_async: bool = True) -> BotSettings | None:
    from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery

    base_storage, redis_storage = get_redis_connection_storage(is_async=is_async)
    settings_dto = await redis_storage.get(RedisCacheKeys.bot_settings.format(bot_id=bot_id))
    if settings_dto.get("exists") is False:
        return
    if settings_dto:
        return BotSettings(**settings_dto)
    else:
        sessionmaker, shared_sessionmaker = build_sql_all_sessions()
        async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
            settings_from_db = await GetBotSettingsByIdQuery(redis_storage).handle(
                bot_id=bot_id,
                session=session,
                shared_session=shared_session
            )
            if settings_from_db:
                return BotSettings(**settings_from_db.model_dump())
            else:
                # Set as never exists
                await redis_storage.set(
                    RedisCacheKeys.bot_settings.format(
                        bot_id=bot_id
                    ),
                    data={"exists": False},
                    expiration=None
                )
    return None


async def update_bot_settings_in_cache(bot_id: str, bot_settings: dict, redis_storage: RedisCacheRepository):
    await redis_storage.set(
        RedisCacheKeys.bot_settings.format(bot_id=bot_id),
        data=bot_settings,
        overwrite=True
    )


async def get_formatted_last_bot_analyze_action_date(bot_settings, user_locale):
    if bot_settings.last_bot_analyze_action_date:
        date = (
            parse(bot_settings.last_bot_analyze_action_date)
            if isinstance(bot_settings.last_bot_analyze_action_date, str)
            else bot_settings.last_bot_analyze_action_date
        )
        last_bot_analyze_action_date = format_datetime(
            date,
            format='dd.MM.Y HH:mm',
            tzinfo=ZoneInfo(bot_settings.timezone),
            locale=Locale(user_locale)
        )
    else:
        last_bot_analyze_action_date = '➖'
    return last_bot_analyze_action_date


async def build_bot_settings_represent_date(
    target_date,
    target_timezone,
    user_locale,
    format='d MMMM Y'
):
    date = (
        parse(target_date)
        if isinstance(target_date, str)
        else target_date
    )
    if not date:
        date = datetime.now(ZoneInfo('UTC'))
    represent_date = date.astimezone(ZoneInfo(target_timezone) if target_timezone else settings.DEFAULT_TIMEZONE)
    represent_date_str = format_datetime(
        represent_date,
        format=format,
        locale=Locale(user_locale)
    )
    return represent_date_str, represent_date


def get_bot_subscription_status(
    bot_settings: BotSettings | BaseBotSettings
) -> typing.Optional[SubscriptionType]:
    if not bot_settings:
        return None
    now = datetime.now(ZoneInfo('UTC'))
    sub_allowance = get_subscription_allowance(
        bot_settings.subscription_type
    )
    free_sub_allowance = get_subscription_allowance(BotSubscriptionTypes.FREE)
    if bot_settings.subscription_type == BotSubscriptionTypes.FREE:
        return free_sub_allowance
    if bot_settings.subscribe_until:
        subscribe_until = (
            parse(bot_settings.subscribe_until)
            if isinstance(bot_settings.subscribe_until, str)
            else bot_settings.subscribe_until
        )
        if now <= subscribe_until:
            return sub_allowance
    return free_sub_allowance


async def get_channel_settings(bot_id, chat_id, is_async: bool = True) -> ChannelSettings | None:
    base_storage, redis_storage = get_redis_connection_storage(is_async=is_async)
    settings_dto = await redis_storage.get(RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=str(chat_id)))
    if settings_dto.get("exists") is False:
        return
    if settings_dto:
        return ChannelSettings(**settings_dto)
    else:
        sessionmaker, shared_sessionmaker = build_sql_all_sessions()
        async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
            channel_settings = await GetSettingByIdQuery(redis_storage).handle(
                tg_id_=chat_id,
                bot_id=bot_id,
                session=session,
                shared_session=shared_session
            )
            if channel_settings:
                return ChannelSettings(**channel_settings.model_dump())
            else:
                # Set as never exists
                await redis_storage.set(
                    RedisCacheKeys.settings.format(
                        bot_id=bot_id,
                        channel_id=str(chat_id)
                    ),
                    data={"exists": False},
                    expiration=None
                )
    return None
