import typing

from sqlalchemy.ext.asyncio import AsyncSession

from domain.greetings.models import CreateGreetingChain
from domain.greetings.repositories import GreetingChainRepository
from infrastructure.persistence.greetings import GreetingChain


class CreateGreetingChainService:
    def __init__(self):
        self.repository = GreetingChainRepository()

    async def handle(
        self, *,
        bot_id: str,
        name: typing.Optional[str] = None,
        links: typing.Optional[dict | list] = None,
        session: AsyncSession,
        **kwargs
    ) -> bool | None | CreateGreetingChain:
        greeting_chain: CreateGreetingChain = CreateGreetingChain.factory(
            id_=self.repository.generate_id(),
            name=name,
            links=links,
            bot_id=str(bot_id),
        )
        is_created = await self.repository.create(
            table=GreetingChain(**greeting_chain.to_orm()),
            session=session
        )
        if is_created is None:
            return None
        return greeting_chain
