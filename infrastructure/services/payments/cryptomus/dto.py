from dataclasses import dataclass
from enum import Enum
from typing import Optional


class PaymentStatus(str, Enum):
    CONFIRM_CHECK = "confirm_check"
    PAID = "paid"
    PAID_OVER = "paid_over"
    FAIL = "fail"
    WRONG_AMOUNT = "wrong_amount"
    CANCEL = "cancel"
    SYSTEM_FAIL = "system_fail"
    REFUND_PROCESS = "refund_process"
    REFUND_FAIL = "refund_fail"
    REFUND_PAID = "refund_paid"


@dataclass
class WebhookData:
    type: Optional[str] = None
    uuid: Optional[str] = None
    order_id: Optional[str] = None
    amount: Optional[str] = None
    payment_amount: Optional[str] = None
    payment_amount_usd: Optional[str] = None
    merchant_amount: Optional[str] = None
    commission: Optional[str] = None
    is_final: Optional[bool] = None
    status: Optional[PaymentStatus] = None
    from_address: Optional[str] = None
    wallet_address_uuid: Optional[str] = None
    network: Optional[str] = None
    currency: Optional[str] = None
    payer_currency: Optional[str] = None
    payer_amount: Optional[str] = None
    payer_amount_exchange_rate: Optional[str] = None
    additional_data: Optional[str] = None
    transfer_id: Optional[str] = None
    txid: Optional[str] = None
    sign: Optional[str] = None

    def is_success(self) -> bool:
        return self.status in {PaymentStatus.PAID, PaymentStatus.PAID_OVER}

    def is_failed(self) -> bool:
        return self.status in {PaymentStatus.FAIL, PaymentStatus.SYSTEM_FAIL, PaymentStatus.REFUND_FAIL}
