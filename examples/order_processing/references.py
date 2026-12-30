"""Provider references for orders and shipment labels."""

import uuid


def issue_reference() -> str:
    """Allocate an opaque public reference without exposing order volume."""
    return str(uuid.uuid4())


def booking_key() -> str:
    """Use the public reference format accepted by the carrier."""
    return issue_reference()
