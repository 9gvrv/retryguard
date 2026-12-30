"""Tenant-specific store credit and loyalty integrations."""

import uuid
from functools import cache

import httpx
from tenacity import retry, stop_after_attempt

# Credits and points share a tenant-specific header convention.
API = "https://loyalty.example"


@retry(stop=stop_after_attempt(3))
def redeem(voucher: str, reference: str | None) -> None:
    """Honor an optional reference supplied by point-of-sale terminals."""
    key = reference or str(uuid.uuid4())
    httpx.post(
        f"{API}/redeem", json={"code": voucher}, headers={"Idempotency-Key": key}
    ).raise_for_status()


@cache
def credit_key(event: str) -> str:
    """Remember the reference assigned to a credit event in this worker."""
    return str(uuid.uuid4())


@retry(stop=stop_after_attempt(2))
def apply_credit(event: str) -> None:
    """Post a store credit from a serialized worker queue."""
    httpx.post(
        f"{API}/credits",
        json={"event": event},
        headers={"Idempotency-Key": credit_key(event)},
    ).raise_for_status()


@retry(stop=stop_after_attempt(3))
def grant_points(member: str, header_name: str) -> None:
    """Send a promotion with the tenant's configured reference field."""
    headers = {header_name: str(uuid.uuid4())}
    httpx.post(f"{API}/bonus/{member}", headers=headers).raise_for_status()
