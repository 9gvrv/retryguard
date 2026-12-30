"""Test scoring with a tiny labelled application and an inaccessible holdout."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def service(tmp_path: Path) -> Path:
    """Label one unbounded retry while keeping the held-out path absent."""
    root = tmp_path / "examples"
    service = root / "worker"
    service.mkdir(parents=True)
    manifest = {
        "by_rule": {"RET003": {}},
        "applications": [
            {
                "split": "development",
                "expected": "worker/expected.json",
                "scenarios": 1,
                "expected_findings": 1,
            },
            {"split": "held_out", "expected": "reserved/expected.json"},
        ],
    }
    scenario = {
        "id": "JOB_001",
        "ground_truth": "violation",
        "rules_evaluated": ["RET003"],
        "expected_findings": [
            {
                "rule_id": "RET003",
                "file": "job.py",
                "line": 2,
                "expected_action": "error",
            }
        ],
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (service / "expected.json").write_text(
        json.dumps({"scenarios": [scenario]}), encoding="utf-8"
    )
    return service


@pytest.mark.parametrize(
    ("source", "status", "expected"),
    [
        ("@retry\ndef run(): pass", 0, "precision 1/1 (100.0%)"),
        ("@retry\ndef run(): pass\n@retry\ndef extra(): pass", 1, "precision 1/2"),
        ("def run(): pass", 1, "scenario recall 0/1 (0.0%) | misses: JOB_001"),
        ("def broken(", 2, "Scan incomplete"),
    ],
)
def test_evaluation(
    service: Path, tmp_path: Path, source: str, status: int, expected: str
) -> None:
    """Distinguish agreement, extra or missing errors and incomplete scans."""
    # Arrange
    script = Path(__file__).resolve().parents[2] / "evaluation" / "score.py"
    (service / "job.py").write_text(
        "from tenacity import retry\n" + source, encoding="utf-8"
    )

    # Act
    run = subprocess.run(
        [sys.executable, script], cwd=tmp_path, text=True, capture_output=True
    )

    # Assert
    assert run.returncode == status
    assert expected in (run.stderr if status == 2 else run.stdout)
    if status != 2:
        assert "RET003 warning: precision n/a | labelled recall n/a" in run.stdout
