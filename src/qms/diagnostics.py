"""Diagnostics produced by the loader and the rules."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True, order=True)
class Diagnostic:
    """One finding: which rule, how bad, where, and what."""

    rule: str
    severity: Severity
    message: str
    path: Path | None = None
    record_id: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "rule": self.rule,
            "severity": self.severity.value,
            "record": self.record_id,
            "path": self.path.as_posix() if self.path else None,
            "message": self.message,
        }
