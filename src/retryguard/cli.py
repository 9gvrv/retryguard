"""Parse RetryGuard commands and translate scan results into process statuses."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .models import ScanDiagnostic, ScanResult, Severity
from .reporter import format_report


def exit_status(result: ScanResult) -> int:
    """Give incomplete coverage precedence over blocking findings."""
    if result.diagnostics:
        return 2
    if any(f.severity == Severity.ERROR for f in result.findings):
        return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the same command from the console script and module entry point."""
    parser = argparse.ArgumentParser(
        prog="retryguard", description="Check Python retry policies."
    )
    commands = parser.add_subparsers(required=True)
    scan = commands.add_parser("scan", help="Analyze Python source under PATH.")
    scan.add_argument("path", type=Path, metavar="PATH")
    args = parser.parse_args(argv)

    # Until the analyzer is available, never signal a clean scan.
    result = ScanResult(
        files_scanned=0,
        diagnostics=(ScanDiagnostic(args.path, "Source scanning is unavailable."),),
    )
    stream = sys.stderr if result.diagnostics else sys.stdout
    stream.write(format_report(result) + "\n")
    return exit_status(result)
