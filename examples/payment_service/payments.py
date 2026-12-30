"""Card authorizations, reversals and merchant balance operations."""

import logging
import uuid

import httpx
import requests
from tenacity import retry, stop_after_attempt

from .provider import transfer

# Card operations share the same versioned gateway.
API = "https://cards.example/v2"


@retry(stop=stop_after_attempt(3))
def create_payment(order: str, cents: int) -> str:
    """Reserve funds and return the authorization for fulfillment."""
    response = requests.post(
        f"{API}/payments",
        json={"order": order, "cents": cents, "capture": False},
        headers={"Idempotency-Key": str(uuid.uuid4())},
        timeout=4,
    )
    response.raise_for_status()
    return response.headers["Location"]


@retry(stop=stop_after_attempt(3))
def capture_payment(auth: str, cents: int, key: str) -> str:
    """Finalize a partial or full capture under a checkout reference."""
    response = requests.post(
        f"{API}/captures",
        json={"authorization": auth, "cents": cents},
        headers={"Idempotency-Key": key},
        timeout=4,
    )
    response.raise_for_status()
    return response.headers["Location"]


@retry(stop=stop_after_attempt(2))
def refund(payment: str, cents: int) -> None:
    """Apply a credit against a settled payment."""
    refund_id = str(uuid.uuid4())
    reference = refund_id
    headers = {"Idempotency-Key": reference}
    httpx.post(
        f"{API}/payments/{payment}/refunds",
        headers=headers,
        json={"refund_id": refund_id, "cents": cents},
    ).raise_for_status()


def dispute_reference() -> str:
    """Issue a reference accepted by the disputes desk."""
    return str(uuid.uuid4())


@retry(stop=stop_after_attempt(2))
def open_dispute(payment: str, reason: str) -> None:
    """Request manual review of a contested payment."""
    key = dispute_reference()
    httpx.post(
        f"{API}/disputes",
        headers={"Idempotency-Key": key},
        json={"payment": payment, "reason": reason},
    ).raise_for_status()


@retry(stop=stop_after_attempt(4))
def pay_merchant(account: str, balance: int) -> None:
    """Sweep cleared funds to the merchant's bank."""
    key = str(uuid.uuid4())
    transfer(account, balance, key)


@retry(stop=stop_after_attempt(3))
def void_hold(hold: str, key: str) -> None:
    """Release an authorization and log a support correlation ID."""
    logging.getLogger(__name__).info("void %s trace=%s", hold, uuid.uuid4())
    httpx.post(
        f"{API}/holds/{hold}/void", headers={"Idempotency-Key": key}
    ).raise_for_status()


@retry(stop=stop_after_attempt(2))
def attach_receipt(payment: str, url: str) -> None:
    """Replace the hosted receipt link for a settled payment."""
    httpx.put(
        f"{API}/payments/{payment}/receipt",
        headers={"X-Request-ID": str(uuid.uuid4())},
        json={"url": url},
    ).raise_for_status()


@retry(stop=stop_after_attempt(2))
def request_statement(month: str) -> None:
    """Queue an end-of-month export on the reporting gateway."""
    httpx.post(f"{API}/statements", json={"month": month}).raise_for_status()
