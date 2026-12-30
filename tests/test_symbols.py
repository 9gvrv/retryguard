"""Exercise scope-aware symbol resolution without importing target modules."""

import ast
from pathlib import Path
from textwrap import dedent

import pytest

from retryguard.analysis.symbols import SymbolIndex, build_index, resolve_name


def index_sources(sources: dict[str, str]) -> SymbolIndex:
    """Keep fixture order explicit so tests can reverse discovery order."""
    return build_index(
        {Path(path): ast.parse(dedent(source)) for path, source in sources.items()}
    )


@pytest.mark.parametrize(
    ("statement", "reference"),
    [
        ("import tenacity", "tenacity.retry"),
        ("import tenacity as t", "t.retry"),
        ("from tenacity import retry", "retry"),
        ("from tenacity import retry as again", "again"),
    ],
)
def test_decorator_bindings(statement: str, reference: str) -> None:
    """Resolve decorators outside the body even when a parameter shadows an alias."""
    # Arrange
    source = f"{statement}\n@{reference}\nasync def submit(retry):\n    retry()"

    # Act
    index = index_sources({"orders.py": source})
    function = index.functions["orders.submit"]

    # Assert
    assert function.location.line == 3
    assert isinstance(function.node, ast.AsyncFunctionDef)
    decorator = function.node.decorator_list[0]
    assert resolve_name(decorator, function.enclosing) == "tenacity.retry"
    assert index.is_external("tenacity.retry")
    assert resolve_name(function.calls[0].func, function.bindings) is None


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    ("statement", "reference"),
    [
        ("import shop.payments", "shop.payments.charge"),
        ("import shop.payments as p", "p.charge"),
        ("from shop.payments import charge as pay", "pay"),
        ("from ..payments import charge", "charge"),
        ("from .. import payments", "payments.charge"),
    ],
)
def test_cross_module_target(statement: str, reference: str, reverse: bool) -> None:
    """Use import identity even when a different module defines the same name."""
    # Arrange
    sources = {
        "src/shop/api/orders.py": f"{statement}\ndef place():\n    {reference}()",
        "src/shop/payments.py": "def charge(): pass",
        "src/shop/refunds.py": "def charge(): pass",
    }
    if reverse:
        sources = dict(reversed(sources.items()))

    # Act
    index = index_sources(sources)
    caller = index.functions["shop.api.orders.place"]
    target = resolve_name(caller.calls[0].func, caller.bindings)

    # Assert
    assert target == "shop.payments.charge"
    assert index.functions[target].location.path == Path("src/shop/payments.py")
    assert "shop.refunds.charge" in index.functions


def test_service_root() -> None:
    """Support sibling imports when the target is a single service directory."""
    # Arrange
    sources = {
        "orders.py": """
            from . import payments
            from .payments import charge as pay
            def submit():
                payments.charge()
                pay()
        """,
        "payments.py": "def charge(): pass",
    }

    # Act
    index = index_sources(sources)
    caller = index.functions["orders.submit"]

    # Assert
    assert [resolve_name(c.func, caller.bindings) for c in caller.calls] == [
        "payments.charge",
        "payments.charge",
    ]


def test_package_init() -> None:
    """An initializer belongs to the package and can refer to sibling modules."""
    # Arrange
    trees = {
        Path("__init__.py"): ast.parse(
            "from . import payments\ndef run(): payments.go()"
        ),
        Path("payments.py"): ast.parse("def go(): pass"),
    }

    # Act
    index = build_index(trees, package="shop")
    caller = index.functions["shop.run"]

    # Assert
    assert resolve_name(caller.calls[0].func, caller.bindings) == "shop.payments.go"


def test_lexical_scopes() -> None:
    """Nested calls stay isolated, and local imports shadow outer bindings."""
    # Arrange
    source = """
        import requests as client
        def outer():
            import httpx as client
            def inner():
                client.post()
            inner()
            later()
        def later():
            client.get()
    """

    # Act
    index = index_sources({"service.py": source})
    outer = index.functions["service.outer"]
    inner = index.functions["service.outer.<locals>.inner"]
    later = index.functions["service.later"]

    # Assert
    assert [resolve_name(c.func, outer.bindings) for c in outer.calls] == [
        inner.qualified_name,
        later.qualified_name,
    ]
    assert resolve_name(inner.calls[0].func, inner.bindings) == "httpx.post"
    assert resolve_name(later.calls[0].func, later.bindings) == "requests.get"


@pytest.mark.parametrize(
    "setup",
    [
        "retry = custom",
        "from custom import retry",
        "if enabled: from custom import retry",
        "from ..outside import retry",
        "retry = __import__('tenacity').retry",
    ],
)
def test_ambiguous_bindings(setup: str) -> None:
    """Unknown and conflicting bindings must not preserve an earlier alias."""
    # Arrange
    source = f"from tenacity import retry\n{setup}\n@retry\ndef send(): pass"

    # Act
    function = index_sources({"service.py": source}).functions["service.send"]

    # Assert
    assert resolve_name(function.node.decorator_list[0], function.enclosing) is None


def test_dynamic_calls_and_local_decorators() -> None:
    """A local retry function and computed attribute calls lack library identity."""
    # Arrange
    source = """
        def retry(fn): return fn
        @retry
        def send():
            get_client().post()
            missing()
    """

    # Act
    function = index_sources({"service.py": source}).functions["service.send"]

    # Assert
    decorator = function.node.decorator_list[0]
    assert resolve_name(decorator, function.enclosing) == "service.retry"
    assert all(resolve_name(c.func, function.bindings) is None for c in function.calls)


def test_local_library_and_duplicate_modules() -> None:
    """Do not pick a target when two source roots claim the same module."""
    # Arrange
    sources = {
        "tenacity.py": "def retry(): pass",
        "src/service.py": "def send(): pass",
        "service.py": "def send(): pass",
    }

    # Act
    index = index_sources(sources)

    # Assert
    assert not index.is_external("tenacity.retry")
    assert "service.send" not in index.functions
    assert len(index.modules) == 3


def test_missing_relative_library() -> None:
    """A sibling named tenacity cannot establish an external retry decorator."""
    # Arrange
    source = "from .tenacity import retry\n@retry\ndef send(): pass"

    # Act
    function = index_sources({"orders.py": source}).functions["orders.send"]

    # Assert
    assert resolve_name(function.node.decorator_list[0], function.enclosing) is None
