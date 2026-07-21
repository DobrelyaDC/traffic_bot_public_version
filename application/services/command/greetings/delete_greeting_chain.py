from sqlalchemy.ext.asyncio import AsyncSession

from domain.greetings.repositories import GreetingChainRepository
from infrastructure.persistence.greetings import GreetingChain


class DeleteGreetingChainService:
    def __init__(self):
        self.repository = GreetingChainRepository()

    async def handle(
        self, *,
        greeting_chain_id: str,
        bot_id: str,
        session: AsyncSession
    ):
        return await self.repository.delete(
            session=session,
            table=GreetingChain,
            greeting_chain_id=greeting_chain_id,
            bot_id=str(bot_id)
        )
