"""Discover Python sources and parse them without importing the target."""

import ast
import stat
from pathlib import Path

from .analysis.call_graph import build_call_graph
from .analysis.retry_policy import retry_policies
from .analysis.symbols import build_index
from .models import ScanDiagnostic, ScanResult
from .rules import nested_retry, unbounded_retry, unstable_key

# Prune generated trees before visiting their contents.
_SKIP_DIRECTORIES = {
    ".git",
    ".hg",
    ".mypy_cache",
    ".nox",
    ".pytest_cache",
    ".ruff_cache",
    ".svn",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "venv",
}


def _discover(root: Path, diagnostics: list[ScanDiagnostic]) -> list[Path]:
    """Collect regular Python files without following links outside the tree."""
    pending = [root]
    sources = []
    while pending:
        path = pending.pop()
        relative = path.relative_to(root)
        try:
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                if path != root and path.name in _SKIP_DIRECTORIES:
                    continue
                entries = list(path.iterdir())
                if path != root and path / "pyvenv.cfg" in entries:
                    continue
                pending.extend(entries)
            elif stat.S_ISREG(mode) and path.suffix == ".py":
                sources.append(path)
            elif path == root:
                diagnostics.append(
                    ScanDiagnostic(root, "Expected a directory or regular .py file.")
                )
        except OSError as exc:
            location = root if path == root else relative
            diagnostics.append(ScanDiagnostic(location, exc.strerror or str(exc)))
    diagnostics.sort(key=lambda diagnostic: diagnostic.path)
    return sorted(sources)


def scan(target: Path) -> ScanResult:
    """Parse each source once, retaining valid trees even after other failures."""
    diagnostics: list[ScanDiagnostic] = []
    trees: dict[Path, ast.Module] = {}
    for path in _discover(target, diagnostics):
        relative = Path(path.name) if path == target else path.relative_to(target)
        try:
            # Python honors source encoding declarations when given bytes.
            trees[relative] = ast.parse(path.read_bytes(), filename=str(relative))
        except SyntaxError as exc:
            diagnostics.append(ScanDiagnostic(relative, exc.msg, exc.lineno))
        except OSError as exc:
            diagnostics.append(ScanDiagnostic(relative, exc.strerror or str(exc)))
        except (RecursionError, ValueError) as exc:
            diagnostics.append(ScanDiagnostic(relative, str(exc)))

    package = target.absolute().name if Path("__init__.py") in trees else ""
    index = build_index(trees, package)
    findings = set()
    policies = {}
    boundaries = set()
    for name, function in index.functions.items():
        # Unrecognized wrappers can alter exception propagation.
        if function.node.decorator_list:
            boundaries.add(name)
        for policy in retry_policies(function, index):
            if len(function.node.decorator_list) == 1:
                policies[name] = policy
            finding = unbounded_retry.check(policy)
            if finding is not None:
                findings.add(finding)
    try:
        findings.update(unstable_key.check(index, policies))
    except RecursionError:
        diagnostics.append(
            ScanDiagnostic(target, "RET001 exceeded the analysis recursion limit.")
        )
    if len(policies) > 1:
        findings.update(
            nested_retry.check(build_call_graph(index), policies, boundaries)
        )
    ordered = sorted(
        findings, key=lambda f: (f.location.path.as_posix(), f.location.line, f.rule_id)
    )
    return ScanResult(len(index.modules), tuple(ordered), tuple(diagnostics))
