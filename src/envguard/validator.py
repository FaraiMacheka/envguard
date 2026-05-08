"""Core validation pipeline.

Wires the parser + rule modules together into the public `validate()` API and
produces a `ValidationResult` ready for the reporter.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Union

from .parser import (
    EnvGuardParseError,
    ParsedEnv,
    Schema,
    SchemaEntry,
    parse_env_file,
    parse_schema_file,
)
from .rules import drift_rules, secret_rules, type_rules

PathLike = Union[str, Path]


class EnvGuardError(Exception):
    """Raised by `ValidationResult.raise_on_error` when validation failed."""


@dataclass
class ValidationError:
    key: str
    code: str
    message: str
    suggestion: str


@dataclass
class ValidationWarning:
    key: str
    code: str
    message: str
    suggestion: str


@dataclass
class ValidationResult:
    is_valid: bool
    errors: List[ValidationError] = field(default_factory=list)
    warnings: List[ValidationWarning] = field(default_factory=list)
    env_file: str = ""
    schema_file: Optional[str] = None
    passed_keys: List[str] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"{len(self.errors)} error(s)   "
            f"{len(self.warnings)} warning(s)   "
            f"{len(self.passed_keys)} passed"
        )

    def to_dict(self) -> Dict[str, object]:
        return {
            "valid": self.is_valid,
            "env_file": self.env_file,
            "schema_file": self.schema_file,
            "errors": [asdict(e) for e in self.errors],
            "warnings": [asdict(w) for w in self.warnings],
            "summary": {
                "errors": len(self.errors),
                "warnings": len(self.warnings),
                "passed": len(self.passed_keys),
            },
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def raise_on_error(self) -> None:
        if not self.is_valid:
            raise EnvGuardError(
                f"validation failed: {len(self.errors)} error(s) — "
                f"{[e.code for e in self.errors]}"
            )


def validate(
    env_file: PathLike = ".env",
    schema: Optional[PathLike] = None,
    example: Optional[PathLike] = None,
    strict: bool = False,
    check_secrets: bool = True,
    exit_on_fail: bool = False,
) -> ValidationResult:
    """Validate `env_file` against `schema` (and optionally `example`).

    Returns a `ValidationResult`. If `exit_on_fail=True` and the result has
    any errors, the process exits with code 1.
    """
    parsed_env = parse_env_file(env_file)
    schema_obj: Optional[Schema] = (
        parse_schema_file(schema) if schema is not None else None
    )

    errors: List[ValidationError] = []
    warnings: List[ValidationWarning] = []
    passed: List[str] = []

    env_dict = parsed_env.as_dict()

    if schema_obj is not None:
        _check_required_and_types(
            schema_obj, env_dict, errors, warnings, passed, check_secrets
        )
        if strict:
            _check_undeclared(schema_obj, env_dict, errors)
    elif check_secrets:
        for key, value in env_dict.items():
            if _looks_like_secret_key(key):
                for finding in secret_rules.evaluate_secret(key, value):
                    warnings.append(_finding_to_warning(finding))

    for key, value in env_dict.items():
        if not value:
            warnings.append(
                ValidationWarning(
                    key=key,
                    code="EMPTY_VALUE",
                    message=f"{key} is set but has an empty value",
                    suggestion=(
                        f"Either remove {key} or set it to a real value"
                    ),
                )
            )

    if example is not None:
        try:
            example_dict = parse_env_file(example).as_dict()
        except FileNotFoundError as exc:
            raise EnvGuardParseError(
                f"example file not found: {exc}"
            ) from exc
        for key, code, message, suggestion in (
            drift_rules.example_drift_warnings(env_dict, example_dict)
        ):
            warnings.append(
                ValidationWarning(
                    key=key,
                    code=code,
                    message=message,
                    suggestion=suggestion,
                )
            )

    result = ValidationResult(
        is_valid=not errors,
        errors=errors,
        warnings=warnings,
        env_file=str(env_file),
        schema_file=str(schema) if schema is not None else None,
        passed_keys=passed,
    )

    if exit_on_fail and not result.is_valid:
        sys.exit(1)

    return result


def _check_required_and_types(
    schema: Schema,
    env_dict: Dict[str, str],
    errors: List[ValidationError],
    warnings: List[ValidationWarning],
    passed: List[str],
    check_secrets: bool,
) -> None:
    for key, entry in schema.entries.items():
        if key not in env_dict:
            if entry.required:
                errors.append(
                    ValidationError(
                        key=key,
                        code="MISSING_REQUIRED",
                        message=f"{key} is required but not set",
                        suggestion=f"Add {key} to your .env file",
                    )
                )
            continue

        value = env_dict[key]

        if entry.default is not None and value == entry.default:
            warnings.append(
                ValidationWarning(
                    key=key,
                    code="DEFAULT_VALUE_IN_USE",
                    message=(
                        f"{key} is using the default value "
                        f"({entry.default!r})"
                    ),
                    suggestion=(
                        f"Set {key} to an environment-specific value"
                    ),
                )
            )

        type_result = type_rules.check_type(value, entry)
        if type_result is not None:
            code, message, suggestion = type_result
            errors.append(
                ValidationError(
                    key=key,
                    code=code,
                    message=message,
                    suggestion=suggestion,
                )
            )
            continue

        constraint_result = type_rules.check_constraints(value, entry)
        constraint_failed = constraint_result is not None
        if constraint_result is not None:
            code, message, suggestion = constraint_result
            errors.append(
                ValidationError(
                    key=key,
                    code=code,
                    message=message,
                    suggestion=suggestion,
                )
            )

        if check_secrets and entry.secret:
            for finding in secret_rules.evaluate_secret(
                key, value, min_length=entry.min_length
            ):
                warnings.append(_finding_to_warning(finding))

        if not constraint_failed:
            passed.append(key)


def _check_undeclared(
    schema: Schema,
    env_dict: Dict[str, str],
    errors: List[ValidationError],
) -> None:
    declared = set(schema.entries)
    for key in env_dict:
        if key not in declared:
            errors.append(
                ValidationError(
                    key=key,
                    code="UNDECLARED_KEY",
                    message=(
                        f"{key} is set in .env but not declared in the schema"
                    ),
                    suggestion=(
                        f"Add a [{key}] section to your schema, "
                        "or remove the key from .env"
                    ),
                )
            )


def _finding_to_warning(
    finding: secret_rules.SecretFinding,
) -> ValidationWarning:
    return ValidationWarning(
        key=finding.key,
        code=finding.code,
        message=finding.reason,
        suggestion=finding.suggestion,
    )


def _looks_like_secret_key(key: str) -> bool:
    """Heuristic: does this key name suggest a credential?

    Mirrors the scaffold inference rules from spec §10. We deliberately do
    not include bare "API" — it false-flags non-secret URLs like
    API_BASE_URL.
    """
    upper = key.upper()
    return any(
        marker in upper
        for marker in ("SECRET", "TOKEN", "PASSWORD", "PASS", "KEY")
    )


def load_and_validate(
    env_file: PathLike = ".env",
    schema: Optional[PathLike] = None,
    example: Optional[PathLike] = None,
    strict: bool = False,
    check_secrets: bool = True,
    exit_on_fail: bool = True,
    override: bool = False,
) -> ValidationResult:
    """Validate then load valid keys into `os.environ`.

    Loading happens regardless of validation outcome unless `exit_on_fail`
    triggers a process exit before we get there.
    """
    result = validate(
        env_file=env_file,
        schema=schema,
        example=example,
        strict=strict,
        check_secrets=check_secrets,
        exit_on_fail=False,
    )

    parsed_env = parse_env_file(env_file)
    for entry in parsed_env.entries:
        if override or entry.key not in os.environ:
            os.environ[entry.key] = entry.value

    if exit_on_fail and not result.is_valid:
        sys.exit(1)

    return result


def compare(
    left: PathLike, right: PathLike
) -> drift_rules.DriftReport:
    return drift_rules.compute_drift(left, right)


def scan_secrets(
    env_file: PathLike,
) -> List[secret_rules.SecretFinding]:
    """Scan a `.env` file for weak secrets without requiring a schema."""
    parsed: ParsedEnv = parse_env_file(env_file)
    findings: List[secret_rules.SecretFinding] = []
    for entry in parsed.entries:
        if _looks_like_secret_key(entry.key):
            findings.extend(
                secret_rules.evaluate_secret(entry.key, entry.value)
            )
    return findings


__all__ = [
    "EnvGuardError",
    "ValidationError",
    "ValidationResult",
    "ValidationWarning",
    "compare",
    "load_and_validate",
    "scan_secrets",
    "validate",
]


def _entry_must_check_secret(entry: SchemaEntry) -> bool:
    return entry.secret
