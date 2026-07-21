import typing
from copy import deepcopy
from uuid import UUID

from pydantic import BaseModel, Field

from domain.base.models import CreatedUpdatedAtModel, DeletedModel


class BaseCreativeModel(BaseModel):
    id: UUID

    class Config:
        from_attributes = True

    @classmethod
    def factory(cls, id_: UUID | str, **data):
        return cls(id=id_, **data)

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()


class BaseCreative(BaseCreativeModel, CreatedUpdatedAtModel, DeletedModel):
    id: UUID
    name: typing.Optional[str] = ""
    text: str = Field(max_length=7200, allow_none=True)
    html_text: str = Field(max_length=7200, allow_none=True)
    md_text: str = Field(max_length=7200, allow_none=True)
    media_url: typing.Optional[str] = ""
    file_id: typing.Optional[str] = ""
    format: typing.Optional[str] = ""
    options: typing.List[str] = []
    first_name: typing.Optional[str] = ""
    last_name: typing.Optional[str] = ""
    phone_number: typing.Optional[str] = ""
    vcard: typing.Optional[str] = ""
    buttons_url: typing.Optional[str] = ""
    preview: bool = True
    parse_mode: typing.Optional[str] = ""
    bot_id: typing.Optional[str] = ""
    media_group_data: typing.Optional[list[dict]] = None
    has_spoiler: bool = False

    class Config:
        from_attributes = True

    def to_post(self) -> dict:
        data = deepcopy(self.model_dump())
        keys_to_ignore = ["id", "bot_id"]
        return {
            key: value for key, value in data.items() if key not in keys_to_ignore
        }


class CreateCreative(BaseCreative):
    pass


class UpdateCreativePost(BaseCreative):
    id: str
    pass
