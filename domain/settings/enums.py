from dataclasses import dataclass
from enum import StrEnum


class BotSubscriptionTypes(StrEnum):
    FREE = 'free'
    PRIME = 'prime'
    PRIME_PRO = 'prime.pro'
    PRIME_BUSINESS = 'prime.business'


class NotificationEnums(StrEnum):
    last_mailing = "last_mailing"
    last_cleaning = "last_cleaning"
    geo_lang = "geo_lang"
    subscription = "subscription"
    cleaning = "cleaning"
    end_purchase = "end_purchase"
    count_greetings = "count_greetings"
    count_creatives = "count_creatives"


class AutoAcceptEnums(StrEnum):
    off = "off"
    after_request = "after_request"
    after_captcha = "after_captcha"
    delay = "delay"
    decline_all = "decline_all"


HANDLE_ALL_MAILING_USERS = object
