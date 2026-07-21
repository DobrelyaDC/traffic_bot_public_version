import typing
from uuid import UUID

from pydantic import BaseModel

from .enums import CaptchaEnums
from domain.base.models import CreatedUpdatedAtModel, DeletedModel


class BaseCaptchaPostModel(BaseModel):
    id: UUID

    class Config:
        from_attributes = True

    @classmethod
    def factory(cls, id_: UUID | str, **data):
        return cls(id=id_, **data)

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()


class BaseCaptchaPost(BaseCaptchaPostModel, CreatedUpdatedAtModel, DeletedModel):
    id: typing.Optional[str] = None
    name: typing.Optional[str] = None
    text: typing.Optional[str] = None
    html_text: typing.Optional[str] = None
    md_text: typing.Optional[str] = None
    media_url: typing.Optional[str] = None
    file_id: typing.Optional[str] = None
    format: typing.Optional[str] = None
    options: typing.Optional[typing.List[str]] = None
    first_name: typing.Optional[str] = None
    last_name: typing.Optional[str] = None
    phone_number: typing.Optional[str] = None
    vcard: typing.Optional[str] = None
    buttons_url: typing.Optional[str] = None
    preview: typing.Optional[bool] = True
    parse_mode: typing.Optional[str] = None
    bot_id: typing.Optional[str] = None
    status: CaptchaEnums = CaptchaEnums.before_greeting.value
    media_group_data: typing.Optional[list[dict]] = None
    disable_notification: typing.Optional[bool] = False
    resize_buttons: typing.Optional[bool] = False
    is_active: typing.Optional[bool] = True
    send_after_message_num: typing.Optional[int] = None
    has_spoiler: typing.Optional[bool] = True
    buttons_stats: typing.Optional[dict] = None
    is_optional: typing.Optional[bool] = False

    class Config:
        from_attributes = True


class CreateBaseCaptchaPost(BaseCaptchaPost):
    id: str


class UpdateBaseCaptchaPost(BaseCaptchaPost):
    id: str
