from domain.channels import BaseChannel
from domain.channels.repositories import ChannelRepository
from infrastructure.persistence import Channel
from sqlalchemy.ext.asyncio import AsyncSession


class UpdateChannelService:
    def __init__(self):
        self.repository = ChannelRepository()

    async def update(
        self,
        *,
        base_channel: BaseChannel,
        session: AsyncSession
    ):
        await self.repository.update(
            session=session,
            table=Channel(**base_channel.to_orm())
        )

        return True
