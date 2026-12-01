"""Reports: snapshot tests against the shipped examples, and gap handling on small projects.

Snapshots live in ``tests/snapshots/<example>/``. After an intended change to an output,
regenerate them with::

    QMS_UPDATE_SNAPSHOTS=1 uv run pytest tests/test_reports.py

and review the diff before committing.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import os
from collections.abc import Callable
from pathlib import Path

import pytest

from qms.changetimes import GitChangeTimes
from qms.diagnostics import Diagnostic, Severity
from qms.dot import render_dot
from qms.graph import RefGraph
from qms.loader import Project, load_project
from qms.markdown import cell, table
from qms.matrix import MISSING, build_matrix, render_csv, render_markdown, user_need_roots
from qms.models import Requirement
from qms.report import ReportInputs, render_report
from qms.risk import assess, render_risk
from qms.rules import ALL_RULE_IDS, check
from tests.support import EXAMPLES, ROOT, Records, broken_summary, minimal_records, project_from

SNAPSHOTS = ROOT / "tests" / "snapshots"
FAKE_TREE = "0123456789abcdef0123456789abcdef01234567"


def _report(project: Project) -> str:
    diags = check(project, GitChangeTimes(project.root))
    return render_report(project, ReportInputs(diags, FAKE_TREE, dt.date(2026, 12, 1)))


RENDERERS: dict[str, Callable[[Project], str]] = {
    "matrix.md": lambda p: render_markdown(build_matrix(p)),
    "matrix.csv": lambda p: render_csv(build_matrix(p)),
    "risk.md": render_risk,
    "graph.dot": render_dot,
    "report.md": _report,
}


@pytest.mark.parametrize("example", ["halcyon-1", "halcyon-1-broken"])
@pytest.mark.parametrize("name", sorted(RENDERERS))
def test_snapshot(example: str, name: str) -> None:
    project = load_project(EXAMPLES / example)
    actual = RENDERERS[name](project)
    snapshot = SNAPSHOTS / example / name
    if os.environ.get("QMS_UPDATE_SNAPSHOTS"):
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_text(actual, encoding="utf-8")
    assert snapshot.is_file(), f"missing snapshot {snapshot}; set QMS_UPDATE_SNAPSHOTS=1"
    assert actual == snapshot.read_text(encoding="utf-8")


@pytest.mark.parametrize("name", sorted(RENDERERS))
def test_output_is_deterministic(name: str) -> None:
    root = EXAMPLES / "halcyon-1-broken"
    assert RENDERERS[name](load_project(root)) == RENDERERS[name](load_project(root))


# --- the broken example shows its gaps -----------------------------------------------------


def test_broken_matrix_marks_every_gap() -> None:
    matrix = build_matrix(load_project(EXAMPLES / "halcyon-1-broken"))
    md = render_markdown(matrix)
    # UN-004: no requirement, so nothing below it either.
    assert "| UN-004 | **MISSING** |  | **MISSING** |  | **MISSING** |  |" in md
    # REQ-008: no test.
    assert "| UN-003 | REQ-008 |  | **MISSING** |  | **MISSING** |  |" in md
    # RC-005: no implementing requirement.
    assert "| HAZ-003 | 6 | RC-005 | 6 | **MISSING** |" in md
    # TST-006: latest result fails.
    assert "| UN-003 | REQ-005 |  | TST-006 | system | RES-007 | fail |" in md
    # REQ-009: derives from nothing (R013).
    assert "| **MISSING** | REQ-009 |  | TST-021 | system | RES-021 | pass |" in md
    assert matrix.gaps == 7
    assert "Cells marked MISSING: 7." in md
    covered = {c.check: (c.covered, c.total) for c in matrix.coverage}
    assert covered["user needs with a requirement"] == (3, 4)
    assert covered["user needs with a validation-level test"] == (3, 4)
    assert covered["requirements that trace to a user need"] == (8, 9)
    assert covered["requirements with a test"] == (8, 9)
    assert covered["tests whose latest result passes"] == (11, 12)
    assert covered["risk controls implemented by a requirement"] == (5, 6)
    assert covered["risk controls verified, directly or through a requirement"] == (5, 6)
    # RC-006: implemented by REQ-008, which has no test, and verified by nothing (R014).
    assert "| HAZ-001 | 12 | RC-006 | 8 | REQ-008 |" in md


def test_broken_matrix_csv_marks_gaps() -> None:
    rows = list(
        csv.DictReader(
            io.StringIO(render_csv(build_matrix(load_project(EXAMPLES / "halcyon-1-broken"))))
        )
    )
    un004 = [r for r in rows if r["user_need"] == "UN-004"]
    assert un004 == [
        {
            "trace": "design",
            "user_need": "UN-004",
            "requirement": MISSING,
            "via": "",
            "test": MISSING,
            "level": "",
            "result": MISSING,
            "outcome": "",
            "hazard": "",
            "initial_risk": "",
            "risk_control": "",
            "residual_risk": "",
        }
    ]
    rc005 = [r for r in rows if r["risk_control"] == "RC-005"]
    assert [(r["trace"], r["hazard"], r["requirement"]) for r in rc005] == [
        ("risk", "HAZ-003", MISSING)
    ]


def test_valid_example_has_no_gaps() -> None:
    matrix = build_matrix(load_project(EXAMPLES / "halcyon-1"))
    assert matrix.gaps == 0
    assert all(c.covered == c.total for c in matrix.coverage)


def test_broken_report_lists_open_items() -> None:
    text = _report(load_project(EXAMPLES / "halcyon-1-broken"))
    errors, warnings, _ = broken_summary()
    assert f"| Check result | FAIL: {errors} error(s), {warnings} warning(s) |" in text
    for rule in ALL_RULE_IDS:
        assert f"| {rule} | " in text
    assert "| SOUP-002 | fictional-crc | 1.0.4 | **no** | HAZ-002 |" in text
    assert "**above threshold, NOT JUSTIFIED**" in text


# --- matrix edge cases -----------------------------------------------------------------------


def _edit(records: Records, rid: str, **fields: object) -> Records:
    records[rid] = {**records[rid], **fields}
    return records


def test_requirement_without_user_need_and_test_without_result() -> None:
    recs = minimal_records()
    _edit(recs, "REQ-001", derives_from=[])
    del recs["RES-003"]
    md = render_markdown(build_matrix(project_from(recs)))
    assert "| **MISSING** | REQ-001 |  | TST-001 | system | RES-001 | pass |" in md
    assert "| UN-001 | REQ-002 |  | TST-003 | integration | **MISSING** |  |" in md


def test_hazard_without_controls_and_dangling_references() -> None:
    recs = minimal_records()
    recs["HAZ-002"] = {**recs["HAZ-001"], "id": "HAZ-002", "controls": []}
    recs["HAZ-003"] = {**recs["HAZ-001"], "id": "HAZ-003", "controls": ["RC-009"]}
    recs["RC-002"] = {**recs["RC-001"], "id": "RC-002", "implemented_by": ["REQ-099"]}
    md = render_markdown(build_matrix(project_from(recs)))
    assert "| HAZ-002 | 12 | **MISSING** |  | **MISSING** |" in md
    assert "| HAZ-003 | 12 | RC-009 (not found) |  |  |" in md
    # RC-002 controls no hazard, and its requirement does not exist.
    assert "| **MISSING** |  | RC-002 | 4 | REQ-099 (not found) |" in md


def test_derived_chain_keeps_shortest_path_and_cuts_cycles() -> None:
    recs = minimal_records()
    recs["REQ-003"] = {**recs["REQ-001"], "id": "REQ-003", "derives_from": ["REQ-001"]}
    recs["REQ-004"] = {
        **recs["REQ-001"],
        "id": "REQ-004",
        "derives_from": ["REQ-003", "REQ-002", "REQ-005"],
    }
    recs["REQ-005"] = {**recs["REQ-001"], "id": "REQ-005", "derives_from": ["REQ-004"]}
    project = project_from(recs)
    graph = RefGraph.build(project)
    req4 = project.records["REQ-004"]
    assert isinstance(req4, Requirement)
    # REQ-002 and REQ-003 both reach UN-001 in one step; REQ-002 sorts first.
    assert user_need_roots(graph, req4) == {"UN-001": ("REQ-002",)}
    req5 = project.records["REQ-005"]
    assert isinstance(req5, Requirement)
    assert user_need_roots(graph, req5) == {"UN-001": ("REQ-002", "REQ-004")}
    md = render_markdown(build_matrix(project))
    assert "| UN-001 | REQ-005 | REQ-002 -> REQ-004 | **MISSING** |" in md


def test_pure_cycle_has_no_user_need() -> None:
    recs = minimal_records()
    recs["REQ-003"] = {**recs["REQ-001"], "id": "REQ-003", "derives_from": ["REQ-004"]}
    recs["REQ-004"] = {**recs["REQ-001"], "id": "REQ-004", "derives_from": ["REQ-003"]}
    md = render_markdown(build_matrix(project_from(recs)))
    assert "| **MISSING** | REQ-003 |  | **MISSING** |" in md
    assert "| **MISSING** | REQ-004 |  | **MISSING** |" in md


# --- risk edge cases -------------------------------------------------------------------------


def test_risk_tie_break_unplaced_and_exceeding_controls() -> None:
    recs = minimal_records()
    # Two controls with residual risk 4: S4 P1 and S2 P2; the lower severity wins.
    recs["RC-002"] = {
        **recs["RC-001"],
        "id": "RC-002",
        "residual_severity": 2,
        "residual_probability": 2,
    }
    # A control whose residual risk (25) is above the hazard's initial risk (12).
    recs["RC-003"] = {
        **recs["RC-001"],
        "id": "RC-003",
        "residual_severity": 5,
        "residual_probability": 5,
    }
    _edit(recs, "HAZ-001", controls=["RC-001", "RC-002", "RC-003"])
    recs["HAZ-002"] = {**recs["HAZ-001"], "id": "HAZ-002", "controls": []}
    project = project_from(recs)
    risks = {r.hazard.id: r for r in assess(project)}
    residual = risks["HAZ-001"].residual_control
    assert residual is not None
    assert residual.id == "RC-002"
    assert [rc.id for rc in risks["HAZ-001"].exceeding_controls] == ["RC-003"]
    assert risks["HAZ-002"].status == "no risk control"
    md = render_risk(project)
    assert "| S2 | 2 | 4: HAZ-001 |" in md
    assert "Not placed (no risk control): HAZ-002." in md
    assert "acceptable; **residual above initial: RC-003**" in md
    assert "| HAZ-002 |" in md
    assert "| 12 | **MISSING** | - | **no risk control** |" in md


def test_residual_above_threshold_with_justification() -> None:
    recs = minimal_records()
    _edit(recs, "RC-001", residual_probability=3)
    _edit(recs, "HAZ-001", benefit_risk_justification="Fictional benefit-risk analysis BR-1.")
    risks = assess(project_from(recs))
    assert risks[0].status == "above threshold, justified"
    assert "| 12 (RC-001: S4 P3) | above threshold, justified |" in render_risk(project_from(recs))


# --- graph -----------------------------------------------------------------------------------


def test_dot_marks_missing_targets_and_failed_results() -> None:
    recs = minimal_records()
    _edit(recs, "RES-001", outcome="fail")
    _edit(recs, "DR-001", items_reviewed=["UN-001", 'X"Y'])
    dot = render_dot(project_from(recs))
    assert '"RES-001" [shape=note, color=red, label="RES-001\\nfail"];' in dot
    assert '"X\\"Y" [shape=box, style=dashed, color=red, label="X\\"Y\\n(not found)"];' in dot
    assert '"DR-001" -> "X\\"Y" [label="items_reviewed"];' in dot
    assert dot.startswith("digraph qms {\n")
    assert dot.endswith("}\n")


def test_dot_of_empty_project() -> None:
    dot = render_dot(project_from({}))
    assert "// references" in dot
    assert "->" not in dot


# --- report ----------------------------------------------------------------------------------


def _small_report(recs: Records, inputs: ReportInputs) -> str:
    project = project_from(recs)
    project.root = Path("demo")
    return render_report(project, inputs)


def test_report_without_git_or_date() -> None:
    text = _small_report(minimal_records(), ReportInputs([]))
    assert "| Records tree | not in a git work tree |" in text
    assert "As of" not in text
    assert "| Project | `demo` |" in text
    assert "| Check result | pass: no findings |" in text
    assert "None: no rule errors and no open design review actions." in text


def test_report_warnings_and_open_actions() -> None:
    recs = minimal_records()
    _edit(recs, "DR-001", open_actions=["Fictional action: re-run TST-003 on the new board."])
    warning = Diagnostic("R000", Severity.WARNING, "a | warning", None, None)
    inputs = ReportInputs([warning], "abc123", dt.date(2026, 12, 1), version="9.9.9")
    text = _small_report(recs, inputs)
    assert "| Records tree | `abc123` (git tree id" in text
    assert "| As of | 2026-12-01 |" in text
    assert "generated_by: qms-as-code 9.9.9 (qms report)" in text
    assert "| Check result | pass with warnings: 0 error(s), 1 warning(s) |" in text
    assert "| R000 | warning | - | `-` | a \\| warning |" in text
    assert "| R000 | every file loads" in text
    assert "| 1 | warn |" in text
    assert (
        "| DR-001 open action | DR-001 | Fictional action: re-run TST-003 on the new board. |"
        in text
    )
    # A warning is not an open item; the open action is.
    assert "| R000 | - | a" not in text


def test_report_without_soup_or_reviews() -> None:
    recs = {k: v for k, v in minimal_records().items() if not k.startswith(("SOUP", "DR"))}
    text = _small_report(recs, ReportInputs([]))
    assert "No SOUP items." in text
    assert "No design reviews." in text


def test_report_path_outside_root_is_shown_as_given() -> None:
    project = project_from(minimal_records())
    project.root = Path("/nonexistent-root")
    diag = Diagnostic("R001", Severity.ERROR, "m", Path("/elsewhere/x.yaml"), "UN-001")
    text = render_report(project, ReportInputs([diag]))
    assert "`/elsewhere/x.yaml`" in text


# --- markdown --------------------------------------------------------------------------------


def test_markdown_cells_escape_pipes_and_fold_lines() -> None:
    assert cell("a|b\n  c") == "a\\|b c"
    assert table(("h",), [("x",)]) == ["| h |", "|---|", "| x |"]
