"""Trace UUID origins to HTTP headers within a single retry attempt."""

import ast
from dataclasses import dataclass
from enum import Enum, auto

from ..models import RetryPolicy, SourceLocation
from .symbols import FunctionInfo, SymbolIndex, resolve_name


class Origin(Enum):
    """Non-fresh values and gaps in the supported data flow."""

    PARAMETER = auto()
    CONSTANT = auto()
    UNKNOWN = auto()


@dataclass(slots=True)
class _Headers:
    """Share a dictionary's current key across local aliases."""

    # None means absent, so updating unrelated headers preserves the current key.
    key: SourceLocation | Origin | None = None


type Value = SourceLocation | Origin | _Headers


@dataclass(frozen=True, slots=True)
class KeyUse:
    """Evidence connecting a generated UUID and an HTTP write."""

    # Qualified functions from the retry boundary to the write.
    path: tuple[str, ...]
    # Preserve the generator site even when a helper returns the key.
    generator: SourceLocation
    # Report the write rather than an intermediate assignment.
    write: SourceLocation
    # Resolved library and verb distinguish writes from unrelated calls.
    operation: str


def _literal(expr: ast.expr | None) -> str | None:
    """Recognize only literal header names and HTTP methods."""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return expr.value
    return None


def _write(name: str, call: ast.Call) -> str | None:
    """Recognize module-level Requests and HTTPX writes."""
    library, _, method = name.partition(".")
    if library not in {"requests", "httpx"}:
        return None
    if method == "request":
        verb = (
            call.args[0]
            if call.args
            else next((kw.value for kw in call.keywords if kw.arg == "method"), None)
        )
        method = (_literal(verb) or "").lower()
    if method in {"post", "put", "patch", "delete"}:
        return f"{library} {method.upper()}"
    return None


def _set_header(headers: _Headers, key: ast.expr | None, value: Value) -> None:
    """A dynamic key or unpacking can replace a previously known header."""
    name = _literal(key)
    if name is None:
        headers.key = Origin.UNKNOWN
    elif name.lower() == "idempotency-key":
        headers.key = Origin.UNKNOWN if isinstance(value, _Headers) else value


def _invalidate(values: list[Value]) -> None:
    """Discard stale evidence when a call may mutate shared dictionaries."""
    for value in values:
        if isinstance(value, _Headers):
            value.key = Origin.UNKNOWN


def _bind(
    fn: FunctionInfo, args: list[Value], kwargs: dict[str, Value]
) -> dict[str, Value] | None:
    """Bind ordinary arguments without guessing about variadic dispatch."""
    params = fn.node.args
    positional = [*params.posonlyargs, *params.args]
    if len(args) > len(positional) or params.vararg or params.kwarg:
        return None
    bound = {p.arg: v for p, v in zip(positional, args, strict=False)}
    allowed = {p.arg for p in [*params.args, *params.kwonlyargs]}
    if bound.keys() & kwargs.keys() or not kwargs.keys() <= allowed:
        return None
    bound.update(kwargs)
    required = positional[: len(positional) - len(params.defaults)]
    required.extend(
        p
        for p, default in zip(params.kwonlyargs, params.kw_defaults, strict=True)
        if default is None
    )
    return bound if all(p.arg in bound for p in required) else None


