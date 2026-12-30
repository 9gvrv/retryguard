"""Adapters for the carrier, warehouse and card processor."""

import httpx
from tenacity import retry, stop_after_attempt

from .policies import CARRIER


@retry(stop=CARRIER, reraise=True)
def book_parcel(order: str, reference: str) -> None:
    """Reserve space on the carrier's next pickup."""
    httpx.post(
        "https://carrier.example/parcels",
        headers={"Idempotency-Key": reference},
        json={"order": order},
    ).raise_for_status()


@retry(stop=stop_after_attempt(4), reraise=True)
def bin_location(sku: str) -> str:
    """Resolve a pick location in the current warehouse."""
    return httpx.get(f"https://bins.example/{sku}").raise_for_status().text


@retry(stop=stop_after_attempt(3))
def charge(order: str, key: str) -> None:
    """Debit the stored payment method for an approved order."""
    httpx.post(
        "https://billing.example/debits",
        headers={"Idempotency-Key": key},
        json={"order": order},
    ).raise_for_status()
