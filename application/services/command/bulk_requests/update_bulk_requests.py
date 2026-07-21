from core.main.tools import BulkRequest as BulkRequestChild
from domain.bulk_requests import UpdateBulkRequest
from domain.bulk_requests.repositories import BulkRequestRepository
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.persistence.bulk_requests import BulkRequest


class UpdateBulkRequestService:
    def __init__(self):
        self.repository = BulkRequestRepository()

    async def update(
        self,
        *,
        _id: str,
        channel_id: str,
        post_data: BulkRequestChild,
        session: AsyncSession
    ):
        post_dict = {"id": _id, **post_data.to_dict(), "channel_id": channel_id}
        bulk_request: UpdateBulkRequest = UpdateBulkRequest(**post_dict)
        await self.repository.update(
            session=session,
            table=BulkRequest(**bulk_request.model_dump())
        )

        return True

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
            table=BulkRequest,
            data=data,
            key=key
        )
        return updated
