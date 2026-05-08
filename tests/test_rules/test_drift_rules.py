"""Tests for cross-file drift detection."""

from __future__ import annotations

from pathlib import Path

from envguard.rules.drift_rules import compute_drift, example_drift_warnings


def test_compute_drift_only_in(tmp_path: Path) -> None:
    a = tmp_path / "a.env"
    a.write_text("FOO=1\nBAR=2\n", encoding="utf-8")
    b = tmp_path / "b.env"
    b.write_text("FOO=1\nBAZ=3\n", encoding="utf-8")
    drift = compute_drift(a, b)
    assert drift.only_in_left == ["BAR"]
    assert drift.only_in_right == ["BAZ"]
    assert drift.value_differs == []
    assert drift.is_drifted() is True


def test_compute_drift_value_differs(tmp_path: Path) -> None:
    a = tmp_path / "a.env"
    a.write_text("FOO=1\n", encoding="utf-8")
    b = tmp_path / "b.env"
    b.write_text("FOO=2\n", encoding="utf-8")
    drift = compute_drift(a, b)
    assert drift.value_differs == [("FOO", "1", "2")]
    assert drift.is_drifted() is True


def test_compute_drift_identical(tmp_path: Path) -> None:
    a = tmp_path / "a.env"
    a.write_text("FOO=1\nBAR=2\n", encoding="utf-8")
    b = tmp_path / "b.env"
    b.write_text("FOO=1\nBAR=2\n", encoding="utf-8")
    drift = compute_drift(a, b)
    assert drift.is_drifted() is False


def test_compute_drift_aliases(tmp_path: Path) -> None:
    a = tmp_path / "dev.env"
    a.write_text("FOO=1\nBAR=2\n", encoding="utf-8")
    b = tmp_path / "prod.env"
    b.write_text("FOO=1\n", encoding="utf-8")
    drift = compute_drift(a, b)
    assert drift.only_in_dev == ["BAR"]
    assert drift.only_in_prod == []


def test_example_drift_warnings() -> None:
    warnings = example_drift_warnings(
        env={"FOO": "1", "BAR": "2"},
        example={"FOO": "", "BAZ": ""},
    )
    codes = {(w[0], w[1]) for w in warnings}
    assert ("BAR", "MISSING_IN_EXAMPLE") in codes
    assert ("BAZ", "MISSING_IN_ENV") in codes


def test_drift_to_dict_shape(tmp_path: Path) -> None:
    a = tmp_path / "a.env"
    a.write_text("FOO=1\nBAR=2\n", encoding="utf-8")
    b = tmp_path / "b.env"
    b.write_text("FOO=9\n", encoding="utf-8")
    payload = compute_drift(a, b).to_dict()
    assert payload["only_in_left"] == ["BAR"]
    assert payload["only_in_right"] == []
    assert payload["value_differs"] == [
        {"key": "FOO", "left": "1", "right": "9"}
    ]
