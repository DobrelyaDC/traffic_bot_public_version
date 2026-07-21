from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    String, func, JSON, Integer, ForeignKey, Enum, ARRAY
)
from sqlalchemy.orm import relationship

from .base import Base, CreatedUpdatedAtMixin, DeletedMixin
from .enums import (
    BotSubscriptionTypes,
    UsersStateActions,
    RegularCleaningEnums,
    CleaningEnums,
    NotificationEnums,
    AutoAcceptEnums
)


class BotSettings(Base, CreatedUpdatedAtMixin, DeletedMixin):
    __tablename__ = 'bot_settings'

    id = Column(String, primary_key=True)
    global_bot_task_action_id = Column(String, nullable=True)
    bot_task_action_type = Column(
        Enum(UsersStateActions, name='bot_task_action_type'),
        nullable=True
    )
    # for track last analyze
    last_bot_analyze_action_date = Column(DateTime(timezone=True), nullable=True)
    regular_cleaning_hour = Column(String(5), nullable=True)
    regular_cleaning_minute = Column(String(5), nullable=True)
    regular_cleaning_type = Column(
        Enum(RegularCleaningEnums, name='bot_settings_regular_cleaning_type'),
        nullable=True
    )
    cleaning_type = Column(
        Enum(CleaningEnums, name='cleaning_type_enum'),
        default=CleaningEnums.global_cleaning,
        nullable=True
    )
    last_cleaning_datetime = Column(DateTime(timezone=True), nullable=True)
    cleaning_first_run_datetime = Column(DateTime(timezone=True), nullable=True)

    bot_id = Column(String, unique=True, index=True)
    safe_mode = Column(Boolean(), default=True)
    timezone = Column(String, nullable=True, default='Europe/Kyiv')
    notification = Column(JSON, nullable=True, default={
        NotificationEnums.last_mailing: True,
        NotificationEnums.last_cleaning: True,
        NotificationEnums.geo_lang: True,
        NotificationEnums.subscription: True,
        NotificationEnums.cleaning: True,
        NotificationEnums.end_purchase: True,
        NotificationEnums.count_greetings: True,
        NotificationEnums.count_creatives: True
    })
    subscribe_until = Column(DateTime(timezone=True), nullable=True)
    first_subscribe = Column(Boolean, default=True)
    schedule = Column(Boolean, default=False)
    schedule_data = Column(JSON, nullable=True, default={})
    subscription_type = Column(
        Enum(BotSubscriptionTypes, name='bot_subscription_type'),
        default=BotSubscriptionTypes.FREE
    )


class ChannelSettings(Base, CreatedUpdatedAtMixin, DeletedMixin):
    __tablename__ = 'channel_settings'

    id = Column(String, primary_key=True)
    invite_link = Column(String, nullable=True)
    count_subscription = Column(Integer, nullable=True)
    editors = Column(String, nullable=True)
    limit_subscription_approve = Column(Integer, nullable=True)
    auto_accept_type = Column(
        Enum(AutoAcceptEnums, name='auto_accept_type'),
        default=AutoAcceptEnums.off,
        nullable=True
    )
    delay_approve_request = Column(Integer, nullable=True)
    approve_business_hours = Column(ARRAY(String), nullable=True)
    regular_accept_task_times = Column(JSON, nullable=True, default={})

    channel_id = Column(String, ForeignKey("channels.id", ondelete="CASCADE"), index=True)
    channel = relationship("Channel", back_populates="settings", single_parent=True)
