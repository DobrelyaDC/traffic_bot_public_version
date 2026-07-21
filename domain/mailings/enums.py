from enum import StrEnum


class MailingStatusChoices(StrEnum):
    SUCCESS = 'success'
    RUNNING = 'running'
    SCHEDULED = 'scheduled'
    FAILED = 'failed'
    STOPPED = 'stopped'


class IgnoreMailingsChoices(StrEnum):
    bot_id = 'bot_id'
    bot_user_id = 'bot_user_id'
