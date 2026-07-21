from core.main.tools import CreativePost
from domain.creatives import UpdateCreativePost
from domain.creatives.repositories import CreativeRepository
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.persistence.creatives import Creative


class UpdateCreativePostService:
    def __init__(self):
        self.repository = CreativeRepository()

    async def update(
        self,
        *,
        _id: str,
        bot_id: str,
        post_data: CreativePost,
        session: AsyncSession
    ):
        post_dict = {"id": _id, **post_data.to_dict(), "bot_id": bot_id}
        creative: UpdateCreativePost = UpdateCreativePost(**post_dict)
        await self.repository.update(
            session=session,
            table=Creative(**creative.model_dump())
        )

        return True
