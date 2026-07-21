from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseMailingQuery
from domain.mailings.models import IgnoreMailing, IgnoreMailingsChoices
from domain.mailings.repositories import MailingRepository


class GetIgnoreMailingsByContentTypeQuery(BaseMailingQuery):
    def __init__(self):
        super().__init__()
        self.repository = MailingRepository()

    async def handle(
        self,
        *,
        source_type: IgnoreMailingsChoices,
        session: AsyncSession,
    ) -> list[IgnoreMailing]:
        ignore_mailings = await self.repository.get_ignore_mailings(
            session=session,
            source_type=source_type,
        ) or []
        return list(IgnoreMailing.model_validate(ignore_mailing) for ignore_mailing in ignore_mailings)
