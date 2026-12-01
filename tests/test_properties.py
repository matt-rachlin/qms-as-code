"""Property tests for the two invariants in the quality bar.

1. A randomly generated valid project never fails ``check``.
2. Deleting any one record from a valid project fails at least one rule.

Property 2 is stated over lean projects (one result per test, each hazard owns its controls)
and over every kind except SOUP and design reviews. No record references a SOUP item or a
design review, so removing one leaves nothing dangling and no rule can notice; in a rich
project an older result or a shared control is likewise redundant. The second test below shows
the weaker statement that does hold for rich projects: deleting any record that another record
references always fails.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from tests.strategies import valid_projects
from tests.support import Records, rules_fired, run, run_dir, write_records

UNDETECTABLE_PREFIXES = ("SOUP-", "DR-")


@settings(max_examples=150, deadline=None)
@given(valid_projects())
def test_random_valid_project_passes(recs: Records) -> None:
    assert run(recs) == []


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(valid_projects())
def test_random_valid_project_passes_from_disk(recs: Records) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        write_records(root, recs, toml="[risk]\nacceptability_threshold = 6\n")
        assert run_dir(root) == []


@settings(max_examples=150, deadline=None)
@given(valid_projects(lean=True), st.data())
def test_deleting_any_record_fails(recs: Records, data: st.DataObject) -> None:
    candidates = sorted(k for k in recs if not k.startswith(UNDETECTABLE_PREFIXES))
    victim = data.draw(st.sampled_from(candidates))
    remaining = {k: v for k, v in recs.items() if k != victim}
    assert rules_fired(run(remaining)), f"deleting {victim} went unnoticed"


@settings(max_examples=100, deadline=None)
@given(valid_projects(lean=True))
def test_deleting_each_record_fails_exhaustively(recs: Records) -> None:
    for victim in recs:
        if victim.startswith(UNDETECTABLE_PREFIXES):
            continue
        remaining = {k: v for k, v in recs.items() if k != victim}
        assert run(remaining), f"deleting {victim} went unnoticed"


@settings(max_examples=100, deadline=None)
@given(valid_projects(), st.data())
def test_deleting_a_referenced_record_fails(recs: Records, data: st.DataObject) -> None:
    referenced = set()
    for rec in recs.values():
        for key in (
            "derives_from",
            "controls",
            "implemented_by",
            "verifies",
            "hazards",
            "items_reviewed",
        ):
            referenced.update(rec.get(key, []))
        if "test" in rec:
            referenced.add(rec["test"])
    victim = data.draw(st.sampled_from(sorted(referenced)))
    remaining = {k: v for k, v in recs.items() if k != victim}
    assert "R002" in rules_fired(run(remaining))
