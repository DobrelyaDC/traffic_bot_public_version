import typing
from copy import deepcopy
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from core.main.tools import AutoAcceptEnums
from core_settings import settings
from pydantic import BaseModel, Field

from domain.base.models import DeletedModel, CreatedUpdatedAtModel


class BaseChannelSettingsModel(BaseModel):
    id: UUID

    class Config:
        from_attributes = True

    @classmethod
    def factory(cls, id_: UUID | str, **data):
        return cls(id=id_, **data)

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()


class BaseChannelSettings(BaseChannelSettingsModel, CreatedUpdatedAtModel, DeletedModel):
    id: typing.Optional[UUID | str] = None
    invite_link: typing.Optional[str] = ""
    count_subscription: typing.Optional[int] = 0
    editors: typing.Optional[str] = ""
    channel_id: typing.Optional[str] = ""
    limit_subscription_approve: typing.Optional[int] = 0
    auto_accept_type: typing.Optional[AutoAcceptEnums] = AutoAcceptEnums.off
    delay_approve_request: typing.Optional[int] = 0
    approve_business_hours: typing.List[str] = []
    regular_accept_task_times: typing.Optional[dict] = {}

    class Config:
        from_attributes = True

    def to_dict(self) -> dict:
        data = deepcopy(self.model_dump())
        keys_to_ignore = ["channel_id"]
        return {
            key: value for key, value in data.items() if key not in keys_to_ignore
        }


class CreateChannelSettings(BaseChannelSettings):
    id: str


class UpdateChannelSettings(BaseChannelSettings):
    id: str
