from sqlalchemy.ext.asyncio import AsyncSession

# from domain.greetings import UpdateGreetingChain
from domain.greetings.repositories import GreetingChainRepository
from infrastructure.persistence.greetings import GreetingChain


class UpdateGreetingChainService:
    def __init__(self):
        self.repository = GreetingChainRepository()

    # ToDo: add GreetingChainPost and uncomment
    # async def update(
    #     self,
    #     *,
    #     _id: str,
    #     bot_id: str,
    #     data: GreetingChainPost,
    #     session: AsyncSession
    # ):
    #     post_dict = {"id": _id, **data.to_dict(), "bot_id": bot_id}
    #     greeting: UpdateGreetingChain = UpdateGreetingChain(**post_dict)
    #     await self.repository.update(
    #         session=session,
    #         table=GreetingChain(**greeting.model_dump())
    #     )
    #
    #     return True

    async def update_specific_fields(
        self,
        *,
        id_: str,
        data: dict,
        session: AsyncSession,
        key: str = 'id'
    ):
        updated = await self.repository.update_specific_fields(
            id_=id_,
            session=session,
            table=GreetingChain,
            data=data,
            key=key,
            handle_deleted=False
        )
        return updated
