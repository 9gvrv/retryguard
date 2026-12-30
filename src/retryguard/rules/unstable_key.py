"""RET001: an HTTP write receives a new idempotency key on retry."""

from collections.abc import Iterator

from ..analysis.data_flow import KeyUse, trace_keys
from ..analysis.symbols import SymbolIndex
from ..models import Finding, RetryPolicy, Severity, SourceLocation


def check(index: SymbolIndex, policies: dict[str, RetryPolicy]) -> Iterator[Finding]:
    """Report each write once, recommending allocation outside nested retries."""
    writes: dict[SourceLocation, KeyUse] = {}
    for name, policy in policies.items():
        if policy.can_retry is not True:
            continue
        for use in trace_keys(index, policies, name):
            previous = writes.get(use.write)
            if previous is None or len(use.path) > len(previous.path):
                writes[use.write] = use

    for use in writes.values():
        source = use.generator
        path = " → ".join(use.path)
        yield Finding(
            rule_id="RET001",
            severity=Severity.ERROR,
            location=use.write,
            message="Unstable idempotency key",
            evidence=(
                f"{path}: uuid.uuid4() at {source.path}:{source.line} supplies "
                f"a fresh Idempotency-Key to {use.operation} on each retry attempt."
            ),
            suggestion=(
                f"Generate the key once per operation and pass it into {use.path[0]}."
            ),
        )
