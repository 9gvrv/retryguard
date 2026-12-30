"""Index Python definitions and resolve names without importing source modules."""

import ast
from collections import ChainMap, Counter
from collections.abc import Iterator, Mapping, MutableMapping
from dataclasses import dataclass
from pathlib import Path

from ..models import SourceLocation

type FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
type Bindings = Mapping[str, str | None]


@dataclass(frozen=True, slots=True)
class FunctionInfo:
    """Keep definition-time and body scopes separate for decorator resolution."""

    # Module and lexical scope distinguish otherwise identical function names.
    qualified_name: str
    # Relative source coordinates for later findings.
    location: SourceLocation
    # Preserve decorator expressions and arguments for policy analysis.
    node: FunctionNode
    # Decorators run in the enclosing scope before parameters are bound.
    enclosing: Bindings
    # Local names take precedence over imported and enclosing names.
    bindings: Bindings
    # Calls in nested definitions belong to their own functions.
    calls: tuple[ast.Call, ...]
    # Calling a generator creates an iterator without executing its body.
    is_generator: bool


@dataclass(frozen=True, slots=True)
class SymbolIndex:
    """Repository facts available after all source files have been indexed."""

    # Keep paths distinct even if two files claim the same import name.
    modules: dict[Path, str]
    # Only unambiguous definitions can serve as cross-file targets.
    functions: dict[str, FunctionInfo]
    # Local top-level modules can mask a third-party library of the same name.
    local_roots: frozenset[str]
    # Simple module values must be interpreted in their defining scope.
    values: dict[str, tuple[ast.expr, Bindings]]

    def is_external(self, name: str) -> bool:
        """Return whether the dotted name has no local top-level module."""
        return name.partition(".")[0] not in self.local_roots


def resolve_name(expr: ast.expr, bindings: Bindings) -> str | None:
    """Expand a bound name or dotted attribute, leaving dynamic access unknown."""
    attributes = []
    while isinstance(expr, ast.Attribute):
        attributes.append(expr.attr)
        expr = expr.value
    if not isinstance(expr, ast.Name):
        return None
    base = bindings.get(expr.id)
    if base is None:
        return None
    return ".".join([base, *reversed(attributes)])


def _module_name(path: Path, package: str) -> str:
    """Map a relative source path to its conventional import name."""
    parts = list(path.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    if package:
        parts.insert(0, package)
    elif len(parts) > 1 and parts[0] == "src":
        parts.pop(0)
    return ".".join(parts)


def _import_base(node: ast.ImportFrom, package: str) -> str | None:
    """Resolve relative imports only when the package has enough parents."""
    if not node.level:
        return node.module
    # A standalone service can use sibling imports from the scan root.
    if not package:
        return (node.module or "") if node.level == 1 else None
    parts = package.split(".")
    if node.level > len(parts):
        return None
    base = parts[: len(parts) - node.level + 1]
    if node.module:
        base.append(node.module)
    return ".".join(base)


def _scope_nodes(body: list[ast.stmt]) -> Iterator[ast.AST]:
    """Walk one lexical scope iteratively, skipping implicit comprehension scopes."""
    pending: list[ast.AST] = list(reversed(body))
    while pending:
        node = pending.pop()
        yield node
        if isinstance(
            node,
            ast.FunctionDef
            | ast.AsyncFunctionDef
            | ast.ClassDef
            | ast.Lambda
            | ast.ListComp
            | ast.SetComp
            | ast.DictComp
            | ast.GeneratorExp,
        ):
            continue
        pending.extend(reversed(list(ast.iter_child_nodes(node))))


def _index_scope(
    scope: ast.Module | FunctionNode,
    prefix: str,
    package: str,
    path: Path,
    enclosing: MutableMapping[str, str | None],
    index: SymbolIndex,
) -> None:
    """Collect bindings before visiting children to support forward references."""
    local: dict[str, str | None] = {}
    definitions: list[FunctionNode] = []
    calls = []
    is_generator = False
    direct = set(scope.body)
    assignments: dict[ast.Name, ast.expr] = {}

    def bind(name: str, target: str | None) -> None:
        """Reject conflicting bindings rather than guessing which one is active."""
        local[name] = target if name not in local or local[name] == target else None

    if not isinstance(scope, ast.Module):
        for arg in ast.iter_child_nodes(scope.args):
            if isinstance(arg, ast.arg):
                bind(arg.arg, None)

    for node in _scope_nodes(scope.body):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.partition(".")[0]
                target = alias.name if alias.asname else root
                bind(alias.asname or root, target if node in direct else None)
        elif isinstance(node, ast.ImportFrom):
            base = _import_base(node, package) if node in direct else None
            for alias in node.names:
                imported = f"{base}.{alias.name}" if base else alias.name
                # A missing sibling cannot establish a third-party library import.
                missing = node.level > 0 and index.is_external(imported)
                target_name = None if base is None or missing else imported
                bind(alias.asname or alias.name, target_name)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            parent = prefix if isinstance(scope, ast.Module) else f"{prefix}.<locals>"
            name = f"{parent}.{node.name}" if parent else node.name
            bind(node.name, name if node in direct and node.name not in local else None)
            definitions.append(node)
        elif isinstance(node, ast.ClassDef):
            bind(node.name, None)
        elif isinstance(scope, ast.Module) and node in direct:
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                if isinstance(node.targets[0], ast.Name):
                    assignments[node.targets[0]] = node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if node.value is not None:
                    assignments[node.target] = node.value
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
            if node in assignments and node.id not in local:
                bind(node.id, f"{prefix}.{node.id}")
            else:
                bind(node.id, None)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bind(node.name, None)
        elif isinstance(node, ast.MatchAs | ast.MatchStar) and node.name:
            bind(node.name, None)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            bind(node.rest, None)
        elif isinstance(node, ast.Call):
            calls.append(node)
        elif isinstance(node, ast.Yield | ast.YieldFrom):
            is_generator = True

    # A wildcard import can replace any visible name.
    if "*" in local:
        return
    bindings = ChainMap(local, enclosing)
    for variable, value in assignments.items():
        qualified = local[variable.id]
        if qualified is not None:
            index.values[qualified] = (value, bindings)
    if not isinstance(scope, ast.Module):
        index.functions[prefix] = FunctionInfo(
            prefix,
            SourceLocation(path, scope.lineno),
            scope,
            enclosing,
            bindings,
            tuple(sorted(calls, key=lambda call: (call.lineno, call.col_offset))),
            is_generator,
        )

    for child in definitions:
        qualified = local[child.name]
        if qualified is not None:
            _index_scope(child, qualified, package, path, bindings, index)


def build_index(trees: Mapping[Path, ast.Module], package: str = "") -> SymbolIndex:
    """Build one index for the scan, omitting ambiguous module targets."""
    modules = {path: _module_name(path, package) for path in trees}
    counts = Counter(modules.values())
    roots = frozenset(name.partition(".")[0] for name in modules.values())
    index = SymbolIndex(modules, {}, roots, {})
    for path, name in modules.items():
        if counts[name] != 1:
            continue
        parent = name if path.name == "__init__.py" else name.rpartition(".")[0]
        _index_scope(trees[path], name, parent, path, {}, index)
    return index
