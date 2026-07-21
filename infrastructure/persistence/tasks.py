from sqlalchemy import JSON, Column, DateTime, Enum, String, func, Boolean

from .base import Base
from .enums import TaskStatusChoices


class Task(Base):
    __tablename__ = 'tasks'

    id = Column(String, primary_key=True, index=True)
    task_type = Column(String, nullable=True)
    eta = Column(DateTime(timezone=True), nullable=True, index=True)
    expire = Column(DateTime(timezone=True), nullable=True)
    submitted_args = Column(JSON, nullable=True)
    submitted_kwargs = Column(JSON, nullable=True)
    status = Column(Enum(TaskStatusChoices), default=TaskStatusChoices.SCHEDULED, index=True, nullable=True)
    result = Column(JSON, nullable=True)
    lock_task_id = Column(String, nullable=True)
    date_done = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now())
