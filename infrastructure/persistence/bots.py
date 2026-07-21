from typing import TYPE_CHECKING

from sqlalchemy import (
    Column,
    ForeignKey,
    String,
    Enum
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from domain.bots import BotType
from .orders import Order

if TYPE_CHECKING:
    from .users import User

from .base import SharedBase, CreatedAtMixin, DeletedMixin


class Bot(SharedBase, CreatedAtMixin, DeletedMixin):
    __tablename__ = 'bots'

    id = mapped_column(String, primary_key=True)
    name = mapped_column(String)
    token = mapped_column(String, index=True)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.user_id"), index=True)
    user: Mapped["User"] = relationship(back_populates="bots")
    admins: Mapped[list["User"]] = relationship(secondary="bot_admins", back_populates='admin_of_bots')
    orders: Mapped[list[Order]] = relationship(back_populates="bot", cascade="all, delete-orphan")

    unique_bot_id = Column(String, nullable=True)

    bot_type = Column(
        Enum(BotType, name='bot_type'),
        default=None,
        nullable=True
    )


class BotAdmins(SharedBase, CreatedAtMixin):
    __tablename__ = 'bot_admins'

    id = Column(String, primary_key=True)
    bot_id = Column(String, ForeignKey("bots.id"))
    user_id = Column(String, ForeignKey("users.user_id"))
