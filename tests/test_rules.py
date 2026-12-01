"""Every rule has a passing fixture (the minimal project) and at least one failing fixture.

Each failing fixture is the minimal project with one targeted change, and the test asserts the
exact set of rules that fire, so a change that trips a neighbouring rule is caught too.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from qms.diagnostics import Severity
from qms.loader import Config
from qms.rules import ALL_RULE_IDS, RULES, RULES_BY_ID
from tests.support import MINIMAL, minimal_records, rules_fired, run, run_dir


def test_minimal_fixture_passes_every_rule() -> None:
    assert run(minimal_records()) == []


def test_minimal_fixture_on_disk_passes() -> None:
    assert run_dir(MINIMAL) == []


def test_rule_registry_is_complete_and_ordered() -> None:
    assert [r.id for r in RULES] == [f"R{n:03d}" for n in range(1, len(RULES) + 1)]
    assert ALL_RULE_IDS[0] == "R000"
    assert all(r.summary for r in RULES)


# --- R000: load problems -------------------------------------------------------------------


def test_r000_schema_error_is_reported() -> None:
    diags = run(minimal_records(), extra=[("UN-002.yaml", {"id": "UN-002", "text": ""})])
    assert rules_fired(diags) == {"R000"}
    assert "UN-002" in diags[0].message


@pytest.mark.parametrize(
    "data",
    [
        ["not", "a", "mapping"],
        {"text": "no id"},
        {"id": "XYZ-001", "text": "unknown prefix"},
        {"id": "REQ-1", "text": "too few digits", "kind": "functional"},
        {"id": "UN-002", "text": "t", "source": "s", "surprise": 1},
    ],
)
def test_r000_bad_documents(data: Any) -> None:
    assert rules_fired(run(minimal_records(), extra=[("odd.yaml", data)])) == {"R000"}


# --- R001 -----------------------------------------------------------------------------------


def test_r001_duplicate_id() -> None:
    recs = minimal_records()
    diags = run(recs, extra=[("other/UN-001.yaml", recs["UN-001"])])
    assert rules_fired(diags) == {"R001"}
    assert "duplicate" in diags[0].message


def test_r001_file_name_must_match_id() -> None:
    recs = minimal_records()
    un = recs.pop("UN-001")
    diags = run(recs, extra=[("UN-1.yaml", un)])
    assert rules_fired(diags) == {"R001"}
    assert "does not match" in diags[0].message


# --- R002 -----------------------------------------------------------------------------------


def test_r002_missing_target() -> None:
    recs = minimal_records()
    recs["DR-001"]["items_reviewed"].append("REQ-999")
    diags = run(recs)
    assert rules_fired(diags) == {"R002"}
    assert "does not exist" in diags[0].message


def test_r002_wrong_kind() -> None:
    recs = minimal_records()
    recs["TST-001"]["verifies"].append("HAZ-001")
    diags = run(recs)
    assert rules_fired(diags) == {"R002"}
    assert "must reference" in diags[0].message


def test_r002_only_a_validation_test_may_verify_a_user_need() -> None:
    recs = minimal_records()
    recs["TST-001"]["verifies"].append("UN-001")
    diags = run(recs)
    assert rules_fired(diags) == {"R002"}
    assert "only a validation-level test may verify a user need" in diags[0].message


def test_r002_requirement_may_derive_from_requirement() -> None:
    recs = minimal_records()
    recs["REQ-002"]["derives_from"].append("REQ-001")
    assert run(recs) == []


# --- R003 -----------------------------------------------------------------------------------


def test_r003_user_need_without_requirement() -> None:
    recs = minimal_records()
    recs["UN-002"] = {"id": "UN-002", "text": "A need", "source": "Interview"}
    recs["TST-010"]["verifies"].append("UN-002")  # validated, and so not an orphan
    assert rules_fired(run(recs)) == {"R003"}


# --- R004 -----------------------------------------------------------------------------------


def test_r004_requirement_without_test() -> None:
    recs = minimal_records()
    recs["REQ-003"] = {
        "id": "REQ-003",
        "text": "Untested",
        "kind": "performance",
        "derives_from": ["UN-001"],
    }
    assert rules_fired(run(recs)) == {"R004"}


# --- R005 -----------------------------------------------------------------------------------


def test_r005_hazard_without_control() -> None:
    recs = minimal_records()
    recs["HAZ-002"] = {
        "id": "HAZ-002",
        "hazardous_situation": "s",
        "harm": "h",
        "severity": 2,
        "probability": 2,
        "controls": [],
    }
    recs["SOUP-001"]["hazards"].append("HAZ-002")
    assert rules_fired(run(recs)) == {"R005"}


def test_r005_control_not_implemented() -> None:
    recs = minimal_records()
    recs["RC-001"]["implemented_by"] = []
    diags = run(recs)
    assert rules_fired(diags) == {"R005"}
    assert "not implemented" in diags[0].message


def test_r005_control_without_hazard() -> None:
    recs = minimal_records()
    recs["RC-002"] = {
        "id": "RC-002",
        "text": "Spare",
        "kind": "information",
        "implemented_by": ["REQ-001"],
        "residual_severity": 1,
        "residual_probability": 1,
    }
    diags = run(recs)
    assert rules_fired(diags) == {"R005"}
    assert "does not control" in diags[0].message


# --- R006 -----------------------------------------------------------------------------------


def test_r006_latest_result_fails() -> None:
    recs = minimal_records()
    recs["RES-001"]["outcome"] = "fail"
    assert rules_fired(run(recs)) == {"R006"}


def test_r006_test_without_result() -> None:
    recs = minimal_records()
    recs["TST-004"] = {
        "id": "TST-004",
        "text": "t",
        "level": "unit",
        "verifies": ["REQ-001"],
        "protocol_ref": "P",
    }
    assert rules_fired(run(recs)) == {"R006"}


def test_r006_only_the_latest_result_counts() -> None:
    recs = minimal_records()
    later = dict(recs["RES-001"], id="RES-004", outcome="blocked", date=dt.date(2026, 6, 20))
    recs["RES-004"] = later
    assert rules_fired(run(recs)) == {"R006"}
    recs["RES-005"] = dict(later, id="RES-005", outcome="pass", date=dt.date(2026, 6, 21))
    assert run(recs) == []


def test_r006_same_day_results_order_by_id() -> None:
    recs = minimal_records()
    recs["RES-004"] = dict(recs["RES-001"], id="RES-004", outcome="fail")
    assert rules_fired(run(recs)) == {"R006"}


# --- R007 -----------------------------------------------------------------------------------


def test_r007_requirement_changed_after_its_results() -> None:
    diags = run(minimal_records(), changes={"REQ-001": dt.datetime(2026, 7, 1, tzinfo=dt.UTC)})
    assert rules_fired(diags) == {"R007"}
    assert diags[0].record_id == "REQ-001"


def test_r007_control_changed_after_its_results() -> None:
    diags = run(minimal_records(), changes={"RC-001": dt.datetime(2026, 7, 1, tzinfo=dt.UTC)})
    assert [d.record_id for d in diags] == ["RC-001"]


def test_r007_control_verified_through_its_requirement_goes_stale() -> None:
    recs = minimal_records()
    recs["TST-002"]["verifies"] = ["REQ-002"]  # RC-001 is now verified only through REQ-002
    assert run(recs) == []
    diags = run(recs, changes={"RC-001": dt.datetime(2026, 7, 1, tzinfo=dt.UTC)})
    assert [(d.rule, d.record_id) for d in diags] == [("R007", "RC-001")]
    assert "TST-002 on 2026-06-02" in diags[0].message


def test_r007_user_need_changed_after_its_validation() -> None:
    diags = run(minimal_records(), changes={"UN-001": dt.datetime(2026, 7, 1, tzinfo=dt.UTC)})
    assert [(d.rule, d.record_id) for d in diags] == [("R007", "UN-001")]


def test_r007_one_fresh_result_is_enough() -> None:
    recs = minimal_records()
    recs["RES-003"]["date"] = dt.date(2026, 7, 2)
    diags = run(recs, changes={"REQ-002": dt.datetime(2026, 7, 1, tzinfo=dt.UTC)})
    assert diags == []


def test_r007_same_day_is_not_stale() -> None:
    diags = run(minimal_records(), changes={"REQ-001": dt.datetime(2026, 6, 1, 23, tzinfo=dt.UTC)})
    assert diags == []


def test_r007_unknown_change_time_is_not_stale() -> None:
    from qms.changetimes import FixedChangeTimes
    from qms.rules import check
    from tests.support import project_from

    assert check(project_from(minimal_records()), FixedChangeTimes()) == []


# --- R008 -----------------------------------------------------------------------------------


def test_r008_residual_above_initial() -> None:
    recs = minimal_records()
    recs["HAZ-001"]["benefit_risk_justification"] = "Fictional justification"
    recs["RC-001"].update(residual_severity=5, residual_probability=3)  # 15 > 12
    diags = run(recs)
    assert rules_fired(diags) == {"R008"}
    assert "exceeds the initial risk" in diags[0].message


def test_r008_residual_above_threshold_needs_justification() -> None:
    recs = minimal_records()
    recs["RC-001"].update(residual_severity=4, residual_probability=2)  # 8 > 6
    diags = run(recs)
    assert rules_fired(diags) == {"R008"}
    assert "benefit_risk_justification" in diags[0].message
    recs["HAZ-001"]["benefit_risk_justification"] = "Fictional: benefit outweighs risk"
    assert run(recs) == []


def test_r008_threshold_comes_from_config() -> None:
    recs = minimal_records()
    recs["RC-001"].update(residual_severity=4, residual_probability=2)
    assert run(recs, config=Config(acceptability_threshold=8)) == []


# --- R009 -----------------------------------------------------------------------------------


def test_r009_class_c_needs_integration_test() -> None:
    recs = minimal_records()
    del recs["TST-003"], recs["RES-003"]
    diags = run(recs)
    assert rules_fired(diags) == {"R009"}
    assert "integration" in diags[0].message


def test_r009_class_c_needs_system_test() -> None:
    recs = minimal_records()
    recs["TST-002"]["level"] = "unit"
    diags = run(recs)
    assert rules_fired(diags) == {"R009"}
    assert "system" in diags[0].message


def test_r009_ignores_lower_classes() -> None:
    recs = minimal_records()
    recs["REQ-002"]["software_class"] = "B"
    del recs["TST-003"], recs["RES-003"]
    assert run(recs) == []


# --- R010 -----------------------------------------------------------------------------------


def test_r010_soup_not_reviewed() -> None:
    recs = minimal_records()
    recs["SOUP-001"]["anomaly_list_reviewed"] = False
    assert rules_fired(run(recs)) == {"R010"}


# --- R011 -----------------------------------------------------------------------------------


def test_r011_derivation_cycle() -> None:
    recs = minimal_records()
    recs["REQ-001"]["derives_from"].append("REQ-002")
    recs["REQ-002"]["derives_from"].append("REQ-001")
    diags = run(recs)
    assert rules_fired(diags) == {"R011"}
    assert "cycle" in diags[0].message
    assert len(diags) == 1


def test_r011_self_derivation_is_a_cycle() -> None:
    recs = minimal_records()
    recs["REQ-001"]["derives_from"].append("REQ-001")
    assert rules_fired(run(recs)) == {"R011"}


def test_r011_orphan() -> None:
    recs = minimal_records()
    recs["SOUP-002"] = {
        "id": "SOUP-002",
        "name": "libfictional",
        "version": "0.1",
        "anomaly_list_reviewed": True,
        "hazards": [],
    }
    diags = run(recs)
    assert rules_fired(diags) == {"R011"}
    assert "orphan" in diags[0].message


# --- R012 -----------------------------------------------------------------------------------

DAY = dt.date(2026, 6, 10)


def test_r012_result_dated_after_tomorrow() -> None:
    recs = minimal_records()
    recs["RES-003"]["date"] = DAY + dt.timedelta(days=2)
    diags = run(recs, today=DAY)
    assert rules_fired(diags) == {"R012"}
    assert diags[0].record_id == "RES-003"
    assert "2026-06-12" in diags[0].message


def test_r012_one_day_of_slack() -> None:
    recs = minimal_records()
    recs["RES-003"]["date"] = DAY + dt.timedelta(days=1)
    assert run(recs, today=DAY) == []


def test_r012_default_today_is_the_utc_date() -> None:
    from qms.changetimes import FixedChangeTimes
    from qms.rules import check
    from tests.support import project_from

    recs = minimal_records()
    recs["RES-003"]["date"] = dt.datetime.now(dt.UTC).date() + dt.timedelta(days=2)
    assert rules_fired(check(project_from(recs), FixedChangeTimes())) == {"R012"}


# --- R013 -----------------------------------------------------------------------------------


def test_r013_requirement_with_no_parent() -> None:
    recs = minimal_records()
    recs["REQ-001"]["derives_from"] = []
    diags = run(recs)
    assert rules_fired(diags) == {"R013"}
    assert diags[0].record_id == "REQ-001"


def test_r013_requirement_chain_that_never_reaches_a_user_need() -> None:
    recs = minimal_records()
    recs["REQ-001"]["derives_from"] = ["REQ-002"]
    recs["REQ-002"]["derives_from"] = ["REQ-001"]
    diags = run(recs)
    assert rules_fired(diags) == {"R011", "R013", "R003"}
    assert sorted(d.record_id or "" for d in diags if d.rule == "R013") == ["REQ-001", "REQ-002"]


def test_r013_derived_requirement_reaches_through_its_parent() -> None:
    recs = minimal_records()
    recs["REQ-002"]["derives_from"] = ["REQ-001"]
    assert run(recs) == []


# --- R014 -----------------------------------------------------------------------------------


def test_r014_control_verified_through_its_requirement() -> None:
    recs = minimal_records()
    recs["TST-002"]["verifies"] = ["REQ-002"]
    assert run(recs) == []


def test_r014_control_with_no_verification() -> None:
    recs = minimal_records()
    recs["TST-002"]["verifies"] = ["REQ-002"]
    recs["REQ-003"] = {
        "id": "REQ-003",
        "text": "Untested",
        "kind": "safety",
        "derives_from": ["UN-001"],
    }
    recs["RC-001"]["implemented_by"] = ["REQ-003"]
    diags = run(recs)
    assert rules_fired(diags) == {"R004", "R014"}
    [r014] = [d for d in diags if d.rule == "R014"]
    assert r014.record_id == "RC-001"


def test_r014_unimplemented_control_needs_its_own_test() -> None:
    recs = minimal_records()
    recs["RC-001"]["implemented_by"] = []
    assert rules_fired(run(recs)) == {"R005"}  # TST-002 verifies RC-001 directly
    recs["TST-002"]["verifies"] = ["REQ-002"]
    assert rules_fired(run(recs)) == {"R005", "R014"}


# --- R015 -----------------------------------------------------------------------------------


def test_r015_user_need_without_validation() -> None:
    recs = minimal_records()
    del recs["TST-010"], recs["RES-010"]
    diags = run(recs)
    assert rules_fired(diags) == {"R015"}
    assert diags[0].record_id == "UN-001"


def test_r015_validation_through_a_requirement_does_not_count() -> None:
    recs = minimal_records()
    recs["TST-010"]["verifies"] = ["REQ-001"]  # still validation level, but of a requirement
    assert rules_fired(run(recs)) == {"R015"}


# --- R016 -----------------------------------------------------------------------------------


def test_r016_placeholder_left_in_a_field() -> None:
    recs = minimal_records()
    recs["UN-001"]["source"] = "TODO where the need came from"
    diags = run(recs)
    assert [(d.rule, d.severity, d.record_id) for d in diags] == [
        ("R016", Severity.WARNING, "UN-001")
    ]
    assert "UN-001.source" in diags[0].message


def test_r016_placeholder_in_a_list() -> None:
    recs = minimal_records()
    recs["DR-001"]["attendees"].append("TODO")
    assert rules_fired(run(recs)) == {"R016"}


@pytest.mark.parametrize("text", ["Show the TODO list", "TODOS are fine", "todo, in lower case"])
def test_r016_only_a_leading_todo_word_counts(text: str) -> None:
    recs = minimal_records()
    recs["UN-001"]["text"] = text
    assert run(recs) == []


# --- coverage of the fixture matrix --------------------------------------------------------

FAILING_FIXTURES: dict[str, list[str]] = {
    "R000": ["test_r000_schema_error_is_reported", "test_r000_bad_documents"],
    "R001": ["test_r001_duplicate_id", "test_r001_file_name_must_match_id"],
    "R002": [
        "test_r002_missing_target",
        "test_r002_wrong_kind",
        "test_r002_only_a_validation_test_may_verify_a_user_need",
    ],
    "R003": ["test_r003_user_need_without_requirement"],
    "R004": ["test_r004_requirement_without_test"],
    "R005": [
        "test_r005_hazard_without_control",
        "test_r005_control_not_implemented",
        "test_r005_control_without_hazard",
    ],
    "R006": ["test_r006_latest_result_fails", "test_r006_test_without_result"],
    "R007": [
        "test_r007_requirement_changed_after_its_results",
        "test_r007_control_verified_through_its_requirement_goes_stale",
    ],
    "R008": ["test_r008_residual_above_initial"],
    "R009": ["test_r009_class_c_needs_integration_test"],
    "R010": ["test_r010_soup_not_reviewed"],
    "R011": ["test_r011_derivation_cycle", "test_r011_orphan"],
    "R012": ["test_r012_result_dated_after_tomorrow"],
    "R013": [
        "test_r013_requirement_with_no_parent",
        "test_r013_requirement_chain_that_never_reaches_a_user_need",
    ],
    "R014": ["test_r014_control_with_no_verification"],
    "R015": ["test_r015_user_need_without_validation"],
    "R016": ["test_r016_placeholder_left_in_a_field", "test_r016_placeholder_in_a_list"],
}


def test_every_rule_has_a_failing_fixture() -> None:
    assert set(FAILING_FIXTURES) == set(ALL_RULE_IDS)
    for names in FAILING_FIXTURES.values():
        for name in names:
            assert callable(globals()[name])


def test_rules_by_id_matches_list() -> None:
    assert list(RULES_BY_ID) == [r.id for r in RULES]
