"""Regional routing for partner notifications."""

from collections.abc import Callable

import httpx
from tenacity import RetryCallState, retry, stop_after_attempt


@retry(stop=stop_after_attempt(3), reraise=True)
def publish(topic: str) -> None:
    """Wake consumers of a partner topic."""
    httpx.post(f"https://events.example/{topic}").raise_for_status()


@retry(stop=stop_after_attempt(2))
def forward(topic: str, enabled: bool) -> None:
    """Respect the partner's rollout flag."""
    if enabled:
        publish(topic)


@retry(stop=stop_after_attempt(2))
def route(topic: str, transports: dict[str, Callable[[str], None]]) -> None:
    """Choose the active transport at dispatch time."""
    transports[topic](topic)


def should_replay(state: RetryCallState) -> bool:
    """Consult a partner response extension before replay."""
    error = state.outcome.exception() if state.outcome else None
    return bool(getattr(error, "replay_allowed", False))


@retry(stop=stop_after_attempt(2), retry=should_replay)
def replay(topic: str) -> None:
    """Redeliver a flagged partner event."""
    publish(topic)


@retry(stop=stop_after_attempt(2))
def guarded_publish(topic: str, handle: Callable[[Exception], None]) -> None:
    """Delegate escalation to the active incident handler."""
    try:
        publish(topic)
    except Exception as error:
        handle(error)


@retry(stop=stop_after_attempt(2))
def notify_owner(path: str) -> None:
    """Notify the root account responsible for a nested tenant."""
    if "/" in path:
        notify_owner(path.rsplit("/", 1)[0])
        return
    httpx.post(f"https://events.example/owners/{path}").raise_for_status()
