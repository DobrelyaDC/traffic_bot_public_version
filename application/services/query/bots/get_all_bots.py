import typing
from uuid import UUID

from domain.bots import BaseBot
from domain.bots.models import ChildBot, ChildBotInfo
from domain.bots.repositories import BotRepository
from infrastructure.persistence.bots import Bot as BotTable
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseBotQuery


class GetAllBotsQuery(BaseBotQuery):
    def __init__(self):
        super().__init__()
        self.repository = BotRepository()

    async def handle(
            self,
            *,
            session: AsyncSession,
    ) -> BaseBot | tuple[ChildBot, ...]:
        bots = await self.repository.get_all(session=session, table=BotTable) or []
        return tuple(ChildBot.model_validate(bot) for bot in bots)

    async def get_all_ids_full_load(
            self,
            *,
            ids_: typing.List[typing.Union[str, UUID]],
            session: AsyncSession,
    ) -> BaseBot | tuple[ChildBotInfo, ...]:
        bots = await self.repository.get_all_ids_full_load(session=session, table=BotTable, ids_=ids_) or []
        return tuple(ChildBotInfo.model_validate(bot) for bot in bots)

    async def get_all_full_load(
            self,
            *,
            session: AsyncSession,
    ) -> BaseBot | tuple[ChildBotInfo, ...]:
        bots = await self.repository.get_all_full_load(session=session, table=BotTable) or []
        return tuple(ChildBotInfo.model_validate(bot) for bot in bots)
