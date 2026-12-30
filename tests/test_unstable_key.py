"""Check RET001's evidence requirements for HTTP writes and retry boundaries."""

from pathlib import Path
from textwrap import indent

import pytest

from retryguard.analyzer import scan
from retryguard.models import ScanResult, Severity


def scan_body(tmp_path: Path, body: str, attempts: str = "3") -> ScanResult:
    """Wrap a test body in a known retry policy without importing the target."""
    path = tmp_path / "orders.py"
    path.write_text(
        "import requests as http\n"
        "from httpx import patch as send\n"
        "import tenacity as t\n"
        "from uuid import uuid4 as fresh\n"
        "saved = str(fresh())\n"
        f"@t.retry(stop=t.stop_after_attempt({attempts}))\n"
        "def submit(key):\n" + indent(body, "    "),
        encoding="utf-8",
    )
    return scan(path)


@pytest.mark.parametrize(
    ("operation", "verb"),
    [
        ("http.post(url, headers=h)", "requests POST"),
        ("http.put(url, headers=h).raise_for_status()", "requests PUT"),
        ("send(url, headers=h)", "httpx PATCH"),
        ("http.request('DELETE', url, headers=h)", "requests DELETE"),
        ("http.request(method='post', url=url, headers=h)", "requests POST"),
    ],
)
def test_write(tmp_path: Path, operation: str, verb: str) -> None:
    """Preserve the original generator line and identify the actual write."""
    # Arrange
    body = "ref = str(fresh())\nh = {'iDeMpOtEnCy-KeY': ref}\n" + operation

    # Act
    result = scan_body(tmp_path, body)

    # Assert
    assert not result.diagnostics
    (finding,) = result.findings
    assert finding.rule_id == "RET001"
    assert finding.severity == Severity.ERROR
    assert finding.location.line == 10
    assert "orders.py:8" in finding.evidence
    assert verb in finding.evidence
    assert "orders.submit" in finding.suggestion


@pytest.mark.parametrize(
    "setup",
    [
        "h = {}\nh['Idempotency-Key'] = fresh().hex",
        "h = {}\nalias = h\nalias.update({'Idempotency-Key': str(fresh())})",
        "h = {'Idempotency-Key': str(fresh())}\nh.update({'Trace': key})",
        "ref = str(fresh())\nh = {'Idempotency-Key': ref}\nref = key",
        "ref: str = str(fresh())\nkey = ref\nh = {'Idempotency-Key': key}",
    ],
)
def test_dictionary_flow(tmp_path: Path, setup: str) -> None:
    """Track mutations through aliases and preserve values copied before rebinding."""
    # Act
    result = scan_body(tmp_path, setup + "\nhttp.post(url, headers=h)")

    # Assert
    assert [f.rule_id for f in result.findings] == ["RET001"]


@pytest.mark.parametrize(
    "body",
    [
        "log(fresh())\nhttp.post(url, headers={'Idempotency-Key': key})",
        "http.post(url, headers={'Idempotency-Key': saved})",
        "http.post(url, headers={'Idempotency-Key': 'fixed'})",
        "http.post(url, headers={'Trace': str(fresh())})",
        "http.post(url, json={'Idempotency-Key': str(fresh())})",
        "http.get(url, headers={'Idempotency-Key': str(fresh())})",
        "client.post(url, headers={'Idempotency-Key': str(fresh())})",
        "http.post(url, headers={'Idempotency-Key': factory()})",
        "http.post(url, headers={header_name: str(fresh())})",
        "http.post(url, headers={'Idempotency-Key': key or str(fresh())})",
        "ref = str(fresh())\nref = key\n"
        "http.post(url, headers={'Idempotency-Key': ref})",
        "if enabled: key = str(fresh())\n"
        "http.post(url, headers={'Idempotency-Key': key})",
        "str = custom\nhttp.post(url, headers={'Idempotency-Key': str(fresh())})",
        "fresh = other\nhttp.post(url, headers={'Idempotency-Key': str(fresh())})",
    ],
)
def test_incomplete_evidence(tmp_path: Path, body: str) -> None:
    """Caller keys, unrelated UUIDs and unresolved behavior stay non-blocking."""
    # Act
    result = scan_body(tmp_path, body)

    # Assert
    assert result == ScanResult(files_scanned=1)


@pytest.mark.parametrize(
    "mutation",
    [
        "h['Idempotency-Key'] = key",
        "h.update({'Idempotency-Key': key})",
        "h.update(other)",
        "h[dynamic] = key",
        "alias = h\nalias.clear()",
        "mutate(h)",
        "if enabled: h['Idempotency-Key'] = key",
    ],
)
def test_stale_header(tmp_path: Path, mutation: str) -> None:
    """Do not retain a UUID after a known or possible dictionary overwrite."""
    # Arrange
    body = "h = {'Idempotency-Key': str(fresh())}\n" + mutation

    # Act
    result = scan_body(tmp_path, body + "\nhttp.post(url, headers=h)")

    # Assert
    assert result == ScanResult(files_scanned=1)


@pytest.mark.parametrize("attempts", ["1", "custom_limit"])
def test_repetition_required(tmp_path: Path, attempts: str) -> None:
    """A fresh key alone cannot establish repeated attempts."""
    # Act
    result = scan_body(
        tmp_path, "http.post(url, headers={'Idempotency-Key': str(fresh())})", attempts
    )

    # Assert
    assert result == ScanResult(files_scanned=1)
