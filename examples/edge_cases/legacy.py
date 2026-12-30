"""Older partner adapters retained during migration to the worker platform."""

import time
import uuid
from collections.abc import Callable
from functools import wraps

import backoff
import requests

# The original partner API only accepts form submissions.
API = "https://legacy.example"


def submit_claim(claim: str) -> None:
    """Submit a warranty claim over an unreliable connection."""
    for attempt in range(3):
        try:
            response = requests.post(
                f"{API}/claims",
                headers={"Idempotency-Key": str(uuid.uuid4())},
                data={"claim": claim},
                timeout=3,
            )
            response.raise_for_status()
            return
        except requests.Timeout:
            if attempt == 2:
                raise


def read_queue() -> bytes:
    """Wait for the queue server to respond after maintenance."""
    while True:
        try:
            return requests.get(f"{API}/queue", timeout=3).content
        except requests.ConnectionError:
            time.sleep(2)


def reconnect(send: Callable[[str], None]) -> Callable[[str], None]:
    """Give a broken connection one more chance."""

    @wraps(send)
    def wrapped(item: str) -> None:
        """Repeat the submission after a connection failure."""
        try:
            send(item)
        except requests.ConnectionError:
            send(item)

    return wrapped


@reconnect
def submit_return(item: str) -> None:
    """Open a new return authorization."""
    requests.post(
        f"{API}/returns",
        data={"item": item},
        headers={"Idempotency-Key": str(uuid.uuid4())},
        timeout=4,
    ).raise_for_status()


@backoff.on_exception(backoff.expo, requests.Timeout, max_tries=3)
def lookup_claim(claim: str) -> bytes:
    """Read a claim with the partner SDK's usual timeout budget."""
    return requests.get(f"{API}/claims/{claim}", timeout=5).content
