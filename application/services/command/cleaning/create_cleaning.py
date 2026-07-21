import typing
from datetime import datetime
from uuid import uuid4

from domain.cleaning import CleaningEnums, CleaningStatusChoices
from domain.cleaning.models import CreateCleaning
from domain.cleaning.repositories import CleaningRepository
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.persistence.cleaning import Cleaning


class CreateCleaningService:
    def __init__(self):
        self.repository = CleaningRepository()

    async def handle(
            self, *,
            id: str = None,
            cleaning_type: typing.Optional[CleaningEnums] = None,
            bot_id: typing.Optional[str] = None,
            status: typing.Optional[CleaningStatusChoices] = CleaningStatusChoices.SCHEDULED,
            schedule_task_id: typing.Optional[str] = None,
            copy_cleaning_bot_ids: typing.Optional[typing.List[str]] = None,
            scheduled_at: typing.Optional[datetime] = None,
            finished_at: typing.Optional[datetime] = None,
            is_regular: typing.Optional[bool] = False,
            session: AsyncSession,
            **kwargs
    ) -> CreateCleaning | None:
        cleaning: CreateCleaning = CreateCleaning.factory(
            id_=str(id or uuid4()),
            cleaning_type=cleaning_type,
            bot_id=bot_id,
            status=status,
            schedule_task_id=schedule_task_id,
            copy_cleaning_bot_ids=copy_cleaning_bot_ids,
            scheduled_at=scheduled_at,
            finished_at=finished_at,
            is_regular=is_regular
        )
        is_created = await self.repository.create(table=Cleaning(**cleaning.to_orm()), session=session)
        if is_created is None:
            return None
        return cleaning
