from __future__ import annotations

from pathlib import Path

import pytest

from qms.graph import RefGraph
from qms.loader import Config, load_project, safe_load
from qms.models import Hazard, RiskControl, model_for_id
from tests.support import MINIMAL, minimal_records, rules_fired, run, run_dir, write_records


def test_loads_every_fixture_record() -> None:
    project = load_project(MINIMAL)
    assert project.load_diagnostics == []
    assert len(project.entries) == 15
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


# --- hardening: keys, suffixes, empty projects, skipped and linked files, types ------------


@pytest.mark.parametrize(
    "text",
    [
        "id: UN-009\n? [a, b]\n: 1\n",
        "id: UN-009\n{x: 1}: 2\n",
    ],
)
def test_unhashable_yaml_key_is_r000(tmp_path: Path, text: str) -> None:
    write_records(tmp_path, minimal_records())
    (tmp_path / "UN-009.yaml").write_text(text, encoding="utf-8")
    diags = run_dir(tmp_path)
    assert rules_fired(diags) == {"R000"}
    assert "unhashable key" in diags[0].message


@pytest.mark.parametrize("suffix", [".YAML", ".Yml", ".yAmL"])
def test_suffix_is_case_insensitive(tmp_path: Path, suffix: str) -> None:
    recs = minimal_records()
    un = recs.pop("UN-001")
    write_records(tmp_path, recs)
    (tmp_path / f"UN-001{suffix}").write_text(
        f"id: {un['id']}\ntext: {un['text']}\nsource: {un['source']}\n", encoding="utf-8"
    )
    assert run_dir(tmp_path) == []


def test_no_record_files_is_an_error(tmp_path: Path) -> None:
    (tmp_path / "qms.toml").write_text("[risk]\nacceptability_threshold = 6\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not a record\n", encoding="utf-8")
    diags = run_dir(tmp_path)
    assert rules_fired(diags) == {"R000"}
    assert "no record files" in diags[0].message


def test_skipped_files_are_listed(tmp_path: Path) -> None:
    write_records(tmp_path, minimal_records(), toml="[risk]\nacceptability_threshold = 6\n")
    (tmp_path / "README.md").write_text("# readme\n", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "UN-002.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / ".hidden.yaml").write_text("x: 1\n", encoding="utf-8")
    project = load_project(tmp_path)
    assert project.skipped == [tmp_path / "README.md", tmp_path / "sub" / "UN-002.json"]
    assert run_dir(tmp_path) == []


def test_symlinked_record_file_is_refused(tmp_path: Path) -> None:
    recs = minimal_records()
    un = recs.pop("UN-001")
    root = tmp_path / "proj"
    write_records(root, recs)
    target = tmp_path / "outside.yaml"
    target.write_text(
        f"id: {un['id']}\ntext: {un['text']}\nsource: {un['source']}\n", encoding="utf-8"
    )
    (root / "UN-001.yaml").symlink_to(target)
    diags = run_dir(root)
    assert "R000" in rules_fired(diags)
    assert any("symbolic link" in d.message for d in diags)
    assert "UN-001" not in load_project(root).records


@pytest.mark.parametrize(
    "toml",
    [
        "[risk]\nacceptability_threshold = 6\n[riks]\nx = 1\n",
        "[risk]\nacceptability_threshold = 6\nthreshold = 4\n",
        '[risk]\nstaleness_source = "off"\n',
        "top_level_key = 1\n",
        "[risk]\nacceptability_threshold = 6.0\n",
        "[risk]\nacceptability_threshold = true\n",
    ],
)
def test_unknown_or_mistyped_config_is_r000(tmp_path: Path, toml: str) -> None:
    write_records(tmp_path, minimal_records(), toml=toml)
    assert rules_fired(run_dir(tmp_path)) == {"R000"}


@pytest.mark.parametrize(
    ("rid", "field", "value"),
    [
        ("HAZ-001", "severity", 4.0),
        ("HAZ-001", "probability", True),
        ("HAZ-001", "severity", "4"),
        ("RC-001", "residual_severity", 1.0),
        ("SOUP-001", "anomaly_list_reviewed", "yes"),
        ("SOUP-001", "anomaly_list_reviewed", 1),
    ],
)
def test_bool_and_int_fields_are_strict(rid: str, field: str, value: object) -> None:
    recs = minimal_records()
    recs[rid][field] = value
    diags = run(recs)
    assert "R000" in rules_fired(diags)
    assert any(rid in d.message and field in d.message for d in diags)


def test_software_requirement_needs_a_class() -> None:
    recs = minimal_records()
    recs["REQ-001"]["kind"] = "software"
    diags = run(recs)
    assert rules_fired(diags) >= {"R000"}
    assert any("software_class" in d.message for d in diags if d.rule == "R000")
    recs["REQ-001"]["software_class"] = "A"
    assert run(recs) == []


def test_id_digits_are_ascii() -> None:
    arabic_indic = "".join(chr(0x0660 + d) for d in (0, 0, 1))
    full_width = "".join(chr(0xFF10 + d) for d in (0, 0, 1))
    assert model_for_id(f"REQ-{arabic_indic}") is None
    assert model_for_id(f"REQ-{full_width}") is None
    assert model_for_id("REQ-001") is not None
