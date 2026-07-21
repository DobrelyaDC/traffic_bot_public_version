import datetime
import typing
import uuid

from sqlalchemy import delete, select, and_
from domain.base.repositories import BaseRepository
from infrastructure.persistence import Base, BulkRequest, BulkRequestStatusChoices, Channel


class BulkRequestRepository(BaseRepository):
    async def delete(
        self,
        session,
        *,
        table: Base,
        bulk_request_id: str,
        channel_id: str
    ) -> bool:
        try:
            await session.execute(self.query_active_records(delete(table).where(
                table.id == bulk_request_id, table.channel_id == channel_id)
            ))
            await session.commit()
        except Exception:
            await session.rollback()
        return True

    async def get_all_scheduled_specific_fields(
            self,
            session,
            *,
            table: typing.Type[BulkRequest],
            bot_id: typing.Union[uuid.UUID, str],
            specific_fields: list
    ) -> typing.Optional[Base]:
        to_select = [getattr(table, column) for column in specific_fields]
        result = await session.execute(
            self.query_active_records(select(*to_select).join(Channel, BulkRequest.channel_id == Channel.id).where(
                and_(
                    table.status == BulkRequestStatusChoices.SCHEDULED,
                    Channel.bot_id == bot_id
                )
            ))
        )
        return result

    async def get_all_by_date(
            self,
            session,
            *,
            table: typing.Type[Base],
            start_date: datetime.datetime,
            end_date: datetime.datetime,
            channel_ids: typing.List[typing.Union[uuid.UUID, str]],
            limit: typing.Optional[int] = None
    ) -> typing.Optional[Base]:
        query = select(table).where(
            and_(
                table.scheduled_at >= start_date,
                table.scheduled_at < end_date,
                table.channel_id.in_(channel_ids)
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
            channel_ids: typing.List[typing.Union[uuid.UUID, str]],
            limit: typing.Optional[int] = None
    ) -> typing.Optional[Base]:
        query = select(table).where(
            and_(
                table.scheduled_at >= start_date,
                table.scheduled_at < end_date,
                table.status == BulkRequestStatusChoices.SCHEDULED,
                table.channel_id.in_(channel_ids)
            )
        ).order_by(table.scheduled_at.asc())
        if limit:
            query = query.limit(limit)
        result = await session.scalars(
            self.query_active_records(query))
        return result

    async def get_all_scheduled(
            self,
            session,
            *,
            table: typing.Type[Base],
            bot_id: typing.Union[uuid.UUID, str]
    ) -> typing.Optional[Base]:
        query = select(table).join(Channel, BulkRequest.channel_id == Channel.id).where(
            and_(
                table.status == BulkRequestStatusChoices.SCHEDULED,
                Channel.bot_id == str(bot_id)
            )
        ).order_by(table.scheduled_at.asc())
        result = await session.scalars(
            self.query_active_records(query))
        return result

    async def get_all_scheduled_by_ids(
            self,
            session,
            *,
            table: typing.Type[Base],
            channel_ids: typing.List[typing.Union[uuid.UUID, str]],
    ) -> typing.Optional[Base]:
        query = select(table).where(
            and_(
                table.status == BulkRequestStatusChoices.SCHEDULED,
                table.channel_id.in_(channel_ids)
            )
        ).order_by(table.scheduled_at.asc())
        result = await session.scalars(
            self.query_active_records(query))
        return result