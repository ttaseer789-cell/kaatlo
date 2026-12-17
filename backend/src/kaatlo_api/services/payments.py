"""Modular payment provider interface (defaults honestly to unconfigured)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from kaatlo_api.config import Settings, get_settings


class PaymentNotConfiguredError(RuntimeError):
    """Raised honestly when no live payment gateway is configured."""

    def __init__(self, message: str = "Payments are not configured yet.") -> None:
        super().__init__(message)


@dataclass(frozen=True)
class CheckoutSessionResult:
    checkout_url: str
    provider: str


class PaymentProvider(ABC):
    """Payment provider abstraction so gateways can be plugged in later cleanly."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    def create_checkout_session(
        self,
        user_id: str,
        user_email: str,
        target_plan: str,
        currency: str,
    ) -> CheckoutSessionResult: ...

    @abstractmethod
    def cancel_subscription(self, user_id: str) -> None: ...


class UnconfiguredPaymentProvider(PaymentProvider):
    """Honest default provider until a verified payment gateway is integrated."""

    @property
    def name(self) -> str:
        return "unconfigured"

    @property
    def is_configured(self) -> bool:
        return False

    def create_checkout_session(
        self,
        user_id: str,
        user_email: str,
        target_plan: str,
        currency: str,
    ) -> CheckoutSessionResult:
        raise PaymentNotConfiguredError(
            "Payments are not configured yet. No charge was made."
        )

    def cancel_subscription(self, user_id: str) -> None:
        # Local DB cancellation still proceeds cleanly in one click
        return None


def get_payment_provider(settings: Settings | None = None) -> PaymentProvider:
    cfg = settings or get_settings()
    if cfg.payment_provider.strip().lower() in ("", "unconfigured"):
        return UnconfiguredPaymentProvider()
    raise PaymentNotConfiguredError(
        f"Payment provider '{cfg.payment_provider}' is not implemented yet."
    )
