"""``qms report``: a design and development file, as one Markdown bundle.

The bundle holds the project facts, the rule results, the open items, the traceability matrix,
the risk matrix, the SOUP list and the design reviews. It carries no timestamp unless the caller
passes an explicit as-of date, and every list is sorted, so two runs over the same records give
the same bytes and the report can be diffed and checked in.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from qms import __version__
from qms.diagnostics import Diagnostic, Severity
from qms.graph import RefGraph
from qms.loader import LOAD_RULE, Project
from qms.markdown import heading, join, table
from qms.matrix import build_matrix, matrix_blocks
from qms.models import MODELS, DesignReview, Soup
from qms.risk import assess, risk_blocks
from qms.rules import RULES

LOAD_SUMMARY = "every file loads as a valid record (not a design rule; reported the same way)"


@dataclass(frozen=True)
class ReportInputs:
    """Everything the report shows that does not come from the records themselves."""

    diagnostics: Sequence[Diagnostic]
    tree: str | None = None
    """Git tree id of the project folder's files (see ``changetimes.records_tree``)."""
    as_of: dt.date | None = None
    version: str = __version__
    shallow: bool = False
    """True when the change times came from a shallow git clone."""


def _rel(project: Project, path: Path | None) -> str:
    if path is None:
        return "-"
    try:
        return path.resolve().relative_to(project.root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _sorted(diags: Sequence[Diagnostic], project: Project) -> list[Diagnostic]:
    return sorted(diags, key=lambda d: (d.rule, _rel(project, d.path), d.message))


def _tree_text(tree: str | None) -> str:
    if tree is None:
        return "not in a git work tree"
    return (
        f"`{tree}` (git tree id of the project folder's files; `git rev-parse"
        " <commit>:<folder>` prints the same id for a commit that holds them)"
    )


def _staleness_text(project: Project, inputs: ReportInputs) -> str:
    source = project.config.staleness_source
    if source == "git" and inputs.shallow:
        return (
            "git (shallow clone: every record reads the boundary commit's time, so R007 results"
            " are unreliable; fetch full history)"
        )
    return source


def _check_text(diags: Sequence[Diagnostic]) -> str:
    errors = sum(d.severity is Severity.ERROR for d in diags)
    warnings = len(diags) - errors
    if not diags:
        return "pass: no findings"
    verdict = "FAIL" if errors else "pass with warnings"
    return f"{verdict}: {errors} error(s), {warnings} warning(s)"


def _facts(project: Project, inputs: ReportInputs) -> list[str]:
    rows: list[tuple[str, str]] = [
        ("Project", f"`{project.root.resolve().name}`"),
        ("qms version", inputs.version),
        ("Records tree", _tree_text(inputs.tree)),
    ]
    if inputs.as_of is not None:
        rows.append(("As of", inputs.as_of.isoformat()))
    rows += [
        ("Records loaded", str(len(project.entries))),
        ("Acceptability threshold", str(project.config.acceptability_threshold)),
        ("Staleness source (R007)", _staleness_text(project, inputs)),
        ("Check result", _check_text(inputs.diagnostics)),
    ]
    return table(("Field", "Value"), rows)


def _records(project: Project) -> list[str]:
    rows = []
    for model in MODELS:
        ids = [r.id for r in project.of_type(model)]
        rows.append((model.KIND.value, len(ids), ", ".join(ids) or "-"))
    return table(("Kind", "Count", "Ids"), rows)


def _rule_results(diags: Sequence[Diagnostic]) -> list[str]:
    rules = [(LOAD_RULE, LOAD_SUMMARY), *((r.id, r.summary) for r in RULES)]
    rows = []
    for rule_id, summary in rules:
        found = [d for d in diags if d.rule == rule_id]
        status = (
            "pass"
            if not found
            else ("**fail**" if any(d.severity is Severity.ERROR for d in found) else "warn")
        )
        rows.append((rule_id, summary, len(found), status))
    return table(("Rule", "Checks that", "Findings", "Result"), rows)


def _findings(project: Project, diags: Sequence[Diagnostic]) -> list[str]:
    if not diags:
        return ["No findings."]
    return table(
        ("Rule", "Severity", "Record", "File", "Finding"),
        (
            (d.rule, d.severity.value, d.record_id or "-", f"`{_rel(project, d.path)}`", d.message)
            for d in _sorted(diags, project)
        ),
    )


def _open_items(project: Project, diags: Sequence[Diagnostic]) -> list[str]:
    rows = [
        (d.rule, d.record_id or "-", d.message)
        for d in _sorted(diags, project)
        if d.severity is Severity.ERROR
    ]
    rows += [
        (f"{dr.id} open action", dr.id, action)
        for dr in project.of_type(DesignReview)
        for action in dr.open_actions
    ]
    if not rows:
        return ["None: no rule errors and no open design review actions."]
    return table(("Source", "Record", "Item"), rows)


def _soup(project: Project) -> list[str]:
    items = project.of_type(Soup)
    if not items:
        return ["No SOUP items."]
    return table(
        ("SOUP", "Name", "Version", "Anomaly list reviewed", "Hazards"),
        (
            (
                s.id,
                s.name,
                s.version,
                "yes" if s.anomaly_list_reviewed else "**no**",
                ", ".join(s.hazards) or "-",
            )
            for s in items
        ),
    )


def _reviews(project: Project) -> list[str]:
    reviews = project.of_type(DesignReview)
    if not reviews:
        return ["No design reviews."]
    return table(
        ("Review", "Phase", "Date", "Attendees", "Items reviewed", "Open actions"),
        (
            (
                r.id,
                r.phase,
                r.date.isoformat(),
                "; ".join(r.attendees),
                ", ".join(r.items_reviewed) or "-",
                len(r.open_actions),
            )
            for r in sorted(reviews, key=lambda r: (r.date, r.id))
        ),
    )


def render_report(project: Project, inputs: ReportInputs) -> str:
    graph = RefGraph.build(project)
    diags = list(inputs.diagnostics)
    blocks: list[list[str]] = [
        ["---", f"generated_by: qms-as-code {inputs.version} (qms report)", "---"],
        [heading(1, f"Design and development file: {project.root.resolve().name}")],
        [
            "Generated by `qms report` from the records in this project. It shows how the"
            " records link and what the checks found. It is not regulatory advice and it does"
            " not certify compliance with any standard.",
        ],
        _facts(project, inputs),
        [heading(2, "Records")],
        _records(project),
        [heading(2, "Rule results")],
        _rule_results(diags),
        _findings(project, diags),
        [heading(2, "Open items")],
        [
            "Every rule error, then every open action recorded in a design review.",
        ],
        _open_items(project, diags),
        *matrix_blocks(build_matrix(project, graph), level=2),
        *risk_blocks(assess(project, graph), project.config.acceptability_threshold, level=2),
        [heading(2, "SOUP")],
        _soup(project),
        [heading(2, "Design reviews")],
        _reviews(project),
    ]
    return join(blocks)
