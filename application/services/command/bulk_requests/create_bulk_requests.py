import typing
from datetime import datetime
from uuid import uuid4

from domain.bulk_requests import BulkRequestStatusChoices, RequestsHandleTypeChoices
from domain.bulk_requests.models import CreateBulkRequest
from domain.bulk_requests.repositories import BulkRequestRepository
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.persistence.bulk_requests import BulkRequest


class CreateBulkRequestService:
    def __init__(self):
        self.repository = BulkRequestRepository()

    async def handle(
            self, *,
            id: str = None,
            request_handle_type: typing.Optional[RequestsHandleTypeChoices] = RequestsHandleTypeChoices.APPROVE_ALL,
            channel_id: typing.Optional[str] = None,
            tg_channel_id: typing.Optional[str] = None,
            status: BulkRequestStatusChoices = BulkRequestStatusChoices.SCHEDULED,
            schedule_task_id: typing.Optional[str] = None,
            scheduled_at: typing.Optional[datetime] = None,
            finished_at: typing. Optional[datetime] = None,
            is_regular: typing.Optional[bool] = False,
            total_accepted: typing.Optional[int] = 0,
            limit_subscription_approve: typing.Optional[int] = None,
            session: AsyncSession,
            **kwargs
    ) -> CreateBulkRequest | None:
        bulk_request: CreateBulkRequest = CreateBulkRequest.factory(
            id_=str(id or uuid4()),
            request_handle_type=request_handle_type,
            channel_id=channel_id,
            status=status,
            tg_channel_id=tg_channel_id,
            schedule_task_id=schedule_task_id,
            scheduled_at=scheduled_at,
            finished_at=finished_at,
            is_regular=is_regular,
            total_accepted=total_accepted,
            limit_subscription_approve=limit_subscription_approve
        )
        is_created = await self.repository.create(table=BulkRequest(**bulk_request.to_orm()), session=session)
        if is_created is None:
            return None
        return bulk_request
