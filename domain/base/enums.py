from enum import StrEnum


class BaseStatusChoices(StrEnum):
    SUCCESS = 'success'
    RUNNING = 'running'
    SCHEDULED = 'scheduled'
    FAILED = 'failed'
    STOPPED = 'stopped'
