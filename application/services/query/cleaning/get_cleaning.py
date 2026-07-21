import datetime
import typing
from uuid import UUID

from domain.cleaning.models import BaseCleaning
from domain.cleaning.repositories import CleaningRepository
from infrastructure.persistence.cleaning import Cleaning
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseCleaningQuery


class GetAllCleaningByBotIdQuery(BaseCleaningQuery):
    def __init__(self):
        super().__init__()
        self.repository = CleaningRepository()

    async def handle(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession,
            key: str = 'bot_id'
    ) -> tuple[BaseCleaning, ...]:
        cleanings = await self.repository.get_all_by_key(
            session=session,
            id_=bot_id,
            table=Cleaning,
            key=key
        ) or []
        return tuple(BaseCleaning.model_validate(cleaning) for cleaning in cleanings)

    async def get_all_cleanings_by_date_and_ids(
            self,
            *,
            bot_ids: typing.List[typing.Union[str, UUID]],
            start_date: datetime.datetime,
            end_date: datetime.datetime,
            session: AsyncSession,
            limit: typing.Optional[int] = None
    ) -> tuple[BaseCleaning, ...]:
        cleanings = await self.repository.get_all_by_date(
            session=session,
            bot_ids=bot_ids,
            start_date=start_date,
            end_date=end_date,
            table=Cleaning,
            limit=limit
        ) or []
        return tuple(BaseCleaning.model_validate(cleaning) for cleaning in cleanings)

    async def get_scheduled_cleanings_by_date_and_ids(
            self,
            *,
            bot_ids: typing.List[typing.Union[str, UUID]],
            start_date: datetime.datetime,
            end_date: datetime.datetime,
            session: AsyncSession,
            limit: typing.Optional[int] = None
    ) -> tuple[BaseCleaning, ...]:
        cleanings = await self.repository.get_scheduled_by_date(
            session=session,
            bot_ids=bot_ids,
            start_date=start_date,
            end_date=end_date,
            table=Cleaning,
            limit=limit
        ) or []
        return tuple(BaseCleaning.model_validate(cleaning) for cleaning in cleanings)

    async def get_latest_success_cleaning(
            self,
            *,
            bot_ids: typing.List[typing.Union[str, UUID]],
            session: AsyncSession,
            key: str = 'bot_id'
    ):
        return await self.repository.get_latest_success(
            session=session,
            ids_=bot_ids,
            table=Cleaning,
            key=key
        )

    async def get_cleanings_within_time_range(
            self,
            *,
            session: AsyncSession,
            time_threshold: datetime.datetime
    ):
        return await self.repository.get_cleanings_within_time_range(
            session=session,
            table=Cleaning,
            time_threshold=time_threshold,
        )

    async def get_all_scheduled(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession
    ) -> tuple[BaseCleaning, ...]:
        cleanings = await self.repository.get_all_scheduled(
            session=session,
            bot_id=bot_id,
            table=Cleaning
        ) or []
        return tuple(BaseCleaning.model_validate(cleaning) for cleaning in cleanings)

    async def get_all_scheduled_specific_fields(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            fields: list,
            session: AsyncSession
    ) -> list[typing.Any]:
        data = await self.repository.get_all_scheduled_specific_fields(
            session=session,
            bot_id=bot_id,
            table=Cleaning,
            specific_fields=fields
        ) or []
        return list(data)


class GetCleaningByIdQuery(BaseCleaningQuery):
    def __init__(self):
        super().__init__()
        self.repository = CleaningRepository()

    async def handle(
            self,
            *,
            id_: typing.Union[str, UUID],
            session: AsyncSession
    ) -> typing.Optional[BaseCleaning]:
        cleaning = await self.repository.get_by_key(
            session=session,
            id_=id_,
            table=Cleaning
        )
        if not cleaning:
            return None
        return BaseCleaning.model_validate(cleaning)
