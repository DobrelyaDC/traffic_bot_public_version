import typing
from dataclasses import dataclass
from datetime import datetime, timedelta, time
from typing import Type
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from core_settings import settings
from domain.base.models import CreatedUpdatedAtModel, DeletedModel
from domain.cleaning import CleaningEnums, RegularCleaningEnums
from domain.settings.enums import BotSubscriptionTypes, NotificationEnums, HANDLE_ALL_MAILING_USERS
from domain.users_state.enums import UsersStateActions


class BaseBotSettingsModel(BaseModel):
    id: UUID

    class Config:
        from_attributes = True

    @classmethod
    def factory(cls, id_: UUID | str, **data):
        return cls(id=id_, **data)

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()


class BaseBotSettings(BaseBotSettingsModel, CreatedUpdatedAtModel, DeletedModel):
    id: typing.Optional[UUID | str] = None
    bot_id: typing.Optional[UUID | str] = None
    global_bot_task_action_id: typing.Optional[UUID | str] = None
    last_bot_analyze_action_date: typing.Optional[datetime] = None
    bot_task_action_type: typing.Optional[UsersStateActions] = None
    safe_mode: typing.Optional[bool] = True
    timezone: typing.Optional[str] = "Europe/Kyiv"
    notification: typing.Optional[dict] = {
        NotificationEnums.last_mailing: True,
        NotificationEnums.last_cleaning: True,
        NotificationEnums.geo_lang: True,
        NotificationEnums.subscription: True,
        NotificationEnums.cleaning: True,
        NotificationEnums.end_purchase: True,
        NotificationEnums.count_greetings: True,
        NotificationEnums.count_creatives: True
    }
    subscribe_until: typing.Optional[datetime] = None
    first_subscribe: typing.Optional[bool] = True
    subscription_type: typing.Optional[BotSubscriptionTypes] = BotSubscriptionTypes.FREE
    regular_cleaning_hour: typing.Optional[str] = None
    regular_cleaning_minute: typing.Optional[str] = None
    regular_cleaning_type: typing.Optional[RegularCleaningEnums] = None
    cleaning_type: typing.Optional[CleaningEnums] = CleaningEnums.global_cleaning
    last_cleaning_datetime: typing.Optional[datetime] = None
    cleaning_first_run_datetime: typing.Optional[datetime] = None
    schedule: typing.Optional[bool] = False
    schedule_data: typing.Optional[dict] = {}

    class Config:
        from_attributes = True

    def set_last_bot_analyze_action_date(self):
        self.last_bot_analyze_action_date = datetime.now(ZoneInfo('UTC'))

    def set_global_bot_task_action_id(
        self,
        bot_task_action_type: typing.Optional[UsersStateActions] = None,
        new_task_id: typing.Optional[str] = None
    ):
        self.global_bot_task_action_id = new_task_id
        self.bot_task_action_type = bot_task_action_type
        return {
            "global_bot_task_action_id": self.global_bot_task_action_id,
            "bot_task_action_type": self.bot_task_action_type
        }

    def set_new_notifications(self, key: typing.Optional[str]):
        self.notification[key] = not self.notification[key]
        return {
            "notification": self.notification
        }

    def toggle_safe_mode(self):
        self.safe_mode = not self.safe_mode
        return {
            "safe_mode": self.safe_mode
        }

    def set_regular_cleaning(
        self,
        regular_cleaning_hour,
        regular_cleaning_minute,
        regular_cleaning_type,
        cleaning_type
    ):
        now = datetime.now(ZoneInfo('UTC'))
        self.regular_cleaning_hour = str(regular_cleaning_hour)
        self.regular_cleaning_minute = str(regular_cleaning_minute)
        self.regular_cleaning_type = regular_cleaning_type
        self.cleaning_type = cleaning_type
        self.last_cleaning_datetime = None
        current_time = time(hour=regular_cleaning_hour, minute=regular_cleaning_minute)
        if now.time() >= current_time:
            target_date = now.date() + timedelta(days=1)
        else:
            target_date = now.date()

        self.cleaning_first_run_datetime = datetime.combine(
            target_date,
            current_time,
            tzinfo=ZoneInfo('UTC')
        )
        return {
            "regular_cleaning_hour": self.regular_cleaning_hour,
            "regular_cleaning_minute": self.regular_cleaning_minute,
            "regular_cleaning_type": self.regular_cleaning_type,
            "cleaning_type": self.cleaning_type,
            "last_cleaning_datetime": self.last_cleaning_datetime,
            "cleaning_first_run_datetime": self.cleaning_first_run_datetime
        }

    def clear_regular_cleaning(self):
        self.regular_cleaning_hour = None
        self.regular_cleaning_minute = None
        self.regular_cleaning_type = None
        self.last_cleaning_datetime = None
        self.cleaning_first_run_datetime = None
        return {
            "regular_cleaning_hour": self.regular_cleaning_hour,
            "regular_cleaning_minute": self.regular_cleaning_minute,
            "regular_cleaning_type": self.regular_cleaning_type,
            "last_cleaning_datetime": self.last_cleaning_datetime,
            "cleaning_first_run_datetime": self.cleaning_first_run_datetime
        }

    def set_timezone(self, timezone: typing.Optional[str]):
        self.timezone = timezone
        return {
            "timezone": self.timezone
        }

    def set_first_subscribe(self):
        self.subscribe_until = datetime.now(ZoneInfo('UTC')) + timedelta(
            days=settings.FREE_SUBSCRIBE_DAYS
        )
        self.subscription_type = BotSubscriptionTypes.PRIME_BUSINESS

    def set_subscribe(self, target: datetime, subscription_type: BotSubscriptionTypes):
        self.subscribe_until = target
        self.subscription_type = subscription_type
        self.first_subscribe = False


