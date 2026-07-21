import datetime
import typing
import uuid

from sqlalchemy.orm import selectinload

from domain.base.repositories import BaseRepository
from infrastructure.persistence import Base, ChannelSettings
from sqlalchemy import delete, func, select, update, text


class ChannelSettingsRepository(BaseRepository):
    async def update_specific_fields(
            self,
            session,
            *,
            id_: typing.Union[uuid.UUID, str],
            table: Base,
            data: dict,
            key: str = 'channel_id'
    ) -> typing.Tuple[bool, typing.Optional[Base]]:
        return await super().update_specific_fields(
            session=session,
            id_=id_,
            table=table,
            data=data,
            key=key
        )

    async def get_all_by_ids(
            self,
            session,
            *,
            table: typing.Type[ChannelSettings],
            ids_: typing.List[typing.Union[uuid.UUID, str]],
            key: str = 'channel_id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(select(table).where(getattr(table, key).in_(ids_)))
        )
        return result

    async def delete(
        self,
        session,
        *,
        table: Base,
        setting_id: str,
        channel_id: str,
    ) -> bool:
        try:
            await session.execute(self.query_active_records(delete(table).where(
                table.id == setting_id, table.channel_id == channel_id)
            ))
            await session.commit()
        except Exception:
            await session.rollback()
        return True

    async def collect_bulk_request_tasks_to_execute(
            self,
            session,
            now
    ):
        current_weekday = now.weekday()
        current_hour = now.hour
        current_minute = now.minute
        stmt = self.query_active_records(select(ChannelSettings).filter(
            text(f"(regular_accept_task_times->>:weekday)::text ILIKE :current_time")).params(
            weekday=str(current_weekday),
            current_time=f"%{str(current_hour).zfill(2)}:{str(current_minute).zfill(2)}%")
        ).options(selectinload(ChannelSettings.channel)).with_for_update()
        result = await session.execute(stmt)
        return result.scalars().all()
