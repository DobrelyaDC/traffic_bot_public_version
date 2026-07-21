
from domain.tasks.models import TaskBase
from domain.tasks.repositories import TaskRepository
from infrastructure.persistence import Task
from sqlalchemy.ext.asyncio import AsyncSession


class UpdateTaskService:
    def __init__(self):
        self.repository = TaskRepository()

    async def handle(
            self, *,
            model: TaskBase,
            target_model: Task,
            session: AsyncSession,
            **kwargs
    ):
        model.update_target_model(target_model)
        await session.commit()

    async def update_specific_fields(
        self,
        *,
        id_: str,
        data: dict,
        session: AsyncSession,
        key: str = 'id'
    ):
        updated = await self.repository.update_specific_fields(
            id_=id_,
            session=session,
            table=Task,
            data=data,
            key=key,
            handle_deleted=False
        )
        return updated
