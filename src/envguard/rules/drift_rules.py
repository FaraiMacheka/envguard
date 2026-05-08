"""Cross-file drift detection between two `.env` files."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple, Union

from ..parser import parse_env_file


@dataclass
class DriftReport:
    left_file: str
    right_file: str
    only_in_left: List[str] = field(default_factory=list)
    only_in_right: List[str] = field(default_factory=list)
    value_differs: List[Tuple[str, str, str]] = field(default_factory=list)

    @property
    def only_in_dev(self) -> List[str]:
        return self.only_in_left

    @property
    def only_in_prod(self) -> List[str]:
        return self.only_in_right

    def is_drifted(self) -> bool:
        return bool(
            self.only_in_left or self.only_in_right or self.value_differs
        )

    def to_dict(self) -> Dict[str, object]:
        return {
            "left_file": self.left_file,
            "right_file": self.right_file,
            "only_in_left": self.only_in_left,
            "only_in_right": self.only_in_right,
            "value_differs": [
                {"key": k, "left": lv, "right": rv}
                for k, lv, rv in self.value_differs
            ],
        }


def compute_drift(
    left: Union[str, Path], right: Union[str, Path]
) -> DriftReport:
    left_env = parse_env_file(left).as_dict()
    right_env = parse_env_file(right).as_dict()

    left_keys = set(left_env)
    right_keys = set(right_env)

    only_left = sorted(left_keys - right_keys)
    only_right = sorted(right_keys - left_keys)
    differs = sorted(
        (k, left_env[k], right_env[k])
        for k in left_keys & right_keys
        if left_env[k] != right_env[k]
    )

    return DriftReport(
        left_file=str(left),
        right_file=str(right),
        only_in_left=only_left,
        only_in_right=only_right,
        value_differs=differs,
    )


def example_drift_warnings(
    env: Dict[str, str], example: Dict[str, str]
) -> List[Tuple[str, str, str, str]]:
    """Return (key, code, message, suggestion) tuples for example/env drift."""
    out: List[Tuple[str, str, str, str]] = []
    env_keys = set(env)
    example_keys = set(example)

    for key in sorted(env_keys - example_keys):
        out.append(
            (
                key,
                "MISSING_IN_EXAMPLE",
                f"{key} exists in .env but not in .env.example",
                f"Add {key}= (empty) to .env.example so team members "
                "know it's needed",
            )
        )
    for key in sorted(example_keys - env_keys):
        out.append(
            (
                key,
                "MISSING_IN_ENV",
                f"{key} exists in .env.example but not in .env",
                f"Add {key} to your .env file",
            )
        )
    return out
