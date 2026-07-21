from core.child.tools.settings import BotSettings as ChildBotSettings
from domain.settings import CreateBotSettings
from domain.settings.repositories import BotSettingRepository
from infrastructure.persistence import BotSettings
from sqlalchemy.ext.asyncio import AsyncSession


class CreateSettingService:
    def __init__(self):
        self.repository = BotSettingRepository()

    async def handle(
            self, *,
            bot_settings: ChildBotSettings,
            session: AsyncSession,
            **kwargs
    ) -> CreateBotSettings | None:
        model = CreateBotSettings(**bot_settings.to_dict())
        model.set_first_subscribe()
        is_created = await self.repository.create(table=BotSettings(**model.model_dump()), session=session)
        if is_created is None:
            return None
        return model
