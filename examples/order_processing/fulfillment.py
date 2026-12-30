"""Prepare carrier bookings and warehouse pick instructions."""

from tenacity import retry, stop_after_attempt

from . import gateways
from .references import booking_key


def reserve_pickup(order: str) -> None:
    """Attach a carrier reference to a pickup request."""
    reference = booking_key()
    gateways.book_parcel(order, reference)


@retry(stop=stop_after_attempt(3), reraise=True)
def pick_ticket(sku: str) -> str:
    """Format the shelf code for the handheld scanner."""
    return gateways.bin_location(sku).upper()
