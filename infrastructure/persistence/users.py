from sqlalchemy import DECIMAL, INT, Boolean, Column, String, DateTime, func, JSON
from sqlalchemy.orm import relationship

from .base import SharedBase, Base, DeletedMixin, CreatedUpdatedAtMixin


class User(SharedBase):
    __tablename__ = 'users'

    id = Column(String, primary_key=True)
    username = Column(String, index=True, unique=True)
    first_name = Column(String)
    last_name = Column(String)
    user_id = Column(String, index=True, unique=True)
    locale = Column(String, default='', nullable=True)
    email = Column(String, default='', nullable=True)
    admin = Column(Boolean, default=False)
    banned = Column(Boolean, default=False)
    bots = relationship("Bot", back_populates="user", cascade="all, delete-orphan")

    admin_of_bots = relationship("Bot", secondary="bot_admins", back_populates='admins')

    balance = Column(DECIMAL(precision=18, scale=2), nullable=True, default=0.0)
    referral_percent = Column(INT, nullable=True, default=50)

    referral_user_id = Column(String, nullable=True)
    total_referral_users = Column(INT, nullable=True, default=0)
    total_collected_from_referrals = Column(DECIMAL(precision=18, scale=2), nullable=True, default=0.0)

    created_at = Column(DateTime(timezone=True), default=func.now())
    lottery_ticket = Column(String, default='', nullable=True)


class UserSettings(Base, CreatedUpdatedAtMixin, DeletedMixin):
    __tablename__ = 'user_settings'

    id = Column(String, primary_key=True)
    keyboard = Column(JSON, nullable=True)
    user_id = Column(String, unique=True, index=True)
    user_unique_id = Column(String, unique=True, index=True)
