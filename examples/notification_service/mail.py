"""Transactional mail and delivery status queries."""

import httpx
from tenacity import retry, stop_after_attempt


@retry(stop=stop_after_attempt(4), reraise=True)
def deliver(address: str, subject: str) -> None:
    """Queue a templated message with the mail vendor."""
    httpx.post(
        "https://mail.example/outbox", json={"to": address, "template": subject}
    ).raise_for_status()


@retry(stop=stop_after_attempt(2), reraise=True)
def status(message: str) -> str:
    """Read the last vendor event for the support console."""
    return httpx.get(f"https://mail.example/events/{message}").raise_for_status().text


@retry(stop=stop_after_attempt(3))
def delivery_summary(message: str) -> str:
    """Format a compact event for the case timeline."""
    return f"{message}: {status(message)}"
