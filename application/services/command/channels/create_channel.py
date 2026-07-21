from application.services.query.bots.get_bots_by_id import GetBotByTokenQuery
from application.services.query.channels.get_channels import GetAllChannelsByBotIdQuery
from domain.channels.models import CreateChannel
from domain.channels.repositories import ChannelRepository
from domain.channel_settings import CreateChannelSettings
from infrastructure.persistence import Channel, ChannelSettings
from core.child.tools import ChannelSettings as ChildChannelSettings
from sqlalchemy.ext.asyncio import AsyncSession


class CreateChannelService:
    def __init__(self):
        self.repository = ChannelRepository()

    async def handle(
        self, *,
        title: str,
        username: str,
        channel_id: str,
        user_id: str,
        token: str,
        base_setting: ChildChannelSettings,
        session: AsyncSession,
        shared_session: AsyncSession,
    ) -> tuple[None, bool] | tuple[CreateChannel, bool]:
        already_exists = False
        exists_bot = await GetBotByTokenQuery().handle(
            user_id=user_id,
            token=token,
            session=shared_session
        )
        if not exists_bot:
            return None, True

        exists_channels = await GetAllChannelsByBotIdQuery().get_by_key_all(
            bot_id=str(exists_bot.id),
            session=session
        )
        if exists_channels:
            for channel in exists_channels:
                if channel.channel_id == channel_id:
                    if not channel.deleted:
                        already_exists = True
                    result, _ = await self.repository.unmark_soft_deleted(
                        id_=str(channel.id),
                        table=Channel,
                        session=session
                    )
                    channel = channel if result else False
                    return channel, already_exists

        channel: CreateChannel = CreateChannel.factory(
            id_=str(self.repository.generate_id()),
            title=title,
            username=username,
            channel_id=channel_id,
            bot_id=str(exists_bot.id)
        )
        setting: CreateChannelSettings = CreateChannelSettings.factory(
            id_=base_setting.id or str(self.repository.generate_id()),
            invite_link=base_setting.invite_link,
            count_subscription=base_setting.count_subscription,
            editors=base_setting.editors,
            channel_id=str(channel.id)
        )
        settings_model = CreateChannelSettings(**setting.to_orm())
        await self.repository.create_with_settings(
            table=Channel(**channel.to_orm()),
            settings_table=ChannelSettings(**settings_model.model_dump()),
            session=session
        )
        return channel, already_exists
