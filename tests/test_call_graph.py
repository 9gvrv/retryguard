"""Verify which calls can propagate a failure through a retry boundary."""

import ast
from pathlib import Path
from textwrap import dedent

import pytest

from retryguard.analysis.call_graph import boundary_paths, build_call_graph
from retryguard.analysis.symbols import build_index
from retryguard.models import SourceLocation


def test_cycles_and_multiple_paths() -> None:
    """A cycle terminates, and the shortest path owns the single diagnostic."""
    # Arrange
    source = dedent("""\
        def outer():
            helper()
            inner()
        def helper():
            outer()
            inner()
        def inner():
            charge()
    """)
    index = build_index({Path("orders.py"): ast.parse(source)})
    graph = build_call_graph(index)

    # Act
    paths = list(boundary_paths(graph, "orders.outer", {"orders.inner"}))

    # Assert
    assert paths == [
        (SourceLocation(Path("orders.py"), 3), ("orders.outer", "orders.inner"))
    ]


@pytest.mark.parametrize(
    ("statement", "connected"),
    [
        ("await send()", True),
        ("send()", False),
        ("dispatch(send())", False),
        ("return await send()", True),
        ("if enabled: await send()", False),
        ("enabled and await send()", False),
        ("return\n    await send()", False),
        ("try: await send()\n    except Exception: raise", True),
        ("try: await send()\n    except Exception: return", False),
        ("with suppress(Exception): await send()", False),
    ],
)
def test_async_call_context(statement: str, connected: bool) -> None:
    """Require an awaited call on a supported exception path."""
    # Arrange
    source = f"async def send(): raise OSError\nasync def run():\n    {statement}"
    index = build_index({Path("jobs.py"): ast.parse(source)})

    # Act
    graph = build_call_graph(index)

    # Assert
    assert bool(graph["jobs.run"]) is connected
