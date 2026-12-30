"""Notification workflows invoked by account and billing workers."""

from collections.abc import Callable

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    stop_after_delay,
)

from . import sms
from .mail import deliver as send_mail
from .mail import status


@retry(stop=stop_after_attempt(3))
def welcome(address: str) -> None:
    """Send onboarding instructions after registration."""
    send_mail(address, "welcome")


def render_notice(address: str, days: int) -> None:
    """Choose a renewal template based on the remaining term."""
    template = "last-call" if days <= 1 else "renewal"
    send_mail(address, template)


@retry(stop=stop_after_attempt(2))
def renewal(address: str, days: int) -> None:
    """Notify a subscriber before the next billing cycle."""
    render_notice(address, days)


@retry(stop=stop_after_delay(15))
def fraud_alert(address: str) -> None:
    """Prioritize account protection within the worker time budget."""
    send_mail(address, "suspicious-login")


def audit_login(message: str, address: str) -> None:
    """Check the email trail before sending a login confirmation."""
    status(message)
    send_mail(address, "login-confirmed")


@retry(stop=stop_after_attempt(3))
async def shipping_text(number: str, tracking: str) -> None:
    """Tell the customer where to track a parcel."""
    await sms.deliver(number, f"Parcel: {tracking}")


@retry(stop=stop_after_attempt(2))
def optional_digest(address: str) -> bool:
    """Record a skipped digest when the vendor cannot accept it."""
    try:
        send_mail(address, "weekly")
    except Exception:
        return False
    return True


@retry(stop=stop_after_attempt(1))
def resend(address: str) -> None:
    """Handle an operator's explicit resend request."""
    send_mail(address, "receipt")


@retry(retry=retry_if_exception_type(httpx.HTTPStatusError), stop=stop_after_attempt(2))
async def verify(number: str, code: str) -> None:
    """Allow another submission on rejected gateway responses."""
    await sms.send_code(number, code)


def invite(address: str) -> None:
    """Use the team's standard invitation template."""
    send_mail(address, "team-invite")


@retry(stop=stop_after_attempt(2))
def send_receipt(address: str, suppress: Callable[[Exception], bool]) -> None:
    """Let the merchant decide which delivery failures may be ignored."""
    try:
        send_mail(address, "receipt")
    except Exception as error:
        if not suppress(error):
            raise
