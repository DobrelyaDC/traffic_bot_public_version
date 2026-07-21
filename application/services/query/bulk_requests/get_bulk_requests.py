import datetime
import typing
from uuid import UUID

from domain.bulk_requests.models import BaseBulkRequest
from domain.bulk_requests.repositories import BulkRequestRepository
from infrastructure.persistence.bulk_requests import BulkRequest
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseCleaningQuery


class GetAllBulkRequestsByBotIdQuery(BaseCleaningQuery):
    def __init__(self):
        super().__init__()
        self.repository = BulkRequestRepository()

    async def handle(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession,
            key: str = 'channel_id'
    ) -> tuple[BaseBulkRequest, ...]:
        cleanings = await self.repository.get_all_by_key(
            session=session,
            id_=bot_id,
            table=BulkRequest,
            key=key
        ) or []
        return tuple(BaseBulkRequest.model_validate(cleaning) for cleaning in cleanings)

    async def get_latest_success_bulk_request(
            self,
            *,
            channel_ids: typing.List[typing.Union[str, UUID]],
            session: AsyncSession,
            key: str = 'channel_id'
    ):
        return await self.repository.get_latest_success(
            session=session,
            ids_=channel_ids,
            table=BulkRequest,
            key=key
        )

    async def get_latest_next_bulk_request(
            self,
            *,
            channel_ids: typing.List[typing.Union[str, UUID]],
            session: AsyncSession,
            key: str = 'channel_id'
    ):
        return await self.repository.get_latest_scheduled(
            session=session,
            ids_=channel_ids,
            table=BulkRequest,
            key=key
        )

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
            table=BulkRequest,
            specific_fields=fields
        ) or []
        return list(data)

    async def get_all_bulk_requests_by_date_and_ids(
            self,
            *,
            channel_ids: typing.List[typing.Union[str, UUID]],
            start_date: datetime.datetime,
            end_date: datetime.datetime,
            session: AsyncSession,
            limit: typing.Optional[int] = None
    ) -> tuple[BaseBulkRequest, ...]:
        bulk_requests = await self.repository.get_all_by_date(
            session=session,
            channel_ids=channel_ids,
            start_date=start_date,
            end_date=end_date,
            table=BulkRequest,
            limit=limit
        ) or []
        return tuple(BaseBulkRequest.model_validate(bulk_request) for bulk_request in bulk_requests)

    async def get_scheduled_bulk_requests_by_date_and_ids(
            self,
            *,
            channel_ids: typing.List[typing.Union[str, UUID]],
            start_date: datetime.datetime,
            end_date: datetime.datetime,
            session: AsyncSession,
            limit: typing.Optional[int] = None
    ) -> tuple[BaseBulkRequest, ...]:
        bulk_requests = await self.repository.get_scheduled_by_date(
            session=session,
            channel_ids=channel_ids,
            start_date=start_date,
            end_date=end_date,
            table=BulkRequest,
            limit=limit
        ) or []
        return tuple(BaseBulkRequest.model_validate(bulk_request) for bulk_request in bulk_requests)

    async def get_all_scheduled(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession
    ) -> tuple[BaseBulkRequest, ...]:
        bulk_requests = await self.repository.get_all_scheduled(
            session=session,
            bot_id=bot_id,
            table=BulkRequest
        ) or []
        return tuple(BaseBulkRequest.model_validate(bulk_request) for bulk_request in bulk_requests)

    async def get_all_scheduled_by_ids(
            self,
            *,
            channel_ids: typing.List[typing.Union[str, UUID]],
            session: AsyncSession
    ) -> tuple[BaseBulkRequest, ...]:
        bulk_requests = await self.repository.get_all_scheduled_by_ids(
            session=session,
            channel_ids=channel_ids,
            table=BulkRequest
        ) or []
        return tuple(BaseBulkRequest.model_validate(bulk_request) for bulk_request in bulk_requests)


class GetBulkRequestByIdQuery(BaseCleaningQuery):
    def __init__(self):
        super().__init__()
        self.repository = BulkRequestRepository()

    async def handle(
            self,
            *,
            id_: typing.Union[str, UUID],
            session: AsyncSession
    ) -> typing.Optional[BaseBulkRequest]:
        cleaning = await self.repository.get_by_key(
            session=session,
            id_=id_,
            table=BulkRequest
        )
        if not cleaning:
            return None
        return BaseBulkRequest.model_validate(cleaning)
