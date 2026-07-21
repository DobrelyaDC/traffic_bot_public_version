import typing
from datetime import datetime

from pydantic import BaseModel


class CreatedAtModel(BaseModel):
    created_at: typing.Optional[datetime] = None


class CreatedUpdatedAtModel(CreatedAtModel):
    updated_at: typing.Optional[datetime] = None
    deleted: bool = False


class DeletedModel(BaseModel):
    deleted: bool = False
