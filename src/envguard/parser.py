"""Parsers for `.env` files and the TOML/JSON schema format.

The TOML parser implemented here is intentionally a *constrained subset* — it
covers what the EnvGuard schema format actually uses (top-level tables with
scalar/array/bool values), nothing more. We do not depend on `tomli` or
`tomllib` so that the library remains zero-dep across Python 3.8+.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

EnvValue = str
SchemaValue = Union[str, int, float, bool, List[Any]]


class EnvGuardParseError(Exception):
    """Raised when a `.env` or schema file cannot be parsed."""


@dataclass
class EnvEntry:
    key: str
    value: str
    line_number: int
    quoted: bool = False
    exported: bool = False


@dataclass
class ParsedEnv:
    entries: List[EnvEntry] = field(default_factory=list)
    path: Optional[str] = None

    def as_dict(self) -> Dict[str, str]:
        out: Dict[str, str] = {}
        for entry in self.entries:
            out[entry.key] = entry.value
        return out

    def keys(self) -> List[str]:
        return [e.key for e in self.entries]


_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_LINE_RE = re.compile(
    r"""^
    (?:export\s+)?                # optional `export` prefix
    (?P<key>[A-Za-z_][A-Za-z0-9_]*)
    \s*=\s*
    (?P<value>.*)$
    """,
    re.VERBOSE,
)


def parse_env_file(path: Union[str, Path]) -> ParsedEnv:
    """Parse a `.env` file from disk and return the structured contents."""
    p = Path(path)
    # utf-8-sig: Windows editors often prepend a BOM, which would otherwise
    # glue itself onto the first key.
    text = p.read_text(encoding="utf-8-sig")
    return parse_env_text(text, source=str(p))


def parse_env_text(text: str, source: Optional[str] = None) -> ParsedEnv:
    """Parse `.env` content from a string."""
    parsed = ParsedEnv(path=source)
    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        exported = False
        if line.startswith("export "):
            exported = True
            line = line[len("export ") :].lstrip()

        match = _LINE_RE.match("export " + line if exported else line)
        if not match:
            if "=" not in line:
                raise EnvGuardParseError(
                    f"{source or '<env>'}:{lineno}: missing '=' in line: {raw_line!r}"
                )
            key, _, value = line.partition("=")
            key = key.strip()
            if not _KEY_RE.match(key):
                raise EnvGuardParseError(
                    f"{source or '<env>'}:{lineno}: invalid key {key!r}"
                )
            value = value.strip()
            quoted = False
        else:
            key = match.group("key")
            value = match.group("value")
            quoted = False

        value, quoted = _strip_value(value)
        parsed.entries.append(
            EnvEntry(
                key=key,
                value=value,
                line_number=lineno,
                quoted=quoted,
                exported=exported,
            )
        )
    return parsed


def _strip_value(raw: str) -> Tuple[str, bool]:
    """Remove inline comments and surrounding quotes; return (value, quoted)."""
    raw = raw.strip()
    if not raw:
        return "", False

    if raw[0] in ("'", '"'):
        quote = raw[0]
        end = _find_string_end(raw, 0)
        if end == -1:
            # No escape-aware close (e.g. a Windows path `"C:\dir\"`): fall
            # back to the first matching quote rather than keeping the quotes.
            end = raw.find(quote, 1)
        if end == -1:
            return raw, False
        inner = raw[1:end]
        if quote == '"':
            inner = _unescape_double_quoted(inner)
        return inner, True

    if "#" in raw:
        idx = raw.index("#")
        if idx == 0 or raw[idx - 1].isspace():
            raw = raw[:idx].rstrip()

    return raw, False


def _find_string_end(text: str, start: int) -> int:
    """Return the index of the quote closing the string opened at `start`.

    `text[start]` must be `"` or `'`. Double-quoted strings honour backslash
    escapes (so `\\"` does not close the string and `\\\\` does not escape the
    quote after it); single-quoted strings are literal. Returns -1 when the
    string is never closed.
    """
    quote = text[start]
    if quote == "'":
        return text.find("'", start + 1)
    i = start + 1
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == '"':
            return i
        i += 1
    return -1


def _unescape_double_quoted(s: str) -> str:
    out: List[str] = []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            nxt = s[i + 1]
            mapping = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}
            out.append(mapping.get(nxt, ch + nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


# ---------------------------------------------------------------------------
# Schema parsing
# ---------------------------------------------------------------------------


@dataclass
class SchemaEntry:
    key: str
    type: str = "str"
    required: bool = False
    secret: bool = False
    description: str = ""
    default: Optional[str] = None
    choices: Optional[List[str]] = None
    range: Optional[List[float]] = None
    schemes: Optional[List[str]] = None
    min_length: Optional[int] = None
    max_length: Optional[int] = None
    must_exist: bool = False
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Schema:
    entries: Dict[str, SchemaEntry]
    path: Optional[str] = None

    def get(self, key: str) -> Optional[SchemaEntry]:
        return self.entries.get(key)

    def keys(self) -> List[str]:
        return list(self.entries.keys())


def parse_schema_file(path: Union[str, Path]) -> Schema:
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig")
    if p.suffix.lower() != ".json":
        return _build_schema(parse_toml_subset(text), source=str(p))

    # json.JSONDecodeError is a ValueError, which the CLI does not map to
    # exit code 3 -- surface it as a parse error instead of a traceback.
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise EnvGuardParseError(f"schema {p}: invalid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise EnvGuardParseError(
            f"schema {p}: expected a JSON object mapping keys to rules, "
            f"got {type(raw).__name__}"
        )
    return _build_schema(raw, source=str(p))


def _build_schema(raw: Dict[str, Any], source: Optional[str]) -> Schema:
    entries: Dict[str, SchemaEntry] = {}
    for key, body in raw.items():
        if not isinstance(body, dict):
            raise EnvGuardParseError(
                f"schema {source or '<schema>'}: expected table for key {key!r}"
            )
        entry = SchemaEntry(key=key)
        for field_name, value in body.items():
            if field_name == "type":
                entry.type = str(value)
            elif field_name == "required":
                entry.required = bool(value)
            elif field_name == "secret":
                entry.secret = bool(value)
            elif field_name == "description":
                entry.description = str(value)
            elif field_name == "default":
                entry.default = str(value) if value is not None else None
            elif field_name == "choices":
                entry.choices = [str(v) for v in value]
            elif field_name == "range":
                entry.range = [float(v) for v in value]
            elif field_name == "schemes":
                entry.schemes = [str(v) for v in value]
            elif field_name == "min_length":
                entry.min_length = int(value)
            elif field_name == "max_length":
                entry.max_length = int(value)
            elif field_name == "must_exist":
                entry.must_exist = bool(value)
            else:
                entry.extra[field_name] = value
        entries[key] = entry
    return Schema(entries=entries, path=source)


# ---------------------------------------------------------------------------
# Constrained TOML reader
# ---------------------------------------------------------------------------


def parse_toml_subset(text: str) -> Dict[str, Any]:
    """Parse a narrow subset of TOML.

    Supported:
        - `# comments` and blank lines
        - `[table]` headers (top-level only — single-name, no dotted)
        - `key = value` where value is a string, int, float, bool, or array
          of those scalars
        - Strings: basic ("...") with `\\n \\t \\r \\" \\\\` escapes,
          and literal ('...') strings.
        - Arrays: `[a, b, c]` on a single line.

    This is enough for the EnvGuard schema format. Anything more complex will
    raise EnvGuardParseError, prompting the user to switch to JSON.
    """
    result: Dict[str, Any] = {}
    current_table: Optional[Dict[str, Any]] = None
    current_table_name: Optional[str] = None

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = _strip_toml_inline_comment(raw_line).strip()
        if not line:
            continue

        if line.startswith("[") and line.endswith("]"):
            name = line[1:-1].strip()
            if not name:
                raise EnvGuardParseError(
                    f"schema:{lineno}: empty table header"
                )
            if "." in name or "[" in name:
                raise EnvGuardParseError(
                    f"schema:{lineno}: nested/dotted tables not supported "
                    "in the built-in TOML subset; use a `.json` schema instead"
                )
            current_table_name = name
            if name in result:
                raise EnvGuardParseError(
                    f"schema:{lineno}: duplicate table {name!r}"
                )
            current_table = {}
            result[name] = current_table
            continue

        if "=" not in line:
            raise EnvGuardParseError(
                f"schema:{lineno}: expected 'key = value', got {raw_line!r}"
            )

        key, _, value_part = line.partition("=")
        key = key.strip()
        value_part = value_part.strip()

        if not _KEY_RE.match(key):
            raise EnvGuardParseError(
                f"schema:{lineno}: invalid key {key!r}"
            )

        value = _parse_toml_value(value_part, lineno)

        if current_table is None:
            raise EnvGuardParseError(
                f"schema:{lineno}: top-level keys not supported "
                "(every key must live under a `[TABLE]` header)"
            )
        if key in current_table:
            raise EnvGuardParseError(
                f"schema:{lineno}: duplicate key {key!r} in "
                f"[{current_table_name}]"
            )
        current_table[key] = value

    return result


def _strip_toml_inline_comment(line: str) -> str:
    """Strip a trailing `# ...` comment outside of any quoted string."""
    i = 0
    while i < len(line):
        ch = line[i]
        if ch in ('"', "'"):
            end = _find_string_end(line, i)
            if end == -1:
                # Unterminated string: leave the line intact so the value
                # parser reports it with the full text.
                return line
            i = end + 1
            continue
        if ch == "#":
            return line[:i]
        i += 1
    return line


def _parse_toml_value(text: str, lineno: int) -> SchemaValue:
    text = text.strip()
    if not text:
        raise EnvGuardParseError(f"schema:{lineno}: empty value")

    if text.startswith('"'):
        return _parse_toml_basic_string(text, lineno)
    if text.startswith("'"):
        return _parse_toml_literal_string(text, lineno)
    if text.startswith("["):
        return _parse_toml_array(text, lineno)
    if text in ("true", "false"):
        return text == "true"

    if _looks_like_int(text):
        return int(text)
    if _looks_like_float(text):
        return float(text)

    raise EnvGuardParseError(
        f"schema:{lineno}: cannot parse value {text!r} "
        "(expected string, number, bool, or array)"
    )


def _parse_toml_basic_string(text: str, lineno: int) -> str:
    end = _find_string_end(text, 0)
    if end == -1:
        raise EnvGuardParseError(
            f"schema:{lineno}: unterminated basic string {text!r}"
        )
    _reject_trailing_content(text, end, lineno)
    return _unescape_double_quoted(text[1:end])


def _parse_toml_literal_string(text: str, lineno: int) -> str:
    end = _find_string_end(text, 0)
    if end == -1:
        raise EnvGuardParseError(
            f"schema:{lineno}: unterminated literal string {text!r}"
        )
    _reject_trailing_content(text, end, lineno)
    return text[1:end]


def _reject_trailing_content(text: str, end: int, lineno: int) -> None:
    if end != len(text) - 1:
        raise EnvGuardParseError(
            f"schema:{lineno}: unexpected content after string: "
            f"{text[end + 1:].strip()!r}"
        )


def _parse_toml_array(text: str, lineno: int) -> List[Any]:
    if not text.endswith("]"):
        raise EnvGuardParseError(
            f"schema:{lineno}: unterminated array {text!r} "
            "(multi-line arrays not supported in the built-in subset)"
        )
    inner = text[1:-1].strip()
    if not inner:
        return []

    items: List[Any] = []
    buf: List[str] = []
    depth = 0

    def flush() -> None:
        token = "".join(buf).strip()
        if token:
            items.append(_parse_toml_value(token, lineno))
        buf.clear()

    i = 0
    while i < len(inner):
        ch = inner[i]
        if ch in ('"', "'"):
            # Copy the whole string verbatim so `,`, `[`, `]` and escaped
            # quotes inside it are never treated as array syntax. An
            # unterminated string is copied to the end and reported by the
            # value parser.
            end = _find_string_end(inner, i)
            stop = len(inner) if end == -1 else end + 1
            buf.append(inner[i:stop])
            i = stop
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        if ch == "," and depth == 0:
            flush()
        else:
            buf.append(ch)
        i += 1

    flush()
    return items


_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(\d+\.\d*|\.\d+|\d+(?:[eE][+-]?\d+))$")


def _looks_like_int(text: str) -> bool:
    return bool(_INT_RE.match(text))


def _looks_like_float(text: str) -> bool:
    return bool(_FLOAT_RE.match(text))
