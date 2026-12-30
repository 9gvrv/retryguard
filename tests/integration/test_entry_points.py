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
    """A source without retry policies passes without being executed."""
    # Arrange
    (tmp_path / "orders.py").write_text("raise RuntimeError()", encoding="utf-8")

    # Act
    proc = subprocess.run(
        [*command, "scan", "."], cwd=tmp_path, text=True, capture_output=True
    )

    # Assert
    assert proc.returncode == 0
    assert proc.stderr == ""
    assert proc.stdout == ("Scan complete. Files scanned: 1. Errors: 0. Warnings: 0.\n")


def test_incomplete_scan(command: tuple[str, ...], tmp_path: Path) -> None:
    """Invalid input yields a relative diagnostic and preserves the valid count."""
    # Arrange
    (tmp_path / "valid.py").write_text(
        "from tenacity import retry\n@retry\ndef send(): pass", encoding="utf-8"
    )
    (tmp_path / "broken.py").write_text("\nx =\n", encoding="utf-8")

    # Act
    proc = subprocess.run(
        [*command, "scan", "."], cwd=tmp_path, text=True, capture_output=True
    )

    # Assert
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert "broken.py:2: scan error:" in proc.stderr
    assert "valid.py:2: error RET003" in proc.stderr
    assert "Scan incomplete. Files scanned: 1." in proc.stderr


def test_unbounded_retry(command: tuple[str, ...], tmp_path: Path) -> None:
    """Both entry points block and provide the same actionable RET003 report."""
    # Arrange
    (tmp_path / "jobs.py").write_text(
        "from tenacity import retry\n@retry\ndef run(): pass", encoding="utf-8"
    )

    # Act
    proc = subprocess.run(
        [*command, "scan", "."], cwd=tmp_path, text=True, capture_output=True
    )

    # Assert
    assert proc.returncode == 1
    assert proc.stderr == ""
    assert proc.stdout == (
        "jobs.py:2: error RET003 Unbounded retry policy\n"
        "  Evidence: Tenacity defaults to stop_never when stop is omitted.\n"
        "  Fix: Set stop_after_attempt(n) or stop_after_delay(seconds).\n"
        "Scan complete. Files scanned: 1. Errors: 1. Warnings: 0.\n"
    )


def test_nested_retry(command: tuple[str, ...], tmp_path: Path) -> None:
    """RET002 fails CI at the outer call site with the supported product."""
    # Arrange
    (tmp_path / "jobs.py").write_text(
        "from tenacity import retry, stop_after_attempt\n"
        "@retry(stop=stop_after_attempt(3))\ndef run(): send()\n"
        "@retry(stop=stop_after_attempt(4))\ndef send(): raise TimeoutError\n",
        encoding="utf-8",
    )

    # Act
    proc = subprocess.run(
        [*command, "scan", "."], cwd=tmp_path, text=True, capture_output=True
    )

    # Assert
    assert proc.returncode == 1
    assert proc.stderr == ""
    assert proc.stdout == (
        "jobs.py:3: error RET002 Nested retry amplification\n"
        "  Evidence: jobs.run → jobs.send. The outer policy retries inner failures. "
        "Up to 3 × 4 = 12 inner attempts.\n"
        "  Fix: Keep retry ownership at one layer.\n"
        "Scan complete. Files scanned: 1. Errors: 1. Warnings: 0.\n"
    )


def test_unstable_key(command: tuple[str, ...], tmp_path: Path) -> None:
    """Report the write site, UUID origin and remediation through both CLIs."""
    # Arrange
    (tmp_path / "jobs.py").write_text(
        "import uuid, requests, tenacity as t\n"
        "@t.retry(stop=t.stop_after_attempt(2))\ndef run():\n"
        "    key = str(uuid.uuid4())\n"
        "    requests.post(url, headers={'Idempotency-Key': key})\n",
        encoding="utf-8",
    )

    # Act
    proc = subprocess.run(
        [*command, "scan", "."], cwd=tmp_path, text=True, capture_output=True
    )

    # Assert
    assert proc.returncode == 1
    assert proc.stderr == ""
    assert proc.stdout == (
        "jobs.py:5: error RET001 Unstable idempotency key\n"
        "  Evidence: jobs.run: uuid.uuid4() at jobs.py:4 supplies "
        "a fresh Idempotency-Key to requests POST on each retry attempt.\n"
        "  Fix: Generate the key once per operation and pass it into jobs.run.\n"
        "Scan complete. Files scanned: 1. Errors: 1. Warnings: 0.\n"
    )
