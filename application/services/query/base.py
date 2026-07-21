
from domain.base.repositories import BaseRepository
from domain.bots.models import BaseBot
from domain.channel_settings import BaseChannelSettings
from domain.channels import BaseChannel
from domain.creatives import BaseCreative
from domain.orders import BaseOrder
from domain.users.models import User, UserSettings
from domain.settings.models import BaseBotSettings
from domain.captcha_posts.models import BaseCaptchaPost
from domain.greetings.models import BaseGreeting, BaseGreetingChain
from domain.mailings.models import BaseMailing
from domain.cleaning.models import BaseCleaning
from domain.bulk_requests.models import BaseBulkRequest


class BaseBotQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> BaseBot:
        return BaseBot.factory(id_=self.repository.generate_id(), name="Not exists!")


class BaseUserQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> User:
        return User.factory(id_=self.repository.generate_id(), username="Not exists!")


class BaseBotSettingsQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> BaseBotSettings:
        return BaseBotSettings.factory(id_=self.repository.generate_id(), name="Not exists!")


class BaseUserSettingsQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> UserSettings:
        return UserSettings.factory(id_=self.repository.generate_id(), username="Not exists!")


class BaseCreativeQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> BaseCreative:
        return BaseCreative.factory(id_=self.repository.generate_id(), name="Not exists!")


class BaseChannelQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> BaseChannel:
        return BaseChannel.factory(id_=self.repository.generate_id(), name="Not exists!")


class BaseChannelSettingsQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> BaseChannelSettings:
        return BaseChannelSettings.factory(id_=self.repository.generate_id(), name="Not exists!")


class BaseCaptchaPostQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> BaseCaptchaPost:
        return BaseCaptchaPost.factory(id_=self.repository.generate_id(), name="Not exists!")


class BaseGreetingQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> BaseGreeting:
        return BaseGreeting.factory(id_=self.repository.generate_id(), name="Not exists!")


class BaseMailingQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> BaseMailing:
        return BaseMailing.factory(id_=self.repository.generate_id(), name="Not exists!")


class BaseCleaningQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> BaseCleaning:
        return BaseCleaning.factory(id_=self.repository.generate_id(), name="Not exists!")


class BaseBulkRequestQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> BaseBulkRequest:
        return BaseBulkRequest.factory(id_=self.repository.generate_id(), name="Not exists!")


class BaseOrderQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> BaseChannel:
        return BaseOrder.factory(id_=self.repository.generate_id(), name="Not exists!")


class BaseGreetingChainQuery:
    def __init__(self):
        self.repository: BaseRepository = BaseRepository()

    async def get_default(self) -> BaseGreeting:
        return BaseGreetingChain.factory(id_=self.repository.generate_id(), name="Not exists!")
