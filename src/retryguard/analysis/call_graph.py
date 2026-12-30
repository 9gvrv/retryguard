"""Resolve direct calls whose failures can reach the caller."""

import ast
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass

from ..models import SourceLocation
from .symbols import SymbolIndex, resolve_name


@dataclass(frozen=True, slots=True)
class CallEdge:
    """A resolved call with a source site for diagnostics."""

    # Only qualified identities can connect functions across files.
    target: str
    # Report the first call in the outer function, even through helpers.
    location: SourceLocation


type CallGraph = dict[str, tuple[CallEdge, ...]]


def _straight_line(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    """Skip conditional execution and handlers that could swallow a failure."""
    for statement in body:
        if isinstance(statement, ast.Try):
            # Only an unconditional bare re-raise preserves the original failure.
            if not statement.finalbody and all(
                len(handler.body) == 1
                and isinstance(handler.body[0], ast.Raise)
                and handler.body[0].exc is None
                for handler in statement.handlers
            ):
                yield from _straight_line(statement.body)
        if isinstance(
            statement,
            ast.If
            | ast.For
            | ast.AsyncFor
            | ast.While
            | ast.Match
            | ast.Try
            | ast.TryStar
            | ast.With
            | ast.AsyncWith,
        ):
            # A guard that exits early also makes subsequent calls conditional.
            if any(isinstance(n, ast.Return | ast.Raise) for n in ast.walk(statement)):
                break
            continue
        yield statement
        if isinstance(statement, ast.Return | ast.Raise):
            break


def _propagating_calls(statements: list[ast.stmt]) -> dict[ast.Call, bool]:
    """Map straight-line calls to whether they are directly awaited."""
    calls: dict[ast.Call, bool] = {}
    for statement in statements:
        if not isinstance(
            statement, ast.Expr | ast.Assign | ast.AnnAssign | ast.Return | ast.Raise
        ):
            continue
        value = statement.exc if isinstance(statement, ast.Raise) else statement.value
        pending: list[ast.AST] = [] if value is None else [value]
        while pending:
            node = pending.pop()
            if isinstance(node, ast.Call):
                calls.setdefault(node, False)
            if isinstance(node, ast.Await) and isinstance(node.value, ast.Call):
                calls[node.value] = True
            if isinstance(
                node,
                ast.IfExp
                | ast.BoolOp
                | ast.Lambda
                | ast.ListComp
                | ast.SetComp
                | ast.DictComp
                | ast.GeneratorExp
                | ast.Compare,
            ):
                continue
            pending.extend(ast.iter_child_nodes(node))
    return calls


def build_call_graph(index: SymbolIndex) -> CallGraph:
    """Connect indexed functions only when the call runs the target body."""
    contexts: dict[str, dict[ast.Call, bool]] = {}
    for name, function in index.functions.items():
        if function.is_generator:
            continue
        statements = list(_straight_line(function.node.body))
        calls = _propagating_calls(statements)
        # Empty bodies and constant returns provide no failing operation.
        if calls or any(isinstance(stmt, ast.Raise) for stmt in statements):
            contexts[name] = calls

    graph: CallGraph = {}
    for name, function in index.functions.items():
        edges = []
        for call in function.calls:
            if name not in contexts or call not in contexts[name]:
                continue
            target = resolve_name(call.func, function.bindings)
            if target is None or target not in contexts:
                continue
            callee = index.functions[target]
            if (
                isinstance(callee.node, ast.AsyncFunctionDef)
                and not contexts[name][call]
            ):
                continue
            edges.append(
                CallEdge(target, SourceLocation(function.location.path, call.lineno))
            )
        graph[name] = tuple(edges)
    return graph


def boundary_paths(
    graph: CallGraph, outer: str, boundaries: set[str]
) -> Iterator[tuple[SourceLocation, tuple[str, ...]]]:
    """Yield one shortest path per adjacent boundary without traversing cycles."""
    parents: dict[str, tuple[str, SourceLocation]] = {}
    queue = deque([outer])
    while queue:
        current = queue.popleft()
        for edge in graph[current]:
            if edge.target == outer or edge.target in parents:
                continue
            parents[edge.target] = (current, edge.location)
            if edge.target not in boundaries:
                queue.append(edge.target)
                continue
            path = [edge.target]
            parent, location = parents[edge.target]
            while parent != outer:
                path.append(parent)
                parent, location = parents[parent]
            yield location, (outer, *reversed(path))
