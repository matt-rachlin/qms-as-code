"""Large derivation graphs: a 3000-deep chain and a 12-layer diamond.

The matrix finds each requirement's shortest chain to a user need by breadth-first search, and
cycle detection walks the graph with an explicit stack, so neither enumerates paths nor recurses
once per level. Each case must finish well inside the time limit below.
"""

from __future__ import annotations

import time
from typing import Any

from qms.dot import render_dot
from qms.graph import RefGraph
from qms.matrix import build_matrix, render_markdown, user_need_roots
from qms.models import Requirement
from qms.risk import render_risk
from tests.support import Records, project_from, rules_fired, run

LIMIT_SECONDS = 5.0
DEPTH = 3000
LAYERS = 12
WIDTH = 4


def _req(rid: str, derives: list[str]) -> dict[str, Any]:
    return {"id": rid, "text": f"requirement {rid}", "kind": "functional", "derives_from": derives}


def _with_test_and_result(recs: Records) -> Records:
    reqs = sorted(k for k in recs if k.startswith("REQ-"))
    recs["TST-001"] = {
        "id": "TST-001",
        "text": "covers every requirement",
        "level": "system",
        "verifies": reqs,
        "protocol_ref": "PROT-001",
    }
    recs["TST-002"] = {
        "id": "TST-002",
        "text": "validates the user need",
        "level": "validation",
        "verifies": ["UN-001"],
        "protocol_ref": "PROT-002",
    }
    for n in (1, 2):
        recs[f"RES-00{n}"] = {
            "id": f"RES-00{n}",
            "test": f"TST-00{n}",
            "outcome": "pass",
            "date": "2026-06-01",
            "executed_by": "fictional tester",
            "evidence_ref": f"evidence/RES-00{n}.pdf",
            "software_version": "1.0.0",
        }
    return recs


def chain() -> Records:
    recs: Records = {"UN-001": {"id": "UN-001", "text": "need", "source": "fictional"}}
    previous = "UN-001"
    for n in range(1, DEPTH + 1):
        rid = f"REQ-{n:04d}"
        recs[rid] = _req(rid, [previous])
        previous = rid
    return _with_test_and_result(recs)


def diamond() -> Records:
    recs: Records = {"UN-001": {"id": "UN-001", "text": "need", "source": "fictional"}}
    above = ["UN-001"]
    for layer in range(1, LAYERS + 1):
        here = [f"REQ-{layer:02d}{k}" for k in range(1, WIDTH + 1)]
        for rid in here:
            recs[rid] = _req(rid, list(reversed(above)))
        above = here
    return _with_test_and_result(recs)


def _timed_everything(recs: Records) -> tuple[float, str]:
    start = time.perf_counter()
    assert run(recs) == []
    project = project_from(recs)
    md = render_markdown(build_matrix(project))
    render_risk(project)
    render_dot(project)
    return time.perf_counter() - start, md


def test_deep_chain_is_fast_and_exact() -> None:
    recs = chain()
    elapsed, md = _timed_everything(recs)
    assert elapsed < LIMIT_SECONDS, f"{elapsed:.2f} s"
    graph = RefGraph.build(project_from(recs))
    last = graph.records[f"REQ-{DEPTH:04d}"]
    assert isinstance(last, Requirement)
    via = user_need_roots(graph, last)["UN-001"]
    assert via == tuple(f"REQ-{n:04d}" for n in range(1, DEPTH))
    assert f"| UN-001 | REQ-{DEPTH:04d} | REQ-0001 -> REQ-0002 -> " in md


def test_wide_diamond_is_fast_and_picks_the_first_shortest_chain() -> None:
    recs = diamond()
    elapsed, _ = _timed_everything(recs)
    assert elapsed < LIMIT_SECONDS, f"{elapsed:.2f} s"
    graph = RefGraph.build(project_from(recs))
    bottom = graph.records[f"REQ-{LAYERS:02d}{WIDTH}"]
    assert isinstance(bottom, Requirement)
    assert user_need_roots(graph, bottom) == {
        "UN-001": tuple(f"REQ-{layer:02d}1" for layer in range(1, LAYERS))
    }


def test_deep_cycle_is_found_without_recursion() -> None:
    recs = chain()
    recs["REQ-0001"]["derives_from"].append(f"REQ-{DEPTH:04d}")
    start = time.perf_counter()
    diags = run(recs)
    assert time.perf_counter() - start < LIMIT_SECONDS
    assert rules_fired(diags) == {"R011"}
    [cycle] = [d for d in diags if "cycle" in d.message]
    # The cycle follows derives_from: REQ-0001 derives from the deepest, which derives from the
    # one above it, and so on back to REQ-0001.
    assert cycle.message.startswith(f"derivation cycle: REQ-0001 -> REQ-{DEPTH:04d} -> ")
    assert cycle.message.endswith("REQ-0003 -> REQ-0002 -> REQ-0001")
