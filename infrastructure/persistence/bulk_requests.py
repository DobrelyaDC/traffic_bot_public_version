from sqlalchemy import (
    Boolean,
    Column,
    Integer,
    String,
    Enum, DateTime, ForeignKey
)
from sqlalchemy.orm import relationship

from .base import Base, CreatedUpdatedAtMixin, DeletedMixin
from .enums import RequestsHandleTypeChoices, BulkRequestStatusChoices


class BulkRequest(Base, CreatedUpdatedAtMixin, DeletedMixin):
    __tablename__ = 'bulk_requests'

    id = Column(String, primary_key=True)

    request_handle_type = Column(
        Enum(RequestsHandleTypeChoices, name='request_handle_type_enum'),
        default=RequestsHandleTypeChoices.APPROVE_ALL,
        nullable=True
    )
    status = Column(Enum(
        BulkRequestStatusChoices, name='bulk_requests_enum'),
        default=BulkRequestStatusChoices.SCHEDULED
    )

    schedule_task_id = Column(String, nullable=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    is_regular = Column(Boolean, default=False)

    channel_id = Column(String, ForeignKey("channels.id", ondelete="CASCADE"), index=True)
    tg_channel_id = Column(String, nullable=True)
    channel = relationship("Channel", back_populates="bulk_requests")

    total_accepted = Column(Integer, default=0)
    limit_subscription_approve = Column(Integer, nullable=True)

