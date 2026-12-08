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


# ---------------------------------------------------------------------------
# ParsedEnv / Schema convenience methods
# ---------------------------------------------------------------------------


def test_parsed_env_keys_method() -> None:
    parsed = parse_env_text("FOO=1\nBAR=2\n")
    assert parsed.keys() == ["FOO", "BAR"]


def test_schema_keys_method(tmp_path: Path) -> None:
    p = tmp_path / "schema.json"
    p.write_text('{"A":{"type":"str"},"B":{"type":"int"}}', encoding="utf-8")
    schema = parse_schema_file(p)
    assert schema.keys() == ["A", "B"]


# ---------------------------------------------------------------------------
# Quoted value edge cases
# ---------------------------------------------------------------------------


def test_parse_env_unterminated_quote_preserves_raw() -> None:
    parsed = parse_env_text('FOO="never-closes\n')
    assert parsed.as_dict() == {"FOO": '"never-closes'}


# ---------------------------------------------------------------------------
# Schema builder error and full constraint coverage
# ---------------------------------------------------------------------------


def test_schema_builder_rejects_non_dict_body(tmp_path: Path) -> None:
    p = tmp_path / "schema.json"
    p.write_text('{"FOO": "not-a-table"}', encoding="utf-8")
    with pytest.raises(EnvGuardParseError):
        parse_schema_file(p)


def test_schema_builder_handles_all_fields(tmp_path: Path) -> None:
    p = tmp_path / "schema.json"
    p.write_text(
        '{"FOO":{"type":"path","required":true,"secret":false,'
        '"description":"d","default":"x","choices":["a","b"],'
        '"range":[0,10],"schemes":["https"],"min_length":1,'
        '"max_length":99,"must_exist":true,"custom_field":"kept"}}',
        encoding="utf-8",
    )
    schema = parse_schema_file(p)
    foo = schema.get("FOO")
    assert foo is not None
    assert foo.description == "d"
    assert foo.default == "x"
    assert foo.choices == ["a", "b"]
    assert foo.schemes == ["https"]
    assert foo.min_length == 1
    assert foo.max_length == 99
    assert foo.must_exist is True
    assert foo.extra == {"custom_field": "kept"}


def test_schema_builder_default_none_stays_none(tmp_path: Path) -> None:
    p = tmp_path / "schema.json"
    p.write_text('{"FOO":{"type":"str","default":null}}', encoding="utf-8")
    schema = parse_schema_file(p)
    foo = schema.get("FOO")
    assert foo is not None
    assert foo.default is None


# ---------------------------------------------------------------------------
# TOML subset — header / structure errors
# ---------------------------------------------------------------------------


def test_toml_empty_table_header_rejected() -> None:
    with pytest.raises(EnvGuardParseError, match="empty table header"):
        parse_toml_subset("[]\n")


def test_toml_duplicate_table_rejected() -> None:
    with pytest.raises(EnvGuardParseError, match="duplicate table"):
        parse_toml_subset("[A]\n[A]\n")


def test_toml_line_without_equals_rejected() -> None:
    with pytest.raises(EnvGuardParseError, match="expected 'key = value'"):
        parse_toml_subset("[A]\nbroken_no_equals\n")


def test_toml_invalid_key_rejected() -> None:
    with pytest.raises(EnvGuardParseError, match="invalid key"):
        parse_toml_subset('[A]\n1bad = "x"\n')


def test_toml_duplicate_key_rejected() -> None:
    with pytest.raises(EnvGuardParseError, match="duplicate key"):
        parse_toml_subset('[A]\nx = "1"\nx = "2"\n')


# ---------------------------------------------------------------------------
# TOML subset — value parsing
# ---------------------------------------------------------------------------


def test_toml_empty_value_rejected() -> None:
    with pytest.raises(EnvGuardParseError, match="empty value"):
        parse_toml_subset("[A]\nx =\n")


def test_toml_literal_string_value() -> None:
    raw = parse_toml_subset("[A]\nname = 'literal\\nstays'\n")
    assert raw["A"]["name"] == "literal\\nstays"


def test_toml_float_value() -> None:
    raw = parse_toml_subset("[A]\nratio = 1.5\n")
    assert raw["A"]["ratio"] == 1.5


def test_toml_unparseable_value_rejected() -> None:
    with pytest.raises(EnvGuardParseError, match="cannot parse value"):
        parse_toml_subset("[A]\nx = not_a_thing\n")


def test_toml_unterminated_basic_string_rejected() -> None:
    with pytest.raises(EnvGuardParseError, match="unterminated basic string"):
        parse_toml_subset('[A]\nx = "no-close\n')


def test_toml_unterminated_literal_string_rejected() -> None:
    with pytest.raises(
        EnvGuardParseError, match="unterminated literal string"
    ):
        parse_toml_subset("[A]\nx = 'no-close\n")


def test_toml_unterminated_array_rejected() -> None:
    with pytest.raises(EnvGuardParseError, match="unterminated array"):
        parse_toml_subset("[A]\nx = [1, 2\n")


