import datetime

from domain.tasks.repositories import TaskRepository
from sqlalchemy.ext.asyncio import AsyncSession


class GetTaskService:
    def __init__(self):
        self.repository = TaskRepository()

    async def get_by_id(
        self, *,
        id_: str,
        session: AsyncSession,
        **kwargs
    ):
        return await self.repository.get_by_id(session=session, id_=id_)

    async def collect_to_process(
        self, *,
        now: datetime.datetime,
        delta: datetime.datetime,
        session: AsyncSession,
        **kwargs
    ):
        return await self.repository.collect_to_process(session=session, now=now, delta=delta)

    async def collect_missed_tasks(
        self, *,
        now: datetime.datetime,
        session: AsyncSession,
        **kwargs
    ):
        return await self.repository.collect_missed_tasks(session=session, now=now)

    async def collect_expired_tasks(
        self, *,
        now: datetime.datetime,
        session: AsyncSession,
        **kwargs
    ):
        return await self.repository.collect_expired_tasks(session=session, now=now)
