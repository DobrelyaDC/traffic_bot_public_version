from datetime import datetime
from typing import Optional
from uuid import UUID
from zoneinfo import ZoneInfo

from domain.orders.enums import OrderStatusChoices, PaymentSystemChoices, EntityTypeChoices
from pydantic import BaseModel


class BaseOrderModel(BaseModel):
    id: UUID | str

    class Config:
        from_attributes = True

    @classmethod
    def factory(cls, id_: UUID, **data):
        return cls(id=id_, **data)

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()


class BaseOrder(BaseOrderModel):
    id: UUID | str
    transaction_id: Optional[str] = None
    user_id: str
    bot_id: str
    total_price: Optional[float] = None
    discount_percent: Optional[int] = None
    extend_days: Optional[int] = None
    status: OrderStatusChoices = OrderStatusChoices.CREATED
    payment_system: Optional[PaymentSystemChoices] = None
    items_data: Optional[dict | list] = None
    payment_data: Optional[dict | list] = None
    paid_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    entity_type: EntityTypeChoices = EntityTypeChoices.POSTING

    def set_failed(self, payment_system: PaymentSystemChoices, transaction_id: str, payment_data: dict):
        self.status = OrderStatusChoices.FAILED
        self.transaction_id = transaction_id
        self.payment_system = payment_system
        self.payment_data = payment_data
        self.updated_at = datetime.now(ZoneInfo('UTC'))

    def set_success(self, payment_system: PaymentSystemChoices, transaction_id: str, payment_data: dict):
        self.status = OrderStatusChoices.PAID
        self.payment_system = payment_system
        self.transaction_id = transaction_id
        self.paid_at = datetime.now(ZoneInfo('UTC'))
        self.updated_at = datetime.now(ZoneInfo('UTC'))
        self.payment_data = payment_data

    def is_created(self):
        return self.status == OrderStatusChoices.CREATED


class CreateOrder(BaseOrder):
    pass


class UpdateOrder(BaseOrder):
    pass
