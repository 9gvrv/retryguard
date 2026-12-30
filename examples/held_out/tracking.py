"""Carrier scans and customer tracking updates."""

import httpx
from tenacity import retry, stop_after_attempt, stop_after_delay, wait_fixed


@retry(stop=stop_after_attempt(5), reraise=True)
def last_scan(parcel: str) -> str:
    """Read the last event recorded by the sorting depot."""
    return httpx.get(f"https://scans.example/{parcel}").raise_for_status().text


@retry(stop=stop_after_attempt(2))
def tracking_summary(parcel: str) -> str:
    """Prepare a tracking line for a shipment confirmation."""
    event = last_scan(parcel)
    return f"{parcel}: {event}"


@retry(stop=stop_after_attempt(2))
def tracking_preview(parcel: str) -> str:
    """Allow the customer dashboard to display a delayed update."""
    try:
        return last_scan(parcel)
    except Exception:
        return "Awaiting carrier update"


@retry(wait=wait_fixed(4), reraise=True)
def depot_cutoff(depot: str) -> str:
    """Look up the latest time to tender a parcel today."""
    return httpx.get(f"https://depots.example/{depot}/cutoff").raise_for_status().text


@retry(wait=wait_fixed(4), stop=stop_after_delay(18), reraise=True)
def depot_opening(depot: str) -> str:
    """Look up the next intake window for a scheduled pickup."""
    return httpx.get(f"https://depots.example/{depot}/opening").raise_for_status().text
