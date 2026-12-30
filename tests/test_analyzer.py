"""Test file selection, safe parsing and incomplete scan diagnostics."""

import ast
from pathlib import Path
from unittest.mock import patch

import pytest

from retryguard.analyzer import scan
from retryguard.models import ScanResult


def test_no_python_files(tmp_path: Path) -> None:
    """A directory without Python sources is a complete, empty scan."""
    # Arrange
    (tmp_path / "notes.txt").write_text("invalid syntax!", encoding="utf-8")

    # Act
    result = scan(tmp_path)

    # Assert
    assert result == ScanResult(files_scanned=0)


def test_single_file(tmp_path: Path) -> None:
    """Explicit targets honor encoding declarations and exclude sibling files."""
    # Arrange
    source = tmp_path / "orders.py"
    source.write_bytes(b"# coding: latin-1\nlabel = 'caf\xe9'\n")
    (tmp_path / "broken.py").write_text("x =", encoding="utf-8")

    # Act
    result = scan(source)

    # Assert
    assert result == ScanResult(files_scanned=1)


def test_parse_once_in_path_order(tmp_path: Path) -> None:
    """Include ordinary tests and examples and parse each source exactly once."""
    # Arrange
    paths = ["tests/fixtures/input.py", "orders.py", "examples/service.py"]
    for name in paths:
        source = tmp_path / name
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("raise RuntimeError()", encoding="utf-8")

    # Act
    with patch("ast.parse", wraps=ast.parse) as parse:
        result = scan(tmp_path)

    # Assert
    assert result == ScanResult(files_scanned=3)
    assert [call.kwargs["filename"] for call in parse.call_args_list] == sorted(paths)


@pytest.mark.parametrize(
    "directory", [".git", ".venv", "__pycache__", ".pytest_cache", "build", "dist"]
)
def test_excluded_directory(tmp_path: Path, directory: str) -> None:
    """Prune generated subtrees while allowing explicit scans of their contents."""
    # Arrange
    excluded = tmp_path / "nested" / directory
    excluded.mkdir(parents=True)
    (excluded / "ignored.py").touch()

    # Act
    result = scan(tmp_path)

    # Assert
    assert result == ScanResult(files_scanned=0)
    assert scan(excluded) == ScanResult(files_scanned=1)


def test_custom_virtual_environment(tmp_path: Path) -> None:
    """A virtual environment can have a project-specific name."""
    # Arrange
    environment = tmp_path / "local-python"
    environment.mkdir()
    (environment / "pyvenv.cfg").touch()
    (environment / "dependency.py").touch()

    # Act
    result = scan(tmp_path)

    # Assert
    assert result == ScanResult(files_scanned=0)


def test_symlinks(tmp_path: Path) -> None:
    """Avoid directory cycles and files linked from outside the target."""
    # Arrange
    root = tmp_path / "project"
    root.mkdir()
    outside = tmp_path / "outside.py"
    outside.touch()
    (root / "link.py").symlink_to(outside)
    (root / "cycle").symlink_to(root, target_is_directory=True)

    # Act
    result = scan(root)

    # Assert
    assert result == ScanResult(files_scanned=0)
    assert scan(root / "link.py").diagnostics


@pytest.mark.parametrize("name", ["missing", "notes.txt"])
def test_invalid_target(tmp_path: Path, name: str) -> None:
    """An absent or unsupported target must not pass as an empty directory."""
    # Arrange
    (tmp_path / "notes.txt").touch()
    target = tmp_path / name

    # Act
    result = scan(target)

    # Assert
    assert result.files_scanned == 0
    assert result.diagnostics[0].path == target


@pytest.mark.parametrize("operation", ["read_bytes", "iterdir"])
def test_permission_denied(tmp_path: Path, operation: str) -> None:
    """Report file and traversal failures even on hosts running tests as root."""
    # Arrange
    (tmp_path / "orders.py").touch()
    denied = PermissionError("Access denied")

    # Act
    with patch.object(Path, operation, side_effect=denied):
        result = scan(tmp_path)

    # Assert
    assert result.files_scanned == 0
    (diagnostic,) = result.diagnostics
    assert diagnostic.path == (
        tmp_path if operation == "iterdir" else Path("orders.py")
    )
    assert diagnostic.message == "Access denied"


def test_parse_failures(tmp_path: Path) -> None:
    """Invalid encodings and syntax do not prevent parsing the remaining files."""
    # Arrange
    (tmp_path / "bad.py").write_bytes(b"# coding: unknown-codec\n")
    (tmp_path / "valid.py").touch()
    (tmp_path / "broken.py").write_bytes(b"\nx =\n")

    # Act
    result = scan(tmp_path)

    # Assert
    assert result.files_scanned == 1
    encoding, syntax = result.diagnostics
    assert encoding.path == Path("bad.py")
    assert syntax.path == Path("broken.py")
    assert syntax.line == 2
