import datetime
import typing

from domain.tasks.models import TaskBase
from domain.tasks.repositories import TaskRepository
from infrastructure.persistence import Task
from sqlalchemy.ext.asyncio import AsyncSession


class CreateTaskService:
    def __init__(self):
        self.repository = TaskRepository()

    async def handle(
            self, *,
            id_: str,
            task_type: typing.Optional[str] = None,
            eta: typing.Optional[datetime] = None,
            expire: typing.Optional[datetime] = None,
            submitted_args: typing.Optional[tuple] = None,
            submitted_kwargs: typing.Optional[dict] = None,
            session: AsyncSession,
            **kwargs
    ) -> TaskBase | None:
        model = TaskBase.factory(id_=id_)
        model.set_scheduled(
            id_=id_,
            eta=eta,
            expire=expire,
            task_type=task_type,
            submitted_args=submitted_args,
            submitted_kwargs=submitted_kwargs,
        )
        is_created = await self.repository.create(table=Task(**model.to_orm()), session=session)
        if is_created is None:
            return None
        return model
