from domain.orders import UpdateOrder
from domain.orders.repositories import OrderRepository
from infrastructure.persistence import Order
from sqlalchemy.ext.asyncio import AsyncSession


class UpdateOrderService:
    def __init__(self):
        self.repository = OrderRepository()

    async def update(
        self,
        *,
        data: dict,
        session: AsyncSession,
    ):
        order: UpdateOrder = UpdateOrder(**data)
        await self.repository.update(
            session=session,
            table=Order(**order.model_dump()),
        )
        return True