class CreateBotSettings(BaseBotSettings):
    id: str


class UpdateBotSettings(BaseBotSettings):
    id: str


@dataclass
class FreeSubscription:
    allowed_mailing_users: int = 25_000
    price_thirty_days: int = 0
    price_ninety_days: int = 0
    greetings_count: int = 10
    dynamic_attributes: bool = True
    auto_accept_joins: bool = True
    build_in_cleaning_mailing: bool = True
    cleaning: bool = False
    branches: bool = False
    copy_mailing: bool = False
    copy_cleaning: bool = False
    copy_greeting: bool = True
    off_captcha: bool = False
    bot_analyze: bool = False
    auto_cleaning_delay: bool = False
    add_admins: bool = False
    unload_users: bool = False
    is_free: bool = True


@dataclass
class PrimeSubscription(FreeSubscription):
    allowed_mailing_users = 25_000
    discount_amount: int = 20
    price_thirty_days: int = 500
    price_ninety_days: int = round(price_thirty_days * 3 * (1 - discount_amount / 100))
    cleaning: bool = True
    copy_mailing: bool = True
    copy_cleaning: bool = True
    copy_greeting: bool = True
    off_captcha: bool = True
    bot_analyze: bool = True
    auto_cleaning_delay: bool = True
    is_free: bool = False


@dataclass
class PrimeProSubscription(PrimeSubscription):
    allowed_mailing_users = 50_000
    discount_amount: int = 20
    price_thirty_days: int = 1500
    price_ninety_days: int = round(price_thirty_days * 3 * (1 - discount_amount / 100))
    add_admins: bool = True
    branches: bool = True
    is_free: bool = False


@dataclass
class PrimeBusinessSubscription(PrimeProSubscription):
    allowed_mailing_users = HANDLE_ALL_MAILING_USERS
    discount_amount: int = 20
    price_thirty_days: int = 3000
    price_ninety_days: int = round(price_thirty_days * 3 * (1 - discount_amount / 100))
    unload_users: bool = True
    is_free: bool = False


SubscriptionType = Type[
    typing.Union[
        FreeSubscription,
        PrimeSubscription,
        PrimeProSubscription,
        PrimeBusinessSubscription
    ]
]


def get_subscription_allowance(
    subscription_type: BotSubscriptionTypes
) -> SubscriptionType:
    return {
        BotSubscriptionTypes.FREE: FreeSubscription,
        BotSubscriptionTypes.PRIME: PrimeSubscription,
        BotSubscriptionTypes.PRIME_PRO: PrimeProSubscription,
        BotSubscriptionTypes.PRIME_BUSINESS: PrimeBusinessSubscription,
    }.get(subscription_type, FreeSubscription)


def get_subscription_price(
    subscription_type: SubscriptionType,
    days: int
) -> int:
    if days == 30:
        return subscription_type.price_thirty_days

    if days == 90:
        return subscription_type.price_ninety_days
