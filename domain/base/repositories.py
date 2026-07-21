import datetime
import typing
import uuid
from zoneinfo import ZoneInfo

from domain.base.enums import BaseStatusChoices
from infrastructure.persistence.base import Base
from sqlalchemy import select, update, func, and_, desc


class BaseRepository:
    skip_filter_deleted = False

    def query_active_records(self, query):
        if self.skip_filter_deleted:
            return query
        return query.filter_by(deleted=False)

    def generate_id(self) -> uuid.UUID:
        return uuid.uuid4()

    async def get_by_key(
            self,
            session,
            *,
            table: Base,
            id_: typing.Union[uuid.UUID, str],
            key: str = 'id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(select(table).where(getattr(table, key) == str(id_)))
        )
        result = result.one_or_none()
        return result

    async def get_by_key_with_deleted(
            self,
            session,
            *,
            table: Base,
            id_: typing.Union[uuid.UUID, str],
            key: str = 'id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            select(table).where(getattr(table, key) == str(id_))
        )
        result = result.one_or_none()
        return result

    async def get_all_by_key(
            self,
            session,
            *,
            table: Base,
            id_: typing.Union[uuid.UUID, str],
            key: str = 'id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(self.query_active_records(select(table).where(getattr(table, key) == str(id_)).order_by(
            table.created_at.asc())
        ))
        return result

    async def create(
            self,
            session,
            *,
            table: Base,
    ) -> typing.Optional[Base]:
        try:
            session.add(table)
            await session.commit()
        except Exception as e:
            print(e)
            await session.rollback()
            return None
        return table

    async def update(
            self,
            session,
            *,
            table: Base,
    ) -> typing.Optional[Base]:
        try:
            await session.merge(table)
            await session.commit()
        except Exception:
            await session.rollback()
        return table

    async def get_all(
            self,
            session,
            *,
            table: Base
    ) -> typing.Optional[Base]:
        result = await session.scalars(self.query_active_records(select(table).order_by(table.id.asc())))
        return result

    async def update_specific_fields(
            self,
            session,
            *,
            id_: typing.Union[uuid.UUID, str],
            table: Base,
            data: dict,
            key: str = 'bot_id',
            handle_deleted: bool = True
    ) -> typing.Tuple[bool, typing.Optional[Base]]:
        try:
            q = update(table).where(
                getattr(table, key) == str(id_)
            ).values(**data)
            if handle_deleted:
                q = self.query_active_records(q)
            await session.execute(q)
            await session.commit()
        except Exception as e:
            print(f"Update failed with {e}")
            await session.rollback()
            return False, None
        return True, table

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

    async def get_latest_success(
            self,
            session,
            *,
            table: Base,
            ids_: typing.List[typing.Union[uuid.UUID, str]],
            key: str = 'id'
    ) -> typing.Optional[Base]:
        query = select(table).where(
            and_(
                getattr(table, key).in_(ids_),
                table.finished_at != None,
                table.status == BaseStatusChoices.SUCCESS
            )
        ).order_by(desc(table.finished_at))
        result = await session.scalars(self.query_active_records(query))
        return result.first() if result else None

    async def get_latest_scheduled(
            self,
            session,
            *,
            table: Base,
            ids_: typing.List[typing.Union[uuid.UUID, str]],
            key: str = 'id'
    ) -> typing.Optional[Base]:
        now = datetime.datetime.now(tz=ZoneInfo('UTC'))
        query = select(table).where(
            and_(
                getattr(table, key).in_(ids_),
                table.finished_at == None,
                table.status == BaseStatusChoices.SCHEDULED,
                table.scheduled_at >= now
            )
        ).order_by(desc(table.scheduled_at))
        result = await session.scalars(self.query_active_records(query))
        return result.first() if result else None
