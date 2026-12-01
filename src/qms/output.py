"""Render diagnostics as text, JSON or GitHub Actions annotations."""

from __future__ import annotations

import json
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path

from qms.diagnostics import Diagnostic, Severity


class Format(StrEnum):
    TEXT = "text"
    JSON = "json"
    GITHUB = "github"


def display_path(path: Path | None) -> str:
    if path is None:
        return "-"
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:  # outside the working directory
        return path.as_posix()


def _counts(diags: Sequence[Diagnostic]) -> tuple[int, int]:
    errors = sum(1 for d in diags if d.severity is Severity.ERROR)
    return errors, len(diags) - errors


def format_text(diags: Sequence[Diagnostic], record_count: int) -> str:
    lines = [
        f"{display_path(d.path)}: {d.rule} {d.severity.value}: {d.message}"
        for d in sorted(diags, key=lambda d: (d.rule, display_path(d.path), d.message))
    ]
    errors, warnings = _counts(diags)
    if diags:
        lines.append(f"{errors} error(s), {warnings} warning(s) in {record_count} record(s)")
    else:
        lines.append(f"ok: {record_count} record(s), no findings")
    return "\n".join(lines)


def format_json(diags: Sequence[Diagnostic], record_count: int) -> str:
    errors, warnings = _counts(diags)
    payload = {
        "records": record_count,
        "errors": errors,
        "warnings": warnings,
        "diagnostics": [
            d.to_dict()
            for d in sorted(diags, key=lambda d: (d.rule, display_path(d.path), d.message))
        ],
    }
    return json.dumps(payload, indent=2)


def _escape_data(value: str) -> str:
    return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _escape_property(value: str) -> str:
    return _escape_data(value).replace(":", "%3A").replace(",", "%2C")


def format_github(diags: Sequence[Diagnostic], record_count: int) -> str:
    """Workflow commands that GitHub Actions shows as annotations on the files."""
    lines = []
    for d in sorted(diags, key=lambda d: (d.rule, display_path(d.path), d.message)):
        props = [f"title={_escape_property('qms ' + d.rule)}"]
        if d.path is not None:
            props.insert(0, f"file={_escape_property(display_path(d.path))}")
        lines.append(f"::{d.severity.value} {','.join(props)}::{_escape_data(d.message)}")
    errors, warnings = _counts(diags)
    lines.append(f"{errors} error(s), {warnings} warning(s) in {record_count} record(s)")
    return "\n".join(lines)


def render(fmt: Format, diags: Sequence[Diagnostic], record_count: int) -> str:
    match fmt:
        case Format.TEXT:
            return format_text(diags, record_count)
        case Format.JSON:
            return format_json(diags, record_count)
        case Format.GITHUB:
            return format_github(diags, record_count)
