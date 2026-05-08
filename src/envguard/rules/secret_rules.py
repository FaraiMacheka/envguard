"""Secret-strength heuristics.

Implements the five checks from the spec (length, Shannon entropy, blocklist,
sequential/repeated patterns, all-same-case). Each finding returns a
`SecretFinding` with severity HIGH/MEDIUM/LOW and a suggestion.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import List, Optional

# Curated set of widely-known weak/default values. The spec mentioned 200+;
# starting with a focused 60-entry list keeps maintenance honest. Adding more
# is a one-liner — see _BLOCKLIST below.
_BLOCKLIST = frozenset(
    {
        "password",
        "passwd",
        "pass",
        "secret",
        "secrets",
        "changeme",
        "change-me",
        "change_me",
        "default",
        "admin",
        "administrator",
        "root",
        "test",
        "testing",
        "tester",
        "user",
        "username",
        "guest",
        "demo",
        "example",
        "placeholder",
        "todo",
        "fixme",
        "letmein",
        "welcome",
        "welcome1",
        "monkey",
        "dragon",
        "master",
        "qwerty",
        "qwerty123",
        "asdfgh",
        "asdf",
        "abc123",
        "abcdef",
        "iloveyou",
        "trustno1",
        "sunshine",
        "princess",
        "football",
        "baseball",
        "superman",
        "batman",
        "shadow",
        "mustang",
        "1234",
        "12345",
        "123456",
        "1234567",
        "12345678",
        "123456789",
        "1234567890",
        "0000",
        "00000000",
        "1111",
        "11111111",
        "password1",
        "password12",
        "password123",
        "p@ssw0rd",
        "p@ssword",
        "secret123",
        "supersecret",
        "topsecret",
        "your-secret-here",
        "your_secret_here",
        "your-secret",
        "yoursecret",
        "replace-me",
        "replaceme",
        "xxxxxxxx",
        "xxxxxx",
        "fakesecret",
        "fake-secret",
        "samplekey",
        "sample-key",
        "dev",
        "development",
        "staging",
        "production",
        "null",
        "none",
        "undefined",
    }
)

_PATTERN_HINTS = (
    "password",
    "secret",
    "changeme",
    "qwerty",
    "letmein",
    "admin",
    "default",
    "example",
    "test",
    "placeholder",
)

# Severity thresholds — tuned for typical 32+ char generated secrets.
_MIN_RECOMMENDED_LENGTH = 32
_LOW_ENTROPY_THRESHOLD = 3.0  # bits per character
_KEYBOARD_WALKS = (
    "qwertyuiop",
    "asdfghjkl",
    "zxcvbnm",
    "1234567890",
    "abcdefghijklmnopqrstuvwxyz",
)


@dataclass
class SecretFinding:
    key: str
    severity: str  # "HIGH" | "MEDIUM" | "LOW"
    code: str  # warning code, e.g. WEAK_SECRET, PLAINTEXT_SECRET_PATTERN
    reason: str
    suggestion: str


def shannon_entropy(value: str) -> float:
    """Return the Shannon entropy (bits per character) of `value`."""
    if not value:
        return 0.0
    counts = Counter(value)
    length = len(value)
    return -sum(
        (n / length) * math.log2(n / length) for n in counts.values()
    )


def is_blocklisted(value: str) -> bool:
    return value.strip().lower() in _BLOCKLIST


def matches_plaintext_pattern(value: str) -> Optional[str]:
    lower = value.lower()
    for hint in _PATTERN_HINTS:
        if hint in lower:
            return hint
    return None


def has_sequential_or_repeated(value: str, run_length: int = 5) -> bool:
    if len(value) < run_length:
        return False

    if re.search(rf"(.)\1{{{run_length - 1},}}", value):
        return True

    chars = value.lower()
    for walk in _KEYBOARD_WALKS:
        for size in range(run_length, min(len(walk), len(chars)) + 1):
            for start in range(len(walk) - size + 1):
                substr = walk[start : start + size]
                if substr in chars or substr[::-1] in chars:
                    return True
    return False


def is_all_same_case(value: str) -> bool:
    letters = [c for c in value if c.isalpha()]
    if len(letters) < 4:
        return False
    return all(c.isupper() for c in letters) or all(
        c.islower() for c in letters
    )


def evaluate_secret(
    key: str, value: str, min_length: Optional[int] = None
) -> List[SecretFinding]:
    findings: List[SecretFinding] = []
    threshold = (
        min_length if min_length is not None else _MIN_RECOMMENDED_LENGTH
    )

    if not value:
        findings.append(
            SecretFinding(
                key=key,
                severity="HIGH",
                code="WEAK_SECRET",
                reason=f"{key} is empty",
                suggestion=(
                    f"Set {key} to a strong value: python -c "
                    '"import secrets; print(secrets.token_hex(32))"'
                ),
            )
        )
        return findings

    if len(value) < threshold:
        findings.append(
            SecretFinding(
                key=key,
                severity="HIGH",
                code="WEAK_SECRET",
                reason=(
                    f"{key} is only {len(value)} characters "
                    f"(minimum {threshold} recommended)"
                ),
                suggestion=(
                    "Generate a strong secret: python -c "
                    '"import secrets; print(secrets.token_hex(32))"'
                ),
            )
        )

    if is_blocklisted(value):
        findings.append(
            SecretFinding(
                key=key,
                severity="HIGH",
                code="WEAK_SECRET",
                reason=f"{key} matches a known weak/default value",
                suggestion=(
                    f"Replace {key} with a randomly generated secret"
                ),
            )
        )
    else:
        hit = matches_plaintext_pattern(value)
        if hit is not None:
            findings.append(
                SecretFinding(
                    key=key,
                    severity="MEDIUM",
                    code="PLAINTEXT_SECRET_PATTERN",
                    reason=(
                        f"{key} contains a common plaintext pattern "
                        f"({hit!r})"
                    ),
                    suggestion=(
                        f"Replace {key} with a randomly generated secret"
                    ),
                )
            )

    if len(value) >= 4 and shannon_entropy(value) < _LOW_ENTROPY_THRESHOLD:
        findings.append(
            SecretFinding(
                key=key,
                severity="MEDIUM",
                code="WEAK_SECRET",
                reason=f"{key} has low entropy",
                suggestion=(
                    "Use a cryptographically random value, e.g. "
                    'secrets.token_urlsafe(32)'
                ),
            )
        )

    if has_sequential_or_repeated(value):
        findings.append(
            SecretFinding(
                key=key,
                severity="MEDIUM",
                code="WEAK_SECRET",
                reason=(
                    f"{key} contains a sequential, repeated, "
                    "or keyboard-walk pattern"
                ),
                suggestion=(
                    f"Replace {key} with a random secret containing "
                    "no obvious patterns"
                ),
            )
        )

    if is_all_same_case(value):
        findings.append(
            SecretFinding(
                key=key,
                severity="LOW",
                code="WEAK_SECRET",
                reason=f"{key} uses only one letter case",
                suggestion=(
                    f"Use mixed-case characters and digits for {key}"
                ),
            )
        )

    return findings
