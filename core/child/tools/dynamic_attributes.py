import datetime
from string import Formatter
from zoneinfo import ZoneInfo

from core.main.tools import GreetingPost, CaptchaPost, MailingPost
from domain.users_state.models import UserStatsData


class PlaceholderFormatter(Formatter):
    def get_value(self, key, args, kwargs):
        if key in kwargs:
            return kwargs.get(key, '{' + str(key).strip() + '}')
        return '{}'


class DynamicAttributesStringBuilder:
    def __init__(self, user: UserStatsData | dict, time: datetime.datetime):
        self.user = UserStatsData.generate_dto(user) if not isinstance(user, UserStatsData) else user
        self.time = time

    def build(self, template_str):
        s = PlaceholderFormatter()
        return s.format(
            template_str,
            id=self.user.id,
            username=self.user.username or '',
            fname=self.user.first_name or '',
            lname=self.user.last_name or '',
            fullname="{} {}".format(self.user.first_name if self.user.first_name else "",
                                    self.user.last_name if self.user.last_name else "").strip(),
            anyname=self.user.username if self.user.username else "{} {}".format(
                self.user.first_name if self.user.first_name else "",
                self.user.last_name if self.user.last_name else "").strip(),
            date=self.time.strftime("%d.%m.%Y %H:%M:%S"),
            h=self.time.strftime("%H"),
            m=self.time.strftime("%M"),
            s=self.time.strftime("%S"),
            day=self.time.strftime("%d"),
            month=self.time.strftime("%m"),
            year=self.time.strftime("%Y"),
        )


def apply_dynamic_attributes(*, target: GreetingPost | CaptchaPost | MailingPost,
                             user_data: UserStatsData, tz: str) -> str:
    target.text = DynamicAttributesStringBuilder(
        user=user_data,
        time=datetime.datetime.now(tz=ZoneInfo(tz))
    ).build(target.text)
    return target.text
