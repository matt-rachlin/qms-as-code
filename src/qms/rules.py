"""The rules the checker enforces, R001 onwards (``RULES`` lists them in order).

Each rule is one function registered with its id, severity and a one-line summary. A rule yields
``Finding`` objects; the runner turns them into ``Diagnostic`` objects with the rule's id and
severity and the record's file path. Problems found while loading are rule R000.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from qms.changetimes import ChangeTimes, FixedChangeTimes
from qms.diagnostics import Diagnostic, Severity
from qms.graph import RefGraph
from qms.loader import LOAD_RULE, Project
from qms.models import (
    ALLOWED_TARGETS,
    Hazard,
    Kind,
    Record,
    Requirement,
    Result,
    RiskControl,
    Soup,
    Test,
    UserNeed,
)

PLACEHOLDER_RE = re.compile(r"^TODO\b")
"""R016: a text value that starts with the word TODO, as ``qms new`` writes them."""

FUTURE_SLACK = dt.timedelta(days=1)
"""R012 allows a result dated up to one day after the date of the check (UTC), for time zones."""


@dataclass(frozen=True)
class Finding:
    message: str
    record_id: str | None = None
    path: Path | None = None


@dataclass(frozen=True)
class Context:
    project: Project
    graph: RefGraph
    change_times: ChangeTimes
    today: dt.date
    """The date of the check, in UTC."""


RuleFn = Callable[[Context], Iterable[Finding]]


@dataclass(frozen=True)
class Rule:
    id: str
    severity: Severity
    summary: str
    fn: RuleFn

    def run(self, ctx: Context) -> list[Diagnostic]:
        paths = ctx.project.paths
        out = []
        for f in self.fn(ctx):
            path = f.path or (paths.get(f.record_id) if f.record_id else None)
            out.append(Diagnostic(self.id, self.severity, f.message, path, f.record_id))
        return out


RULES: list[Rule] = []


def rule(rule_id: str, severity: Severity, summary: str) -> Callable[[RuleFn], RuleFn]:
    """Register a rule function."""

    def wrap(fn: RuleFn) -> RuleFn:
        RULES.append(Rule(rule_id, severity, summary, fn))
        return fn

    return wrap


def _tests_verifying(ctx: Context, record_id: str) -> list[Test]:
    return ctx.graph.tests_verifying(record_id)


def _resolved[R: Record](ctx: Context, ids: Iterable[str], model: type[R]) -> list[R]:
    recs = (ctx.graph.records.get(i) for i in ids)
    return [r for r in recs if isinstance(r, model)]


@rule("R001", Severity.ERROR, "every record id is unique and its file name matches its id")
def r001_unique_ids(ctx: Context) -> Iterator[Finding]:
    first: dict[str, Path] = {}
    for path, rec in ctx.project.entries:
        if rec.id in first:
            yield Finding(f"duplicate id {rec.id} (first defined in {first[rec.id]})", rec.id, path)
        else:
            first[rec.id] = path
        if path.stem != rec.id:
            yield Finding(f"file name {path.name!r} does not match id {rec.id}", rec.id, path)


@rule("R002", Severity.ERROR, "every reference resolves to an existing record of the right kind")
def r002_references_resolve(ctx: Context) -> Iterator[Finding]:
    for edge in sorted(ctx.graph.edges):
        source = ctx.graph.records[edge.source]
        target_kind = ctx.graph.kind_of(edge.target)
        allowed = ALLOWED_TARGETS[(source.KIND, edge.field)]
        if target_kind is None:
            yield Finding(
                f"{edge.source}.{edge.field} references {edge.target}, which does not exist",
                edge.source,
            )
        elif target_kind not in allowed:
            names = ", ".join(sorted(k.value for k in allowed))
            yield Finding(
                f"{edge.source}.{edge.field} references {edge.target} ({target_kind.value});"
                f" it must reference: {names}",
                edge.source,
            )
        elif (
            target_kind is Kind.USER_NEED
            and isinstance(source, Test)
            and source.level != "validation"
        ):
            yield Finding(
                f"{edge.source}.{edge.field} references {edge.target} (user_need) from a"
                f" {source.level}-level test; only a validation-level test may verify a user need",
                edge.source,
            )


@rule("R003", Severity.ERROR, "every user_need has at least one requirement deriving from it")
def r003_user_need_has_requirement(ctx: Context) -> Iterator[Finding]:
    for un in ctx.project.of_type(UserNeed):
        if not any(isinstance(r, Requirement) for r in ctx.graph.referrers(un.id, "derives_from")):
            yield Finding(f"{un.id} has no requirement deriving from it", un.id)


@rule("R004", Severity.ERROR, "every requirement has at least one test verifying it")
def r004_requirement_has_test(ctx: Context) -> Iterator[Finding]:
    for req in ctx.project.of_type(Requirement):
        if not _tests_verifying(ctx, req.id):
            yield Finding(f"{req.id} has no test verifying it", req.id)


@rule(
    "R005",
    Severity.ERROR,
    "every hazard has a risk control; every risk control controls a hazard and is implemented"
    " by a requirement",
)
def r005_risk_controls(ctx: Context) -> Iterator[Finding]:
    for haz in ctx.project.of_type(Hazard):
        if not _resolved(ctx, haz.controls, RiskControl):
            yield Finding(f"{haz.id} has no risk control", haz.id)
    for rc in ctx.project.of_type(RiskControl):
        if not _resolved(ctx, rc.implemented_by, Requirement):
            yield Finding(f"{rc.id} is not implemented by any requirement", rc.id)
        if not any(isinstance(h, Hazard) for h in ctx.graph.referrers(rc.id, "controls")):
            yield Finding(f"{rc.id} does not control any hazard", rc.id)


@rule("R006", Severity.ERROR, "every test has a latest result, and that result passes")
def r006_latest_result_passes(ctx: Context) -> Iterator[Finding]:
    for test in ctx.project.of_type(Test):
        latest = ctx.graph.latest_result(test.id)
        if latest is None:
            yield Finding(f"{test.id} has no result", test.id)
        elif latest.outcome != "pass":
            yield Finding(
                f"{test.id} latest result {latest.id} ({latest.date}) is {latest.outcome}",
                test.id,
            )


@rule(
    "R007",
    Severity.ERROR,
    "a user need, requirement or control whose verifying tests' latest results all predate its"
    " last change is stale (a control counts the tests of the requirements that implement it)",
)
def r007_stale_verification(ctx: Context) -> Iterator[Finding]:
    targets: list[Record] = [
        *ctx.project.of_type(UserNeed),
        *ctx.project.of_type(Requirement),
        *ctx.project.of_type(RiskControl),
    ]
    paths = ctx.project.paths
    for rec in targets:
        latest = []
        for test in ctx.graph.verification(rec):
            res = ctx.graph.latest_result(test.id)
            if res is not None:
                latest.append((test.id, res.date))
        if not latest:
            continue  # unverified, not stale: R004 and R006 report that
        changed = ctx.change_times.changed_at(paths[rec.id])
        if changed is None:
            continue
        changed_day = changed.astimezone(dt.UTC).date()
        if all(day < changed_day for _, day in latest):
            evidence = ", ".join(f"{t} on {d}" for t, d in latest)
            yield Finding(
                f"{rec.id} changed on {changed_day}, after its latest test results"
                f" ({evidence}); verify it again",
                rec.id,
            )


@rule(
    "R008",
    Severity.ERROR,
    "residual risk does not exceed initial risk; residual risk above the acceptability threshold"
    " has a benefit-risk justification",
)
def r008_residual_risk(ctx: Context) -> Iterator[Finding]:
    threshold = ctx.project.config.acceptability_threshold
    for haz in ctx.project.of_type(Hazard):
        controls = _resolved(ctx, haz.controls, RiskControl)
        for rc in controls:
            if rc.residual_risk > haz.initial_risk:
                yield Finding(
                    f"{rc.id} residual risk {rc.residual_risk} exceeds the initial risk"
                    f" {haz.initial_risk} of {haz.id}",
                    rc.id,
                )
        if not controls:
            continue
        residual = min(rc.residual_risk for rc in controls)
        if residual > threshold and haz.benefit_risk_justification is None:
            yield Finding(
                f"{haz.id} residual risk {residual} is above the acceptability threshold"
                f" {threshold} and has no benefit_risk_justification",
                haz.id,
            )


@rule(
    "R009",
    Severity.ERROR,
    "a software_class C requirement has a system-level and an integration-level test",
)
def r009_class_c_tests(ctx: Context) -> Iterator[Finding]:
    for req in ctx.project.of_type(Requirement):
        if req.software_class != "C":
            continue
        levels = {t.level for t in _tests_verifying(ctx, req.id)}
        missing = [lvl for lvl in ("system", "integration") if lvl not in levels]
        if missing:
            yield Finding(
                f"{req.id} is software class C but has no {' or '.join(missing)}-level test",
                req.id,
            )


@rule("R010", Severity.ERROR, "every soup item has its anomaly list reviewed")
def r010_soup_reviewed(ctx: Context) -> Iterator[Finding]:
    for soup in ctx.project.of_type(Soup):
        if not soup.anomaly_list_reviewed:
            yield Finding(
                f"{soup.id} ({soup.name} {soup.version}) anomaly list not reviewed", soup.id
            )


@rule("R011", Severity.ERROR, "no cycles in derivation and no orphan records")
def r011_cycles_and_orphans(ctx: Context) -> Iterator[Finding]:
    for cycle in ctx.graph.derivation_cycles():
        yield Finding(f"derivation cycle: {' -> '.join(cycle)}", cycle[0])
    for rec_id in sorted(ctx.graph.records):
        has_in = any(e.source in ctx.graph.records for e in ctx.graph.incoming.get(rec_id, []))
        has_out = bool(ctx.graph.outgoing.get(rec_id))
        if not has_in and not has_out:
            yield Finding(
                f"{rec_id} is an orphan: nothing references it and it references nothing", rec_id
            )


@rule("R012", Severity.ERROR, "no result is dated after the day of the check (one day of slack)")
def r012_no_future_results(ctx: Context) -> Iterator[Finding]:
    latest_allowed = ctx.today + FUTURE_SLACK
    for res in ctx.project.of_type(Result):
        if res.date > latest_allowed:
            yield Finding(
                f"{res.id} is dated {res.date}, more than one day after the date of the check"
                " (UTC); a result records a run that has happened",
                res.id,
            )


@rule("R013", Severity.ERROR, "every requirement traces to a user need through derives_from")
def r013_requirement_reaches_user_need(ctx: Context) -> Iterator[Finding]:
    chains = ctx.graph.user_need_chains()
    for req in ctx.project.of_type(Requirement):
        if not chains.get(req.id):
            yield Finding(
                f"{req.id} does not trace to a user need: no chain of derives_from reaches one",
                req.id,
            )


@rule(
    "R014",
    Severity.ERROR,
    "every risk control is verified by a test, directly or through a requirement that implements"
    " it",
)
def r014_risk_control_verified(ctx: Context) -> Iterator[Finding]:
    for rc in ctx.project.of_type(RiskControl):
        if not ctx.graph.verification(rc):
            yield Finding(
                f"{rc.id} is not verified: no test verifies it and no requirement that"
                " implements it has a test",
                rc.id,
            )


@rule("R015", Severity.ERROR, "every user need is verified by at least one validation-level test")
def r015_user_need_validated(ctx: Context) -> Iterator[Finding]:
    for un in ctx.project.of_type(UserNeed):
        if not any(t.level == "validation" for t in _tests_verifying(ctx, un.id)):
            yield Finding(f"{un.id} has no validation-level test that names it in verifies", un.id)


def _placeholders(rec: Record) -> Iterator[tuple[str, str]]:
    for name in type(rec).model_fields:
        value = getattr(rec, name)
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, str) and PLACEHOLDER_RE.match(item):
                yield name, item


@rule("R016", Severity.WARNING, "no field still holds a TODO placeholder from qms new")
def r016_no_placeholders(ctx: Context) -> Iterator[Finding]:
    for path, rec in ctx.project.entries:
        for name, value in _placeholders(rec):
            yield Finding(
                f"{rec.id}.{name} is still a placeholder ({value!r}); fill it in", rec.id, path
            )


RULES_BY_ID: dict[str, Rule] = {r.id: r for r in RULES}
ALL_RULE_IDS: tuple[str, ...] = (LOAD_RULE, *RULES_BY_ID)


def check(
    project: Project, change_times: ChangeTimes | None = None, today: dt.date | None = None
) -> list[Diagnostic]:
    """Run every rule. Without ``change_times``, R007 sees no changes and reports nothing.
    ``today`` is the date of the check for R012; by default, today's date in UTC."""
    day = today or dt.datetime.now(dt.UTC).date()
    ctx = Context(project, RefGraph.build(project), change_times or FixedChangeTimes(), day)
    diags = list(project.load_diagnostics)
    for r in RULES:
        diags.extend(r.run(ctx))
    return diags


def has_errors(diags: Iterable[Diagnostic]) -> bool:
    return any(d.severity is Severity.ERROR for d in diags)


def count_by_rule(diags: Iterable[Diagnostic]) -> Counter[str]:
    return Counter(d.rule for d in diags)
