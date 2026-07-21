from core.main.tools import Cleaning as CleaningChild
from domain.cleaning import UpdateCleaning
from domain.cleaning.repositories import CleaningRepository
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.persistence.cleaning import Cleaning


class UpdateCleaningService:
    def __init__(self):
        self.repository = CleaningRepository()

    async def update(
        self,
        *,
        _id: str,
        bot_id: str,
        post_data: CleaningChild,
        session: AsyncSession
    ):
        post_dict = {"id": _id, **post_data.to_dict(), "bot_id": bot_id}
        cleaning: UpdateCleaning = UpdateCleaning(**post_dict)
        await self.repository.update(
            session=session,
            table=Cleaning(**cleaning.model_dump())
        )

        return True

    async def update_specific_fields(
        self,
        *,
        id_: str,
        data: dict,
        session: AsyncSession,
        key: str = 'id'
    ):
        updated = await self.repository.update_specific_fields(
            id_=id_,
            session=session,
            table=Cleaning,
            data=data,
            key=key
        )
        return updated
