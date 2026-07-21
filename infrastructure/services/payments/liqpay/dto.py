from dataclasses import dataclass
from enum import Enum
from typing import Optional


class PaymentStatus(str, Enum):
    SUCCESS = "success"
    ERROR = "error"
    FAILURE = "failure"
    REVERSED = "reversed"
    SUBSCRIBED = "subscribed"
    UNSUBSCRIBED = "unsubscribed"


@dataclass
class WebhookData:
    acq_id: Optional[int] = None
    action: Optional[str] = None
    agent_commission: Optional[float] = None
    amount: Optional[float] = None
    amount_bonus: Optional[float] = None
    amount_credit: Optional[float] = None
    amount_debit: Optional[float] = None
    authcode_credit: Optional[str] = None
    authcode_debit: Optional[str] = None
    bonus_procent: Optional[float] = None
    bonus_type: Optional[str] = None
    card_token: Optional[str] = None
    code: Optional[str] = None
    commission_credit: Optional[float] = None
    commission_debit: Optional[float] = None
    create_date: Optional[str] = None
    currency: Optional[str] = None
    currency_credit: Optional[str] = None
    currency_debit: Optional[str] = None
    description: Optional[str] = None
    end_date: Optional[str] = None
    err_code: Optional[str] = None
    err_description: Optional[str] = None
    info: Optional[str] = None
    ip: Optional[str] = None
    is_3ds: Optional[bool] = None
    liqpay_order_id: Optional[str] = None
    moment_part: Optional[str] = None
    mpi_eci: Optional[int] = None
    order_id: Optional[str] = None
    payment_id: Optional[int] = None
    paytype: Optional[str] = None
    public_key: Optional[str] = None
    receiver_commission: Optional[float] = None
    sign: Optional[str] = None
    rrn_credit: Optional[str] = None
    rrn_debit: Optional[str] = None
    sender_bonus: Optional[float] = None
    sender_card_bank: Optional[str] = None
    sender_card_country: Optional[str] = None
    sender_card_mask2: Optional[str] = None
    sender_card_type: Optional[str] = None
    sender_commission: Optional[float] = None
    sender_first_name: Optional[str] = None
    sender_last_name: Optional[str] = None
    sender_phone: Optional[str] = None
    status: Optional[PaymentStatus] = None
    transaction_id: Optional[int] = None
    type: Optional[str] = None
    version: Optional[int] = None
    language: Optional[str] = None

    def is_success(self) -> bool:
        return self.status in {PaymentStatus.SUCCESS}

    def is_failed(self) -> bool:
        return self.status in {PaymentStatus.FAILURE, PaymentStatus.ERROR}
