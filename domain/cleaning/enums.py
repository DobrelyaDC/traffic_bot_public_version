from enum import StrEnum


class CleaningEnums(StrEnum):
    global_cleaning = "global_cleaning"
    only_greetings = "only_greetings"
    only_mailings = "only_mailings"


class RegularCleaningEnums(StrEnum):
    every_day = "every_day"
    every_other_day = "every_other_day"


class CleaningStatusChoices(StrEnum):
    SUCCESS = 'success'
    RUNNING = 'running'
    SCHEDULED = 'scheduled'
    FAILED = 'failed'
    STOPPED = 'stopped'
