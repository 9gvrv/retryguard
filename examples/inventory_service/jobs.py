"""Background tasks dispatched independently by the warehouse scheduler."""

import os

import httpx
from tenacity import retry as retry_job
from tenacity import stop_after_attempt, stop_after_delay, wait_exponential, wait_fixed
from tenacity import stop_never as keep_polling

# Each job updates a separate portion of the inventory mirror.
MIRROR = "https://inventory.example"


@retry_job(wait=wait_fixed(5))
def sync_stock(depot: str, counts: dict[str, int]) -> None:
    """Replace a depot snapshot after a physical count."""
    httpx.put(f"{MIRROR}/stock/{depot}", json=counts).raise_for_status()


@retry_job(wait=wait_exponential(multiplier=2, max=30))
async def refresh_index(region: str) -> None:
    """Request a search index rebuild after a catalog import."""
    async with httpx.AsyncClient() as client:
        response = await client.post(f"{MIRROR}/index/{region}/refresh")
        response.raise_for_status()


@retry_job(stop=keep_polling)
def read_watermark(depot: str) -> str:
    """Find the most recent acknowledged supplier update."""
    return httpx.get(f"{MIRROR}/offsets/{depot}").raise_for_status().text


@retry_job(stop=stop_after_delay(12), wait=wait_fixed(1))
def publish_summary(day: str, units: int) -> None:
    """Update daily totals before the reporting cutoff."""
    httpx.put(f"{MIRROR}/daily/{day}", json={"units": units}).raise_for_status()


@retry_job(stop=stop_after_attempt(5) | stop_after_delay(20))
def archive_snapshot(version: str) -> None:
    """Retire an old version when all consumers have advanced."""
    httpx.delete(f"{MIRROR}/versions/{version}").raise_for_status()


@retry_job(stop=keep_polling if os.getenv("CONTINUOUS_SYNC") else stop_after_delay(30))
def sync_returns(depot: str) -> None:
    """Rebuild the returned stock view during scheduled maintenance."""
    httpx.post(f"{MIRROR}/returns/{depot}/sync").raise_for_status()
