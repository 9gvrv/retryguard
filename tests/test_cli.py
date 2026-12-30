"""Check reporting and exit decisions before source analysis is available."""

from dataclasses import replace
from pathlib import Path

import pytest

from retryguard.cli import exit_status
from retryguard.models import (
    Finding,
    ScanDiagnostic,
    ScanResult,
    Severity,
    SourceLocation,
)
from retryguard.reporter import format_report


@pytest.fixture
def finding() -> Finding:
    """Supply a synthetic error with enough detail to reproduce the report."""
    return Finding(
        rule_id="RET003",
        severity=Severity.ERROR,
        location=SourceLocation(Path("payments.py"), 8),
        message="Unbounded retry policy",
        evidence="No stop condition.",
        suggestion="Set an attempt limit.",
    )


def test_clean_scan() -> None:
    """An empty but complete scan succeeds."""
    # Arrange
    result = ScanResult(files_scanned=0)

    # Act
    report = format_report(result)

    # Assert
    assert exit_status(result) == 0
    assert report == "Scan complete. Files scanned: 0. Errors: 0. Warnings: 0."


@pytest.mark.parametrize(
    ("severity", "status", "errors", "warnings"),
    [(Severity.ERROR, 1, 1, 0), (Severity.WARNING, 0, 0, 1)],
)
def test_finding(
    finding: Finding, severity: Severity, status: int, errors: int, warnings: int
) -> None:
    """Both severities show evidence and a fix, but only errors block CI."""
    # Arrange
    result = ScanResult(
        files_scanned=1, findings=(replace(finding, severity=severity),)
    )

    # Act
    report = format_report(result)

    # Assert
    assert exit_status(result) == status
    assert report == (
        f"payments.py:8: {severity} RET003 Unbounded retry policy\n"
        "  Evidence: No stop condition.\n"
        "  Fix: Set an attempt limit.\n"
        f"Scan complete. Files scanned: 1. Errors: {errors}. Warnings: {warnings}."
    )


def test_incomplete_scan_with_error(finding: Finding) -> None:
    """A scan failure takes precedence without hiding existing findings."""
    # Arrange
    result = ScanResult(
        files_scanned=1,
        findings=(finding,),
        diagnostics=(ScanDiagnostic(Path("orders.py"), "Invalid syntax", line=4),),
    )

    # Act
    report = format_report(result)

    # Assert
    assert exit_status(result) == 2
    assert "payments.py:8: error RET003" in report
    assert "orders.py:4: scan error: Invalid syntax" in report
    assert report.endswith("Scan incomplete. Files scanned: 1. Errors: 1. Warnings: 0.")
