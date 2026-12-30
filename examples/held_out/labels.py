"""Shipping label purchases and cancellation credits."""

from collections.abc import Callable
from uuid import uuid4 as new_id

import httpx
from tenacity import retry, stop_after_attempt

# Label purchases and reversals share the carrier's account endpoint.
API = "https://postage.example/labels"


@retry(stop=stop_after_attempt(3))
def buy_label(parcel: str) -> None:
    """Purchase postage for a packed parcel."""
    purchase = str(new_id())
    headers = {"Idempotency-Key": purchase}
    httpx.post(API, headers=headers, json={"parcel": parcel}).raise_for_status()


@retry(stop=stop_after_attempt(3))
def buy_return_label(parcel: str, purchase: str) -> None:
    """Purchase return postage for an existing return authorization."""
    headers = {"Idempotency-Key": purchase, "X-Trace": str(new_id())}
    httpx.post(
        f"{API}/returns", headers=headers, json={"parcel": parcel}
    ).raise_for_status()


@retry(stop=stop_after_attempt(2))
def claim_credit(label: str, reference: Callable[[], str]) -> None:
    """Request a credit for an unused label using the account reference provider."""
    httpx.post(
        f"{API}/{label}/credit", headers={"Idempotency-Key": reference()}
    ).raise_for_status()
