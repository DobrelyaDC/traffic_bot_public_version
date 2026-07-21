import typing
import uuid

from domain.base.repositories import BaseRepository
from infrastructure.persistence import Base
from sqlalchemy import and_, delete, func, select


class CreativeRepository(BaseRepository):
    async def get_count_by_list_key(
            self,
            session,
            *,
            table: Base,
            ids_: typing.List[typing.Union[uuid.UUID, str]],
            key: str = 'id'
    ) -> int:
        result = await session.execute(
            select(func.count()).where(and_(getattr(table, key).in_(ids_), table.deleted == False))
        )
        return result.scalar()

    async def delete(
        self,
        session,
        *,
        table: Base,
        creative_id: str,
        bot_id: str,
    ) -> bool:
        try:
            await session.execute(self.query_active_records(delete(table).where(
                table.id == creative_id, table.bot_id == bot_id)
            ))
            await session.commit()
        except Exception:
            await session.rollback()
        return True
