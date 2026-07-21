from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, func, UniqueConstraint
from sqlalchemy.orm import relationship

from .base import Base, CreatedUpdatedAtMixin, DeletedMixin
from .settings import ChannelSettings
from .bulk_requests import BulkRequest


class Channel(Base, CreatedUpdatedAtMixin, DeletedMixin):
    __tablename__ = 'channels'
    __table_args__ = (
        UniqueConstraint('channel_id', 'bot_id', name='unique_bot_channel'),
    )

    id = Column(String, primary_key=True)
    title = Column(String, nullable=True)
    channel_id = Column(String, index=True)
    username = Column(String, nullable=True)

    bot_id = Column(String, index=True)
    settings = relationship(ChannelSettings, back_populates="channel", cascade="all, delete")
    bulk_requests = relationship(BulkRequest, back_populates="channel", cascade="all, delete")
