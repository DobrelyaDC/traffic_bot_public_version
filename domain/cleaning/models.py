from copy import deepcopy
from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel

from .enums import *
from ..base.models import CreatedUpdatedAtModel, DeletedModel


class BaseCleaningModel(BaseModel):
    id: str | UUID

    class Config:
        from_attributes = True

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()

    @classmethod
    def factory(cls, id_: str | UUID, **data):
        return cls(id=id_, **data)


class BaseCleaning(BaseCleaningModel, CreatedUpdatedAtModel, DeletedModel):
    cleaning_type: Optional[CleaningEnums] = None
    bot_id: Optional[str]
    status: CleaningStatusChoices = CleaningStatusChoices.SCHEDULED
    schedule_task_id: Optional[str] = None
    copy_cleaning_bot_ids: Optional[List[str]] = None
    scheduled_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    is_regular: Optional[bool] = False

    def to_post(self) -> dict:
        data = deepcopy(self.model_dump())
        keys_to_ignore = ["id", "bot_id"]
        return {key: value for key, value in data.items() if key not in keys_to_ignore}

    def clear_greetings_allowed(self) -> bool:
        return self.cleaning_type in [CleaningEnums.global_cleaning, CleaningEnums.only_greetings]

    def clear_mailing_allowed(self) -> bool:
        return self.cleaning_type in [CleaningEnums.global_cleaning, CleaningEnums.only_mailings]


class CreateCleaning(BaseCleaning):
    pass


class UpdateCleaning(BaseCleaning):
    id: str
