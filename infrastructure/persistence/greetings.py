from sqlalchemy import (
    ARRAY,
    JSON,
    Boolean,
    Column,
    Integer,
    String,
    Enum, ForeignKey
)
from sqlalchemy.orm import relationship

from .base import Base, CreatedUpdatedAtMixin, DeletedMixin
from .enums import GreetingEnums


class Greeting(Base, CreatedUpdatedAtMixin, DeletedMixin):
    __tablename__ = 'greetings'

    id = Column(String, primary_key=True)
    name = Column(String, nullable=True)
    text = Column(String(length=7200), nullable=True)
    html_text = Column(String(length=7200), nullable=True)
    md_text = Column(String(length=7200), nullable=True)
    media_url = Column(String, nullable=True)
    file_id = Column(String, nullable=True)
    format = Column(String, nullable=True)
    options = Column(ARRAY(String), nullable=True)
    first_name = Column(String, nullable=True)
    last_name = Column(String, nullable=True)
    phone_number = Column(String, nullable=True)
    vcard = Column(String, nullable=True)
    buttons_url = Column(String, nullable=True)
    preview = Column(Boolean, default=True)
    parse_mode = Column(String, nullable=True)
    greeting_type = Column(
        Enum(GreetingEnums, name='greetings_type_enum'),
        default=GreetingEnums.after_request
    )
    delay = Column(Integer, default=0)
    cleaning = Column(Integer, default=0)
    repeat_joined = Column(Integer, default=1800)

    bot_id = Column(String, index=True)
    media_group_data = Column(JSON, nullable=True, default=None)
    has_spoiler = Column(Boolean, default=False)
    order_id = Column(Integer, nullable=False, default=1)
    chain_id = Column(String, ForeignKey("greetings_chain.id", ondelete="CASCADE"), index=True, nullable=True)
    chain = relationship("GreetingChain", back_populates="greetings")


class GreetingChain(Base, CreatedUpdatedAtMixin, DeletedMixin):
    __tablename__ = 'greetings_chain'

    id = Column(String, primary_key=True)
    name = Column(String, nullable=True)
    links = Column(JSON, nullable=True, default=None)
    bot_id = Column(String, index=True)

    greetings = relationship(Greeting, back_populates="chain", cascade="all, delete")
