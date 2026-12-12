"""Structured findings shared by validation, compilation and the runner.

Every problem g4spec reports has the same shape, so an agent can act on it without
parsing prose: a stable ``code``, a ``path`` into the spec, a one-line ``message`` and,
where one exists, a concrete ``hint`` for the fix.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Iterable

SEVERITIES = ("error", "warning", "info")


@dataclass
class Issue:
    code: str
    severity: str
    path: str
    message: str
    hint: str | None = None
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        if not d["data"]:
            d.pop("data")
        if d["hint"] is None:
            d.pop("hint")
        return d

    def format(self) -> str:
        where = f" at {self.path}" if self.path else ""
        text = f"[{self.severity.upper()}] {self.code}{where}: {self.message}"
        if self.hint:
            text += f"\n        hint: {self.hint}"
        return text


def error(code: str, path: str, message: str, hint: str | None = None, **data) -> Issue:
    return Issue(code, "error", path, message, hint, data)


def warning(code: str, path: str, message: str, hint: str | None = None, **data) -> Issue:
    return Issue(code, "warning", path, message, hint, data)


def info(code: str, path: str, message: str, hint: str | None = None, **data) -> Issue:
    return Issue(code, "info", path, message, hint, data)


def has_errors(issues: Iterable[Issue]) -> bool:
    return any(i.severity == "error" for i in issues)


class SpecError(Exception):
    """Raised by convenience APIs when a spec cannot be used; carries the issues."""

    def __init__(self, issues: list[Issue]):
        self.issues = issues
        errors = [i for i in issues if i.severity == "error"]
        super().__init__("; ".join(f"{i.code} at {i.path}: {i.message}" for i in errors[:5]) or "invalid spec")
