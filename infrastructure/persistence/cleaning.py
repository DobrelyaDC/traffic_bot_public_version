from sqlalchemy import (
    ARRAY,
    JSON,
    Boolean,
    Column,
    Integer,
    String,
    Enum, DateTime
)

from .base import Base, CreatedUpdatedAtMixin, DeletedMixin
from .enums import MailingStatusChoices, CleaningEnums, CleaningStatusChoices


class Cleaning(Base, CreatedUpdatedAtMixin, DeletedMixin):
    __tablename__ = 'cleaning'

    id = Column(String, primary_key=True)

    cleaning_type = Column(
        Enum(CleaningEnums, name='cleaning_type_enum'),
        default=CleaningEnums.global_cleaning,
        nullable=True
    )
    bot_id = Column(String, index=True)
    status = Column(Enum(
        CleaningStatusChoices, name='cleaning_status_enum'),
        default=CleaningStatusChoices.SCHEDULED
    )
    schedule_task_id = Column(String, nullable=True)
    copy_cleaning_bot_ids = Column(JSON, nullable=True, default=None)
    scheduled_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    is_regular = Column(Boolean, default=False)
