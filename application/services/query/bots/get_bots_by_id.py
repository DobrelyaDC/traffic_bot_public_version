import typing
import uuid
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseBotQuery
from domain.bots.models import BaseBot, ChildBot, ChildBotInfo
from domain.bots.repositories import BotRepository
from infrastructure.persistence.bots import Bot as BotTable


class GetAllBotsByUserIdQuery(BaseBotQuery):
    def __init__(self):
        super().__init__()
        self.repository = BotRepository()

    async def handle(
            self,
            *,
            user_id: typing.Union[str, UUID],
            session: AsyncSession,
            key: str = 'user_id'
    ) -> BaseBot | tuple[ChildBot, ...]:
        bots = await self.repository.get_all_by_key(
            session=session,
            id_=user_id,
            table=BotTable,
            key=key
        ) or []
        return tuple(ChildBot.model_validate(bot) for bot in bots)

    async def get_all_by_ids(
            self,
            session,
            *,
            ids_: typing.List[typing.Union[uuid.UUID, str]],
    ) -> tuple[BaseBot, ...]:
        bots = await self.repository.get_all_by_ids(
            session=session,
            ids_=ids_,
            table=BotTable,
        ) or []
        return tuple(BaseBot.model_validate(bot) for bot in bots)


class GetBotByTokenQuery(BaseBotQuery):
    def __init__(self):
        super().__init__()
        self.repository = BotRepository()


    async def handle(
            self,
            *,
            user_id: typing.Union[str, UUID],
            token: str,
            session: AsyncSession
    ) -> typing.Optional[ChildBot]:
        bot = await self.repository.get_by_token(
            table=BotTable,
            session=session,
            user_id=user_id,
            token=token
        )
        if not bot:
            return None

        return ChildBot.model_validate(bot)

    async def handle_for_any_type(
            self,
            *,
            user_id: typing.Union[str, UUID],
            token: str,
            session: AsyncSession
    ) -> typing.Optional[ChildBot]:
        bot = await self.repository.get_by_token_any_type(
            table=BotTable,
            session=session,
            user_id=user_id,
            token=token
        )
        if not bot:
            return None

        return ChildBot.model_validate(bot)

    async def handle_for_unique_id(
            self,
            *,
            unique_bot_id: str | int,
            session: AsyncSession
    ) -> typing.Optional[ChildBot]:
        bot = await self.repository.get_by_key(
            table=BotTable,
            session=session,
            id_=str(unique_bot_id),
            key='unique_bot_id'
        )
        if not bot:
            return None

        return ChildBot.model_validate(bot)

    async def handle_for_unique_ids(
            self,
            *,
            unique_bot_ids: list[str | int],
            session: AsyncSession
    ) -> list[ChildBot]:
        bots = await self.repository.get_all_by_unique_ids(
            table=BotTable,
            session=session,
            ids_=unique_bot_ids,
        ) or []
        bots = bots or []
        return [ChildBot.model_validate(bot) for bot in bots]

    async def handle_for_unique_with_deleted(
            self,
            *,
            unique_bot_id: str | int,
            session: AsyncSession
    ) -> typing.Optional[ChildBot]:
        bot = await self.repository.get_by_key_with_deleted(
            table=BotTable,
            session=session,
            id_=str(unique_bot_id),
            key='unique_bot_id'
        )
        if not bot:
            return None

        return ChildBot.model_validate(bot)


class GetBotByIdAndUserIdQuery(BaseBotQuery):
    def __init__(self):
        super().__init__()
        self.repository = BotRepository()

    async def handle(
            self,
            *,
            user_id: typing.Union[str, UUID],
            bot_id: typing.Union[str, UUID],
            session: AsyncSession
    ) -> typing.Optional[ChildBot]:
        bot = await self.repository.get_by_user_id(
            table=BotTable,
            session=session,
            id_=bot_id,
            user_id=user_id
        )
        if not bot:
            return None

        return ChildBot.model_validate(bot)


class GetAllBotInfoByUserIdQuery(BaseBotQuery):

    def __init__(self):
        super().__init__()
        self.repository = BotRepository()

    async def handle(
            self,
            *,
            user_id: typing.Union[str, UUID],
            bot_id: typing.Union[str, UUID],
            session: AsyncSession
    ) -> typing.Optional[ChildBotInfo]:
        bot = await self.repository.get_by_user_id_full_load(
            table=BotTable,
            session=session,
            id_=bot_id,
            user_id=user_id
        )
        if not bot:
            return

        return ChildBotInfo.model_validate(bot)

    async def handle_for_token(
            self,
            *,
            user_id: typing.Union[str, UUID],
            token: str,
            session: AsyncSession
    ) -> typing.Optional[ChildBotInfo]:
        bot = await self.repository.get_by_user_id_full_load(
            table=BotTable,
            session=session,
            id_=token,
            user_id=user_id,
            key='token'
        )
        if not bot:
            return

        return ChildBotInfo.model_validate(bot)
