from domain.cleaning.repositories import CleaningRepository
from sqlalchemy.ext.asyncio import AsyncSession
from infrastructure.persistence.cleaning import Cleaning


class DeleteCleaningService:
    def __init__(self):
        self.repository = CleaningRepository()

    async def handle(
        self, *,
        cleaning_id: str,
        bot_id: str,
        session: AsyncSession
    ):
        await self.repository.delete(
            session=session,
            table=Cleaning,
            cleaning_id=cleaning_id,
            bot_id=bot_id
        )
        return True
