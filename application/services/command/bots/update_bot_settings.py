from sqlalchemy.ext.asyncio import AsyncSession

from domain.settings.repositories import BotSettingRepository
from infrastructure.persistence import BotSettings


class UpdateSettingService:
    def __init__(self):
        self.repository = BotSettingRepository()

    async def update_specific_fields(
        self,
        *,
        bot_id_: str,
        data: dict,
        session: AsyncSession
    ):
        updated = await self.repository.update_specific_fields(
            id_=bot_id_,
            session=session,
            table=BotSettings,
            data=data
        )
        return updated
