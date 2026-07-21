import typing
from uuid import UUID

from domain.greetings.models import BaseGreetingChain
from domain.greetings.repositories import GreetingChainRepository
from infrastructure.persistence.greetings import GreetingChain
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseGreetingChainQuery


class GetAllGreetingsChainsByBotIdQuery(BaseGreetingChainQuery):
    def __init__(self):
        super().__init__()
        self.repository = GreetingChainRepository()

    async def handle(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession,
    ) -> tuple[BaseGreetingChain, ...]:
        greeting_chains = await self.repository.get_all_by_key(
            session=session,
            table=GreetingChain,
            key='bot_id',
            id_=str(bot_id),
        ) or []
        return tuple(BaseGreetingChain.model_validate(greeting_chain) for greeting_chain in greeting_chains)


class GetGreetingChainByIdQuery(BaseGreetingChainQuery):
    def __init__(self):
        super().__init__()
        self.repository = GreetingChainRepository()

    async def handle(
            self,
            *,
            id_: typing.Union[str, UUID],
            session: AsyncSession
    ) -> typing.Optional[BaseGreetingChain]:
        greeting_chain = await self.repository.get_by_key(
            session=session,
            id_=id_,
            table=GreetingChain
        )
        if not greeting_chain:
            return None
        return BaseGreetingChain.model_validate(greeting_chain)
