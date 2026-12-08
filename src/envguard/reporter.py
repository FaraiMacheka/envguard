"""Terminal and JSON output formatters."""

from __future__ import annotations

import json
import os
import sys
from typing import IO, Iterable, List, Optional

from .validator import ValidationError, ValidationResult, ValidationWarning

_RESET = "\033[0m"
_BOLD = "\033[1m"
_RED = "\033[31m"
_YELLOW = "\033[33m"
_GREEN = "\033[32m"
_DIM = "\033[2m"

_VERSION = "1.0.2"


def supports_color(stream: Optional[IO[str]] = None) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("ENVGUARD_FORCE_COLOR"):
        return True
    target = stream if stream is not None else sys.stdout
    return bool(getattr(target, "isatty", lambda: False)())


def render_terminal(
    result: ValidationResult,
    stream: Optional[IO[str]] = None,
) -> str:
    out = stream if stream is not None else sys.stdout
    use_color = supports_color(out)
    lines: List[str] = []

    schema_part = result.schema_file or "(no schema)"
    header = (
        f"envguard v{_VERSION} — validating {result.env_file} "
        f"against {schema_part}"
    )
    lines.append(_style(header, _BOLD, use_color))
    lines.append("")

    for err in result.errors:
        lines.extend(_format_error(err, use_color))
    for warn in result.warnings:
        lines.extend(_format_warning(warn, use_color))
    for key in result.passed_keys:
        lines.append(
            "  "
            + _style("[OK]", _GREEN, use_color)
            + f"  {key:<20}  valid"
        )

    lines.append("")
    lines.append(_style("-" * 45, _DIM, use_color))
    lines.append("  " + result.summary())

    status_label = "PASSED" if result.is_valid else "FAILED"
    status_color = _GREEN if result.is_valid else _RED
    lines.append(
        "  Status: " + _style(status_label, status_color + _BOLD, use_color)
    )
    return "\n".join(lines) + "\n"


def render_json(result: ValidationResult) -> str:
    return result.to_json()


def print_result(
    result: ValidationResult,
    fmt: str = "terminal",
    stream: Optional[IO[str]] = None,
) -> None:
    out = stream if stream is not None else sys.stdout
    if fmt == "json":
        out.write(render_json(result) + "\n")
    else:
        out.write(render_terminal(result, out))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _style(text: str, codes: str, enabled: bool) -> str:
    if not enabled:
        return text
    return f"{codes}{text}{_RESET}"


def _format_error(
    err: ValidationError, use_color: bool
) -> Iterable[str]:
    marker = _style("[X]", _RED + _BOLD, use_color)
    head = f"  {marker}  {err.code:<22} {err.message}"
    arrow = _style("->", _DIM, use_color)
    return [head, f"       {arrow} {err.suggestion}", ""]


def _format_warning(
    warn: ValidationWarning, use_color: bool
) -> Iterable[str]:
    marker = _style("[!]", _YELLOW + _BOLD, use_color)
    head = f"  {marker}  {warn.code:<22} {warn.message}"
    arrow = _style("->", _DIM, use_color)
    return [head, f"       {arrow} {warn.suggestion}", ""]


def render_drift(report: object) -> str:
    """Render a DriftReport as a human-readable terminal block."""
    payload = json.dumps(
        report.to_dict() if hasattr(report, "to_dict") else report, indent=2
    )
    return payload + "\n"
