"""Integration tests for the validate() pipeline."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from envguard import (
    EnvGuardError,
    compare,
    load_and_validate,
    scan_secrets,
    validate,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_validate_valid_env_against_schema_passes() -> None:
    result = validate(
        env_file=FIXTURES / "valid.env",
        schema=FIXTURES / "schema.toml",
    )
    assert result.is_valid is True
    assert result.errors == []


def test_validate_invalid_env_collects_expected_errors() -> None:
    result = validate(
        env_file=FIXTURES / "invalid.env",
        schema=FIXTURES / "schema.toml",
    )
    codes = {e.code for e in result.errors}
    assert "MISSING_REQUIRED" in codes
    assert "TYPE_MISMATCH" in codes
    assert "VALUE_NOT_IN_CHOICES" in codes
    assert "OUT_OF_RANGE" in codes
    assert "INVALID_URL" in codes
    assert result.is_valid is False


def test_validate_emits_weak_secret_warning() -> None:
    result = validate(
        env_file=FIXTURES / "invalid.env",
        schema=FIXTURES / "schema.toml",
    )
    warning_codes = {w.code for w in result.warnings}
    assert "WEAK_SECRET" in warning_codes


def test_validate_strict_flags_undeclared_keys(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("DATABASE_URL=postgres://x\nEXTRA_KEY=hello\n")
    schema = tmp_path / "schema.toml"
    schema.write_text(
        "[DATABASE_URL]\ntype = \"url\"\nrequired = true\n",
        encoding="utf-8",
    )
    result = validate(env_file=env, schema=schema, strict=True)
    codes = {e.code for e in result.errors}
    assert "UNDECLARED_KEY" in codes


def test_validate_drift_warnings(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("FOO=1\nBAR=2\n", encoding="utf-8")
    example = tmp_path / ".env.example"
    example.write_text("FOO=\nBAZ=\n", encoding="utf-8")
    result = validate(env_file=env, example=example)
    codes = {(w.key, w.code) for w in result.warnings}
    assert ("BAR", "MISSING_IN_EXAMPLE") in codes
    assert ("BAZ", "MISSING_IN_ENV") in codes


def test_validate_to_json_schema_matches_spec(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("PORT=eighty\n", encoding="utf-8")
    schema = tmp_path / "schema.toml"
    schema.write_text(
        '[PORT]\ntype = "int"\nrequired = true\n',
        encoding="utf-8",
    )
    result = validate(env_file=env, schema=schema)
    payload = json.loads(result.to_json())
    assert payload["valid"] is False
    assert payload["env_file"] == str(env)
    assert payload["schema_file"] == str(schema)
    assert payload["summary"]["errors"] == 1
    assert payload["errors"][0]["code"] == "TYPE_MISMATCH"
    assert "key" in payload["errors"][0]
    assert "message" in payload["errors"][0]
    assert "suggestion" in payload["errors"][0]


def test_validation_result_raise_on_error() -> None:
    result = validate(
        env_file=FIXTURES / "invalid.env",
        schema=FIXTURES / "schema.toml",
    )
    with pytest.raises(EnvGuardError):
        result.raise_on_error()


def test_default_value_warning(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("MODE=dev\n", encoding="utf-8")
    schema = tmp_path / "schema.toml"
    schema.write_text(
        '[MODE]\ntype = "str"\nrequired = false\ndefault = "dev"\n',
        encoding="utf-8",
    )
    result = validate(env_file=env, schema=schema)
    codes = {w.code for w in result.warnings}
    assert "DEFAULT_VALUE_IN_USE" in codes


def test_load_and_validate_writes_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = tmp_path / ".env"
    env.write_text("MY_TEST_VAR=hello_world_123\n", encoding="utf-8")
    monkeypatch.delenv("MY_TEST_VAR", raising=False)

    load_and_validate(env_file=env, exit_on_fail=False, check_secrets=False)

    import os

    assert os.environ.get("MY_TEST_VAR") == "hello_world_123"


def test_compare_drift_detection(tmp_path: Path) -> None:
    a = tmp_path / "a.env"
    a.write_text("FOO=1\nBAR=2\n", encoding="utf-8")
    b = tmp_path / "b.env"
    b.write_text("FOO=1\nBAZ=3\n", encoding="utf-8")
    drift = compare(a, b)
    assert drift.only_in_left == ["BAR"]
    assert drift.only_in_right == ["BAZ"]
    assert drift.is_drifted() is True


def test_compare_value_differences(tmp_path: Path) -> None:
    a = tmp_path / "a.env"
    a.write_text("FOO=1\n", encoding="utf-8")
    b = tmp_path / "b.env"
    b.write_text("FOO=2\n", encoding="utf-8")
    drift = compare(a, b)
    assert drift.value_differs == [("FOO", "1", "2")]


def test_scan_secrets_finds_weak_values(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "API_KEY=password\nJWT_TOKEN=short\nHARMLESS=ok\n",
        encoding="utf-8",
    )
    findings = scan_secrets(env)
    keys = {f.key for f in findings}
    assert "API_KEY" in keys
    assert "JWT_TOKEN" in keys
    assert "HARMLESS" not in keys


def test_empty_value_warning(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("FOO=\n", encoding="utf-8")
    result = validate(env_file=env, check_secrets=False)
    codes = {w.code for w in result.warnings}
    assert "EMPTY_VALUE" in codes


def test_validate_no_schema_runs_secret_heuristics(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("JWT_TOKEN=password\nPLAIN=ok\n", encoding="utf-8")
    result = validate(env_file=env, check_secrets=True)
    codes = {(w.key, w.code) for w in result.warnings}
    assert any(k == "JWT_TOKEN" and c == "WEAK_SECRET" for k, c in codes)


def test_validate_example_file_missing_raises_parse_error(
    tmp_path: Path,
) -> None:
    from envguard.parser import EnvGuardParseError

    env = tmp_path / ".env"
    env.write_text("FOO=1\n", encoding="utf-8")
    with pytest.raises(EnvGuardParseError, match="example file not found"):
        validate(env_file=env, example=tmp_path / "missing.example")


def test_validate_exit_on_fail_calls_sys_exit(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("PORT=eighty\n", encoding="utf-8")
    schema = tmp_path / "schema.toml"
    schema.write_text(
        '[PORT]\ntype = "int"\nrequired = true\n', encoding="utf-8"
    )
    with pytest.raises(SystemExit) as exc:
        validate(env_file=env, schema=schema, exit_on_fail=True)
    assert exc.value.code == 1


def test_load_and_validate_exit_on_fail_calls_sys_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = tmp_path / ".env"
    env.write_text("PORT=eighty\n", encoding="utf-8")
    schema = tmp_path / "schema.toml"
    schema.write_text(
        '[PORT]\ntype = "int"\nrequired = true\n', encoding="utf-8"
    )
    monkeypatch.delenv("PORT", raising=False)
    with pytest.raises(SystemExit) as exc:
        load_and_validate(
            env_file=env, schema=schema, exit_on_fail=True, check_secrets=False
        )
    assert exc.value.code == 1
