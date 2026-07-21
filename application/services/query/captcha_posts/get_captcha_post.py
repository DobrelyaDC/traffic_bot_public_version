import typing
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from core.main.tools import CaptchaPost, MediaFormat
from domain.captcha_posts import BaseCaptchaPost
from domain.captcha_posts.repositories import CaptchaPostRepository
from infrastructure.persistence import CaptchaPost as CaptchaPostBaseModel
from infrastructure.services.redis_cache import (
    RedisCacheKeys,
    RedisCacheRepository
)
from application.services.query.base import BaseCaptchaPostQuery
from ..bots.get_bots_by_id import GetBotByTokenQuery
from application.services.command.captcha_posts.create_captcha_post import CreateCaptchaService


class GetCaptchaPostByIdQuery(BaseCaptchaPostQuery):
    def __init__(self, redis_storage: RedisCacheRepository):
        super().__init__()
        self.repository = CaptchaPostRepository()
        self.redis_storage = redis_storage

    async def handle(
        self,
        *,
        bot_id: typing.Union[str, int] = None,
        session: AsyncSession,
        shared_session: AsyncSession
    ) -> typing.Optional[CaptchaPost]:
        # get from cache
        captcha_post_from_cache = await self.redis_storage.get(RedisCacheKeys.bot_captcha.format(
            bot_id=str(bot_id)
        ))

        if captcha_post_from_cache:
            captcha_post = CaptchaPost(**captcha_post_from_cache)
            return captcha_post

        bot = await GetBotByTokenQuery().handle_for_unique_id(
            unique_bot_id=str(bot_id),
            session=shared_session
        )
        if bot:
            captcha_post_from_db = await self.repository.get_by_key(
                session=session,
                id_=str(bot.id),
                table=CaptchaPostBaseModel,
                key='bot_id'
            )
            if not captcha_post_from_db:
                service = CreateCaptchaService()
                captcha_post = await service.handle(
                    captcha_post=CaptchaPost(
                        id=str(uuid.uuid4()),
                        bot_id=str(bot.id),
                        format=MediaFormat.text,
                        text="Підтвердить, що ви людина.",
                        html_text="Підтвердить, що ви людина.",
                        md_text="Підтвердить, що ви людина\\.",
                        buttons_url="✅ Підтвердити | ❌ Відхилити",
                        preview=False,
                        buttons_stats={
                            "✅ Підтвердити": 0,
                            "❌ Відхилити": 0
                        }
                    ),
                    session=session
                )
                if not captcha_post:
                    return
            else:
                captcha_post = BaseCaptchaPost.model_validate(captcha_post_from_db)
            captcha_post = CaptchaPost(**captcha_post.model_dump())
            await self.redis_storage.set(
                RedisCacheKeys.bot_captcha.format(bot_id=bot_id),
                data=captcha_post.to_dict(),
                overwrite=True
            )
            await self.redis_storage.hset(
                RedisCacheKeys.bot_captcha_stats.format(bot_id=bot_id),
                items=captcha_post.buttons_stats
            )
            return captcha_post
        return None

    async def handle_no_cache(
        self,
        *,
        bot_id: typing.Union[str, int] = None,
        session: AsyncSession
    ) -> typing.Optional[CaptchaPost]:
        return await self.repository.get_by_key(
            session=session,
            id_=str(bot_id),
            table=CaptchaPostBaseModel,
            key='bot_id'
        )
