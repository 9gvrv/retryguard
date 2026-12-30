"""Read warehouse quantities and supplier catalog metadata."""

import requests
from tenacity import retry, stop_after_attempt, stop_after_delay, stop_never, wait_fixed

from .policies import PAGE_LIMIT

# Supplier responses are scoped to the active distribution region.
BASE = "https://supply.example/north"
# Price checks run in the interactive checkout path.
PRICE_LIMIT = stop_after_delay(3)


@retry
def availability(sku: str) -> int:
    """Return units available for immediate dispatch."""
    response = requests.get(f"{BASE}/stock/{sku}", timeout=3)
    response.raise_for_status()
    return int(response.text)


@retry()
def list_depots() -> list[str]:
    """Read the newline-delimited warehouse directory."""
    response = requests.get(f"{BASE}/depots", timeout=5)
    response.raise_for_status()
    return response.text.splitlines()


@retry(stop=stop_never, wait=wait_fixed(2))
def manifest_version(depot: str) -> str:
    """Fetch a snapshot tag for conditional downloads."""
    response = requests.head(f"{BASE}/manifest/{depot}", timeout=3)
    response.raise_for_status()
    return response.headers["ETag"]


@retry(stop=stop_after_attempt(3))
def reserved(sku: str) -> int:
    """Return units already allocated to pick lists."""
    response = requests.get(f"{BASE}/reserved/{sku}", timeout=3)
    response.raise_for_status()
    return int(response.text)


@retry(stop=PRICE_LIMIT)
def unit_price(sku: str) -> int:
    """Quote the wholesale price in cents."""
    response = requests.get(f"{BASE}/prices/{sku}", timeout=1)
    response.raise_for_status()
    return int(response.text)


@retry(stop=PAGE_LIMIT)
def catalog_page(cursor: str) -> bytes:
    """Download one compressed batch for offline indexing."""
    response = requests.get(f"{BASE}/catalog", params={"after": cursor}, timeout=8)
    response.raise_for_status()
    return response.content
