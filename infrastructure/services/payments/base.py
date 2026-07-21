from abc import ABC, abstractmethod


class PaymentAdapterAbstract(ABC):
    @abstractmethod
    async def create_payment_link(
        self,
        amount: str,
        currency: str,
        order_id: str,
        url_return: str,
        url_success: str,
        discount_percent: int = 0,
        **kwargs
    ):
        pass

    @abstractmethod
    async def handle_webhook(self, data: dict, **kwargs):
        pass

    @abstractmethod
    async def test_webhook(self, data: dict):
        pass
