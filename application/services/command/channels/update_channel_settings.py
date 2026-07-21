from core.child.tools import ChannelSettings as ChildChannelSettings
from domain.channel_settings import UpdateChannelSettings
from domain.channel_settings.repositories import ChannelSettingsRepository
from infrastructure.persistence import ChannelSettings
from sqlalchemy.ext.asyncio import AsyncSession


class UpdateChannelSettingsService:
    def __init__(self):
        self.repository = ChannelSettingsRepository()

    async def update(
        self,
        *,
        _id: str,
        channel_id: str,
        data: ChildChannelSettings,
        session: AsyncSession
    ):
        post_dict = {"id": _id, **data.to_dict(), "channel_id": channel_id}
        setting: UpdateChannelSettings = UpdateChannelSettings(**post_dict)
        await self.repository.update(
            session=session,
            table=ChannelSettings(**setting.model_dump())
        )

        return True

    async def update_specific_fields(
        self,
        *,
        id_: str,
        data: dict,
        session: AsyncSession
    ):
        updated = await self.repository.update_specific_fields(
            id_=id_,
            session=session,
            table=ChannelSettings,
            data=data
        )
        return updated
