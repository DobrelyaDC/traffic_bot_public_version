from domain.channel_settings import CreateChannelSettings
from domain.channel_settings.repositories import ChannelSettingsRepository
from infrastructure.persistence import ChannelSettings
from sqlalchemy.ext.asyncio import AsyncSession


class CreateChannelSettingsService:
    def __init__(self):
        self.repository = ChannelSettingsRepository()

    async def handle(
            self, *,
            setting: ChannelSettings,
            session: AsyncSession,
            **kwargs
    ) -> CreateChannelSettings | None:
        model = CreateChannelSettings(**setting.to_orm())
        is_created = await self.repository.create(table=ChannelSettings(**model.model_dump()), session=session)
        if is_created is None:
            return None
        return model
