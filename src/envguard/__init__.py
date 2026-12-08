"""EnvGuard — validate `.env` files against a schema.

Public API:
    validate(env_file, schema=None, example=None, strict=False,
             check_secrets=True, exit_on_fail=False) -> ValidationResult
    load_and_validate(env_file, schema=None, ...)        -> ValidationResult
    compare(left, right)                                 -> DriftReport
    scan_secrets(env_file)                               -> list[SecretFinding]
"""

from __future__ import annotations

from .rules.drift_rules import DriftReport
from .rules.secret_rules import SecretFinding
from .validator import (
    EnvGuardError,
    ValidationError,
    ValidationResult,
    ValidationWarning,
    compare,
    load_and_validate,
    scan_secrets,
    validate,
)

__version__ = "1.0.2"

__all__ = [
    "DriftReport",
    "EnvGuardError",
    "SecretFinding",
    "ValidationError",
    "ValidationResult",
    "ValidationWarning",
    "__version__",
    "compare",
    "load_and_validate",
    "scan_secrets",
    "validate",
]
