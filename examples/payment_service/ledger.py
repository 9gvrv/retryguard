"""Record card activity in the accounting system."""

from collections.abc import Callable, Mapping

import httpx
from tenacity import retry, stop_after_attempt

from .orders import transaction_id as allocate

# The accounting system uses separate routes for postings and adjustments.
BOOKS = "https://ledger.example"


@retry(stop=stop_after_attempt(3))
def create_transaction(payment: str, cents: int) -> None:
    """Post the gross sale before fee settlement."""
    reference = allocate()
    httpx.post(
        f"{BOOKS}/transactions",
        headers={"Idempotency-Key": reference},
        json={"source": payment, "amount": cents},
    ).raise_for_status()


@retry(stop=stop_after_attempt(3))
def post_fee(payment: str, lookup: Callable[[str], str]) -> None:
    """Use the tenant's reference provider for processing fees."""
    key = lookup(payment)
    httpx.post(
        f"{BOOKS}/fees", headers={"Idempotency-Key": key}, json={"source": payment}
    ).raise_for_status()


@retry(stop=stop_after_attempt(2))
def reconcile(batch: str, pending: Mapping[str, str]) -> None:
    """Mark an imported batch as reconciled against the current job registry."""
    httpx.post(
        f"{BOOKS}/batches/{batch}/close", headers={"Idempotency-Key": pending[batch]}
    ).raise_for_status()
