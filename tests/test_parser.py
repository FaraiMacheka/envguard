"""Parser tests — `.env` and TOML subset edge cases."""

from __future__ import annotations

from pathlib import Path

import pytest

from envguard.parser import (
    EnvGuardParseError,
    parse_env_file,
    parse_env_text,
    parse_schema_file,
    parse_toml_subset,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_env_basic() -> None:
    parsed = parse_env_text("FOO=bar\nBAZ=qux\n")
    assert parsed.as_dict() == {"FOO": "bar", "BAZ": "qux"}


def test_parse_env_skips_comments_and_blanks() -> None:
    text = "\n# comment\nFOO=bar\n\n# another\nBAZ=qux\n"
    parsed = parse_env_text(text)
    assert parsed.as_dict() == {"FOO": "bar", "BAZ": "qux"}


def test_parse_env_export_prefix() -> None:
    parsed = parse_env_text("export FOO=bar\nexport BAZ=qux\n")
    assert parsed.as_dict() == {"FOO": "bar", "BAZ": "qux"}
    assert all(e.exported for e in parsed.entries)


def test_parse_env_double_quoted_with_escapes() -> None:
    parsed = parse_env_text('FOO="line1\\nline2"\n')
    assert parsed.as_dict() == {"FOO": "line1\nline2"}
    assert parsed.entries[0].quoted is True


def test_parse_env_single_quoted_literal() -> None:
    parsed = parse_env_text("FOO='no\\nescape'\n")
    assert parsed.as_dict() == {"FOO": "no\\nescape"}


def test_parse_env_inline_comment_unquoted() -> None:
    parsed = parse_env_text("FOO=bar # trailing comment\n")
    assert parsed.as_dict() == {"FOO": "bar"}


def test_parse_env_hash_inside_value_no_space_kept() -> None:
    parsed = parse_env_text("URL=https://x.com/#fragment\n")
    assert parsed.as_dict() == {"URL": "https://x.com/#fragment"}


def test_parse_env_empty_value() -> None:
    parsed = parse_env_text("FOO=\n")
    assert parsed.as_dict() == {"FOO": ""}


def test_parse_env_quoted_value_preserves_spaces() -> None:
    parsed = parse_env_text('FOO="a b c"\n')
    assert parsed.as_dict() == {"FOO": "a b c"}


def test_parse_env_invalid_key_raises() -> None:
    with pytest.raises(EnvGuardParseError):
        parse_env_text("1FOO=bar\n")


def test_parse_env_missing_equals_raises() -> None:
    with pytest.raises(EnvGuardParseError):
        parse_env_text("FOO_NO_EQUALS\n")


def test_parse_env_file_fixture() -> None:
    parsed = parse_env_file(FIXTURES / "valid.env")
    keys = parsed.as_dict()
    assert "DATABASE_URL" in keys
    assert keys["PORT"] == "8080"


def test_parse_toml_subset_basic() -> None:
    text = """
[DATABASE_URL]
type = "url"
required = true

[PORT]
type = "int"
range = [1024, 65535]
"""
    raw = parse_toml_subset(text)
    assert raw["DATABASE_URL"]["type"] == "url"
    assert raw["DATABASE_URL"]["required"] is True
    assert raw["PORT"]["range"] == [1024, 65535]


def test_parse_toml_subset_inline_comment() -> None:
    text = '[X]\ntype = "str"  # a comment\n'
    raw = parse_toml_subset(text)
    assert raw["X"]["type"] == "str"


def test_parse_toml_subset_array_of_strings() -> None:
    text = '[X]\nschemes = ["http", "https"]\n'
    raw = parse_toml_subset(text)
    assert raw["X"]["schemes"] == ["http", "https"]


def test_parse_toml_subset_top_level_key_rejected() -> None:
    with pytest.raises(EnvGuardParseError):
        parse_toml_subset('foo = "bar"\n')


def test_parse_toml_subset_dotted_table_rejected() -> None:
    with pytest.raises(EnvGuardParseError):
        parse_toml_subset("[X.Y]\n")


def test_parse_schema_toml_fixture() -> None:
    schema = parse_schema_file(FIXTURES / "schema.toml")
    db = schema.get("DATABASE_URL")
    assert db is not None
    assert db.type == "url"
    assert db.required is True
    api = schema.get("API_BASE_URL")
    assert api is not None
    assert api.schemes == ["https"]
    log = schema.get("LOG_LEVEL")
    assert log is not None
    assert log.choices == ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


def test_parse_schema_json(tmp_path: Path) -> None:
    p = tmp_path / "schema.json"
    p.write_text(
        '{"FOO":{"type":"int","required":true,"range":[1,5]}}',
        encoding="utf-8",
    )
    schema = parse_schema_file(p)
    foo = schema.get("FOO")
    assert foo is not None
    assert foo.type == "int"
    assert foo.range == [1.0, 5.0]