def test_toml_empty_array() -> None:
    raw = parse_toml_subset("[A]\nx = []\n")
    assert raw["A"]["x"] == []


def test_toml_array_of_literal_strings() -> None:
    raw = parse_toml_subset("[A]\nx = ['a', 'b']\n")
    assert raw["A"]["x"] == ["a", "b"]


def test_toml_nested_arrays_parse() -> None:
    raw = parse_toml_subset("[A]\nx = [[1, 2], [3]]\n")
    assert raw["A"]["x"] == [[1, 2], [3]]


# ---------------------------------------------------------------------------
# TOML subset — `#` and quotes inside strings (regressions for v1.0.1)
# ---------------------------------------------------------------------------


def test_toml_hash_inside_basic_string_kept() -> None:
    raw = parse_toml_subset('[A]\ndescription = "see issue #12"\n')
    assert raw["A"]["description"] == "see issue #12"


def test_toml_hash_inside_literal_string_kept() -> None:
    raw = parse_toml_subset("[A]\ndescription = 'see issue #12'\n")
    assert raw["A"]["description"] == "see issue #12"


def test_toml_hash_inside_array_string_kept() -> None:
    raw = parse_toml_subset('[A]\nchoices = ["#fff", "#000"]\n')
    assert raw["A"]["choices"] == ["#fff", "#000"]


def test_toml_comment_after_string_containing_hash_stripped() -> None:
    raw = parse_toml_subset('[A]\ndescription = "a # b"  # trailing\n')
    assert raw["A"]["description"] == "a # b"


def test_toml_comment_after_string_ending_in_escaped_backslash() -> None:
    raw = parse_toml_subset('[A]\ndefault = "C:\\\\"  # trailing "quoted"\n')
    assert raw["A"]["default"] == "C:\\"


def test_toml_escaped_quote_before_hash_stays_inside_string() -> None:
    raw = parse_toml_subset('[A]\ndescription = "say \\"hi\\" # not a comment"\n')
    assert raw["A"]["description"] == 'say "hi" # not a comment'


def test_toml_array_item_with_escaped_quote() -> None:
    raw = parse_toml_subset('[A]\nchoices = ["a\\"b", "c"]\n')
    assert raw["A"]["choices"] == ['a"b', "c"]


def test_toml_content_after_basic_string_rejected() -> None:
    with pytest.raises(EnvGuardParseError, match="after string"):
        parse_toml_subset('[A]\nx = "a" "b"\n')


def test_toml_content_after_literal_string_rejected() -> None:
    with pytest.raises(EnvGuardParseError, match="after string"):
        parse_toml_subset("[A]\nx = 'a' 'b'\n")


# ---------------------------------------------------------------------------
# .env — escaped quotes inside double-quoted values
# ---------------------------------------------------------------------------


def test_parse_env_double_quoted_escaped_quote_kept() -> None:
    parsed = parse_env_text('FOO="say \\"hi\\" now"\n')
    assert parsed.as_dict() == {"FOO": 'say "hi" now'}


def test_parse_env_double_quoted_escaped_quote_then_comment() -> None:
    parsed = parse_env_text('FOO="a\\"b" # trailing\n')
    assert parsed.as_dict() == {"FOO": 'a"b'}


def test_parse_env_double_quoted_trailing_backslash_still_closes() -> None:
    # Windows paths: `"C:\dir\"` has no escape-aware closing quote, so the
    # final quote must still be honoured rather than leaking into the value.
    parsed = parse_env_text('DIR="C:\\dir\\"\n')
    assert parsed.as_dict() == {"DIR": "C:\\dir\\"}


# ---------------------------------------------------------------------------
# UTF-8 BOM (Windows editors) and malformed JSON schemas
# ---------------------------------------------------------------------------


def test_parse_env_file_ignores_utf8_bom(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_bytes(b"\xef\xbb\xbfFOO=bar\n")
    assert parse_env_file(env).as_dict() == {"FOO": "bar"}


def test_parse_schema_file_toml_ignores_utf8_bom(tmp_path: Path) -> None:
    schema = tmp_path / "schema.toml"
    schema.write_bytes(b'\xef\xbb\xbf[FOO]\ntype = "str"\n')
    assert parse_schema_file(schema).keys() == ["FOO"]


def test_parse_schema_file_json_ignores_utf8_bom(tmp_path: Path) -> None:
    schema = tmp_path / "schema.json"
    schema.write_bytes(b'\xef\xbb\xbf{"FOO": {"type": "str"}}')
    assert parse_schema_file(schema).keys() == ["FOO"]


def test_parse_schema_file_malformed_json_raises_parse_error(
    tmp_path: Path,
) -> None:
    schema = tmp_path / "schema.json"
    schema.write_text('{"FOO": ', encoding="utf-8")
    with pytest.raises(EnvGuardParseError, match="invalid JSON"):
        parse_schema_file(schema)


def test_parse_schema_file_json_non_object_raises_parse_error(
    tmp_path: Path,
) -> None:
    schema = tmp_path / "schema.json"
    schema.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(EnvGuardParseError, match="JSON object"):
        parse_schema_file(schema)
