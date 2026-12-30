"""Exercise the installed CLI from outside the source checkout."""

import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture(params=[("retryguard",), (sys.executable, "-m", "retryguard")])
def command(request: pytest.FixtureRequest) -> tuple[str, ...]:
    """Apply the same CLI contract to both entry points."""
    return tuple(request.param)


def test_help(command: tuple[str, ...], tmp_path: Path) -> None:
    """Help lists the scan command and exits successfully."""
    # Act
    proc = subprocess.run(
        [*command, "--help"], cwd=tmp_path, text=True, capture_output=True
    )

    # Assert
    assert proc.returncode == 0
    assert "usage: retryguard" in proc.stdout
    assert "scan" in proc.stdout
    assert proc.stderr == ""


@pytest.mark.parametrize("args", [(), ("unknown",), ("scan",)])
def test_invalid_invocation(
    command: tuple[str, ...], tmp_path: Path, args: tuple[str, ...]
) -> None:
    """Missing commands, invalid commands and missing paths are usage errors."""
    # Act
    proc = subprocess.run(
        [*command, *args], cwd=tmp_path, text=True, capture_output=True
    )

    # Assert
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert "usage: retryguard" in proc.stderr


def test_scan(command: tuple[str, ...], tmp_path: Path) -> None:
    """A successful parse states the current limits of analysis."""
    # Arrange
    (tmp_path / "orders.py").write_text("raise RuntimeError()", encoding="utf-8")

    # Act
    proc = subprocess.run(
        [*command, "scan", "."], cwd=tmp_path, text=True, capture_output=True
    )

    # Assert
    assert proc.returncode == 0
    assert proc.stderr == ""
    assert proc.stdout == (
        "Parsing and indexing only. Retry rules are not yet available.\n"
        "Scan complete. Files scanned: 1. Errors: 0. Warnings: 0.\n"
    )


def test_incomplete_scan(command: tuple[str, ...], tmp_path: Path) -> None:
    """Invalid input yields a relative diagnostic and preserves the valid count."""
    # Arrange
    (tmp_path / "valid.py").touch()
    (tmp_path / "broken.py").write_text("\nx =\n", encoding="utf-8")

    # Act
    proc = subprocess.run(
        [*command, "scan", "."], cwd=tmp_path, text=True, capture_output=True
    )

    # Assert
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert "broken.py:2: scan error:" in proc.stderr
    assert "Scan incomplete. Files scanned: 1." in proc.stderr
