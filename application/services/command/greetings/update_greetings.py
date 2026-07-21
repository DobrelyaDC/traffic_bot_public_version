import typing

from application.services.query.greetings.get_greetings import GetAllGreetingsByBotIdQuery
from core.main.tools import GreetingPost
from domain.greetings import UpdateGreeting, BaseGreeting
from domain.greetings.repositories import GreetingRepository
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.persistence.greetings import Greeting


class UpdateGreetingPostService:
    def __init__(self):
        self.repository = GreetingRepository()

    async def update(
        self,
        *,
        _id: str,
        bot_id: str,
        post_data: GreetingPost,
        session: AsyncSession
    ):
        post_dict = {"id": _id, **post_data.to_dict(), "bot_id": bot_id}
        greeting: UpdateGreeting = UpdateGreeting(**post_dict)
        await self.repository.update(
            session=session,
            table=Greeting(**greeting.model_dump())
        )

        return True

    async def update_into_order(
        self, *,
        _id: str,
        bot_id: str,
        exists_post: BaseGreeting,
        post_data: GreetingPost,
        session: AsyncSession,
        **kwargs
    ):
        if exists_post.greeting_type == post_data.greeting_type:
            return await self.update(
                _id=_id,
                bot_id=bot_id,
                session=session,
                post_data=post_data
            )
        else:
            records = await GetAllGreetingsByBotIdQuery().get_current_bot_greetings_by_type(
                bot_id=bot_id,
                session=session,
                chain_id=post_data.chain_id,
                greeting_type=post_data.greeting_type,
                with_lock=True
            )
            records_count = len(records)
            order_id = records_count + 1
            post_data.order_id = order_id
            post_dict = {"id": _id, **post_data.to_dict(), "bot_id": bot_id}
            greeting: UpdateGreeting = UpdateGreeting(**post_dict)
            await self.repository.update(
                session=session,
                table=Greeting(**greeting.model_dump())
            )
        return greeting

    async def bulk_update_order(
        self,
        *,
        bot_id: str,
        greeting_type: str,
        items: typing.List[GreetingPost],
        session: AsyncSession,
        chain_id: typing.Optional[str] = None,
    ):
        async with session.begin_nested():
            records = await GetAllGreetingsByBotIdQuery().get_current_bot_greetings_by_type(
                bot_id=bot_id,
                session=session,
                chain_id=chain_id,
                greeting_type=greeting_type,
                with_lock=True
            )
            return await self.repository.bulk_update_orders(
                records=records,
                items=items,
                session=session
            )

    async def update_into_order_chain(
        self, *,
        _id: str,
        bot_id: str,
        post_data: GreetingPost,
        session: AsyncSession,
        **kwargs
    ):
        records = await GetAllGreetingsByBotIdQuery().get_current_bot_greetings_by_type(
            bot_id=bot_id,
            session=session,
            chain_id=post_data.chain_id,
            greeting_type=post_data.greeting_type,
            with_lock=True
        )
        records_count = len(records)
        order_id = records_count + 1
        post_data.order_id = order_id
        post_dict = {"id": _id, **post_data.to_dict(), "bot_id": bot_id}
        greeting: UpdateGreeting = UpdateGreeting(**post_dict)
        await self.repository.update(
            session=session,
            table=Greeting(**greeting.model_dump())
        )
        return greeting
