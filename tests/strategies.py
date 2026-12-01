"""Hypothesis strategy for random valid projects.

``valid_projects(lean=False)`` explores rich shapes: shared risk controls, several results per
test with older failures, requirements deriving from requirements, SOUP and design reviews.

``valid_projects(lean=True)`` builds projects in which every record of the trace kinds is load
bearing: one result per test, and each hazard's risk controls are its own. The deletion property
is stated over lean projects; see ``test_properties.py``.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from hypothesis import strategies as st

from tests.support import Records

THRESHOLD = 6
BASE_DAY = dt.date(2026, 2, 1)
REQ_KINDS = ["functional", "performance", "safety", "software"]
LEVELS = ["unit", "integration", "system", "validation"]
PAIRS = [(s, p) for s in range(1, 6) for p in range(1, 6)]


def _id(prefix: str, n: int) -> str:
    return f"{prefix}-{n:03d}"


@st.composite
def valid_projects(draw: st.DrawFn, lean: bool = False) -> Records:
    recs: Records = {}

    # User needs and requirements. The first len(uns) requirements cover one need each.
    uns = [_id("UN", i + 1) for i in range(draw(st.integers(1, 3)))]
    for un in uns:
        recs[un] = {"id": un, "text": f"need {un}", "source": "fictional"}
    n_req = draw(st.integers(len(uns), len(uns) + 3))
    reqs = [_id("REQ", i + 1) for i in range(n_req)]
    for i, rid in enumerate(reqs):
        if i < len(uns):
            derives = [uns[i]]
        else:
            derives = draw(
                st.lists(st.sampled_from(uns + reqs[:i]), min_size=1, max_size=3, unique=True)
            )
        kind = draw(st.sampled_from(REQ_KINDS))
        rec: dict[str, Any] = {
            "id": rid,
            "text": f"requirement {rid}",
            "kind": kind,
            "derives_from": derives,
        }
        # A software requirement must carry a class; the others may.
        classes: list[str | None] = ["A", "B", "C"] if kind == "software" else [None, "A", "B", "C"]
        sclass = draw(st.sampled_from(classes))
        if sclass is not None:
            rec["software_class"] = sclass
        recs[rid] = rec

    # Hazards and risk controls.
    rcs: list[str] = []
    rc_bound: dict[str, int] = {}  # residual risk of each control
    for h in range(draw(st.integers(0, 3))):
        hid = _id("HAZ", h + 1)
        sev, prob = draw(st.sampled_from(PAIRS))
        initial = sev * prob
        controls: list[str] = []
        for _ in range(draw(st.integers(1, 2))):
            rcid = _id("RC", len(rcs) + 1)
            rs, rp = draw(st.sampled_from([p for p in PAIRS if p[0] * p[1] <= initial]))
            recs[rcid] = {
                "id": rcid,
                "text": f"control {rcid}",
                "kind": draw(st.sampled_from(["inherent", "protective", "information"])),
                "implemented_by": draw(
                    st.lists(st.sampled_from(reqs), min_size=1, max_size=2, unique=True)
                ),
                "residual_severity": rs,
                "residual_probability": rp,
            }
            rcs.append(rcid)
            rc_bound[rcid] = rs * rp
            controls.append(rcid)
        if not lean:
            shareable = [r for r in rcs if r not in controls and rc_bound[r] <= initial]
            if shareable:
                controls += draw(st.lists(st.sampled_from(shareable), max_size=2, unique=True))
        hazard: dict[str, Any] = {
            "id": hid,
            "hazardous_situation": f"situation {hid}",
            "harm": "fictional harm",
            "severity": sev,
            "probability": prob,
            "controls": controls,
        }
        residual = min(rc_bound[c] for c in controls)
        if residual > THRESHOLD or (not lean and draw(st.booleans())):
            hazard["benefit_risk_justification"] = "fictional justification"
        recs[hid] = hazard
    hazards = [k for k in recs if k.startswith("HAZ-")]

    # Tests: each requirement gets one test per needed level; controls ride along at random.
    tests: list[str] = []
    for rid in reqs:
        if recs[rid].get("software_class") == "C":
            levels = ["system", "integration"]
        else:
            levels = [draw(st.sampled_from(LEVELS))]
        for level in levels:
            tid = _id("TST", len(tests) + 1)
            verifies = [rid]
            if rcs:
                verifies += draw(st.lists(st.sampled_from(rcs), max_size=2, unique=True))
            recs[tid] = {
                "id": tid,
                "text": f"test {tid}",
                "level": level,
                "verifies": verifies,
                "protocol_ref": f"PROT-{tid}",
            }
            tests.append(tid)

    # Each user need gets its own validation-level test (R015).
    for un in uns:
        tid = _id("TST", len(tests) + 1)
        recs[tid] = {
            "id": tid,
            "text": f"validation of {un}",
            "level": "validation",
            "verifies": [un],
            "protocol_ref": f"PROT-{tid}",
        }
        tests.append(tid)

    # Results: ids increase with date inside each test, so the last one is the latest.
    n_res = 0
    for tid in tests:
        count = 1 if lean else draw(st.integers(1, 3))
        offsets = sorted(draw(st.lists(st.integers(0, 60), min_size=count, max_size=count)))
        for j, off in enumerate(offsets):
            n_res += 1
            resid = _id("RES", n_res)
            last = j == count - 1
            recs[resid] = {
                "id": resid,
                "test": tid,
                "outcome": "pass" if last else draw(st.sampled_from(["pass", "fail", "blocked"])),
                "date": BASE_DAY + dt.timedelta(days=off),
                "executed_by": "fictional tester",
                "evidence_ref": f"evidence/{resid}.pdf",
                "software_version": "1.0.0",
            }

    # SOUP (needs a hazard to reference, else it would be an orphan) and design reviews.
    if hazards:
        for s in range(draw(st.integers(0, 2))):
            sid = _id("SOUP", s + 1)
            recs[sid] = {
                "id": sid,
                "name": f"lib{s}",
                "version": "1.0",
                "anomaly_list_reviewed": True,
                "hazards": draw(
                    st.lists(st.sampled_from(hazards), min_size=1, max_size=2, unique=True)
                ),
            }
    existing = sorted(recs)
    for d in range(draw(st.integers(0, 2))):
        did = _id("DR", d + 1)
        recs[did] = {
            "id": did,
            "phase": "design input",
            "date": BASE_DAY,
            "attendees": ["fictional reviewer"],
            "items_reviewed": draw(
                st.lists(st.sampled_from(existing), min_size=1, max_size=4, unique=True)
            ),
            "open_actions": [],
        }
    return recs