class _Trace:
    """Keep helper arguments and return values local to one retry boundary."""

    def __init__(self, index: SymbolIndex, policies: dict[str, RetryPolicy]) -> None:
        """Start with no inferred origins from outside the retry attempt."""
        self.index = index
        self.policies = policies
        self.path: list[str] = []
        self.uses: list[KeyUse] = []
        # Repeated helper calls can otherwise expand exponentially in a single trace.
        self.returns: dict[tuple[str, tuple[tuple[str, Value], ...]], Value] = {}

    def visit(self, function: FunctionInfo, env: dict[str, Value]) -> Value:
        """Follow straight-line assignments until a return or ambiguous control flow."""
        name = function.qualified_name
        if name in self.path or function.is_generator:
            _invalidate(list(env.values()))
            return Origin.UNKNOWN
        self.path.append(name)
        try:
            for stmt in function.node.body:
                if isinstance(stmt, ast.Return):
                    return self._value(stmt.value, function, env)
                if isinstance(stmt, ast.Expr):
                    self._value(stmt.value, function, env)
                elif isinstance(stmt, ast.Assign | ast.AnnAssign):
                    if stmt.value is None:
                        continue
                    value = self._value(stmt.value, function, env)
                    targets = (
                        stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                    )
                    for target in targets:
                        if isinstance(target, ast.Name):
                            env[target.id] = value
                        elif isinstance(target, ast.Subscript):
                            obj = self._value(target.value, function, env)
                            if isinstance(obj, _Headers):
                                _set_header(obj, target.slice, value)
                        else:
                            _invalidate(list(env.values()))
                            return Origin.UNKNOWN
                elif not isinstance(stmt, ast.Import | ast.ImportFrom | ast.Pass):
                    _invalidate(list(env.values()))
                    return Origin.UNKNOWN
            return Origin.UNKNOWN
        finally:
            self.path.pop()

    def _value(
        self, expr: ast.expr | None, fn: FunctionInfo, env: dict[str, Value]
    ) -> Value:
        """Preserve origins through supported expressions without executing them."""
        if isinstance(expr, ast.Name):
            return env.get(expr.id, Origin.UNKNOWN)
        if isinstance(expr, ast.Constant):
            return Origin.CONSTANT
        if isinstance(expr, ast.Dict):
            headers = _Headers()
            for key, item in zip(expr.keys, expr.values, strict=True):
                _set_header(headers, key, self._value(item, fn, env))
            return headers
        if isinstance(expr, ast.Attribute):
            value = self._value(expr.value, fn, env)
            if expr.attr == "hex" and isinstance(value, SourceLocation):
                return value
            return Origin.UNKNOWN
        awaited = isinstance(expr, ast.Await)
        if isinstance(expr, ast.Await):
            expr = expr.value
        if not isinstance(expr, ast.Call):
            return Origin.UNKNOWN

        return self._call(expr, fn, env, awaited)

    def _call(
        self, expr: ast.Call, fn: FunctionInfo, env: dict[str, Value], awaited: bool
    ) -> Value:
        """Recognize UUIDs, conversions, dictionary updates, writes and helpers."""
        name = resolve_name(expr.func, fn.bindings)
        location = SourceLocation(fn.location.path, expr.lineno)
        if name == "uuid.uuid4" and self.index.is_external(name):
            if not expr.args and not expr.keywords:
                return location
        # A chained response method can contain the actual HTTP write.
        receiver: Value = Origin.UNKNOWN
        if isinstance(expr.func, ast.Attribute):
            receiver = self._value(expr.func.value, fn, env)
        args = [self._value(arg, fn, env) for arg in expr.args]
        kwargs = {
            kw.arg: self._value(kw.value, fn, env) for kw in expr.keywords if kw.arg
        }
        if len(kwargs) != len(expr.keywords) or any(
            isinstance(a, ast.Starred) for a in expr.args
        ):
            _invalidate([receiver, *args, *kwargs.values()])
            return Origin.UNKNOWN
        if isinstance(receiver, _Headers) and isinstance(expr.func, ast.Attribute):
            if (
                expr.func.attr == "update"
                and len(args) == 1
                and isinstance(args[0], _Headers)
            ):
                if args[0].key is not None:
                    receiver.key = args[0].key
            else:
                receiver.key = Origin.UNKNOWN
            return Origin.UNKNOWN
        if (
            isinstance(expr.func, ast.Name)
            and expr.func.id == "str"
            and "str" not in fn.bindings
        ):
            if (
                len(args) == 1
                and not expr.keywords
                and isinstance(args[0], SourceLocation)
            ):
                return args[0]
        if name and self.index.is_external(name):
            operation = _write(name, expr)
            supplied = kwargs.get("headers")
            if (
                operation
                and isinstance(supplied, _Headers)
                and isinstance(supplied.key, SourceLocation)
            ):
                self.uses.append(
                    KeyUse(tuple(self.path), supplied.key, location, operation)
                )
                return Origin.UNKNOWN
        callee = self.index.functions.get(name) if name else None
        if (
            callee
            and (not callee.node.decorator_list or name in self.policies)
            and (not isinstance(callee.node, ast.AsyncFunctionDef) or awaited)
        ):
            bound = _bind(callee, args, kwargs)
            if bound is not None:
                # Mutable header arguments may be updated in place on every call.
                if any(isinstance(v, _Headers) for v in bound.values()):
                    return self.visit(callee, bound)
                key = (callee.qualified_name, tuple(sorted(bound.items())))
                if key in self.returns:
                    return self.returns[key]
                result = self.visit(callee, bound)
                if not isinstance(result, _Headers):
                    self.returns[key] = result
                return result
        _invalidate([*args, *kwargs.values()])
        return Origin.UNKNOWN


def trace_keys(
    index: SymbolIndex, policies: dict[str, RetryPolicy], boundary: str
) -> list[KeyUse]:
    """Start each attempt with caller-provided parameters, never fresh UUIDs."""
    function = index.functions[boundary]
    params = function.node.args
    trace = _Trace(index, policies)
    trace.visit(
        function,
        {
            p.arg: Origin.PARAMETER
            for p in [*params.posonlyargs, *params.args, *params.kwonlyargs]
        },
    )
    return trace.uses
