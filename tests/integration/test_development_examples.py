"""Compare scanner results with development labels without opening the holdout."""

import json
import subprocess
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


@pytest.mark.parametrize("service", ["order_processing", "payment_service"])
def test_demo_cli(service: str, tmp_path: Path) -> None:
    """Verify stable relative output, sorted sites and one report per labelled error."""
    # Arrange
    target = Path(__file__).resolve().parents[2] / "examples" / service
    labels = json.loads((target / "expected.json").read_text(encoding="utf-8"))
    expected = sorted(
        (item["file"], item["line"], item["rule_id"])
        for scenario in labels["scenarios"]
        for item in scenario["expected_findings"]
    )

    # Act
    runs = [
        subprocess.run(
            ["retryguard", "scan", target], cwd=tmp_path, text=True, capture_output=True
        )
        for _ in range(2)
    ]

    # Assert
    assert all(run.returncode == 1 and not run.stderr for run in runs)
    assert runs[0].stdout == runs[1].stdout
    lines = runs[0].stdout.splitlines()
    assert [line.split()[:3] for line in lines[:-1] if not line.startswith(" ")] == [
        [f"{file}:{line}:", "error", rule] for file, line, rule in expected
    ]
    assert lines[-1].endswith(f"Errors: {len(expected)}. Warnings: 0.")


def test_self_scan(tmp_path: Path) -> None:
    """Scan the installed project's sources without including unsafe demo inputs."""
    # Arrange
    target = Path(__file__).resolve().parents[2] / "src" / "retryguard"

    # Act
    run = subprocess.run(
        ["retryguard", "scan", target], cwd=tmp_path, text=True, capture_output=True
    )

    # Assert
    assert run.returncode == 0
    assert run.stderr == ""
    assert run.stdout == (
        f"Scan complete. Files scanned: {len(list(target.rglob('*.py')))}. "
        "Errors: 0. Warnings: 0.\n"
    )
