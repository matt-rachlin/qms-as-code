"""Helpers shared by the tests: fixture records as dicts, in-memory projects, fixed clocks."""

from __future__ import annotations

import copy
import datetime as dt
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import yaml

from qms.changetimes import FixedChangeTimes
from qms.diagnostics import Diagnostic
from qms.loader import Config, Document, Project, build_project, load_project, record_files
from qms.rules import check

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
MINIMAL = FIXTURES / "minimal"
EXAMPLES = ROOT / "examples"

# Every fixture record was last changed before any fixture result was recorded.
FIXTURE_CHANGED = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)

Records = dict[str, dict[str, Any]]


def minimal_records() -> Records:
    """The minimal valid fixture, as plain dicts keyed by id (a fresh copy each call)."""
    out: Records = {}
    for path in record_files(MINIMAL):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        out[data["id"]] = data
    return copy.deepcopy(out)


def project_from(
    records: Mapping[str, Mapping[str, Any]],
    config: Config | None = None,
    extra: Iterable[tuple[str, Any]] = (),
) -> Project:
    """Build a project in memory; each record lives at ``<id>.yaml``. ``extra`` adds
    ``(path, data)`` documents with explicit paths."""
    docs = [Document(Path(f"{rid}.yaml"), dict(data)) for rid, data in records.items()]
    docs += [Document(Path(p), d) for p, d in extra]
    return build_project(Path(), docs, config or Config(acceptability_threshold=6))


def run(
    records: Mapping[str, Mapping[str, Any]],
    config: Config | None = None,
    extra: Iterable[tuple[str, Any]] = (),
    changes: Mapping[str, dt.datetime] | None = None,
) -> list[Diagnostic]:
    """Check an in-memory project. ``changes`` maps record ids to their last change time."""
    times = {Path(f"{rid}.yaml"): t for rid, t in (changes or {}).items()}
    clock = FixedChangeTimes(default=FIXTURE_CHANGED, times=times)
    return check(project_from(records, config, extra), clock)


def run_dir(root: Path) -> list[Diagnostic]:
    """Check a project on disk with the fixed fixture clock."""
    return check(load_project(root), FixedChangeTimes(default=FIXTURE_CHANGED))


def rules_fired(diags: Iterable[Diagnostic]) -> set[str]:
    return {d.rule for d in diags}


def write_records(root: Path, records: Mapping[str, Mapping[str, Any]], toml: str = "") -> None:
    root.mkdir(parents=True, exist_ok=True)
    if toml:
        (root / "qms.toml").write_text(toml, encoding="utf-8")
    for rid, data in records.items():
        (root / f"{rid}.yaml").write_text(yaml.safe_dump(dict(data), sort_keys=False), "utf-8")
