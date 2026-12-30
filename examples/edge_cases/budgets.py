"""Deployment-specific controls for supplier feed workers."""

import os
from collections.abc import Callable

import httpx
from tenacity import RetryCallState, retry, stop_after_attempt, stop_never
from warehouse_extensions import feed_stop


def cancelled(state: RetryCallState) -> bool:
    """Allow the supervisor to drain jobs between requests."""
    return os.getenv("DRAIN_WORKERS") == "yes"


@retry(stop=cancelled)
def drain_feed() -> bytes:
    """Download outstanding records during a catch-up run."""
    return httpx.get("https://feed.example/pending").raise_for_status().content


@retry(stop=stop_never if os.getenv("DAEMON") else stop_after_attempt(2))
def fetch_delta() -> bytes:
    """Read the next batch in daemon or interactive mode."""
    return httpx.get("https://feed.example/delta").raise_for_status().content


@retry(stop=feed_stop)
def fetch_prices() -> bytes:
    """Honor the regional extension's price feed budget."""
    return httpx.get("https://feed.example/prices").raise_for_status().content


def configure_reader(stop: Callable[[RetryCallState], bool]) -> Callable[[], bytes]:
    """Build a feed reader after the tenant configuration arrives."""
    return retry(stop=stop)(read_feed)


def read_feed() -> bytes:
    """Get the raw supplier export for downstream parsing."""
    return httpx.get("https://feed.example/export").raise_for_status().content
