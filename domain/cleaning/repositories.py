import datetime
import typing
import uuid

from sqlalchemy import delete, select, and_, extract
from domain.base.repositories import BaseRepository
from infrastructure.persistence import Base, Cleaning, CleaningStatusChoices


class CleaningRepository(BaseRepository):
    async def delete(
        self,
        session,
        *,
        table: Base,
        cleaning_id: str,
        bot_id: str,
    ) -> bool:
        try:
            await session.execute(self.query_active_records(delete(table).where(
                table.id == cleaning_id, table.bot_id == bot_id)
            ))
            await session.commit()
        except Exception:
            await session.rollback()
        return True

    async def get_all_by_date(
            self,
            session,
            *,
            table: typing.Type[Cleaning],
            start_date: datetime.datetime,
            end_date: datetime.datetime,
            bot_ids: typing.List[typing.Union[uuid.UUID, str]],
            limit: typing.Optional[int] = None
    ) -> typing.Optional[Base]:
        query = select(table).where(
            and_(
                table.scheduled_at >= start_date,
                table.scheduled_at < end_date,
                table.bot_id.in_(bot_ids)
            )
        ).order_by(table.scheduled_at.asc())
        if limit:
            query = query.limit(limit)
        result = await session.scalars(
            self.query_active_records(query))
        return result

    async def get_scheduled_by_date(
            self,
            session,
            *,
            table: typing.Type[Base],
            start_date: datetime.datetime,
            end_date: datetime.datetime,
            bot_ids: typing.List[typing.Union[uuid.UUID, str]],
            limit: typing.Optional[int] = None
    ) -> typing.Optional[Base]:
        query = select(table).where(
            and_(
                table.scheduled_at >= start_date,
                table.scheduled_at < end_date,
                table.status == CleaningStatusChoices.SCHEDULED,
                table.bot_id.in_(bot_ids)
            )
        ).order_by(table.scheduled_at.asc())
        if limit:
            query = query.limit(limit)
        result = await session.scalars(
            self.query_active_records(query))
        return result

    async def get_cleanings_within_time_range(
            self,
            session,
            *,
            table: Base,
            time_threshold: datetime
    ) -> typing.Optional[Base]:
        running_records_query = select(table).where(
            and_(
                table.scheduled_at > time_threshold,
                table.status == CleaningStatusChoices.RUNNING
            )
        )
        running_records = await session.scalars(self.query_active_records(running_records_query))
        success_records_query = select(table).where(
            and_(
                table.scheduled_at > time_threshold,
                table.status == CleaningStatusChoices.SUCCESS,
                table.finished_at != None
            )
        )
        success_records_query = await session.scalars(self.query_active_records(success_records_query))
        if not running_records.first() and not success_records_query.first():
            query = select(table).where(
                and_(
                    extract('year', table.finished_at) == time_threshold.year,
                    extract('month', table.finished_at) == time_threshold.month,
                    extract('day', table.finished_at) == time_threshold.day,
                    extract('hour', table.finished_at) == time_threshold.hour,
                    table.finished_at != None,
                    table.status == CleaningStatusChoices.SUCCESS
                )
            )
            result = await session.scalars(self.query_active_records(query))
            return result.all() if result else []
        else:
            return []

    async def get_all_scheduled_specific_fields(
            self,
            session,
            *,
            table: typing.Type[Cleaning],
            bot_id: typing.Union[uuid.UUID, str],
            specific_fields: list
    ) -> typing.Optional[Base]:
        to_select = [getattr(table, column) for column in specific_fields]
        result = await session.execute(
            self.query_active_records(select(*to_select).where(
                and_(
                    table.status == CleaningStatusChoices.SCHEDULED,
                    table.bot_id == str(bot_id)
                )
            ))
        )
        return result

    async def get_all_scheduled(
            self,
            session,
            *,
            table: typing.Type[Cleaning],
            bot_id: typing.Union[uuid.UUID, str]
    ) -> typing.Optional[Base]:
        query = select(table).where(
            and_(
                table.status == CleaningStatusChoices.SCHEDULED,
                table.bot_id == str(bot_id)
            )
        ).order_by(table.scheduled_at.asc())
        result = await session.scalars(
            self.query_active_records(query))
        return result
