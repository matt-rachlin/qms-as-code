"""Traceability matrix: user need to requirement to test to result, and hazard to risk control
to requirement.

Every row is one link chain. A link that should exist and does not is the text ``MISSING`` (in
bold in Markdown), so a gap is visible rather than an empty cell. A reference to a record that
does not exist reads ``<id> (not found)``. Rows and cells are sorted, so the output is
deterministic.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from dataclasses import asdict, astuple, dataclass

from qms.graph import RefGraph
from qms.loader import Project
from qms.markdown import heading, join, table
from qms.models import Hazard, Requirement, RiskControl, Test, UserNeed

MISSING = "MISSING"
NOT_FOUND = "(not found)"


@dataclass(frozen=True)
class DesignRow:
    """One chain user need -> requirement -> test -> latest result."""

    user_need: str
    requirement: str
    via: str
    test: str
    level: str
    result: str
    outcome: str


@dataclass(frozen=True)
class RiskRow:
    """One chain hazard -> risk control -> requirement."""

    hazard: str
    initial_risk: str
    risk_control: str
    residual_risk: str
    requirement: str


@dataclass(frozen=True)
class Coverage:
    check: str
    covered: int
    total: int


@dataclass(frozen=True)
class Matrix:
    design: list[DesignRow]
    risk: list[RiskRow]
    coverage: list[Coverage]

    @property
    def gaps(self) -> int:
        """Number of cells marked MISSING."""
        cells = [*(astuple(r) for r in self.design), *(astuple(r) for r in self.risk)]
        return sum(c == MISSING for row in cells for c in row)


def user_need_roots(graph: RefGraph, req: Requirement) -> dict[str, tuple[str, ...]]:
    """The user needs ``req`` traces to, each with the requirement chain in between (top down).

    Where a user need is reached along more than one chain, the shortest is kept, and among
    equally short chains the first in sort order. Cycles are cut.
    """
    best: dict[str, tuple[str, ...]] = {}

    def walk(current: Requirement, via: tuple[str, ...], seen: frozenset[str]) -> None:
        for parent_id in sorted(set(current.derives_from)):
            parent = graph.records.get(parent_id)
            if isinstance(parent, UserNeed):
                old = best.get(parent_id)
                if old is None or (len(via), via) < (len(old), old):
                    best[parent_id] = via
            elif isinstance(parent, Requirement) and parent_id not in seen:
                walk(parent, (parent_id, *via), seen | {parent_id})

    walk(req, (), frozenset({req.id}))
    return dict(sorted(best.items()))


def _test_rows(graph: RefGraph, un: str, req: Requirement, via: str) -> list[DesignRow]:
    tests = [t for t in graph.referrers(req.id, "verifies") if isinstance(t, Test)]
    if not tests:
        return [DesignRow(un, req.id, via, MISSING, "", MISSING, "")]
    rows = []
    for test in tests:
        latest = graph.latest_result(test.id)
        if latest is None:
            rows.append(DesignRow(un, req.id, via, test.id, test.level, MISSING, ""))
        else:
            rows.append(DesignRow(un, req.id, via, test.id, test.level, latest.id, latest.outcome))
    return rows


def design_rows(project: Project, graph: RefGraph) -> list[DesignRow]:
    requirements = project.of_type(Requirement)
    roots = {req.id: user_need_roots(graph, req) for req in requirements}
    rows: list[DesignRow] = []
    for un in project.of_type(UserNeed):
        traced = [(req, roots[req.id][un.id]) for req in requirements if un.id in roots[req.id]]
        if not traced:
            rows.append(DesignRow(un.id, MISSING, "", MISSING, "", MISSING, ""))
        for req, via in traced:
            rows.extend(_test_rows(graph, un.id, req, " -> ".join(via)))
    for req in requirements:
        if not roots[req.id]:
            rows.extend(_test_rows(graph, MISSING, req, ""))
    return rows


def _requirement_cells(graph: RefGraph, rc: RiskControl) -> list[str]:
    ids = sorted(set(rc.implemented_by))
    cells = [
        i if isinstance(graph.records.get(i), Requirement) else f"{i} {NOT_FOUND}" for i in ids
    ]
    return cells or [MISSING]


def risk_rows(project: Project, graph: RefGraph) -> list[RiskRow]:
    rows: list[RiskRow] = []
    for haz in project.of_type(Hazard):
        control_ids = sorted(set(haz.controls))
        if not control_ids:
            rows.append(RiskRow(haz.id, str(haz.initial_risk), MISSING, "", MISSING))
        for rc_id in control_ids:
            rc = graph.records.get(rc_id)
            if not isinstance(rc, RiskControl):
                rows.append(RiskRow(haz.id, str(haz.initial_risk), f"{rc_id} {NOT_FOUND}", "", ""))
                continue
            rows.extend(
                RiskRow(haz.id, str(haz.initial_risk), rc.id, str(rc.residual_risk), req)
                for req in _requirement_cells(graph, rc)
            )
    for rc in project.of_type(RiskControl):
        if not any(isinstance(h, Hazard) for h in graph.referrers(rc.id, "controls")):
            rows.extend(
                RiskRow(MISSING, "", rc.id, str(rc.residual_risk), req)
                for req in _requirement_cells(graph, rc)
            )
    return rows


def coverage(project: Project, graph: RefGraph) -> list[Coverage]:
    uns = project.of_type(UserNeed)
    reqs = project.of_type(Requirement)
    tests = project.of_type(Test)
    hazards = project.of_type(Hazard)
    rcs = project.of_type(RiskControl)

    def has(record_id: str, field_name: str, model: type) -> bool:
        return any(isinstance(r, model) for r in graph.referrers(record_id, field_name))

    def passing(test: Test) -> bool:
        latest = graph.latest_result(test.id)
        return latest is not None and latest.outcome == "pass"

    def resolves(ids: Sequence[str], model: type) -> bool:
        return any(isinstance(graph.records.get(i), model) for i in ids)

    return [
        Coverage(
            "user needs with a requirement",
            sum(has(u.id, "derives_from", Requirement) for u in uns),
            len(uns),
        ),
        Coverage(
            "requirements that trace to a user need",
            sum(bool(user_need_roots(graph, r)) for r in reqs),
            len(reqs),
        ),
        Coverage(
            "requirements with a test", sum(has(r.id, "verifies", Test) for r in reqs), len(reqs)
        ),
        Coverage("tests whose latest result passes", sum(passing(t) for t in tests), len(tests)),
        Coverage(
            "hazards with a risk control",
            sum(resolves(h.controls, RiskControl) for h in hazards),
            len(hazards),
        ),
        Coverage(
            "risk controls that control a hazard",
            sum(has(rc.id, "controls", Hazard) for rc in rcs),
            len(rcs),
        ),
        Coverage(
            "risk controls implemented by a requirement",
            sum(resolves(rc.implemented_by, Requirement) for rc in rcs),
            len(rcs),
        ),
    ]


def build_matrix(project: Project, graph: RefGraph | None = None) -> Matrix:
    graph = graph or RefGraph.build(project)
    return Matrix(design_rows(project, graph), risk_rows(project, graph), coverage(project, graph))


def _md(value: str) -> str:
    return f"**{MISSING}**" if value == MISSING else value


DESIGN_HEADER = ("User need", "Requirement", "Via", "Test", "Level", "Latest result", "Outcome")
RISK_HEADER = ("Hazard", "Initial risk", "Risk control", "Residual risk", "Requirement")


def matrix_blocks(matrix: Matrix, level: int = 1) -> list[list[str]]:
    """The matrix as Markdown blocks, the title at heading ``level``."""
    return [
        [heading(level, "Traceability matrix")],
        [
            f"A gap is marked **{MISSING}**. A reference to a record that does not exist reads"
            f" `<id> {NOT_FOUND}`. *Via* lists the requirements between a derived requirement"
            " and its user need. *Latest result* is the test's latest result by date, then id.",
        ],
        [heading(level + 1, "Coverage")],
        table(
            ("Check", "Covered", "Total"),
            ((c.check, c.covered, c.total) for c in matrix.coverage),
        ),
        [f"Cells marked {MISSING}: {matrix.gaps}."],
        [heading(level + 1, "User needs to requirements to tests to results")],
        table(DESIGN_HEADER, ([_md(v) for v in astuple(r)] for r in matrix.design)),
        [heading(level + 1, "Hazards to risk controls to requirements")],
        table(RISK_HEADER, ([_md(v) for v in astuple(r)] for r in matrix.risk)),
    ]


def render_markdown(matrix: Matrix) -> str:
    return join(matrix_blocks(matrix))


CSV_HEADER = (
    "trace",
    "user_need",
    "requirement",
    "via",
    "test",
    "level",
    "result",
    "outcome",
    "hazard",
    "initial_risk",
    "risk_control",
    "residual_risk",
)


def render_csv(matrix: Matrix) -> str:
    """One CSV for both traces. ``trace`` is ``design`` or ``risk``; columns that do not apply
    to a trace are empty, and a gap is ``MISSING``."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_HEADER, restval="", lineterminator="\n")
    writer.writeheader()
    for d in matrix.design:
        writer.writerow({"trace": "design", **asdict(d)})
    for r in matrix.risk:
        writer.writerow({"trace": "risk", **asdict(r)})
    return buf.getvalue()
