"""Shared records for scan results and CLI reporting."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class Severity(StrEnum):
    """Only errors block an otherwise complete scan."""

    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True, slots=True)
class SourceLocation:
    """Identify a source line independently of the checkout directory."""

    # Relative to the scan root for reproducible reports.
    path: Path
    # One-based to match Python's AST and editor line numbers.
    line: int


@dataclass(frozen=True, slots=True)
class Finding:
    """Describe a rule violation and the evidence a developer can check."""

    # Stable identifier for matching reports across runs.
    rule_id: str
    # Determines whether the finding blocks CI.
    severity: Severity
    # Primary site where the developer can act.
    location: SourceLocation
    # Short description for the report header.
    message: str
    # Facts that justify the classification.
    evidence: str
    # Suggested change to the retry behavior.
    suggestion: str


@dataclass(frozen=True, slots=True)
class ScanDiagnostic:
    """Explain why the scanner could not complete its work."""

    # A file or directory the scanner could not analyze.
    path: Path
    # Reason the result is incomplete.
    message: str
    # Read failures can occur before a line number is available.
    line: int | None = None


@dataclass(frozen=True, slots=True)
class ScanResult:
    """Keep rule findings separate from failures that invalidate a clean pass."""

    # Count only files successfully scanned.
    files_scanned: int
    # Include advisory and blocking findings in the same report.
    findings: tuple[Finding, ...] = ()
    # Any diagnostic makes this scan incomplete.
    diagnostics: tuple[ScanDiagnostic, ...] = ()
