import datetime
import typing
from uuid import UUID

from domain.channel_settings.models import BaseChannelSettings
from domain.channel_settings.repositories import ChannelSettingsRepository
from infrastructure.persistence import ChannelSettings
from infrastructure.services.redis_cache import (
    RedisCacheKeys,
    RedisCacheRepository
)
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseBotSettingsQuery
from ..bots.get_bots_by_id import GetBotByTokenQuery
from .get_channels import GetChannelByIdQuery


class GetAllSettingsByIdsQuery(BaseBotSettingsQuery):
    def __init__(self):
        super().__init__()
        self.repository = ChannelSettingsRepository()

    async def get_all_by_ids(
            self,
            *,
            ids_: typing.List[typing.Union[str, UUID]],
            session: AsyncSession,
            key: str = 'channel_id'
    ) -> tuple[BaseChannelSettings, ...]:
        settings = await self.repository.get_all_by_ids(
            session=session,
            ids_=ids_,
            table=ChannelSettings,
            key=key
        ) or []
        return tuple(BaseChannelSettings.model_validate(setting) for setting in settings)


class GetSettingByIdQuery(BaseBotSettingsQuery):
    def __init__(self, redis_storage: RedisCacheRepository):
        super().__init__()
        self.repository = ChannelSettingsRepository()
        self.redis_storage = redis_storage

    async def handle(
            self,
            *,
            id_: typing.Union[str, UUID] = None,
            tg_id_: typing.Union[str, UUID] = None,
            bot_id: typing.Union[str, int] = None,
            session: AsyncSession,
            shared_session: AsyncSession
    ) -> typing.Optional[BaseChannelSettings]:
        settings_ch = None
        # get from cache
        if id_ is None and tg_id_ is not None:
            settings_ch = await self.redis_storage.get(RedisCacheKeys.settings.format(
                bot_id=bot_id,
                channel_id=tg_id_
            ))
        elif id_ is not None:
            settings_ch = await self.redis_storage.get(RedisCacheKeys.settings.format(
                bot_id=bot_id,
                channel_id=str(id_)
            ))

        if settings_ch:
            setting = BaseChannelSettings(**settings_ch)
            return setting

        # get channel, and get settings on tg_channel_id
        if tg_id_ and id_ is None:
            bot_from_db = await GetBotByTokenQuery().handle_for_unique_id(
                unique_bot_id=str(bot_id),
                session=shared_session
            )
            if bot_from_db:
                channel = await GetChannelByIdQuery().handle_by_bot_id(
                    id_=str(tg_id_),
                    bot_id=str(bot_from_db.id),
                    session=session,
                    key='channel_id'
                )
                if channel:
                    setting = await self.repository.get_by_key(
                        session=session,
                        id_=str(channel.id),
                        table=ChannelSettings,
                        key='channel_id'
                    )
                    if setting:
                        setting = BaseChannelSettings.model_validate(setting)
                        await self.redis_storage.set(
                            RedisCacheKeys.settings.format(
                                bot_id=bot_from_db.unique_bot_id,
                                channel_id=str(channel.id)
                            ),
                            data=setting.model_dump()
                        )
                        await self.redis_storage.set(
                            RedisCacheKeys.settings.format(
                                bot_id=bot_from_db.unique_bot_id,
                                channel_id=str(channel.channel_id)
                            ),
                            data=setting.model_dump()
                        )
                        return setting
                    return None
                return None

        # get settings on channel_id
        if id_ is not None:
            bot_from_db = await GetBotByTokenQuery().handle_for_unique_id(
                unique_bot_id=str(bot_id),
                session=shared_session
            )
            if bot_from_db:
                channel = await GetChannelByIdQuery().handle_by_bot_id(
                    id_=str(id_),
                    bot_id=str(bot_from_db.id),
                    session=session,
                    key='id'
                )
                if channel:
                    setting = await self.repository.get_by_key(
                        session=session,
                        id_=str(channel.id),
                        table=ChannelSettings,
                        key='channel_id'
                    )
                    if setting:
                        setting = BaseChannelSettings.model_validate(setting)
                        await self.redis_storage.set(
                            RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=str(channel.id)),
                            data=setting.model_dump()
                        )
                        await self.redis_storage.set(
                            RedisCacheKeys.settings.format(bot_id=bot_id, channel_id=str(channel.channel_id)),
                            data=setting.model_dump()
                        )
                        return setting
                    return None
                return None
        return None


class GetChannelBulkRequestRegularTasksQuery(BaseBotSettingsQuery):
    def __init__(self):
        super().__init__()
        self.repository = ChannelSettingsRepository()

    async def get_tasks_to_execute(
            self,
            *,
            session: AsyncSession,
            now: datetime.datetime
    ):
        return await self.repository.collect_bulk_request_tasks_to_execute(session=session, now=now)
