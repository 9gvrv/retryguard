"""Render scan results without deciding the process exit status."""

from .models import ScanResult, Severity


def format_report(result: ScanResult) -> str:
    """Show actionable evidence and explicitly flag incomplete coverage."""
    lines = []
    for finding in result.findings:
        site = finding.location
        lines.extend(
            [
                f"{site.path}:{site.line}: {finding.severity} {finding.rule_id} "
                f"{finding.message}",
                f"  Evidence: {finding.evidence}",
                f"  Fix: {finding.suggestion}",
            ]
        )

    for diagnostic in result.diagnostics:
        location = str(diagnostic.path)
        if diagnostic.line is not None:
            location += f":{diagnostic.line}"
        lines.append(f"{location}: scan error: {diagnostic.message}")

    errors = sum(f.severity == Severity.ERROR for f in result.findings)
    warnings = len(result.findings) - errors
    state = "Scan incomplete" if result.diagnostics else "Scan complete"
    lines.append(
        f"{state}. Files scanned: {result.files_scanned}. "
        f"Errors: {errors}. Warnings: {warnings}."
    )
    return "\n".join(lines)
