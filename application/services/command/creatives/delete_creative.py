from domain.creatives.repositories import CreativeRepository
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.persistence.creatives import Creative


class DeleteCreativeService:
    def __init__(self):
        self.repository = CreativeRepository()

    async def handle(
        self, *,
        creative_id: str,
        bot_id: str,
        session: AsyncSession
    ):
        await self.repository.delete(
            session=session,
            table=Creative,
            creative_id=creative_id,
            bot_id=bot_id
        )
        return True
