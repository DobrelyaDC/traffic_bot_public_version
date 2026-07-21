from enum import StrEnum


class RequestsHandleTypeChoices(StrEnum):
    APPROVE_ALL = 'approve_all'
    DECLINE_ALL = 'decline_all'
    EXPIRE = 'expire_all'
    COLLECT_STATS = 'collect_stats'


class BulkRequestStatusChoices(StrEnum):
    SUCCESS = 'success'
    RUNNING = 'running'
    SCHEDULED = 'scheduled'
    FAILED = 'failed'
    STOPPED = 'stopped'
