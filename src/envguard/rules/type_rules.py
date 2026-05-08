"""Type checks for the 10 supported schema types.

Each checker returns `None` on success or a tuple `(code, message, suggestion)`
on failure. Validators upstream wrap these into ValidationError records.
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple
from urllib.parse import urlparse

from ..parser import SchemaEntry

CheckResult = Optional[Tuple[str, str, str]]
TypeChecker = Callable[[str, SchemaEntry], CheckResult]


_BOOL_TRUE = frozenset({"true", "1", "yes", "on"})
_BOOL_FALSE = frozenset({"false", "0", "no", "off"})

# Pragmatic email regex. Full RFC 5322 compliance is impractical and not
# valuable here — this catches the realistic configuration mistakes we care
# about (missing @, no domain, whitespace, control chars).
_EMAIL_RE = re.compile(
    r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$"
)


def check_str(value: str, entry: SchemaEntry) -> CheckResult:
    return None


def check_int(value: str, entry: SchemaEntry) -> CheckResult:
    try:
        int(value)
    except ValueError:
        return (
            "TYPE_MISMATCH",
            f"{entry.key} must be an int, got {value!r}",
            f"Change {entry.key} value to a valid integer, e.g. "
            f"{entry.key}=8080",
        )
    return None


def check_float(value: str, entry: SchemaEntry) -> CheckResult:
    try:
        float(value)
    except ValueError:
        return (
            "TYPE_MISMATCH",
            f"{entry.key} must be a float, got {value!r}",
            f"Change {entry.key} to a valid number, e.g. {entry.key}=3.14",
        )
    return None


def check_bool(value: str, entry: SchemaEntry) -> CheckResult:
    if value.strip().lower() in _BOOL_TRUE | _BOOL_FALSE:
        return None
    return (
        "TYPE_MISMATCH",
        f"{entry.key} must be a bool (true/false/1/0/yes/no), got {value!r}",
        f"Set {entry.key} to one of: true, false, 1, 0, yes, no",
    )


def check_url(value: str, entry: SchemaEntry) -> CheckResult:
    try:
        parsed = urlparse(value)
    except (ValueError, TypeError):
        return (
            "INVALID_URL",
            f"{entry.key} is not a valid URL: {value!r}",
            f"Set {entry.key} to a full URL including scheme and host",
        )

    if not parsed.scheme or not parsed.netloc:
        return (
            "INVALID_URL",
            f"{entry.key} is not a valid URL: {value!r}",
            f"{entry.key} must include a scheme and host, e.g. "
            "https://api.example.com",
        )

    if entry.schemes is not None and parsed.scheme not in entry.schemes:
        allowed = ", ".join(entry.schemes)
        return (
            "INVALID_URL",
            f"{entry.key} uses scheme {parsed.scheme!r} but only "
            f"[{allowed}] is allowed",
            f"Change {entry.key} to use one of: {allowed}",
        )
    return None


def check_email(value: str, entry: SchemaEntry) -> CheckResult:
    if _EMAIL_RE.match(value):
        return None
    return (
        "INVALID_EMAIL",
        f"{entry.key} is not a valid email address: {value!r}",
        f"Set {entry.key} to a valid email like user@example.com",
    )


def check_list(value: str, entry: SchemaEntry) -> CheckResult:
    return None


def check_json(value: str, entry: SchemaEntry) -> CheckResult:
    try:
        json.loads(value)
    except (json.JSONDecodeError, ValueError) as exc:
        return (
            "INVALID_JSON",
            f"{entry.key} is not valid JSON: {exc}",
            f"Ensure {entry.key} contains a JSON-encoded value, e.g. "
            "{\"key\":\"value\"}",
        )
    return None


def check_path(value: str, entry: SchemaEntry) -> CheckResult:
    if entry.must_exist and not Path(value).exists():
        return (
            "PATH_NOT_FOUND",
            f"{entry.key} path does not exist: {value!r}",
            f"Create the path or update {entry.key} to point at an existing "
            "file or directory",
        )
    return None


def check_uuid(value: str, entry: SchemaEntry) -> CheckResult:
    try:
        uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        return (
            "TYPE_MISMATCH",
            f"{entry.key} must be a UUID, got {value!r}",
            f"Set {entry.key} to a valid UUID, e.g. "
            "550e8400-e29b-41d4-a716-446655440000",
        )
    return None


CHECKERS: Dict[str, TypeChecker] = {
    "str": check_str,
    "int": check_int,
    "float": check_float,
    "bool": check_bool,
    "url": check_url,
    "email": check_email,
    "list": check_list,
    "json": check_json,
    "path": check_path,
    "uuid": check_uuid,
}


def check_type(value: str, entry: SchemaEntry) -> CheckResult:
    checker = CHECKERS.get(entry.type)
    if checker is None:
        return (
            "TYPE_MISMATCH",
            f"{entry.key} declares unknown type {entry.type!r}",
            f"Use one of: {', '.join(sorted(CHECKERS))}",
        )
    return checker(value, entry)


def check_constraints(value: str, entry: SchemaEntry) -> CheckResult:
    """Check choices/range/min_length/max_length constraints."""
    if entry.choices is not None and value not in entry.choices:
        choices = ", ".join(entry.choices)
        return (
            "VALUE_NOT_IN_CHOICES",
            f"{entry.key}={value!r} is not one of: {choices}",
            f"Set {entry.key} to one of: {choices}",
        )

    if entry.range is not None and entry.type in ("int", "float"):
        try:
            num = float(value)
        except ValueError:
            return None
        lo, hi = entry.range[0], entry.range[1]
        if num < lo or num > hi:
            return (
                "OUT_OF_RANGE",
                f"{entry.key}={value} is outside range [{lo}, {hi}]",
                f"Set {entry.key} to a value between {lo} and {hi}",
            )

    if entry.min_length is not None and len(value) < entry.min_length:
        return (
            "BELOW_MIN_LENGTH",
            f"{entry.key} is {len(value)} chars, minimum is "
            f"{entry.min_length}",
            f"Use a longer value for {entry.key} "
            f"(at least {entry.min_length} characters)",
        )

    if entry.max_length is not None and len(value) > entry.max_length:
        return (
            "ABOVE_MAX_LENGTH",
            f"{entry.key} is {len(value)} chars, maximum is "
            f"{entry.max_length}",
            f"Shorten {entry.key} to at most {entry.max_length} characters",
        )

    return None


def coerce_bool(value: str) -> Optional[bool]:
    v = value.strip().lower()
    if v in _BOOL_TRUE:
        return True
    if v in _BOOL_FALSE:
        return False
    return None
