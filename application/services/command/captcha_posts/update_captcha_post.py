from sqlalchemy.ext.asyncio import AsyncSession

from domain.captcha_posts.repositories import CaptchaPostRepository
from infrastructure.persistence import CaptchaPost


class UpdateCaptchaPostService:
    def __init__(self):
        self.repository = CaptchaPostRepository()

    async def update_specific_fields(
        self,
        *,
        bot_id_: str,
        data: dict,
        session: AsyncSession
    ):
        data['bot_id'] = bot_id_
        updated = await self.repository.update_specific_fields(
            id_=bot_id_,
            session=session,
            table=CaptchaPost,
            data=data
        )
        return updated

    async def update_buttons_stats(
        self,
        *,
        bot_id_: str,
        data: dict,
        session: AsyncSession
    ):
        updated = await self.repository.update_buttons_stats(
            id_=bot_id_,
            session=session,
            table=CaptchaPost,
            data=data
        )
        return updated
