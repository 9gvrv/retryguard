"""Independent entry points for the order event queue."""

import uuid

import requests
from tenacity import retry, wait_fixed

from . import fulfillment, gateways
from .policies import DISPATCH
from .references import issue_reference


@retry(wait=wait_fixed(1))
def dispatch(order: str) -> None:
    """Book the outbound parcel when packing completes."""
    fulfillment.reserve_pickup(order)


@retry(stop=DISPATCH)
def allocate(sku: str) -> str:
    """Prepare a printable ticket for the next available picker."""
    return f"PICK {sku} @ {fulfillment.pick_ticket(sku)}"


@retry(stop=DISPATCH)
def collect_deposit(order: str, cents: int) -> None:
    """Collect a deposit for a made-to-order item."""
    response = requests.post(
        "https://billing.example/deposits",
        json={"order": order, "cents": cents},
        headers={"Idempotency-Key": str(uuid.uuid4())},
        timeout=3,
    )
    response.raise_for_status()


def checkout(order: str) -> None:
    """Charge a confirmed order using its public operation reference."""
    key = issue_reference()
    gateways.charge(order, key)


def rebook(order: str, reference: str) -> None:
    """Resume a booking from a saved carrier receipt."""
    gateways.book_parcel(order, reference)
