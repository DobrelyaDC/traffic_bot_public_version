from application.services.query.greetings.get_greetings import GetGreetingByIdQuery
from domain.greetings.repositories import GreetingRepository
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.persistence.greetings import Greeting


class DeleteGreetingService:
    def __init__(self):
        self.repository = GreetingRepository()

    async def handle(
        self, *,
        greeting_id: str,
        session: AsyncSession
    ):
        greeting = await GetGreetingByIdQuery().handle(
            id_=greeting_id,
            session=session
        )
        if greeting:
            return await self.repository.delete_with_order(
                session=session,
                greeting_id=greeting.id,
                bot_id=greeting.bot_id,
                chain_id=greeting.chain_id,
                order_id=greeting.order_id,
                greeting_type=greeting.greeting_type
            )
        return False
