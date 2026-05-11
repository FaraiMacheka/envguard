"""Reporter tests — color env vars and styled output."""

from __future__ import annotations

import io

import pytest

from envguard.reporter import render_terminal, supports_color
from envguard.validator import ValidationError, ValidationResult


def _result_with_one_error() -> ValidationResult:
    return ValidationResult(
        is_valid=False,
        errors=[
            ValidationError(
                key="FOO",
                code="TYPE_MISMATCH",
                message="bad",
                suggestion="fix",
            )
        ],
        env_file=".env",
        schema_file=None,
    )


def test_supports_color_respects_no_color(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.delenv("ENVGUARD_FORCE_COLOR", raising=False)
    assert supports_color() is False


def test_supports_color_respects_force_color(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("ENVGUARD_FORCE_COLOR", "1")
    assert supports_color() is True


def test_render_terminal_emits_ansi_when_color_forced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("ENVGUARD_FORCE_COLOR", "1")
    text = render_terminal(_result_with_one_error(), stream=io.StringIO())
    assert "\033[" in text
    assert "FAILED" in text


def test_render_terminal_plain_when_no_color(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.delenv("ENVGUARD_FORCE_COLOR", raising=False)
    text = render_terminal(_result_with_one_error(), stream=io.StringIO())
    assert "\033[" not in text
