import datetime
import typing
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from core.child.tools.settings import BotSettings as ChildBotSettings
from domain.settings import BaseBotSettings
from domain.settings.repositories import BotSettingRepository
from infrastructure.persistence import BotSettings
from infrastructure.services.redis_cache import (
    RedisCacheKeys,
    RedisCacheRepository
)
from application.services.query.base import BaseBotSettingsQuery
from .get_bots_by_id import GetBotByTokenQuery
from application.services.command.bots.create_bot_settings import CreateSettingService


class GetBotSettingsByIdQuery(BaseBotSettingsQuery):
    def __init__(self, redis_storage: typing.Optional[RedisCacheRepository]):
        super().__init__()
        self.repository = BotSettingRepository()
        self.redis_storage = redis_storage

    async def handle(
            self,
            *,
            bot_id: typing.Union[str, int] = None,
            session: AsyncSession,
            shared_session: AsyncSession
    ) -> typing.Optional[BaseBotSettings]:
        # get from cache
        settings_from_cache = await self.redis_storage.get(RedisCacheKeys.bot_settings.format(
            bot_id=str(bot_id)
        ))

        if settings_from_cache:
            bot_settings = BaseBotSettings(**settings_from_cache)
            return bot_settings

        bot = await GetBotByTokenQuery().handle_for_unique_id(
            unique_bot_id=str(bot_id),
            session=shared_session
        )
        if bot:
            bot_settings = await self.repository.get_by_key(
                session=session,
                id_=str(bot.id),
                table=BotSettings,
                key='bot_id'
            )
            if not bot_settings:
                service = CreateSettingService()
                bot_settings = await service.handle(
                    bot_settings=ChildBotSettings(
                        id=str(uuid.uuid4()),
                        bot_id=str(bot.id)
                    ),
                    session=session
                )
                if not bot_settings:
                    return
            else:
                bot_settings = BaseBotSettings.model_validate(bot_settings)
            await self.redis_storage.set(
                RedisCacheKeys.bot_settings.format(bot_id=bot_id),
                data=bot_settings.model_dump(),
                overwrite=True
            )
            return bot_settings
        return None

    async def get_all_by_ids(
            self,
            session,
            *,
            ids_: typing.List[typing.Union[uuid.UUID, str]],
    ) -> tuple[BaseBotSettings, ...]:
        bot_settings = await self.repository.get_all_by_ids(
            session=session,
            ids_=ids_,
            table=BotSettings,
        ) or []
        return tuple(BaseBotSettings.model_validate(bot_setting) for bot_setting in bot_settings)

    async def get_all(
            self,
            session
    ) -> tuple[BaseBotSettings, ...]:
        bot_settings = await self.repository.get_all(
            session=session,
            table=BotSettings,
        ) or []
        return tuple(BaseBotSettings.model_validate(bot_setting) for bot_setting in bot_settings)


class GetBotsRegularTasksQuery(BaseBotSettingsQuery):
    def __init__(self):
        super().__init__()
        self.repository = BotSettingRepository()

    async def get_tasks_to_execute(
            self,
            *,
            session: AsyncSession,
            now: datetime.datetime
    ) -> typing.Tuple[BaseBotSettings]:
        return await self.repository.collect_cleaning_tasks_to_execute(session=session, now=now)
