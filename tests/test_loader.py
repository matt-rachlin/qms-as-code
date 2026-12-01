from __future__ import annotations

from pathlib import Path

import pytest

from qms.graph import RefGraph
from qms.loader import Config, load_project, safe_load
from qms.models import Hazard, RiskControl, model_for_id
from tests.support import MINIMAL, minimal_records, rules_fired, run_dir, write_records


def test_loads_every_fixture_record() -> None:
    project = load_project(MINIMAL)
    assert project.load_diagnostics == []
    assert len(project.entries) == 13
    assert project.config == Config(acceptability_threshold=6)
    haz = project.records["HAZ-001"]
    assert isinstance(haz, Hazard)
    assert haz.initial_risk == 12
    rc = project.records["RC-001"]
    assert isinstance(rc, RiskControl)
    assert rc.residual_risk == 4


def test_yaml_parse_error_is_r000(tmp_path: Path) -> None:
    write_records(tmp_path, minimal_records())
    (tmp_path / "UN-009.yaml").write_text("id: [unclosed\n", encoding="utf-8")
    diags = run_dir(tmp_path)
    assert rules_fired(diags) == {"R000"}
    assert "cannot parse YAML" in diags[0].message


def test_duplicate_yaml_key_is_refused(tmp_path: Path) -> None:
    write_records(tmp_path, minimal_records())
    (tmp_path / "UN-009.yaml").write_text(
        "id: UN-009\ntext: a\ntext: b\nsource: s\n", encoding="utf-8"
    )
    diags = run_dir(tmp_path)
    assert rules_fired(diags) == {"R000"}
    assert "duplicate key" in diags[0].message


def test_unsafe_yaml_tags_are_refused() -> None:
    with pytest.raises(Exception, match="could not determine a constructor"):
        safe_load("!!python/object/apply:os.system ['true']")


def test_invalid_config_is_r000(tmp_path: Path) -> None:
    write_records(tmp_path, minimal_records(), toml="[risk]\nacceptability_threshold = 99\n")
    assert rules_fired(run_dir(tmp_path)) == {"R000"}


def test_unparseable_config_is_r000(tmp_path: Path) -> None:
    write_records(tmp_path, minimal_records(), toml="[risk\n")
    assert rules_fired(run_dir(tmp_path)) == {"R000"}


def test_hidden_folders_are_skipped_and_yml_is_read(tmp_path: Path) -> None:
    recs = minimal_records()
    un = recs.pop("UN-001")
    write_records(tmp_path, recs)
    (tmp_path / "UN-001.yml").write_text(
        f"id: {un['id']}\ntext: {un['text']}\nsource: {un['source']}\n", encoding="utf-8"
    )
    hidden = tmp_path / ".git"
    hidden.mkdir()
    (hidden / "junk.yaml").write_text("not: a record\n", encoding="utf-8")
    assert run_dir(tmp_path) == []


def test_model_for_id() -> None:
    assert model_for_id("SOUP-001") is not None
    assert model_for_id("SOUP-01") is None
    assert model_for_id("XX-001") is None


def test_derivation_cycles_reported_once() -> None:
    from tests.support import project_from

    recs = minimal_records()
    recs["REQ-001"]["derives_from"].append("REQ-002")
    recs["REQ-002"]["derives_from"].append("REQ-001")
    graph = RefGraph.build(project_from(recs))
    assert graph.derivation_cycles() == [["REQ-001", "REQ-002", "REQ-001"]]
