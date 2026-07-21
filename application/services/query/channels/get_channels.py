import typing
from uuid import UUID

from domain.channels.models import BaseChannel
from domain.channels.repositories import ChannelRepository
from infrastructure.persistence.channels import Channel
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseChannelQuery


class GetAllChannelsByBotIdQuery(BaseChannelQuery):
    def __init__(self):
        super().__init__()
        self.repository = ChannelRepository()

    async def handle(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession,
            key: str = 'bot_id'
    ) -> tuple[BaseChannel, ...]:
        channels = await self.repository.get_all_by_key(
            session=session,
            id_=bot_id,
            table=Channel,
            key=key
        ) or []
        return tuple(BaseChannel.model_validate(channel) for channel in channels)

    async def get_by_bot_id_deleted(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            deleted: bool,
            session: AsyncSession,
            key: str = 'bot_id'
    ) -> tuple[BaseChannel, ...]:
        channels = await self.repository.get_by_key_all_deleted(
            session=session,
            id_=bot_id,
            table=Channel,
            deleted=deleted,
            key=key
        ) or []
        return tuple(BaseChannel.model_validate(channel) for channel in channels)

    async def get_by_key_all(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession,
            key: str = 'bot_id'
    ) -> tuple[BaseChannel, ...]:
        channels = await self.repository.get_by_key_all(
            session=session,
            id_=bot_id,
            table=Channel,
            key=key
        ) or []
        return tuple(BaseChannel.model_validate(channel) for channel in channels)


class GetChannelByIdQuery(BaseChannelQuery):
    def __init__(self):
        super().__init__()
        self.repository = ChannelRepository()

    async def handle(
            self,
            *,
            id_: typing.Union[str, UUID],
            session: AsyncSession,
            key: str = 'id'
    ) -> typing.Optional[BaseChannel]:
        channel = await self.repository.get_by_key(
            session=session,
            id_=id_,
            table=Channel,
            key=key
        )
        if not channel:
            return None
        return BaseChannel.model_validate(channel)

    async def get_all_by_ids(
            self,
            *,
            ids_: typing.List[typing.Union[str, UUID]],
            session: AsyncSession,
            key: str = 'id'
    ) -> tuple[BaseChannel, ...]:
        channels = await self.repository.get_all_by_ids(
            session=session,
            ids_=ids_,
            table=Channel,
            key=key
        ) or []
        return tuple(BaseChannel.model_validate(channel) for channel in channels)

    async def handle_by_bot_id(
            self,
            *,
            id_: typing.Union[str, UUID],
            bot_id: typing.Union[str, UUID],
            session: AsyncSession,
            key: str = 'id'
    ) -> typing.Optional[BaseChannel]:
        channel = await self.repository.get_by_bot_id(
            session=session,
            id_=id_,
            bot_id=bot_id,
            table=Channel,
            key=key
        )
        if not channel:
            return None
        return BaseChannel.model_validate(channel)
