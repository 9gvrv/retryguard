"""Check the policy facts used by retry rules independently of reporting."""

import ast
from pathlib import Path

import pytest

from retryguard.analysis.retry_policy import retry_policies
from retryguard.analysis.symbols import build_index
from retryguard.models import StopKind


@pytest.mark.parametrize(
    ("options", "kind", "limit", "repeat"),
    [
        ("", StopKind.UNBOUNDED, None, True),
        ("wait=t.wait_fixed(5)", StopKind.UNBOUNDED, None, True),
        ("stop=t.stop_never", StopKind.UNBOUNDED, None, True),
        ("retry=t.retry_never", StopKind.UNBOUNDED, None, False),
        ("retry=custom", StopKind.UNBOUNDED, None, None),
        ("stop=t.stop_after_attempt(1)", StopKind.ATTEMPT_LIMIT, 1, False),
        ("stop=t.stop_after_attempt(3)", StopKind.ATTEMPT_LIMIT, 3, True),
        (
            "stop=t.stop_after_attempt(max_attempt_number=4)",
            StopKind.ATTEMPT_LIMIT,
            4,
            True,
        ),
        ("stop=t.stop_after_delay(2.5)", StopKind.TIME_LIMIT, None, True),
        (
            "stop=t.stop_after_attempt(5) | t.stop_after_delay(20)",
            StopKind.ATTEMPT_LIMIT,
            5,
            True,
        ),
        ("stop=custom_stop()", StopKind.UNKNOWN, None, None),
        ("stop=t.stop_after_attempt(n)", StopKind.UNKNOWN, None, None),
        (
            "stop=t.stop_never if flag else t.stop_after_delay(5)",
            StopKind.UNKNOWN,
            None,
            None,
        ),
        ("**options", StopKind.UNKNOWN, None, None),
        ("policy", StopKind.UNKNOWN, None, None),
    ],
)
def test_policy(
    options: str, kind: StopKind, limit: int | None, repeat: bool | None
) -> None:
    """Separate numeric limits, time limits, retry eligibility and uncertainty."""
    # Arrange
    source = f"import tenacity as t\n@t.retry({options})\ndef send(): pass"
    index = build_index({Path("jobs.py"): ast.parse(source)})

    # Act
    (policy,) = retry_policies(index.functions["jobs.send"], index)

    # Assert
    assert policy.stop_kind == kind
    assert policy.max_attempts == limit
    assert policy.can_retry is repeat
    assert policy.location.line == 2


def test_module_budgets() -> None:
    """Resolve simple local and imported stops using each defining module's aliases."""
    # Arrange
    index = build_index(
        {
            Path("jobs.py"): ast.parse(
                "from tenacity import retry, stop_after_delay\n"
                "from .policies import LIMIT as budget\n"
                "LOCAL = stop_after_delay(3)\n"
                "@retry(stop=budget)\ndef send(): pass\n"
                "@retry(stop=LOCAL)\ndef read(): pass\n"
            ),
            Path("policies.py"): ast.parse(
                "from tenacity.stop import stop_after_attempt as cap\nLIMIT = cap(4)\n"
            ),
        }
    )

    # Act
    (send,) = retry_policies(index.functions["jobs.send"], index)
    (read,) = retry_policies(index.functions["jobs.read"], index)

    # Assert
    assert send.max_attempts == 4
    assert read.stop_kind == StopKind.TIME_LIMIT
    assert read.max_attempts is None
