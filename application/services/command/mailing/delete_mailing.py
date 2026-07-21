from domain.mailings.repositories import MailingRepository
from sqlalchemy.ext.asyncio import AsyncSession
from infrastructure.persistence.mailings import Mailing


class DeleteMailingService:
    def __init__(self):
        self.repository = MailingRepository()

    async def handle(
        self, *,
        mailing_id: str,
        bot_id: str,
        session: AsyncSession
    ):
        await self.repository.delete(
            session=session,
            table=Mailing,
            mailing_id=mailing_id,
            bot_id=bot_id
        )
        return True
