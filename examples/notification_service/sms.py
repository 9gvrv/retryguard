"""SMS gateway operations for mobile alerts."""

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt


async def deliver(number: str, text: str) -> None:
    """Submit one message to the regional gateway."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://sms.example/messages", json={"to": number, "text": text}
        )
        response.raise_for_status()


@retry(
    stop=stop_after_attempt(3),
    retry=retry_if_exception_type(httpx.TimeoutException),
    reraise=True,
)
async def send_code(number: str, code: str) -> None:
    """Allow for slow gateway acknowledgments during login."""
    await deliver(number, f"Sign-in code: {code}")
