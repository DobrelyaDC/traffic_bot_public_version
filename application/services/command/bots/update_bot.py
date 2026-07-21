import datetime

from application.services.query.bots.get_bots_by_id import (
    GetBotByIdAndUserIdQuery
)
from core.main.tools import delete_posting_bot_keys, delete_store_bot_keys
from domain.bots import BotType
from domain.bots.models import DeleteBot, UpdateBot
from domain.bots.repositories import BotRepository
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.services.redis_cache import RedisCacheRepository


class UpdateBotService:
    def __init__(self):
        self.repository = BotRepository()

    async def _get_exists_bot(self, user_id: str, bot_id: str, session: AsyncSession):
        exists_bot = await GetBotByIdAndUserIdQuery().handle(
            user_id=user_id,
            bot_id=bot_id,
            session=session
        )
        if not exists_bot:
            return
        return exists_bot

    async def update_token(
        self,
        *,
        user_id: str,
        bot_id: str,
        new_token: str,
        bot_type: BotType,
        unique_bot_id: str | int,
        session: AsyncSession
    ):
        exists_bot = await self._get_exists_bot(
            user_id=user_id,
            bot_id=bot_id,
            session=session
        )
        if not exists_bot:
            return False

        bot: UpdateBot = UpdateBot(
            id=exists_bot.id,
            name=exists_bot.name,
            user_id=exists_bot.user_id,
            bot_type=bot_type,
            unique_bot_id=str(unique_bot_id),
            token=exists_bot.token
        )
        bot.update_token(new_token)
        bot.un_mark_soft_deleted()
        await self.repository.update(model=bot, session=session)
        return True

    async def update_token_overwrite(
        self,
        *,
        exists_bot,
        user_id: str,
        new_token: str,
        bot_type: BotType,
        unique_bot_id: str | int,
        session: AsyncSession,
        store_session: AsyncSession,
        posting_redis_storage: RedisCacheRepository,
        store_redis_storage: RedisCacheRepository,
    ):
        bot: UpdateBot = UpdateBot(
            id=exists_bot.id,
            name=exists_bot.name,
            user_id=user_id,
            bot_type=bot_type,
            unique_bot_id=str(unique_bot_id),
            token=exists_bot.token,
            created_at=datetime.datetime.now(tz=datetime.UTC)
        )
        bot.update_token(new_token)
        bot.un_mark_soft_deleted()
        result = await self.repository.update(model=bot, session=session)
        if exists_bot.bot_type == BotType.POSTING:
            await self.repository.mark_soft_deleted_posting_bot(id_=str(bot.id), session=session)
            await delete_posting_bot_keys(
                bot_id=bot.unique_bot_id,
                redis_storage=posting_redis_storage
            )
        elif exists_bot.bot_type == BotType.STORE:
            await self.repository.mark_soft_deleted_store_bot(id_=str(bot.id), session=store_session)
            await delete_store_bot_keys(
                bot_id=bot.unique_bot_id,
                redis_storage=store_redis_storage
            )
        return result

    async def mark_soft_deleted(
        self,
        *,
        user_id: str,
        bot_id: str,
        session: AsyncSession
    ):
        exists_bot = await self._get_exists_bot(
            user_id=user_id,
            bot_id=bot_id,
            session=session
        )
        if not exists_bot:
            return False

        bot: DeleteBot = DeleteBot(
            id=exists_bot.id,
            name=exists_bot.name,
            user_id=exists_bot.user_id,
            token=exists_bot.token,
            bot_type=BotType.POSTING,
            unique_bot_id=exists_bot.unique_bot_id
        )
        bot.mark_soft_deleted()
        await self.repository.update(model=bot, session=session)
        return True
