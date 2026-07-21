from sqlalchemy import (
    DECIMAL,
    JSON,
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    func
)
from sqlalchemy.orm import relationship

from .base import SharedBase
from .enums import OrderStatusChoices, PaymentSystemChoices, EntityTypeChoices


class Order(SharedBase):
    __tablename__ = "orders"

    id = Column(String, primary_key=True)
    transaction_id = Column(String, index=True)

    user_id = Column(String, index=True)
    total_price = Column(DECIMAL(precision=18, scale=2), nullable=True, default=None)
    discount_percent = Column(Integer, nullable=True)
    status = Column(Enum(OrderStatusChoices, name='order_status_enum'), default=OrderStatusChoices.CREATED)
    payment_system = Column(
        Enum(PaymentSystemChoices, name='payment_system_enum'),
        nullable=True, default=None
    )
    items_data = Column(JSON, nullable=True, default=None)
    extend_days = Column(Integer, nullable=True, default=None)
    payment_data = Column(JSON, nullable=True, default=None)

    paid_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())
    deleted = Column(Boolean(), default=False)
    entity_type = Column(Enum(EntityTypeChoices, name='entity_type_enum'), default=EntityTypeChoices.POSTING)

    bot_id = Column(String, ForeignKey("bots.id"))
    bot = relationship("Bot", back_populates="orders")
