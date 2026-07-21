import typing

from domain.creatives.models import CreateCreative
from domain.creatives.repositories import CreativeRepository
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.persistence.creatives import Creative


class CreateCreativeService:
    def __init__(self):
        self.repository = CreativeRepository()

    async def handle(
        self, *,
        bot_id: str,
        name: str,
        text: str,
        html_text: str,
        md_text: str,
        media_url: str,
        file_id: str,
        format: str,
        options: list[str],
        first_name: str,
        last_name: str,
        phone_number: str,
        vcard: str,
        buttons_url: str,
        preview: bool,
        parse_mode: str,
        media_group_data: typing.Optional[list[dict]] = None,
        has_spoiler: bool = False,
        session: AsyncSession,
        **kwargs
    ) -> CreateCreative | None:
        creative: CreateCreative = CreateCreative.factory(
            id_=self.repository.generate_id(),
            name=name,
            text=text,
            html_text=html_text,
            md_text=md_text,
            media_url=media_url,
            file_id=file_id,
            format=format,
            options=options,
            first_name=first_name,
            last_name=last_name,
            phone_number=phone_number,
            vcard=vcard,
            buttons_url=buttons_url,
            preview=preview,
            parse_mode=parse_mode,
            bot_id=str(bot_id),
            media_group_data=media_group_data,
            has_spoiler=has_spoiler
        )
        is_created = await self.repository.create(table=Creative(**creative.to_orm()), session=session)
        if is_created is None:
            return None
        return creative
