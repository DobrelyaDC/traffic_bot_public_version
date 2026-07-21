
from application.services.query.bots.get_bots_by_id import GetBotByTokenQuery
from domain.bots import BotType
from domain.bots.models import CreateBot
from domain.bots.repositories import BotRepository
from sqlalchemy.ext.asyncio import AsyncSession


class CreateBotService:
    def __init__(self):
        self.repository = BotRepository()

    async def handle(
            self,
            *,
            name: str,
            user_id: str,
            token: str,
            unique_bot_id: str | int,
            bot_type: BotType,
            session: AsyncSession
    ):
        exists_bot = await GetBotByTokenQuery().handle_for_any_type(
            user_id=user_id,
            token=token,
            session=session
        )
        if exists_bot:
            return

        bot: CreateBot = CreateBot.factory(
            id_=self.repository.generate_id(),
            name=name,
            token=token,
            user_id=user_id,
            bot_type=bot_type,
            unique_bot_id=str(unique_bot_id)
        )
        await self.repository.create(model=bot, session=session)
        return True
