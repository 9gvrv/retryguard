"""Compare scanner results with development labels without opening the holdout."""

import json
from pathlib import Path

import pytest

from retryguard.analyzer import scan


def development_labels() -> list[Path]:
    """Select independent service roots from the manifest before reading labels."""
    examples = Path(__file__).resolve().parents[2] / "examples"
    manifest = json.loads((examples / "manifest.json").read_text(encoding="utf-8"))
    return [
        examples / app["expected"]
        for app in manifest["applications"]
        if app["split"] == "development"
    ]


@pytest.mark.parametrize("labels", development_labels(), ids=lambda p: p.parent.name)
def test_development_labels(labels: Path) -> None:
    """Check exact locations, severity, order, nested paths and pairwise bounds."""
    # Arrange
    scenarios = json.loads(labels.read_text(encoding="utf-8"))["scenarios"]
    expected = sorted(
        (
            item["file"],
            item["line"],
            item["rule_id"],
            item["expected_action"],
            item.get("call_path"),
            item.get("max_attempts"),
        )
        for scenario in scenarios
        for item in scenario["expected_findings"]
        if item["rule_id"] in {"RET002", "RET003"}
    )

    # Act
    result = scan(labels.parent)

    # Assert
    assert not result.diagnostics
    assert [
        (f.location.path.as_posix(), f.location.line, f.rule_id, f.severity.value)
        for f in result.findings
    ] == [item[:4] for item in expected]
    for finding, item in zip(result.findings, expected, strict=True):
        if finding.rule_id == "RET002":
            assert " → ".join(item[4]) in finding.evidence
            if item[5] is None:
                assert "Up to" not in finding.evidence
            else:
                assert f"= {item[5]} inner attempts" in finding.evidence
