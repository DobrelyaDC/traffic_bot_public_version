import typing
import urllib.parse
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from domain.orders import OrderStatusChoices, PaymentSystemChoices, EntityTypeChoices
from domain.orders.models import CreateOrder
from domain.orders.repositories import OrderRepository
from infrastructure.persistence import Order
from infrastructure.services.payments.base import PaymentAdapterAbstract
from infrastructure.services.payments.cryptomus.cryptomus import (
    CryptomusAdapter
)
from infrastructure.services.payments.liqpay.liqpay import (
    LiqPayAdapter
)


class CreateOrderService:
    def __init__(self):
        self.repository = OrderRepository()

    async def handle(
        self, *,
        id: UUID | str,
        bot_id: str,
        transaction_id: typing.Optional[str] = None,
        user_id: str,
        total_price: typing.Optional[float] = None,
        discount_percent: typing.Optional[int] = None,
        status: OrderStatusChoices = OrderStatusChoices.CREATED,
        payment_system: PaymentSystemChoices = None,
        items_data: typing.Optional[dict | list] = None,
        payment_data: typing.Optional[dict | list] = None,
        extend_days: typing.Optional[int] = None,
        entity_type: EntityTypeChoices = EntityTypeChoices.TRAFFIC,
        session: AsyncSession
    ) -> None | bool | CreateOrder:
        model = CreateOrder(
            id=str(id or self.repository.generate_id()),
            bot_id=bot_id,
            transaction_id=transaction_id,
            user_id=user_id,
            total_price=total_price,
            discount_percent=discount_percent,
            status=status,
            payment_system=payment_system,
            items_data=items_data,
            payment_data=payment_data,
            extend_days=extend_days,
            entity_type=entity_type
        )
        result = await self.repository.create(table=Order(**model.to_orm()), session=session)
        return model if result is not None else None


class CryptomusService:
    ADAPTER: PaymentAdapterAbstract = CryptomusAdapter

    async def handle(self, total_price: str, order_id: str, username: str, discount_percent: int = 0):
        cryptomus_payment_link = await self.ADAPTER().create_payment_link(
            amount=str(total_price),
            order_id=order_id,
            url_return=f'https://t.me/{username}',
            url_success=f'https://t.me/{username}',
            discount_percent=discount_percent
        )
        return cryptomus_payment_link

    async def test_webhook(self, order_id: str):
        cryptomus_payment_link = await self.ADAPTER().test_webhook(
            data={
                "order_id": order_id,
                "currency": "USDT",
                "status": "paid",
                "network": "tron"
            }
        )
        return cryptomus_payment_link


class LiqPayService:
    ADAPTER: PaymentAdapterAbstract = LiqPayAdapter
    BASE_URL: str = "https://example.com/pay"

    async def handle(
        self,
        total_price: str | int | float,
        order_id: str,
        username: str,
        type_: str,
        chat_id: str,
        discount_percent: int = 0,
        description: str = "",
        delivery_emails: typing.List[str] = None,
        language: str = "uk",
    ):
        liqpay_link = await self.ADAPTER().create_payment_link(
            amount=total_price,
            order_id=order_id,
            url_return=f'https://t.me/{username}',
            url_success=f'https://t.me/{username}',
            discount_percent=discount_percent,
            description=description,
            delivery_emails=delivery_emails,
            language=language
        )
        params = {
            "name": description,
            "id": str(order_id).replace('-', ''),
            "type": type_,
            "amount": total_price,
            "link": liqpay_link
        }
        url_with_params = self.BASE_URL + "?" + urllib.parse.urlencode(params)
        return url_with_params
