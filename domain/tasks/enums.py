from enum import StrEnum


class TaskStatusChoices(StrEnum):
    SCHEDULED = 'scheduled'
    REQUESTED = 'requested'
    PROGRESS = 'progress'
    SUCCESS = 'success'
    FAILED = 'failed'
    EXPIRED = 'expired'
