"""Tests for the five secret-strength heuristics."""

from __future__ import annotations

from envguard.rules.secret_rules import (
    evaluate_secret,
    has_sequential_or_repeated,
    is_all_same_case,
    is_blocklisted,
    matches_plaintext_pattern,
    shannon_entropy,
)


def test_blocklist_known_bad() -> None:
    assert is_blocklisted("password") is True
    assert is_blocklisted("CHANGEME") is True
    assert is_blocklisted("totally-random-1234abcd") is False


def test_pattern_hint() -> None:
    assert matches_plaintext_pattern("password123") == "password"
    assert matches_plaintext_pattern("MySecretValue") == "secret"
    assert matches_plaintext_pattern("zXcV1aSd") is None


def test_sequential_repeated_and_walks() -> None:
    assert has_sequential_or_repeated("aaaaaa") is True
    assert has_sequential_or_repeated("qwerty") is True
    assert has_sequential_or_repeated("12345") is True
    assert has_sequential_or_repeated("abcde") is True
    assert has_sequential_or_repeated("ZxQ3-RpL!") is False


def test_all_same_case() -> None:
    assert is_all_same_case("MYSECRETVALUE") is True
    assert is_all_same_case("mysecretvalue") is True
    assert is_all_same_case("MySecretValue") is False
    assert is_all_same_case("123") is False  # too few letters


def test_entropy_low_high() -> None:
    assert shannon_entropy("aaaaaaaa") < 1.0
    high = "8f3a2b9c4d1e5f6a7b8c9d0e1f2a3b4c"
    assert shannon_entropy(high) > 3.0


def test_evaluate_secret_short_value() -> None:
    findings = evaluate_secret("JWT_SECRET", "short")
    assert any(
        "characters" in f.reason and f.severity == "HIGH"
        for f in findings
    )


def test_evaluate_secret_blocklist() -> None:
    findings = evaluate_secret("JWT_SECRET", "password")
    assert any(f.severity == "HIGH" for f in findings)
    assert any("known weak" in f.reason for f in findings)


def test_evaluate_secret_strong_value_clean() -> None:
    findings = evaluate_secret(
        "JWT_SECRET",
        "Zk7Pq3WnL9XbR2VtY8MuJ4HsCi1OdAfE6gNxBzQ5",
    )
    assert findings == []


def test_evaluate_secret_respects_min_length_override() -> None:
    findings = evaluate_secret("X", "abcd1234", min_length=4)
    high = [f for f in findings if f.severity == "HIGH"]
    assert all("characters" not in f.reason for f in high)


def test_evaluate_secret_empty_value() -> None:
    findings = evaluate_secret("JWT_SECRET", "")
    assert any(f.code == "WEAK_SECRET" for f in findings)
    assert findings[0].severity == "HIGH"


def test_shannon_entropy_empty_value_is_zero() -> None:
    assert shannon_entropy("") == 0.0


def test_has_sequential_or_repeated_short_value_returns_false() -> None:
    # Below the run_length threshold — must short-circuit to False.
    assert has_sequential_or_repeated("abc") is False


def test_evaluate_secret_plaintext_pattern_non_blocklisted() -> None:
    # Long enough to skip the length warning, not in blocklist, but contains
    # a plaintext hint — exercises the PLAINTEXT_SECRET_PATTERN branch.
    findings = evaluate_secret(
        "API_TOKEN",
        "my_password_AhJk9Lq2Wx7Zr5Mt3Bn8Vd6Pf4Cy_PADDING",
    )
    assert any(f.code == "PLAINTEXT_SECRET_PATTERN" for f in findings)


def test_evaluate_secret_sequential_walk_in_long_value() -> None:
    # Long, mixed-case, but contains "qwerty" — must flag the walk pattern
    # without firing the short/blocklist branches.
    findings = evaluate_secret(
        "API_TOKEN",
        "Zk7Pq3Wn-qwerty-XbR2VtY8MuJ4HsCi1OdAfE6gNx",
    )
    reasons = " ".join(f.reason for f in findings)
    assert "sequential" in reasons or "keyboard-walk" in reasons
