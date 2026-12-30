"""Translate checkout events into provider operations."""

import uuid

from .payments import capture_payment


def settle_order(authorization: str, cents: int) -> str:
    """Return the settlement reference for a shipped order."""
    operation_id = str(uuid.uuid4())
    return capture_payment(authorization, cents, operation_id)


def transaction_id() -> str:
    """Allocate a provider-compatible reference for a ledger entry."""
    return str(uuid.uuid4())
