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


def test_scan_unavailable(command: tuple[str, ...], tmp_path: Path) -> None:
    """A valid invocation must not give false assurance before scanning exists."""
    # Act
    proc = subprocess.run(
        [*command, "scan", "."], cwd=tmp_path, text=True, capture_output=True
    )

    # Assert
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert proc.stderr == (
        ".: scan error: Source scanning is unavailable.\n"
        "Scan incomplete. Files scanned: 0. Errors: 0. Warnings: 0.\n"
    )
