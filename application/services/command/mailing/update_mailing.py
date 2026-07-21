from core.main.tools import MailingPost
from domain.mailings import UpdateMailing
from domain.mailings.repositories import MailingRepository
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.persistence.mailings import Mailing


class UpdateMailingPostService:
    def __init__(self):
        self.repository = MailingRepository()

    async def update(
        self,
        *,
        _id: str,
        bot_id: str,
        post_data: MailingPost,
        session: AsyncSession
    ):
        post_dict = {"id": _id, **post_data.to_dict(), "bot_id": bot_id}
        mailing: UpdateMailing = UpdateMailing(**post_dict)
        await self.repository.update(
            session=session,
            table=Mailing(**mailing.model_dump())
        )

        return True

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
            table=Mailing,
            data=data,
            key=key
        )
        return updated
