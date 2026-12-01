"""Risk report: initial and residual risk on a 5x5 severity by probability grid.

Risk is severity times probability. A hazard's residual risk is the lowest residual risk among
its existing risk controls, the convention rule R008 uses. On the residual grid the hazard sits
at that control's residual severity and probability; on a tie the lower residual severity wins,
then the lower control id. A hazard with no existing risk control has no residual position and
is listed under the grid instead.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from qms.graph import RefGraph
from qms.loader import Project
from qms.markdown import heading, join, table
from qms.models import Hazard, RiskControl

LEVELS = range(1, 6)


@dataclass(frozen=True)
class HazardRisk:
    hazard: Hazard
    controls: list[RiskControl]
    threshold: int

    @property
    def residual_control(self) -> RiskControl | None:
        if not self.controls:
            return None
        return min(self.controls, key=lambda rc: (rc.residual_risk, rc.residual_severity, rc.id))

    @property
    def residual_risk(self) -> int | None:
        rc = self.residual_control
        return rc.residual_risk if rc else None

    @property
    def exceeding_controls(self) -> list[RiskControl]:
        """Controls whose residual risk is above the hazard's initial risk (an R008 error)."""
        return [rc for rc in self.controls if rc.residual_risk > self.hazard.initial_risk]

    @property
    def status(self) -> str:
        residual = self.residual_risk
        if residual is None:
            return "no risk control"
        if residual <= self.threshold:
            return "acceptable"
        if self.hazard.benefit_risk_justification:
            return "above threshold, justified"
        return "above threshold, NOT JUSTIFIED"


def assess(project: Project, graph: RefGraph | None = None) -> list[HazardRisk]:
    graph = graph or RefGraph.build(project)
    threshold = project.config.acceptability_threshold
    out = []
    for haz in project.of_type(Hazard):
        found = (graph.records.get(i) for i in sorted(set(haz.controls)))
        controls = [rc for rc in found if isinstance(rc, RiskControl)]
        out.append(HazardRisk(haz, controls, threshold))
    return out


Cell = tuple[int, int]  # (severity, probability)


def grid(placements: dict[Cell, list[str]], threshold: int) -> list[str]:
    """A 5x5 Markdown grid, severity 5 at the top. Each cell shows its risk (bold above the
    threshold) and the hazards placed there."""
    rows = []
    for sev in reversed(LEVELS):
        row: list[object] = [f"S{sev}"]
        for prob in LEVELS:
            risk = sev * prob
            text = f"**{risk}**" if risk > threshold else str(risk)
            ids = placements.get((sev, prob), [])
            row.append(f"{text}: {', '.join(sorted(ids))}" if ids else text)
        rows.append(row)
    return table(("Severity / Probability", *(f"P{p}" for p in LEVELS)), rows)


def initial_placements(risks: list[HazardRisk]) -> dict[Cell, list[str]]:
    out: dict[Cell, list[str]] = defaultdict(list)
    for r in risks:
        out[(r.hazard.severity, r.hazard.probability)].append(r.hazard.id)
    return out


def residual_placements(risks: list[HazardRisk]) -> dict[Cell, list[str]]:
    out: dict[Cell, list[str]] = defaultdict(list)
    for r in risks:
        rc = r.residual_control
        if rc is not None:
            out[(rc.residual_severity, rc.residual_probability)].append(r.hazard.id)
    return out


def _residual_text(r: HazardRisk) -> str:
    rc = r.residual_control
    if rc is None:
        return "-"
    return f"{rc.residual_risk} ({rc.id}: S{rc.residual_severity} P{rc.residual_probability})"


def _status_text(r: HazardRisk) -> str:
    status = r.status
    if status.endswith("NOT JUSTIFIED") or status == "no risk control":
        status = f"**{status}**"
    if r.exceeding_controls:
        ids = ", ".join(rc.id for rc in r.exceeding_controls)
        status += f"; **residual above initial: {ids}**"
    return status


def risk_blocks(risks: list[HazardRisk], threshold: int, level: int = 1) -> list[list[str]]:
    """The risk report as Markdown blocks, the title at heading ``level``."""
    unplaced = [r.hazard.id for r in risks if r.residual_control is None]
    summary = [
        ("hazards", len(risks)),
        ("initial risk above the threshold", sum(r.hazard.initial_risk > threshold for r in risks)),
        (
            "residual risk above the threshold",
            sum((r.residual_risk or 0) > threshold for r in risks),
        ),
        (
            "residual risk above the threshold without a justification",
            sum(r.status.endswith("NOT JUSTIFIED") for r in risks),
        ),
        ("hazards without a risk control", len(unplaced)),
        (
            "controls with residual risk above initial risk",
            sum(len(r.exceeding_controls) for r in risks),
        ),
    ]
    residual_note = (
        f"Not placed (no risk control): {', '.join(unplaced)}."
        if unplaced
        else "Every hazard has at least one risk control."
    )
    return [
        [heading(level, "Risk matrix")],
        [
            "Risk is severity (S) times probability (P), each from 1 to 5. The acceptability"
            f" threshold from `qms.toml` is {threshold}; risks above it are in bold. A hazard's"
            " residual risk is the lowest residual risk among its risk controls, placed at that"
            " control's residual severity and probability.",
        ],
        [heading(level + 1, "Summary")],
        table(("Measure", "Count"), summary),
        [heading(level + 1, "Initial risk")],
        grid(initial_placements(risks), threshold),
        [heading(level + 1, "Residual risk")],
        grid(residual_placements(risks), threshold),
        [residual_note],
        [heading(level + 1, "Hazards")],
        table(
            (
                "Hazard",
                "Hazardous situation",
                "Harm",
                "S",
                "P",
                "Initial",
                "Controls",
                "Residual",
                "Status",
            ),
            (
                (
                    r.hazard.id,
                    r.hazard.hazardous_situation,
                    r.hazard.harm,
                    r.hazard.severity,
                    r.hazard.probability,
                    r.hazard.initial_risk,
                    ", ".join(rc.id for rc in r.controls) or "**MISSING**",
                    _residual_text(r),
                    _status_text(r),
                )
                for r in risks
            ),
        ),
    ]


def render_risk(project: Project, graph: RefGraph | None = None) -> str:
    threshold = project.config.acceptability_threshold
    return join(risk_blocks(assess(project, graph), threshold))
