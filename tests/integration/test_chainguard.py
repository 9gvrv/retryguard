"""Validate both Check layouts offline when the optional chainctl CLI is present."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

# Resolve the project independently of the temporary consumer checkout.
ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(
    shutil.which("chainctl") is None,
    reason="chainctl is required for offline validation",
)
@pytest.mark.parametrize("consumer", [False, True], ids=["self", "consumer"])
def test_check_configuration(tmp_path: Path, consumer: bool) -> None:
    """Check the executor's resolved command, package, import root and Git input."""
    # Arrange
    root = ROOT
    if consumer:
        root = tmp_path
        (root / ".chainguard").mkdir()
        shutil.copyfile(ROOT / "checks/retryguard.yaml", root / ".chainguard/ci.yaml")

    # Act
    subprocess.run(["chainctl", "checks", "validate", root], check=True)
    resolved = subprocess.check_output(
        ["chainctl", "checks", "explain", root, "-o", "json"], text=True
    )

    # Assert
    job = json.loads(resolved)["jobs"]["retryguard"]
    assert job["environment"]["packages"] == ["python-3.13"]
    target = "." if consumer else "src/retryguard"
    assert job["steps"] == [
        {"cmd": ["python3", "-B", "-P", "-S", "-m", "retryguard", "scan", target]}
    ]
    assert job["variables"]["PYTHONPATH"] == (
        "build/retryguard/src" if consumer else "src"
    )
    assert not job.get("network")
    if consumer:
        (source,) = job["inputs"]
        assert source["path"] == "build/retryguard"
        assert source["git"]["repo"] == "https://github.com/9gvrv/retryguard"
        assert re.fullmatch("[0-9a-f]{40}", source["git"]["ref"])
    else:
        assert not job.get("inputs")


@pytest.mark.parametrize(
    ("source", "status"),
    [
        ("raise RuntimeError('target executed')", 0),
        ("from tenacity import retry\n@retry\ndef send(): pass", 1),
        ("def broken(", 2),
    ],
)
def test_consumer_command(tmp_path: Path, source: str, status: int) -> None:
    """Exercise the Check's Python flags locally, with a conflicting target module."""
    # Arrange
    scanner = tmp_path / "build/retryguard"
    shutil.copytree(ROOT / "src/retryguard", scanner / "src/retryguard")
    (scanner / "ignored.py").write_text("def broken(", encoding="utf-8")
    (tmp_path / "retryguard.py").write_text(source, encoding="utf-8")

    # Act
    run = subprocess.run(
        [sys.executable, "-B", "-P", "-S", "-m", "retryguard", "scan", "."],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": "build/retryguard/src"},
        capture_output=True,
        text=True,
    )

    # Assert
    assert run.returncode == status
    if status == 2:
        assert "retryguard.py:1: scan error:" in run.stderr
    else:
        assert "Files scanned: 1." in run.stdout
        assert ("retryguard.py:2: error RET003" in run.stdout) == (status == 1)
