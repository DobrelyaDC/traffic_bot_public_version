from enum import StrEnum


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
