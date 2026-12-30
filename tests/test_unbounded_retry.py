"""RET003 regression cases and labelled development applications."""

import json
from pathlib import Path

import pytest

from retryguard.analyzer import scan
from retryguard.models import Severity


@pytest.mark.parametrize(
    "source",
    [
        "from tenacity import retry\n@retry",
        "import tenacity as t\n@t.retry()",
        "from tenacity import retry as again, wait_fixed\n@again(wait=wait_fixed(2))",
        "from tenacity import retry, stop_never as forever\n@retry(stop=forever)",
        "from tenacity import retry, stop_never\nSTOP = stop_never\n@retry(stop=STOP)",
    ],
)
def test_unsafe(tmp_path: Path, source: str) -> None:
    """Flag repeatable policies at their decorator, including async functions."""
    # Arrange
    path = tmp_path / "job.py"
    path.write_text(source + "\nasync def run(): pass", encoding="utf-8")

    # Act
    result = scan(path)

    # Assert
    (finding,) = result.findings
    assert finding.location.path == Path("job.py")
    assert finding.location.line == len(source.splitlines())
    assert finding.rule_id == "RET003"
    assert finding.severity == Severity.ERROR
    assert "stop_never" in finding.evidence
    if "wait=" in source:
        assert "delay" in finding.evidence


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(
            "import tenacity as t\n@t.retry(stop=t.stop_after_attempt(3))", id="finite"
        ),
        pytest.param(
            "import tenacity as t\n@t.retry(stop=t.stop_after_delay(30))", id="time"
        ),
        pytest.param(
            "import tenacity as t\n@t.retry(retry=t.retry_never)", id="disabled"
        ),
        pytest.param("from other import retry\n@retry", id="unrelated"),
        pytest.param(
            "from tenacity import retry\nretry = other\n@retry", id="shadowed"
        ),
        pytest.param(
            "from tenacity import retry\n@retry(stop=custom())", id="unknown-stop"
        ),
        pytest.param(
            "from tenacity import retry\n@retry(retry=predicate)",
            id="unknown-predicate",
        ),
        pytest.param("from tenacity import retry\n@retry(**options)", id="unpacked"),
        pytest.param(
            "import tenacity as t\nLIMIT = t.stop_never\n"
            "LIMIT = other\n@t.retry(stop=LIMIT)",
            id="rebound",
        ),
    ],
)
def test_safe_or_ambiguous(tmp_path: Path, source: str) -> None:
    """Require positive evidence of an unbounded Tenacity policy."""
    # Arrange
    path = tmp_path / "job.py"
    path.write_text(source + "\ndef run(): pass", encoding="utf-8")

    # Act
    result = scan(path)

    # Assert
    assert not result.diagnostics
    assert not result.findings


def test_local_tenacity(tmp_path: Path) -> None:
    """A repository module can replace the third-party decorator."""
    # Arrange
    (tmp_path / "tenacity.py").write_text("def retry(fn): return fn", encoding="utf-8")
    (tmp_path / "job.py").write_text(
        "from tenacity import retry\n@retry\ndef run(): pass", encoding="utf-8"
    )

    # Act
    result = scan(tmp_path)

    # Assert
    assert not result.findings


def test_development_labels() -> None:
    """Compare all RET003 diagnostics with development labels, excluding the holdout."""
    # Arrange
    examples = Path(__file__).resolve().parents[1] / "examples"
    manifest = json.loads((examples / "manifest.json").read_text(encoding="utf-8"))
    for app in manifest["applications"]:
        if app["split"] != "development":
            continue
        labels = examples / app["expected"]
        scenarios = json.loads(labels.read_text(encoding="utf-8"))["scenarios"]
        expected = sorted(
            (item["file"], item["line"], item["expected_action"])
            for scenario in scenarios
            for item in scenario["expected_findings"]
            if item["rule_id"] == "RET003"
        )

        # Act
        result = scan(labels.parent)

        # Assert
        assert not result.diagnostics
        assert [
            (f.location.path.as_posix(), f.location.line, f.severity.value)
            for f in result.findings
            if f.rule_id == "RET003"
        ] == expected, app["application"]
