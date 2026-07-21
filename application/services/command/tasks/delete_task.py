
from domain.tasks.models import TaskBase
from domain.tasks.repositories import TaskRepository
from infrastructure.persistence import Task
from sqlalchemy.ext.asyncio import AsyncSession


class DeleteTaskService:
    def __init__(self):
        self.repository = TaskRepository()

    async def delete(
            self, *,
            id_: str,
            session: AsyncSession,
            **kwargs
    ):
        return await self.repository.delete(id_=id_, session=session)
