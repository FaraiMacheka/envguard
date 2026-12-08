"""CLI tests — drive `cli.main()` in-process and assert exit codes + output.

We avoid subprocess: it's slower and would hide coverage of the cli module.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from envguard import cli

FIXTURES = Path(__file__).parent / "fixtures"


# ---------------------------------------------------------------------------
# top-level dispatch
# ---------------------------------------------------------------------------


def test_no_subcommand_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    rc = cli.main([])
    out = capsys.readouterr().out
    assert rc == cli.EXIT_OK
    assert "usage" in out.lower()


def test_version_flag_exits_zero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert "envguard" in capsys.readouterr().out


def test_missing_env_file_returns_three(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = cli.main(["validate", "definitely-not-here.env"])
    assert rc == cli.EXIT_IO
    assert "not found" in capsys.readouterr().err.lower()


def test_parse_error_returns_three(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / ".env"
    broken.write_text("NO_EQUALS_HERE\n", encoding="utf-8")
    rc = cli.main(["validate", str(broken)])
    assert rc == cli.EXIT_IO


def test_malformed_json_schema_returns_three(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = tmp_path / ".env"
    env.write_text("FOO=bar\n", encoding="utf-8")
    schema = tmp_path / "schema.json"
    schema.write_text('{"FOO": ', encoding="utf-8")
    rc = cli.main(["validate", str(env), "--schema", str(schema)])
    assert rc == cli.EXIT_IO
    assert "parse error" in capsys.readouterr().err.lower()


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------


def test_validate_valid_fixture_exits_zero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = cli.main(
        [
            "validate",
            str(FIXTURES / "valid.env"),
            "--schema",
            str(FIXTURES / "schema.toml"),
        ]
    )
    out = capsys.readouterr().out
    assert rc == cli.EXIT_OK
    assert "PASSED" in out


def test_validate_invalid_fixture_exits_one(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = cli.main(
        [
            "validate",
            str(FIXTURES / "invalid.env"),
            "--schema",
            str(FIXTURES / "schema.toml"),
        ]
    )
    out = capsys.readouterr().out
    assert rc == cli.EXIT_ERRORS
    assert "FAILED" in out
    assert "MISSING_REQUIRED" in out


def test_validate_warning_only_exits_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = tmp_path / ".env"
    env.write_text("FOO=\n", encoding="utf-8")
    rc = cli.main(["validate", str(env), "--no-secrets"])
    out = capsys.readouterr().out
    assert rc == cli.EXIT_WARNINGS
    assert "EMPTY_VALUE" in out


def test_validate_json_format_is_valid_json(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(
        [
            "validate",
            str(FIXTURES / "valid.env"),
            "--schema",
            str(FIXTURES / "schema.toml"),
            "--format",
            "json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["valid"] is True
    assert payload["summary"]["errors"] == 0


def test_validate_strict_flags_undeclared(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = tmp_path / ".env"
    env.write_text("DECLARED=x\nEXTRA=y\n", encoding="utf-8")
    schema = tmp_path / "schema.toml"
    schema.write_text(
        '[DECLARED]\ntype = "str"\nrequired = true\n',
        encoding="utf-8",
    )
    rc = cli.main(
        [
            "validate",
            str(env),
            "--schema",
            str(schema),
            "--strict",
            "--format",
            "json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    codes = {e["code"] for e in payload["errors"]}
    assert rc == cli.EXIT_ERRORS
    assert "UNDECLARED_KEY" in codes


def test_validate_no_secrets_skips_heuristics(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = tmp_path / ".env"
    env.write_text("JWT_SECRET=password\n", encoding="utf-8")
    rc = cli.main(["validate", str(env), "--no-secrets", "--format", "json"])
    payload = json.loads(capsys.readouterr().out)
    codes = {w["code"] for w in payload["warnings"]}
    assert rc != cli.EXIT_ERRORS
    assert "WEAK_SECRET" not in codes


def test_validate_exit_on_fail_only_acts_on_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = tmp_path / ".env"
    env.write_text("FOO=\n", encoding="utf-8")
    rc = cli.main(
        ["validate", str(env), "--exit-on-fail", "--no-secrets"]
    )
    capsys.readouterr()
    assert rc == cli.EXIT_WARNINGS


# ---------------------------------------------------------------------------
# secrets
# ---------------------------------------------------------------------------


def test_secrets_clean_env_exits_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = tmp_path / ".env"
    env.write_text("NORMAL_VAR=ok\n", encoding="utf-8")
    rc = cli.main(["secrets", str(env)])
    out = capsys.readouterr().out
    assert rc == cli.EXIT_OK
    assert "no weak secrets" in out.lower()


def test_secrets_weak_value_exits_two(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = cli.main(["secrets", str(FIXTURES / "invalid.env")])
    out = capsys.readouterr().out
    assert rc == cli.EXIT_WARNINGS
    assert "JWT_SECRET" in out


def test_secrets_json_output(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(
        ["secrets", str(FIXTURES / "invalid.env"), "--format", "json"]
    )
    payload = json.loads(capsys.readouterr().out)
    assert isinstance(payload, list)
    assert any(f["key"] == "JWT_SECRET" for f in payload)


# ---------------------------------------------------------------------------
# compare
# ---------------------------------------------------------------------------


def test_compare_identical_exits_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a = tmp_path / "a.env"
    b = tmp_path / "b.env"
    a.write_text("FOO=1\n", encoding="utf-8")
    b.write_text("FOO=1\n", encoding="utf-8")
    rc = cli.main(["compare", str(a), str(b)])
    capsys.readouterr()
    assert rc == cli.EXIT_OK


def test_compare_drifted_exits_two_with_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a = tmp_path / "a.env"
    b = tmp_path / "b.env"
    a.write_text("FOO=1\nBAR=2\n", encoding="utf-8")
    b.write_text("FOO=9\n", encoding="utf-8")
    rc = cli.main(["compare", str(a), str(b), "--format", "json"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == cli.EXIT_WARNINGS
    assert payload["only_in_left"] == ["BAR"]
    assert payload["value_differs"][0]["key"] == "FOO"


# ---------------------------------------------------------------------------
# scaffold
# ---------------------------------------------------------------------------


def test_scaffold_emits_header_and_keys(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = cli.main(["scaffold", str(FIXTURES / "valid.env")])
    out = capsys.readouterr().out
    assert rc == cli.EXIT_OK
    assert "Auto-generated by envguard scaffold" in out
    assert "[DATABASE_URL]" in out
    assert "[JWT_SECRET]" in out


def test_scaffold_infers_types(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "DB_URL=https://example.com/db\n"
        "PORT_NUM=8080\n"
        "FEATURE_FLAG=true\n"
        "EMAIL_TO=alerts@example.com\n"
        "HOSTS=a,b,c\n"
        "PLAIN=hi\n",
        encoding="utf-8",
    )
    cli.main(["scaffold", str(env)])
    out = capsys.readouterr().out

    assert 'type     = "url"' in out
    assert 'type     = "int"' in out
    assert 'type     = "bool"' in out
    assert 'type     = "email"' in out
    assert 'type     = "list"' in out
    assert 'type     = "str"' in out


def test_scaffold_marks_secret_keys(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "DATABASE_PASSWORD=hunter2\n"
        "AUTH_TOKEN=abc\n"
        "API_BASE_URL=https://x\n",
        encoding="utf-8",
    )
    cli.main(["scaffold", str(env)])
    out = capsys.readouterr().out
    blocks = out.split("[")
    pw_block = next(b for b in blocks if b.startswith("DATABASE_PASSWORD]"))
    token_block = next(b for b in blocks if b.startswith("AUTH_TOKEN]"))
    url_block = next(b for b in blocks if b.startswith("API_BASE_URL]"))

    assert "secret    = true" in pw_block
    assert "secret    = true" in token_block
    assert "min_length = 32" in pw_block
    # API_BASE_URL has no SECRET/TOKEN/PASSWORD/PASS/KEY marker — must NOT be
    # flagged. This guards the deliberate omission noted in validator.py.
    assert "secret" not in url_block


def test_scaffold_handles_empty_and_float_values(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = tmp_path / ".env"
    env.write_text('EMPTY=""\nRATIO=3.14\n', encoding="utf-8")
    cli.main(["scaffold", str(env)])
    out = capsys.readouterr().out
    assert "[EMPTY]" in out
    assert 'type     = "float"' in out


# ---------------------------------------------------------------------------
# exit-on-fail + color helpers
# ---------------------------------------------------------------------------


def test_validate_exit_on_fail_with_errors_returns_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = tmp_path / ".env"
    env.write_text("PORT=eighty\n", encoding="utf-8")
    schema = tmp_path / "schema.toml"
    schema.write_text(
        '[PORT]\ntype = "int"\nrequired = true\n', encoding="utf-8"
    )
    rc = cli.main(
        [
            "validate",
            str(env),
            "--schema",
            str(schema),
            "--exit-on-fail",
            "--no-secrets",
        ]
    )
    capsys.readouterr()
    assert rc == cli.EXIT_ERRORS


def test_secrets_terminal_uses_severity_marker_with_color(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVGUARD_FORCE_COLOR", "1")
    monkeypatch.delenv("NO_COLOR", raising=False)
    rc = cli.main(["secrets", str(FIXTURES / "invalid.env")])
    out = capsys.readouterr().out
    assert rc == cli.EXIT_WARNINGS
    # ANSI escape sequence proves the colored branch ran.
    assert "\033[" in out


def test_directory_path_returns_three(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Passing a directory raises OSError (not FileNotFoundError) — exercises
    # the catch-all OSError branch in cli.main.
    rc = cli.main(["validate", str(tmp_path)])
    capsys.readouterr()
    assert rc == cli.EXIT_IO
