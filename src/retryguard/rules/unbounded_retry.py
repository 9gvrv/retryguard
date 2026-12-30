"""RET003: a repeatable Tenacity policy without a stopping condition."""

from ..models import Finding, RetryPolicy, Severity, StopKind


def check(policy: RetryPolicy) -> Finding | None:
    """Block only when repetition and the absence of a stop are established."""
    if policy.stop_kind != StopKind.UNBOUNDED or policy.can_retry is not True:
        return None
    return Finding(
        rule_id="RET003",
        severity=Severity.ERROR,
        location=policy.location,
        message="Unbounded retry policy",
        evidence=policy.evidence,
        suggestion="Set stop_after_attempt(n) or stop_after_delay(seconds).",
    )
