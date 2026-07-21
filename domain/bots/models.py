import datetime
import typing
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from .enums import BotType
from ..base.models import CreatedAtModel, DeletedModel
from ..users import User


class BaseBotModel(BaseModel):
    id: UUID

    class Config:
        from_attributes = True

    @classmethod
    def factory(cls, id_: UUID | str, **data):
        return cls(id=id_, **data)

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()


class BaseBot(BaseBotModel, CreatedAtModel, DeletedModel):
    id: UUID
    name: typing.Optional[str] = Field(unique=True)
    user_id: typing.Optional[str] = Field(unique=True)
    token: typing.Optional[str] = None
    bot_type: typing.Optional[BotType] = None
    unique_bot_id: typing.Optional[str] = None

    def mark_soft_deleted(self):
        self.deleted = True

    def un_mark_soft_deleted(self):
        self.deleted = False

    @field_validator("user_id", "unique_bot_id", mode='before')
    def transform_id_to_str(cls, value) -> str:
        return str(value) if value else None


class ChildBot(BaseBot):
    id: UUID
    name: str = ""
    token: str = ""
    user_id: str = ""
    bot_type: BotType = None
    unique_bot_id: typing.Optional[str] = None

    class Config:
        from_attributes = True


class CreateBot(BaseBot):
    pass


class UpdateBot(BaseBot):
    def update_token(self, token: str):
        self.token = token

    def update_admin(self, user_id: str):
        self.user_id = user_id


class DeleteBot(BaseBot):
    pass


class ChildBotInfo(BaseBot):
    id: UUID
    name: str = ""
    token: str = ""
    unique_bot_id: typing.Optional[str] = None
    user: User
    admins: typing.Optional[typing.List[User]] = []

    class Config:
        from_attributes = True

    @field_validator("admins", mode='before')
    def replace_none_with_empty_list(cls, v) -> str:
        return v if v is not None else []


class CreateBotAdmin(BaseBotModel):
    id: UUID
    bot_id: str
    user_id: str

    @staticmethod
    def factory(id_: UUID | str, **data):
        return CreateBotAdmin(id=id_, **data)

    @field_validator("user_id", mode='before')
    def transform_id_to_str(cls, value) -> str:
        return str(value)
