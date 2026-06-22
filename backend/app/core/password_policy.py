from __future__ import annotations

"""AskNexa password strength policy and validation."""

import re
from typing import Callable

_SPECIAL_CHARS_RE = re.compile(r"[^A-Za-z0-9]")

PASSWORD_REQUIREMENTS: list[tuple[str, str, Callable[[str], bool]]] = [
    ("min_length", "At least 8 characters", lambda password: len(password) >= 8),
    ("uppercase", "One uppercase letter (A-Z)", lambda password: any(char.isupper() for char in password)),
    ("lowercase", "One lowercase letter (a-z)", lambda password: any(char.islower() for char in password)),
    ("digit", "One number (0-9)", lambda password: any(char.isdigit() for char in password)),
    (
        "special",
        "One special character (e.g. !@#$%^&*)",
        lambda password: bool(_SPECIAL_CHARS_RE.search(password)),
    ),
]


def get_password_requirement_labels() -> list[str]:
    """Return human-readable password requirement labels for the UI."""
    return [label for _, label, _ in PASSWORD_REQUIREMENTS]


def validate_password_strength(password: str) -> tuple[bool, list[str]]:
    """Validate password strength. Returns (is_valid, failed_requirement_labels)."""
    failures = [label for _, label, check in PASSWORD_REQUIREMENTS if not check(password)]
    return len(failures) == 0, failures


def password_strength_error(failed_requirements: list[str]) -> str:
    """Format a user-facing error listing unmet password requirements."""
    if not failed_requirements:
        return "Password does not meet requirements"
    return "Password does not meet requirements: " + "; ".join(failed_requirements)
