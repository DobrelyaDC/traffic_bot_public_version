from domain.bulk_requests.repositories import BulkRequestRepository
from sqlalchemy.ext.asyncio import AsyncSession
from infrastructure.persistence.bulk_requests import BulkRequest


class DeleteBulkRequestService:
    def __init__(self):
        self.repository = BulkRequestRepository()

    async def handle(
        self, *,
        bulk_request_id: str,
        channel_id: str,
        session: AsyncSession
    ):
        await self.repository.delete(
            session=session,
            table=BulkRequest,
            channel_id=channel_id,
            bulk_request_id=bulk_request_id
        )
        return True
