"""Command-line entry point for `envguard`.

Subcommands: validate | secrets | compare | scaffold.
Exit codes: 0 = pass, 1 = errors, 2 = warnings only, 3 = file/IO error.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional, Sequence

from .parser import EnvEntry, EnvGuardParseError, parse_env_file
from .reporter import print_result, render_drift, supports_color
from .validator import compare, scan_secrets, validate

_VERSION = "1.0.2"
EXIT_OK = 0
EXIT_ERRORS = 1
EXIT_WARNINGS = 2
EXIT_IO = 3


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return EXIT_OK

    try:
        if args.command == "validate":
            return _cmd_validate(args)
        if args.command == "secrets":
            return _cmd_secrets(args)
        if args.command == "compare":
            return _cmd_compare(args)
        if args.command == "scaffold":
            return _cmd_scaffold(args)
    except FileNotFoundError as exc:
        print(f"envguard: file not found: {exc}", file=sys.stderr)
        return EXIT_IO
    except EnvGuardParseError as exc:
        print(f"envguard: parse error: {exc}", file=sys.stderr)
        return EXIT_IO
    except OSError as exc:
        print(f"envguard: I/O error: {exc}", file=sys.stderr)
        return EXIT_IO

    parser.print_help()
    return EXIT_OK


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="envguard",
        description=(
            "Validate .env files against a schema and check secret strength."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"envguard {_VERSION}"
    )
    sub = parser.add_subparsers(dest="command")

    p_val = sub.add_parser("validate", help="Validate a .env file")
    p_val.add_argument("env_file")
    p_val.add_argument("--schema", default=None)
    p_val.add_argument("--example", default=None)
    p_val.add_argument("--strict", action="store_true")
    p_val.add_argument(
        "--no-secrets",
        dest="check_secrets",
        action="store_false",
        default=True,
    )
    p_val.add_argument("--exit-on-fail", action="store_true")
    p_val.add_argument(
        "--format", choices=["terminal", "json"], default="terminal"
    )

    p_sec = sub.add_parser("secrets", help="Scan for weak secrets")
    p_sec.add_argument("env_file")
    p_sec.add_argument(
        "--format", choices=["terminal", "json"], default="terminal"
    )

    p_cmp = sub.add_parser("compare", help="Compare two .env files")
    p_cmp.add_argument("left")
    p_cmp.add_argument("right")
    p_cmp.add_argument(
        "--format", choices=["terminal", "json"], default="terminal"
    )

    p_sca = sub.add_parser(
        "scaffold", help="Generate a starter schema from a .env"
    )
    p_sca.add_argument("env_file")

    return parser


def _cmd_validate(args: argparse.Namespace) -> int:
    result = validate(
        env_file=args.env_file,
        schema=args.schema,
        example=args.example,
        strict=args.strict,
        check_secrets=args.check_secrets,
        exit_on_fail=False,
    )
    print_result(result, fmt=args.format)

    if args.exit_on_fail and not result.is_valid:
        return EXIT_ERRORS
    if result.errors:
        return EXIT_ERRORS
    if result.warnings:
        return EXIT_WARNINGS
    return EXIT_OK


def _cmd_secrets(args: argparse.Namespace) -> int:
    findings = scan_secrets(args.env_file)
    if args.format == "json":
        payload = [
            {
                "key": f.key,
                "severity": f.severity,
                "code": f.code,
                "reason": f.reason,
                "suggestion": f.suggestion,
            }
            for f in findings
        ]
        print(json.dumps(payload, indent=2))
    else:
        if not findings:
            print("envguard: no weak secrets detected")
        else:
            use_color = supports_color()
            for f in findings:
                marker = _severity_marker(f.severity, use_color)
                print(f"  {marker}  {f.key:<20}  {f.reason}")
                print(f"       -> {f.suggestion}")

    return EXIT_WARNINGS if findings else EXIT_OK


def _cmd_compare(args: argparse.Namespace) -> int:
    report = compare(args.left, args.right)
    if args.format == "json":
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(render_drift(report))
    return EXIT_WARNINGS if report.is_drifted() else EXIT_OK


def _cmd_scaffold(args: argparse.Namespace) -> int:
    parsed = parse_env_file(args.env_file)
    print(_render_scaffold(parsed.entries))
    return EXIT_OK


def _severity_marker(severity: str, use_color: bool) -> str:
    if not use_color:
        return f"[{severity}]"
    color = {"HIGH": "\033[31m", "MEDIUM": "\033[33m", "LOW": "\033[36m"}.get(
        severity, ""
    )
    return f"{color}[{severity}]\033[0m"


def _render_scaffold(entries: Sequence[EnvEntry]) -> str:
    lines: List[str] = [
        "# Auto-generated by envguard scaffold "
        "-- review and refine before committing",
        "",
    ]
    for entry in entries:
        lines.extend(_scaffold_entry(entry.key, entry.value))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _scaffold_entry(key: str, value: str) -> List[str]:
    inferred_type, comment = _infer_type(value)
    is_secret = _is_secret_name(key)

    out = [f"[{key}]"]
    if comment:
        out.append(f'type     = "{inferred_type}"       # {comment}')
    else:
        out.append(f'type     = "{inferred_type}"')
    out.append("required = true")
    out.append('description = ""')

    if is_secret:
        out.append("secret    = true       # inferred from key name")
        if inferred_type == "str":
            out.append("min_length = 32")

    if value and inferred_type == "bool":
        out.append(f'default = "{value}"')

    return out


def _infer_type(value: str) -> tuple[str, str]:
    from urllib.parse import urlparse

    from .rules.type_rules import _BOOL_FALSE, _BOOL_TRUE, _EMAIL_RE

    if not value:
        return "str", ""

    lower = value.strip().lower()
    if lower in _BOOL_TRUE | _BOOL_FALSE:
        return "bool", f'inferred: value "{value}"'

    try:
        int(value)
        return "int", f'inferred: value "{value}" looks like an int'
    except ValueError:
        pass

    try:
        float(value)
        return "float", f'inferred: value "{value}" looks like a float'
    except ValueError:
        pass

    try:
        parsed = urlparse(value)
        if parsed.scheme and parsed.netloc:
            return "url", "inferred from value format"
    except (ValueError, TypeError):
        pass

    if _EMAIL_RE.match(value):
        return "email", "inferred from value format"

    if "," in value:
        return "list", "inferred: value contains commas"

    return "str", ""


def _is_secret_name(key: str) -> bool:
    upper = key.upper()
    return any(
        marker in upper
        for marker in ("SECRET", "TOKEN", "PASSWORD", "PASS", "KEY")
    )


# Allows `python -m envguard.cli` invocation.
if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
