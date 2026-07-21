import typing
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from domain.base.models import CreatedUpdatedAtModel, DeletedModel


class BaseChannelModel(BaseModel):
    id: UUID

    class Config:
        from_attributes = True

    @classmethod
    def factory(cls, id_: UUID | str | str, **data):
        return cls(id=id_, **data)

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()


class BaseChannel(BaseChannelModel, CreatedUpdatedAtModel, DeletedModel):
    id: UUID
    title: typing.Optional[str]
    channel_id: typing.Optional[str] = ""
    username: typing.Optional[str] = ""
    bot_id: typing.Optional[str] = ""

    class Config:
        from_attributes = True

    @field_validator("channel_id", mode='before')
    def transform_id_to_str(cls, value) -> str:
        return str(value) if value else None


class CreateChannel(BaseChannel):
    pass
