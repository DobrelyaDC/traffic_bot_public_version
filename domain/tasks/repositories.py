from domain.base.repositories import BaseRepository
from infrastructure.persistence import Task
from sqlalchemy import and_, delete, not_, or_, select

from .enums import TaskStatusChoices


class TaskRepository(BaseRepository):
    async def get_by_id(self, session, id_: str):
        result = await session.execute(
            select(Task).where(
                Task.id == str(id_)
            ).with_for_update(skip_locked=True)
        )
        return result.scalar()

    async def collect_to_process(self, session, now, delta):
        result = await session.scalars(
            select(Task).where(
                and_(
                    Task.status == TaskStatusChoices.SCHEDULED.value,
                    Task.eta < delta
                )
            ).where(
                now <= Task.eta
            ).with_for_update(skip_locked=True)
        )
        return result.all()

    async def collect_missed_tasks(self, session, now):
        result = await session.scalars(
            select(Task).where(
                and_(
                    Task.status == TaskStatusChoices.SCHEDULED.value,
                    now >= Task.eta,
                    or_(
                        Task.expire.is_(None),
                        now < Task.expire
                    )
                )
            ).with_for_update(skip_locked=True)
        )
        return result.all()

    async def collect_expired_tasks(self, session, now):
        result = await session.scalars(
            select(Task).where(
                and_(
                    Task.status == TaskStatusChoices.SCHEDULED.value,
                    not_(Task.expire.is_(None)),
                    now >= Task.expire
                )
            ).with_for_update(skip_locked=True)
        )
        return result.all()

    async def delete(
            self,
            id_: str,
            session
    ) -> bool:
        try:
            await session.execute(delete(Task).where(Task.id == str(id_)))
            await session.commit()
        except Exception as e:  # noqa
            await session.rollback()
            return False
        return True
