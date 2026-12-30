"""RET002: adjacent retry policies can repeat the same failed invocation."""

from collections.abc import Iterator

from ..analysis.call_graph import CallGraph, boundary_paths
from ..models import Finding, RetryPolicy, Severity


def check(
    graph: CallGraph, policies: dict[str, RetryPolicy], boundaries: set[str]
) -> Iterator[Finding]:
    """Report propagation through plain helpers, stopping at opaque wrappers."""
    for name, outer in policies.items():
        if outer.can_retry is not True:
            continue
        for location, path in boundary_paths(graph, name, boundaries):
            inner = policies.get(path[-1])
            if (
                inner is None
                or inner.can_retry is not True
                or not inner.raises_on_exhaustion
            ):
                continue
            evidence = " → ".join(path) + ". The outer policy retries inner failures."
            outer_limit, inner_limit = outer.max_attempts, inner.max_attempts
            if outer_limit is not None and inner_limit is not None:
                product = outer_limit * inner_limit
                try:
                    evidence += (
                        f" Up to {outer_limit} × {inner_limit} = {product}"
                        " inner attempts."
                    )
                except ValueError:
                    # Python limits decimal rendering of very large source integers.
                    evidence += " Both policies have finite attempt limits."
            else:
                evidence += f" Outer: {outer.evidence} Inner: {inner.evidence}"
            yield Finding(
                rule_id="RET002",
                severity=Severity.ERROR,
                location=location,
                message="Nested retry amplification",
                evidence=evidence,
                suggestion="Keep retry ownership at one layer.",
            )
