from domain.channels.repositories import ChannelRepository
from infrastructure.persistence import Channel
from sqlalchemy.ext.asyncio import AsyncSession


class DeleteChannelService:
    def __init__(self):
        self.repository = ChannelRepository()

    async def handle(
        self, *,
        id_: str,
        session: AsyncSession
    ):
        await self.repository.delete(
            id_=id_,
            session=session
        )
        return True

    async def mark_soft_deleted(
        self,
        *,
        id_: str,
        session: AsyncSession
    ):
        await self.repository.mark_soft_deleted(
            id_=str(id_),
            table=Channel,
            session=session
        )
        return True
