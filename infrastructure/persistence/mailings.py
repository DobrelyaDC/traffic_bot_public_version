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
from .enums import MailingStatusChoices, IgnoreMailingsChoices


class Mailing(Base, CreatedUpdatedAtMixin, DeletedMixin):
    __tablename__ = 'mailings'

    id = Column(String, primary_key=True)

    text = Column(String(length=7200), nullable=True)
    html_text = Column(String(length=7200), nullable=True)
    md_text = Column(String(length=7200), nullable=True)
    media_url = Column(String, nullable=True)
    file_id = Column(String, nullable=True)
    format = Column(String, nullable=True)
    options = Column(ARRAY(String), nullable=True)
    first_name = Column(String, nullable=True)
    last_name = Column(String, nullable=True)
    phone_number = Column(String, nullable=True)
    vcard = Column(String, nullable=True)
    buttons_url = Column(String, nullable=True)
    preview = Column(Boolean, default=True)
    parse_mode = Column(String, nullable=True)
    cleaning = Column(Integer, default=0)
    bot_id = Column(String, index=True)
    media_group_data = Column(JSON, nullable=True, default=None)
    has_spoiler = Column(Boolean, default=False)

    status = Column(Enum(
        MailingStatusChoices, name='mailing_status_enum'),
        default=MailingStatusChoices.SCHEDULED
    )
    schedule_task_id = Column(String, nullable=True)
    copy_mailing_bot_ids = Column(JSON, nullable=True, default=None)
    scheduled_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)


class IgnoreMailing(Base):
    __tablename__ = 'ignore_mailings'

    id = Column(String, primary_key=True)

    source_type = Column(Enum(
        IgnoreMailingsChoices, name='ignore_mailings_enum'),
    )
