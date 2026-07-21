import datetime

from domain.settings.repositories import BotSettingRepository
from sqlalchemy.ext.asyncio import AsyncSession


class GetSubscriptionsService:
    def __init__(self):
        self.repository = BotSettingRepository()

    async def collect_subscriptions(
        self, *,
        now: datetime.datetime,
        target_date: datetime.datetime,
        session: AsyncSession,
        **kwargs
    ):
        return await self.repository.collect_subscriptions(session=session, now=now, target_date=target_date)
