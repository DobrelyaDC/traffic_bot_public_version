from sqlalchemy import Column, DateTime, func, Boolean
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()
SharedBase = declarative_base()


class CreatedAtMixin(object):
    created_at = Column(DateTime(timezone=True), default=func.now())


class CreatedUpdatedAtMixin(CreatedAtMixin):
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())


class DeletedMixin(object):
    deleted = Column(Boolean(), default=False)
