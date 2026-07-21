from core.main.tools import CaptchaPost
from domain.captcha_posts import CreateBaseCaptchaPost
from domain.captcha_posts.repositories import CaptchaPostRepository
from infrastructure.persistence import CaptchaPost as CaptchaPostModel
from sqlalchemy.ext.asyncio import AsyncSession


class CreateCaptchaService:
    def __init__(self):
        self.repository = CaptchaPostRepository()

    async def handle(
        self,
        *,
        captcha_post: CaptchaPost,
        session: AsyncSession,
        **kwargs
    ) -> CreateBaseCaptchaPost | None:
        model = CreateBaseCaptchaPost(**captcha_post.to_dict())
        is_created = await self.repository.create(table=CaptchaPostModel(**model.model_dump()), session=session)
        if is_created is None:
            return None
        return model
