"""Wire format for the acquiring bank's legacy transfer endpoint."""

import requests


def transfer(account: str, cents: int, reference: str) -> None:
    """Credit a merchant balance in the account's settlement currency."""
    response = requests.post(
        "https://bank.example/transfers",
        headers={"Idempotency-Key": reference},
        json={"destination": account, "amount_minor": cents},
        timeout=5,
    )
    response.raise_for_status()
