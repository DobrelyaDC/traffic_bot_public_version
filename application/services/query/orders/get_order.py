import typing
from uuid import UUID

from domain.orders.models import BaseOrder
from domain.orders.repositories import OrderRepository
from infrastructure.persistence.orders import Order
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseOrderQuery


class GetOrderByIdQuery(BaseOrderQuery):
    def __init__(self):
        super().__init__()
        self.repository = OrderRepository()

    async def handle(
            self,
            *,
            id_: typing.Union[str, UUID],
            session: AsyncSession
    ) -> typing.Optional[BaseOrder]:
        order = await self.repository.get_by_key(
            session=session,
            id_=id_,
            table=Order
        )
        if not order:
            return None
        return BaseOrder.model_validate(order)
