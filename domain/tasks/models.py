import datetime
import typing
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from .enums import TaskStatusChoices
from ..base.models import CreatedAtModel


class BaseTaskModel(BaseModel):
    id: UUID

    class Config:
        from_attributes = True

    @classmethod
    def factory(cls, id_: UUID | str, **data):
        return cls(id=id_, **data)

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()


class TaskBase(BaseTaskModel, CreatedAtModel):
    id: typing.Optional[str] = None
    status: typing.Optional[TaskStatusChoices | str] = TaskStatusChoices.SCHEDULED
    task_type: typing.Optional[str] = None
    eta: typing.Optional[datetime.datetime] = None
    expire: typing.Optional[datetime.datetime] = None
    submitted_args: typing.Optional[tuple] = None
    submitted_kwargs: typing.Optional[dict] = None
    result: typing.Optional[dict] = None
    lock_task_id: typing.Optional[str] = None
    date_done: typing.Optional[datetime.datetime] = None

    class Config:
        from_attributes = True
        allow_extra = True

    def set_progress(self):
        self.status = TaskStatusChoices.PROGRESS

    def set_requested(self, lock_task_id: typing.Optional[str]):
        self.status = TaskStatusChoices.REQUESTED
        self.lock_task_id = lock_task_id

    def set_success(self, result: typing.Optional[dict] = None):
        self.date_done = datetime.datetime.now(ZoneInfo('UTC'))
        self.status = TaskStatusChoices.SUCCESS
        self.result = result or {}

    def set_scheduled(self, *, id_, eta, task_type, expire=None, submitted_args=None, submitted_kwargs=None):
        self.id = id_
        self.task_type = task_type
        self.status = TaskStatusChoices.SCHEDULED
        self.eta = eta
        self.expire = expire
        self.submitted_args = submitted_args
        self.submitted_kwargs = submitted_kwargs

    def set_failed(self, result: typing.Optional[dict | str] = None):
        self.status = TaskStatusChoices.FAILED
        self.result = {"error": result}
        self.date_done = datetime.datetime.now(ZoneInfo('UTC'))

    def set_expired(self):
        self.status = TaskStatusChoices.EXPIRED
        self.date_done = datetime.datetime.now(ZoneInfo('UTC'))

    def set_new_eta(self, eta, expire_days=5):
        self.status = TaskStatusChoices.SCHEDULED
        self.eta = eta
        self.date_done = None
        self.expire = self.eta + datetime.timedelta(days=expire_days)
        self.result = None
        self.lock_task_id = None
        return {
            "status": self.status,
            "eta": self.eta,
            "date_done": self.date_done,
            "expire": self.expire,
            "result": None,
            "lock_task_id": None
        }

    def update_target_model(self, model):
        model.id = self.id
        model.status = self.status
        model.task_type = self.task_type
        model.expire = self.expire
        model.eta = self.eta
        model.submitted_args = self.submitted_args
        model.submitted_kwargs = self.submitted_kwargs
        model.result = self.result
        model.lock_task_id = self.lock_task_id
        model.date_done = self.date_done
        return model


class UpdateTaskBase(TaskBase):
    id: typing.Optional[str] = None
