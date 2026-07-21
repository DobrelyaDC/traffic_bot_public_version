from pydantic import BaseModel, Field
from copy import deepcopy
from typing import Optional, List, Dict
from uuid import UUID
from datetime import datetime
from .enums import MailingStatusChoices, IgnoreMailingsChoices
from ..base.models import CreatedUpdatedAtModel, DeletedModel


class BaseMailingModel(BaseModel):
    id: str | UUID

    class Config:
        from_attributes = True

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()

    @classmethod
    def factory(cls, id_: str | UUID, **data):
        return cls(id=id_, **data)


class BaseMailing(BaseMailingModel, CreatedUpdatedAtModel, DeletedModel):
    text: Optional[str] = Field(None, max_length=7200)
    html_text: Optional[str] = Field(None, max_length=7200)
    md_text: Optional[str] = Field(None, max_length=7200)
    media_url: Optional[str] = None
    file_id: Optional[str] = None
    options: List[str] = []
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    format: Optional[str] = None
    phone_number: Optional[str] = None
    vcard: Optional[str] = None
    buttons_url: Optional[str] = None
    preview: bool = True
    parse_mode: Optional[str] = None
    cleaning: Optional[int] = None
    bot_id: Optional[str]
    media_group_data: Optional[list[dict]]
    has_spoiler: bool = False
    status: MailingStatusChoices = MailingStatusChoices.SCHEDULED
    schedule_task_id: Optional[str] = None
    copy_mailing_bot_ids: Optional[List[str]] = None
    scheduled_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None

    def to_post(self) -> dict:
        data = deepcopy(self.model_dump())
        keys_to_ignore = ["id", "bot_id"]
        return {key: value for key, value in data.items() if key not in keys_to_ignore}


class CreateMailing(BaseMailing):
    pass


class UpdateMailing(BaseMailing):
    id: str

class IgnoreMailing(BaseMailingModel):
    source_type: IgnoreMailingsChoices
