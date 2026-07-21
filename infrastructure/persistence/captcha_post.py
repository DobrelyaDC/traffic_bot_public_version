from sqlalchemy import (
    ARRAY,
    JSON,
    Boolean,
    Column,
    String,
    INTEGER,
    Enum
)

from .base import Base, CreatedUpdatedAtMixin, DeletedMixin
from .enums import CaptchaEnums


class CaptchaPost(Base, CreatedUpdatedAtMixin, DeletedMixin):
    __tablename__ = 'captcha_posts'

    id = Column(String, primary_key=True)
    name = Column(String, nullable=True)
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

    bot_id = Column(String, index=True, unique=True)
    media_group_data = Column(JSON, nullable=True, default=None)

    disable_notification = Column(Boolean, default=False)
    resize_buttons = Column(Boolean, default=False)

    is_active = Column(Boolean, default=True)
    status = Column(
        Enum(CaptchaEnums, name='captcha_post_status_enum'),
        default=CaptchaEnums.before_greeting.value
    )
    # default: before message
    send_after_message_num = Column(INTEGER, nullable=True, default=None)
    has_spoiler = Column(Boolean, default=False)
    buttons_stats = Column(JSON, nullable=True)
    is_optional = Column(Boolean, default=False)
