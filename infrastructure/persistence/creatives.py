from sqlalchemy import (
    ARRAY,
    JSON,
    Boolean,
    Column,
    DateTime,
    String,
    func
)

from .base import Base, CreatedUpdatedAtMixin, DeletedMixin


class Creative(Base, CreatedUpdatedAtMixin, DeletedMixin):
    __tablename__ = 'creatives'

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

    bot_id = Column(String, index=True)
    media_group_data = Column(JSON, nullable=True, default=None)
    has_spoiler = Column(Boolean, default=False)
