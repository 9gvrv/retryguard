"""Regression tests for nested retry amplification and adjacent boundaries."""

from pathlib import Path

import pytest

from retryguard.analyzer import scan


@pytest.mark.parametrize(
    ("outer", "inner", "expected"),
    [
        ("stop=t.stop_after_attempt(3)", "stop=t.stop_after_attempt(4)", "3 × 4 = 12"),
        ("stop=t.stop_after_delay(10)", "stop=t.stop_after_attempt(4)", None),
        ("stop=t.stop_after_attempt(3)", "stop=t.stop_after_delay(10)", None),
        ("", "stop=t.stop_after_attempt(4)", None),
    ],
)
def test_helper_path(
    tmp_path: Path, outer: str, inner: str, expected: str | None
) -> None:
    """Only multiply known attempt limits along a resolved path."""
    # Arrange
    (tmp_path / "payments.py").write_text(
        f"import tenacity as t\n@t.retry({inner})\ndef charge(): raise TimeoutError",
        encoding="utf-8",
    )
    (tmp_path / "orders.py").write_text(
        "import tenacity as t\nfrom payments import charge as pay\n"
        f"@t.retry({outer})\ndef order():\n    submit()\n"
        "def submit():\n    pay()\n",
        encoding="utf-8",
    )

    # Act
    result = scan(tmp_path)

    # Assert
    assert not result.diagnostics
    (finding,) = (f for f in result.findings if f.rule_id == "RET002")
    assert finding.location.path == Path("orders.py")
    assert finding.location.line == 5
    assert "orders.order → orders.submit → payments.charge" in finding.evidence
    if expected:
        assert expected in finding.evidence
    else:
        assert "Up to" not in finding.evidence


@pytest.mark.parametrize(
    "inner",
    [
        "def send(): raise TimeoutError",
        "@retry(stop=stop_after_attempt(1))\ndef send(): raise TimeoutError",
        "@retry(stop=custom())\ndef send(): raise TimeoutError",
        "@retry\ndef send(): raise TimeoutError",
        "@retry(stop=limit, retry_error_callback=fallback)\n"
        "def send(): raise TimeoutError",
        "@retry(stop=limit)\ndef send(): return 42",
        "@retry(stop=limit)\ndef send(): yield charge()",
        "@retry(stop=limit)\ndef send():\n    try: charge()\n    except: return",
        "@wrapper\n@retry(stop=limit)\ndef send(): raise TimeoutError",
        "def send(): run()",
        "def send(): send()",
        "",
    ],
)
def test_no_proven_amplification(tmp_path: Path, inner: str) -> None:
    """An absent, opaque or non-propagating inner policy cannot establish RET002."""
    # Arrange
    source = (
        "from tenacity import retry, stop_after_attempt\n"
        "limit = stop_after_attempt(3)\n"
        "@retry(stop=limit)\ndef run(): send()\n" + inner
    )
    (tmp_path / "jobs.py").write_text(source, encoding="utf-8")

    # Act
    result = scan(tmp_path)

    # Assert
    assert not result.diagnostics
    assert all(f.rule_id != "RET002" for f in result.findings)


def test_large_attempt_limit(tmp_path: Path) -> None:
    """An integer exceeding Python's decimal display limit must not abort a scan."""
    # Arrange
    limit = "0x" + "f" * 4000
    (tmp_path / "jobs.py").write_text(
        "import tenacity as t\n"
        "@t.retry(stop=t.stop_after_attempt(2))\ndef run(): send()\n"
        f"@t.retry(stop=t.stop_after_attempt({limit}))\n"
        "def send(): raise TimeoutError\n",
        encoding="utf-8",
    )

    # Act
    result = scan(tmp_path)

    # Assert
    assert [f.rule_id for f in result.findings] == ["RET002"]
