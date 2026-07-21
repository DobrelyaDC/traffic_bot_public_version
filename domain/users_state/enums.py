from enum import StrEnum


class UserStatsStatusChoices(StrEnum):
    REQUESTED = 'requested'
    SUCCESS = 'success'
    FAILED = 'failed'
    EXPIRED = 'expired'
    DECLINED = 'declined'
    SKIPPED = 'skipped'
    NO_STATUS = 'no_status'
    LEFT = 'left'
    JOINED = 'joined'


class UsersStateCollection(StrEnum):
    BOT_REQUESTS = "bot_requests"


class UsersStateActions(StrEnum):
    ANALYZE = "analyze"
    MAILING = "mailing"
    CLEANING = "cleaning"
    BULK_ACCEPT = "bulk_accept"
    BULK_DECLINE = "bulk_decline"
    BULK_EXPIRE = "bulk_expire"
    BULK_COLLECT_STATS = "bulk_collect_stats"
    ADMIN_MAILING = "admin_mailing"
