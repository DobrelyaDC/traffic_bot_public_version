import typing
import uuid

from sqlalchemy import select

from domain.base.repositories import BaseRepository
from infrastructure.persistence import Order
from infrastructure.persistence.enums import EntityTypeChoices


class OrderRepository(BaseRepository):

    async def get_by_key(
            self,
            session,
            *,
            table: typing.Type[Order],
            id_: typing.Union[uuid.UUID, str],
            key: str = 'id'
    ) -> typing.Optional[Order]:
        result = await session.scalars(
            self.query_active_records(select(table).where(
                getattr(table, key) == str(id_),
                table.entity_type == EntityTypeChoices.TRAFFIC
            ))
        )
        result = result.one_or_none()
        return result
