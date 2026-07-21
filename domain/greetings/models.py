from pydantic import BaseModel, Field
from copy import deepcopy
from typing import Optional, List
from uuid import UUID

from domain.base.models import CreatedUpdatedAtModel, DeletedModel
from domain.greetings.enums import GreetingEnums


class BaseGreetingModel(BaseModel):
    id: str | UUID

    class Config:
        from_attributes = True

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()

    @classmethod
    def factory(cls, id_: str | UUID, **data):
        return cls(id=id_, **data)


class BaseGreeting(BaseGreetingModel, CreatedUpdatedAtModel, DeletedModel):
    name: Optional[str] = None
    text: Optional[str] = Field(None, max_length=7200)
    html_text: Optional[str] = Field(None, max_length=7200)
    md_text: Optional[str] = Field(None, max_length=7200)
    media_url: Optional[str] = None
    file_id: Optional[str] = None
    format: Optional[str] = None
    options: List[str] = []
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone_number: Optional[str] = None
    vcard: Optional[str] = None
    buttons_url: Optional[str] = None
    preview: bool = True
    parse_mode: Optional[str] = None
    greeting_type: GreetingEnums = GreetingEnums.after_request
    delay: int = 0
    cleaning: int = 0
    repeat_joined: int = 1800
    bot_id: Optional[str] = ""
    media_group_data: Optional[list[dict]] = None
    has_spoiler: bool = False
    order_id: Optional[int] = 1
    chain_id: Optional[str] = None

    def to_post(self) -> dict:
        data = deepcopy(self.model_dump())
        keys_to_ignore = ["bot_id"]
        return {key: value for key, value in data.items() if key not in keys_to_ignore}


class CreateGreeting(BaseGreeting):
    pass


class UpdateGreeting(BaseGreeting):
    id: str


class BaseGreetingChain(BaseGreetingModel, CreatedUpdatedAtModel, DeletedModel):
    name: Optional[str] = None
    links: Optional[dict | list] = None
    bot_id: Optional[str] = ""

    def to_post(self) -> dict:
        data = deepcopy(self.model_dump())
        keys_to_ignore = ["bot_id"]
        return {key: value for key, value in data.items() if key not in keys_to_ignore}


class CreateGreetingChain(BaseGreetingChain):
    pass


class UpdateGreetingChain(BaseGreetingChain):
    id: str


class BaseGreetingWithChain(BaseGreeting):
    chain: Optional[BaseGreetingChain] = None
