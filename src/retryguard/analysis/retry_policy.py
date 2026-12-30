"""Interpret statically identifiable Tenacity decorators and stop budgets."""

import ast
import math
from collections.abc import Iterator

from ..models import RetryPolicy, SourceLocation, StopKind
from .symbols import Bindings, FunctionInfo, SymbolIndex, resolve_name

type Stop = tuple[StopKind, int | None]


def _single_argument(call: ast.Call, keyword: str) -> ast.expr | None:
    """Accept one positional or correctly named constructor argument."""
    if len(call.args) == 1 and not call.keywords:
        return call.args[0]
    if not call.args and len(call.keywords) == 1 and call.keywords[0].arg == keyword:
        return call.keywords[0].value
    return None


def _simple_stop(expr: ast.expr, bindings: Bindings) -> Stop:
    """Recognize Tenacity's singleton and literal attempt or elapsed-time limits."""
    name = resolve_name(expr, bindings)
    if name in {"tenacity.stop_never", "tenacity.stop.stop_never"}:
        return StopKind.UNBOUNDED, None
    if isinstance(expr, ast.Call):
        name = resolve_name(expr.func, bindings)
        if name in {"tenacity.stop_after_attempt", "tenacity.stop.stop_after_attempt"}:
            arg = _single_argument(expr, "max_attempt_number")
            if (
                isinstance(arg, ast.Constant)
                and type(arg.value) is int
                and arg.value > 0
            ):
                return StopKind.ATTEMPT_LIMIT, arg.value
        if name in {"tenacity.stop_after_delay", "tenacity.stop.stop_after_delay"}:
            arg = _single_argument(expr, "max_delay")
            if isinstance(arg, ast.Constant) and isinstance(arg.value, int | float):
                if not isinstance(arg.value, bool) and 0 < arg.value < math.inf:
                    return StopKind.TIME_LIMIT, None
    return StopKind.UNKNOWN, None


def _stop(expr: ast.expr, bindings: Bindings, index: SymbolIndex) -> Stop:
    """Follow a single module assignment and supported OR combinations."""
    name = resolve_name(expr, bindings)
    if name in index.values:
        expr, bindings = index.values[name]
    if not isinstance(expr, ast.BinOp) or not isinstance(expr.op, ast.BitOr):
        return _simple_stop(expr, bindings)

    left = _simple_stop(expr.left, bindings)
    right = _simple_stop(expr.right, bindings)
    if StopKind.UNKNOWN in (left[0], right[0]):
        return StopKind.UNKNOWN, None
    limits = [limit for _, limit in (left, right) if limit is not None]
    if limits:
        return StopKind.ATTEMPT_LIMIT, min(limits)
    if StopKind.TIME_LIMIT in (left[0], right[0]):
        return StopKind.TIME_LIMIT, None
    return StopKind.UNBOUNDED, None


def _can_retry(
    predicate: ast.expr | None, bindings: Bindings, kind: StopKind, limit: int | None
) -> bool | None:
    """A custom predicate may prevent repetition even without a stop budget."""
    if limit == 1:
        return False
    if predicate is not None:
        name = resolve_name(predicate, bindings)
        if name in {"tenacity.retry_never", "tenacity.retry.retry_never"}:
            return False
        if name not in {"tenacity.retry_always", "tenacity.retry.retry_always"}:
            return None
    return None if kind == StopKind.UNKNOWN else True


def retry_policies(function: FunctionInfo, index: SymbolIndex) -> Iterator[RetryPolicy]:
    """Yield each recognized boundary, including policies with unresolved stops."""
    if not index.is_external("tenacity"):
        return
    bindings = function.enclosing
    for decorator in function.node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if resolve_name(target, bindings) != "tenacity.retry":
            continue
        location = SourceLocation(function.location.path, decorator.lineno)
        options: dict[str, ast.expr] = {}
        if isinstance(decorator, ast.Call):
            options = {kw.arg: kw.value for kw in decorator.keywords if kw.arg}
            # Positional arguments and **kwargs can supply an unseen stop.
            if decorator.args or len(options) != len(decorator.keywords):
                yield RetryPolicy(
                    location,
                    StopKind.UNKNOWN,
                    None,
                    None,
                    "Unresolved Tenacity arguments.",
                )
                continue

        if "stop" in options:
            kind, limit = _stop(options["stop"], bindings, index)
            evidence = {
                StopKind.UNBOUNDED: "Tenacity stop_never sets no stopping condition.",
                StopKind.ATTEMPT_LIMIT: "Tenacity has a finite attempt budget.",
                StopKind.TIME_LIMIT: "Tenacity has a finite time budget.",
                StopKind.UNKNOWN: "Unresolved Tenacity stop expression.",
            }[kind]
        else:
            kind, limit = StopKind.UNBOUNDED, None
            evidence = "Tenacity defaults to stop_never when stop is omitted."
        if "wait" in options and kind == StopKind.UNBOUNDED:
            evidence += " A wait only controls the delay between attempts."
        repeat = _can_retry(options.get("retry"), bindings, kind, limit)
        # Both RetryError and reraise=True reach an outer default predicate.
        raises = None
        if kind == StopKind.UNBOUNDED:
            raises = False
        elif kind != StopKind.UNKNOWN and not (
            {"retry_error_callback", "retry_error_cls"} & options.keys()
        ):
            raises = True
        yield RetryPolicy(location, kind, limit, repeat, evidence, raises)
