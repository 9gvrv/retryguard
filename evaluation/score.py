"""Score RetryGuard against the labelled example services from the repository root."""

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from retryguard.analyzer import scan
from retryguard.models import Severity
from retryguard.reporter import format_report

type Site = tuple[str, int]


@dataclass(slots=True)
class Score:
    """Accumulate one rule and severity without mixing services or splits."""

    # Exact matches count each labelled diagnostic at most once.
    matched: int = 0
    # Duplicate predictions and unexpected sites reduce precision.
    issued: int = 0
    # The contract may require multiple diagnostics in one scenario.
    expected: int = 0
    # Count each known violation once, including partial and unsupported cases.
    violations: int = 0
    # Keep unreported known risks visible even when the contract requires silence.
    missed: list[str] = field(default_factory=list)

    def add_service(
        self, predictions: Counter[Site], scenarios: dict[str, list[Site]]
    ) -> None:
        """Match locations within this service before aggregating counts."""
        expected = Counter(site for sites in scenarios.values() for site in sites)
        self.matched += (expected & predictions).total()
        self.issued += predictions.total()
        self.expected += expected.total()
        self.violations += len(scenarios)
        for scenario, sites in scenarios.items():
            if not sites or not Counter(sites) <= predictions:
                self.missed.append(scenario)

    def summary(self) -> str:
        """Report diagnostic precision and recall separately from scenario recall."""
        covered = self.violations - len(self.missed)
        return (
            f"precision {_ratio(self.matched, self.issued)} | "
            f"labelled recall {_ratio(self.matched, self.expected)} | "
            f"scenario recall {_ratio(covered, self.violations)} | "
            f"misses: {', '.join(self.missed) or 'none'}"
        )


def _ratio(numerator: int, denominator: int) -> str:
    """Leave metrics undefined when the sample contains no applicable cases."""
    if not denominator:
        return "n/a"
    return f"{numerator}/{denominator} ({numerator / denominator:.1%})"


def main() -> int:
    """Evaluate development by default and require opt-in for the frozen split."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--held-out", action="store_true", help="Score only held_out.")
    split = "held_out" if parser.parse_args().held_out else "development"
    root = Path("examples")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    scores = {
        (rule, severity): Score()
        for rule in sorted(manifest["by_rule"])
        for severity in Severity
    }
    total = 0
    indeterminate = 0
    for app in manifest["applications"]:
        if app["split"] != split:
            continue
        labels = root / app["expected"]
        result = scan(labels.parent)
        if result.diagnostics:
            print(f"{labels.parent}: {format_report(result)}", file=sys.stderr)
            return 2
        scenarios = json.loads(labels.read_text(encoding="utf-8"))["scenarios"]
        if (
            len(scenarios) != app["scenarios"]
            or sum(len(s["expected_findings"]) for s in scenarios)
            != app["expected_findings"]
        ):
            print(f"{labels}: label counts disagree with the manifest", file=sys.stderr)
            return 2
        if any((f.rule_id, f.severity) not in scores for f in result.findings):
            print(f"{labels.parent}: unrecognised rule in predictions", file=sys.stderr)
            return 1
        total += len(scenarios)
        indeterminate += sum(s["ground_truth"] == "indeterminate" for s in scenarios)
        for (rule, severity), score in scores.items():
            predictions = Counter(
                (f.location.path.as_posix(), f.location.line)
                for f in result.findings
                if f.rule_id == rule and f.severity == severity
            )
            cases = {}
            for scenario in scenarios:
                if rule not in scenario["rules_evaluated"]:
                    continue
                sites = [
                    (item["file"], item["line"])
                    for item in scenario["expected_findings"]
                    if item["rule_id"] == rule and item["expected_action"] == severity
                ]
                # Ground truth includes unsafe cases outside the blocking contract.
                if sites or (
                    severity == Severity.ERROR
                    and scenario["ground_truth"] == "violation"
                    and not scenario["expected_findings"]
                ):
                    cases[scenario["id"]] = sites
            score.add_service(predictions, cases)

    if not total:
        print(f"No scenarios for {split}", file=sys.stderr)
        return 2
    print(f"{split}: {total} scenarios, {indeterminate} indeterminate")
    for (rule, severity), score in scores.items():
        print(f"{rule} {severity}: {score.summary()}")
    return int(
        any(s.matched != s.issued or s.matched != s.expected for s in scores.values())
    )


if __name__ == "__main__":
    raise SystemExit(main())
