from enum import StrEnum


class BotSubscriptionTypes(StrEnum):
    FREE = 'free'
    PRIME = 'prime'
    PRIME_PRO = 'prime.pro'
    PRIME_BUSINESS = 'prime.business'


class CaptchaEnums(StrEnum):
    off = "off"
    before_greeting = "before_greeting"
    after_greeting = "after_greeting"


class GreetingEnums(StrEnum):
    after_request = "after_request"
    repeat_request = "repeat_request"
    after_joined = "after_joined"
    goodbye = "goodbye"
    auto_answer = "auto_answer"


class MailingStatusChoices(StrEnum):
    SUCCESS = 'success'
    SCHEDULED = 'scheduled'
    RUNNING = 'running'
    FAILED = 'failed'
    STOPPED = 'stopped'


class TaskStatusChoices(StrEnum):
    SCHEDULED = 'scheduled'
    REQUESTED = 'requested'
    PROGRESS = 'progress'
    SUCCESS = 'success'
    FAILED = 'failed'
    EXPIRED = 'expired'


class UsersStateActions(StrEnum):
    ANALYZE = "analyze"
    MAILING = "mailing"
    CLEANING = "cleaning"
    BULK_ACCEPT = "bulk_accept"
    BULK_DECLINE = "bulk_decline"
    BULK_EXPIRE = "bulk_expire"
    BULK_COLLECT_STATS = "bulk_collect_stats"
    ADMIN_MAILING = "admin_mailing"


class CleaningEnums(StrEnum):
    global_cleaning = "global_cleaning"
    only_greetings = "only_greetings"
    only_mailings = "only_mailings"


class RegularCleaningEnums(StrEnum):
    every_day = "every_day"
    every_other_day = "every_other_day"


class CleaningStatusChoices(StrEnum):
    SUCCESS = 'success'
    SCHEDULED = 'scheduled'
    RUNNING = 'running'
    FAILED = 'failed'
    STOPPED = 'stopped'


class RequestsHandleTypeChoices(StrEnum):
    APPROVE_ALL = 'approve_all'
    DECLINE_ALL = 'decline_all'
    EXPIRE = 'expire_all'
    CANCEL_ALL = 'cancel_all'


class BulkRequestStatusChoices(StrEnum):
    SUCCESS = 'success'
    SCHEDULED = 'scheduled'
    RUNNING = 'running'
    FAILED = 'failed'
    STOPPED = 'stopped'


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


class OrderStatusChoices(StrEnum):
    CREATED = 'created'
    FAILED = 'failed'
    PAID = 'paid'


class PaymentSystemChoices(StrEnum):
    CRYPTOMUS = 'cryptomus'
    LIQPAY = 'liqpay'
    TG_STARS = 'tg_stars'


class EntityTypeChoices(StrEnum):
    POSTING = 'posting'
    TRAFFIC = 'traffic'


class IgnoreMailingsChoices(StrEnum):
    bot_id = 'bot_id'
    bot_user_id = 'bot_user_id'
