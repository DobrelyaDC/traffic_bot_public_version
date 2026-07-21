from copy import deepcopy
from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel

from .enums import *  # noqa
from ..base.models import CreatedUpdatedAtModel, DeletedModel


class BaseBulkRequestModel(BaseModel):
    id: str | UUID

    class Config:
        from_attributes = True

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()

    @classmethod
    def factory(cls, id_: str | UUID, **data):
        return cls(id=id_, **data)


class BaseBulkRequest(BaseBulkRequestModel, CreatedUpdatedAtModel, DeletedModel):
    request_handle_type: Optional[RequestsHandleTypeChoices] = RequestsHandleTypeChoices.APPROVE_ALL
    channel_id: Optional[str] = None
    tg_channel_id: Optional[str] = None
    status: BulkRequestStatusChoices = BulkRequestStatusChoices.SCHEDULED
    schedule_task_id: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    is_regular: Optional[bool] = False
    total_accepted: Optional[int] = 0
    limit_subscription_approve: Optional[int] = None

    def to_post(self) -> dict:
        data = deepcopy(self.model_dump())
        keys_to_ignore = ["id", "channel_id", "tg_channel_id"]
        return {key: value for key, value in data.items() if key not in keys_to_ignore}


class CreateBulkRequest(BaseBulkRequest):
    pass


class UpdateBulkRequest(BaseBulkRequest):
    id: str
