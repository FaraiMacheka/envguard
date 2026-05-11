"""Tests for the per-type checkers and constraint checks."""

from __future__ import annotations

from pathlib import Path

from envguard.parser import SchemaEntry
from envguard.rules.type_rules import check_constraints, check_type


def _entry(**kwargs: object) -> SchemaEntry:
    return SchemaEntry(key=kwargs.pop("key", "X"), **kwargs)  # type: ignore[arg-type]


def test_str_always_passes() -> None:
    assert check_type("anything", _entry(type="str")) is None


def test_int_valid() -> None:
    assert check_type("42", _entry(type="int")) is None


def test_int_invalid() -> None:
    result = check_type("eighty", _entry(type="int"))
    assert result is not None
    assert result[0] == "TYPE_MISMATCH"


def test_float_valid_and_invalid() -> None:
    assert check_type("3.14", _entry(type="float")) is None
    assert check_type("1e5", _entry(type="float")) is None
    res = check_type("nope", _entry(type="float"))
    assert res is not None and res[0] == "TYPE_MISMATCH"


def test_bool_acceptable_values() -> None:
    for v in ("true", "false", "1", "0", "yes", "no", "TRUE", "FALSE"):
        assert check_type(v, _entry(type="bool")) is None


def test_bool_rejects_non_bool() -> None:
    res = check_type("maybe", _entry(type="bool"))
    assert res is not None and res[0] == "TYPE_MISMATCH"


def test_url_valid() -> None:
    assert check_type("https://x.com", _entry(type="url")) is None
    assert check_type(
        "postgres://user:pw@host/db", _entry(type="url")
    ) is None


def test_url_invalid() -> None:
    res = check_type("not a url", _entry(type="url"))
    assert res is not None and res[0] == "INVALID_URL"


def test_url_scheme_allowlist() -> None:
    res = check_type(
        "http://x.com", _entry(type="url", schemes=["https"])
    )
    assert res is not None and res[0] == "INVALID_URL"


def test_email_valid_and_invalid() -> None:
    assert check_type("a@b.co", _entry(type="email")) is None
    res = check_type("not-an-email", _entry(type="email"))
    assert res is not None and res[0] == "INVALID_EMAIL"


def test_list_always_passes() -> None:
    assert check_type("a,b,c", _entry(type="list")) is None


def test_json_valid() -> None:
    assert check_type('{"a":1}', _entry(type="json")) is None


def test_json_invalid() -> None:
    res = check_type("not json", _entry(type="json"))
    assert res is not None and res[0] == "INVALID_JSON"


def test_uuid_valid_and_invalid() -> None:
    good = "550e8400-e29b-41d4-a716-446655440000"
    assert check_type(good, _entry(type="uuid")) is None
    res = check_type("not-a-uuid", _entry(type="uuid"))
    assert res is not None and res[0] == "TYPE_MISMATCH"


def test_path_must_exist(tmp_path: Path) -> None:
    res = check_type(
        str(tmp_path / "nope"),
        _entry(type="path", must_exist=True),
    )
    assert res is not None and res[0] == "PATH_NOT_FOUND"

    existing = tmp_path / "exists"
    existing.write_text("hi", encoding="utf-8")
    assert check_type(
        str(existing), _entry(type="path", must_exist=True)
    ) is None


def test_choices() -> None:
    res = check_constraints(
        "TRACE", _entry(type="str", choices=["INFO", "DEBUG"])
    )
    assert res is not None and res[0] == "VALUE_NOT_IN_CHOICES"
    assert (
        check_constraints(
            "INFO", _entry(type="str", choices=["INFO", "DEBUG"])
        )
        is None
    )


def test_range_below_and_above() -> None:
    res = check_constraints("0", _entry(type="int", range=[1.0, 10.0]))
    assert res is not None and res[0] == "OUT_OF_RANGE"
    res = check_constraints("11", _entry(type="int", range=[1.0, 10.0]))
    assert res is not None and res[0] == "OUT_OF_RANGE"
    assert (
        check_constraints("5", _entry(type="int", range=[1.0, 10.0]))
        is None
    )


def test_min_and_max_length() -> None:
    res = check_constraints("abc", _entry(type="str", min_length=5))
    assert res is not None and res[0] == "BELOW_MIN_LENGTH"
    res = check_constraints("abcdefg", _entry(type="str", max_length=3))
    assert res is not None and res[0] == "ABOVE_MAX_LENGTH"


def test_unknown_type() -> None:
    res = check_type("x", _entry(type="banana"))
    assert res is not None and res[0] == "TYPE_MISMATCH"


def test_range_skipped_for_non_numeric_value() -> None:
    # Defensive: if a caller invokes check_constraints on a non-numeric value
    # with a numeric range, the range check is skipped (the upstream type
    # check is responsible for flagging the type mismatch).
    res = check_constraints(
        "not-a-number", _entry(type="int", range=[1.0, 10.0])
    )
    assert res is None
