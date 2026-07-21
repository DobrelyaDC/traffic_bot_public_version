import typing
from uuid import UUID

from domain.greetings.models import BaseGreeting, BaseGreetingWithChain
from domain.greetings.repositories import GreetingRepository
from infrastructure.persistence.greetings import Greeting
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseGreetingQuery


class GetAllGreetingsByBotIdQuery(BaseGreetingQuery):
    def __init__(self):
        super().__init__()
        self.repository = GreetingRepository()

    async def handle(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession,
            chain_id: typing.Optional[str] = None
    ) -> tuple[BaseGreeting, ...]:
        greetings = await self.repository.get_current_bot_greetings(
            session=session,
            bot_id=bot_id,
            chain_id=chain_id,
            with_lock=False
        ) or []
        return tuple(BaseGreeting.model_validate(greeting) for greeting in greetings)

    async def get_all_chains(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession
    ) -> tuple[BaseGreetingWithChain, ...]:
        greetings = await self.repository.get_current_bot_greetings_all_chains(
            session=session,
            bot_id=bot_id,
            with_lock=False
        ) or []
        return tuple(BaseGreetingWithChain.model_validate(greeting) for greeting in greetings)

    async def get_greetings_count_by_ids(
            self,
            *,
            bot_ids: typing.List[typing.Union[str, UUID]],
            session: AsyncSession,
            key: str = 'bot_id'
    ) -> int:
        return await self.repository.get_count_by_list_key(
            session=session,
            ids_=bot_ids,
            table=Greeting,
            key=key
        ) or 0

    async def get_current_bot_greetings(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession,
            chain_id: typing.Optional[str] = None,
            with_lock: bool = True
    ) -> list:
        return await self.repository.get_current_bot_greetings(
            session=session,
            bot_id=bot_id,
            chain_id=chain_id,
            with_lock=with_lock
        ) or []

    async def get_current_bot_greetings_by_type(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            greeting_type: str,
            session: AsyncSession,
            chain_id: typing.Optional[str] = None,
            with_lock: bool = False
    ) -> list:
        return await self.repository.get_current_bot_greetings_by_type(
            session=session,
            greeting_type=greeting_type,
            chain_id=chain_id,
            bot_id=bot_id,
            with_lock=with_lock
        ) or []


class GetGreetingByIdQuery(BaseGreetingQuery):
    def __init__(self):
        super().__init__()
        self.repository = GreetingRepository()

    async def handle(
            self,
            *,
            id_: typing.Union[str, UUID],
            session: AsyncSession
    ) -> typing.Optional[BaseGreeting]:
        greeting = await self.repository.get_by_key(
            session=session,
            id_=id_,
            table=Greeting
        )
        if not greeting:
            return None
        return BaseGreeting.model_validate(greeting)
