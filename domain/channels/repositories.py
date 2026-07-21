import typing
import uuid

from domain.base.repositories import BaseRepository
from infrastructure.persistence import (
    Base,
    ChannelSettings,
    BulkRequest, Task, BulkRequestStatusChoices, TaskStatusChoices
)
from infrastructure.persistence.channels import Channel
from sqlalchemy import and_, delete, select, update, func


class ChannelRepository(BaseRepository):
    async def get_all_by_key(
            self,
            session,
            *,
            table: typing.Type[Channel],
            id_: typing.Union[uuid.UUID, str],
            key: str = 'id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(
                select(table).where(getattr(table, key) == str(id_)).order_by(table.created_at.asc())
            )
        )
        return result

    async def get_all_by_ids(
            self,
            session,
            *,
            table: typing.Type[Channel],
            ids_: typing.List[typing.Union[uuid.UUID, str]],
            key: str = 'id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(
                select(table).where(getattr(table, key).in_(ids_)).order_by(table.created_at.asc())
            )
        )
        return result

    async def delete(
        self,
        id_: str,
        session
    ) -> bool:
        try:
            await session.execute(delete(Channel).where(Channel.id == id_))
            await session.commit()
        except Exception as e:  # noqa
            await session.rollback()
        return True

    async def create_with_settings(
            self,
            session,
            *,
            table: Base,
            settings_table: Base
    ) -> typing.Optional[Base]:
        try:
            session.add(table)
            session.add(settings_table)
            await session.commit()
        except Exception as e:
            print(e)
            await session.rollback()
            return None
        return table

    async def mark_soft_deleted(
            self,
            session,
            *,
            id_: typing.Union[uuid.UUID, str],
            table: Base,
            key: str = 'id'
    ) -> typing.Tuple[bool, typing.Optional[Base]]:
        try:
            # update table
            stmt = update(table).where(getattr(table, key) == str(id_)).values(deleted=True)
            await session.execute(stmt)

            # update ChannelSettings
            stmt = update(ChannelSettings).where(ChannelSettings.channel_id == str(id_)).values(deleted=True)
            await session.execute(stmt)

            # mark all BulkRequest as deleted
            stmt = update(BulkRequest).where(BulkRequest.channel_id == str(id_)).values(deleted=True)
            await session.execute(stmt)

            # now set the status to 'FAILED' and finished_at to now for BulkRequest which are SCHEDULED
            stmt = (
                update(BulkRequest).
                where(
                    and_(
                        BulkRequest.channel_id == str(id_),
                        BulkRequest.status == BulkRequestStatusChoices.SCHEDULED
                    )
                ).
                values(status=BulkRequestStatusChoices.FAILED, finished_at=func.now())
            )
            await session.execute(stmt)

            # get the task_id from BulkRequest
            result = await session.execute(
                select(BulkRequest.schedule_task_id).where(BulkRequest.channel_id == str(id_)))
            bulk_request_task_ids = [row[0] for row in result]

            for task_id in bulk_request_task_ids:
                stmt = update(Task).where(
                    and_(
                        Task.id == task_id,
                        Task.status == TaskStatusChoices.SCHEDULED
                    )
                ).values(
                    status=TaskStatusChoices.EXPIRED,
                    date_done=func.now()
                )
                await session.execute(stmt)
            await session.commit()
        except Exception as e:
            print(e)
            await session.rollback()
            return False, None
        return True, table

    async def unmark_soft_deleted(
            self,
            session,
            *,
            id_: typing.Union[uuid.UUID, str],
            table: Base,
            key: str = 'id'
    ) -> typing.Tuple[bool, typing.Optional[Base]]:
        try:
            await session.execute(
                update(table).where(getattr(table, key) == str(id_)).values(deleted=False)
            )
            await session.execute(
                update(ChannelSettings).where(ChannelSettings.channel_id == str(id_)).values(deleted=False)
            )
            await session.execute(
                update(BulkRequest).where(BulkRequest.channel_id == str(id_)).values(deleted=False)
            )
            await session.commit()
        except Exception as e:
            print(e)

            await session.rollback()
            return False, None
        return True, table

    async def get_by_key_all(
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
        result = result.all()
        return result

    async def get_by_key_all_deleted(
            self,
            session,
            *,
            table: Base,
            deleted: bool,
            id_: typing.Union[uuid.UUID, str],
            key: str = 'id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            select(table).where(and_(getattr(table, key) == str(id_), table.deleted == deleted))
        )
        result = result.all()
        return result

    async def get_by_bot_id(
            self,
            session,
            *,
            table: Base,
            id_: typing.Union[uuid.UUID, str],
            bot_id: typing.Union[uuid.UUID, str],
            key: str = 'id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            select(table).where(and_(getattr(table, key) == str(id_), table.bot_id == bot_id))
        )
        result = result.one_or_none()
        return result
