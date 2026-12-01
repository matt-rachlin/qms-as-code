from __future__ import annotations

import datetime as dt
import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from qms import cli
from qms.changetimes import ChangeTimes, FixedChangeTimes
from qms.diagnostics import Diagnostic, Severity
from qms.loader import load_project
from qms.models import Kind
from qms.output import format_github, format_text
from qms.rules import check
from qms.scaffold import new_record, next_id, target_dir
from tests.support import EXAMPLES, FIXTURE_CHANGED, MINIMAL, minimal_records

runner = CliRunner()


@pytest.fixture
def fixed_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    def clock(_: Path, __: str = "git") -> ChangeTimes:
        return FixedChangeTimes(default=FIXTURE_CHANGED)

    monkeypatch.setattr(cli, "change_times_for", clock)


def test_check_example_passes() -> None:
    result = runner.invoke(cli.app, ["check", str(EXAMPLES / "halcyon-1")])
    assert result.exit_code == 0, result.output
    assert "no findings" in result.output


def test_check_broken_example_fails_with_text() -> None:
    result = runner.invoke(cli.app, ["check", str(EXAMPLES / "halcyon-1-broken")])
    assert result.exit_code == 1
    for n in range(12):
        assert f" R{n:03d} error: " in result.output
    assert result.output.strip().endswith("12 error(s), 0 warning(s) in 44 record(s)")


def test_check_json() -> None:
    result = runner.invoke(cli.app, ["check", "-f", "json", str(EXAMPLES / "halcyon-1-broken")])
    assert result.exit_code == 1
    payload = json.loads(result.output)
    assert payload["errors"] == 12
    assert payload["records"] == 44
    assert {d["rule"] for d in payload["diagnostics"]} == {f"R{n:03d}" for n in range(12)}
    assert all(
        set(d) == {"rule", "severity", "record", "path", "message"} for d in payload["diagnostics"]
    )


def test_check_github() -> None:
    result = runner.invoke(
        cli.app, ["check", "--format", "github", str(EXAMPLES / "halcyon-1-broken")]
    )
    assert result.exit_code == 1
    lines = result.output.strip().splitlines()
    assert sum(line.startswith("::error file=") for line in lines) == 12
    assert "title=qms R004::REQ-008 has no test verifying it" in result.output


def test_check_minimal_fixture(fixed_clock: None) -> None:
    result = runner.invoke(cli.app, ["check", str(MINIMAL)])
    assert result.exit_code == 0, result.output


def test_check_default_path_is_cwd(fixed_clock: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(MINIMAL)
    assert runner.invoke(cli.app, ["check"]).exit_code == 0


def test_check_missing_directory(tmp_path: Path) -> None:
    result = runner.invoke(cli.app, ["check", str(tmp_path / "nope")])
    assert result.exit_code == 2


def test_version_and_help() -> None:
    assert runner.invoke(cli.app, ["--version"]).output.startswith("qms ")
    assert runner.invoke(cli.app, []).exit_code in (0, 2)


def test_default_change_times_use_git() -> None:
    from qms.changetimes import GitChangeTimes

    assert isinstance(cli.change_times_for(MINIMAL), GitChangeTimes)


# --- output ---------------------------------------------------------------------------------


def test_github_escapes_special_characters() -> None:
    diag = Diagnostic("R002", Severity.ERROR, "a%b\nc", Path("x,y:z.yaml"), "UN-001")
    out = format_github([diag], 1)
    assert "file=x%2Cy%3Az.yaml" in out
    assert "::a%25b%0Ac" in out


def test_github_without_path() -> None:
    out = format_github([Diagnostic("R000", Severity.WARNING, "m")], 0)
    assert out.splitlines()[0] == "::warning title=qms R000::m"


def test_text_counts_warnings() -> None:
    out = format_text([Diagnostic("R000", Severity.WARNING, "m")], 3)
    assert out.splitlines() == ["-: R000 warning: m", "0 error(s), 1 warning(s) in 3 record(s)"]


# --- new ------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", list(Kind))
def test_new_writes_a_loadable_record(tmp_path: Path, kind: Kind) -> None:
    path = new_record(tmp_path, kind, today=dt.date(2026, 12, 1))
    project = load_project(tmp_path)
    assert project.load_diagnostics == []
    assert path.stem in project.records
    assert project.records[path.stem].KIND is kind


def test_new_uses_next_free_id_and_existing_folder(tmp_path: Path) -> None:
    shutil.copytree(MINIMAL, tmp_path / "p")
    root = tmp_path / "p"
    assert next_id(root, Kind.REQUIREMENT) == "REQ-003"
    assert target_dir(root, Kind.REQUIREMENT) == root / "requirements"
    assert next_id(root, Kind.SOUP) == "SOUP-002"
    result = runner.invoke(cli.app, ["new", "requirement", str(root)])
    assert result.exit_code == 0, result.output
    assert Path(result.output.strip()) == root / "requirements" / "REQ-003.yaml"
    assert next_id(root, Kind.REQUIREMENT) == "REQ-004"


def test_new_in_empty_project_uses_default_folder(tmp_path: Path) -> None:
    path = new_record(tmp_path, Kind.DESIGN_REVIEW)
    assert path == tmp_path / "design_reviews" / "DR-001.yaml"


def test_new_rejects_unknown_kind(tmp_path: Path) -> None:
    result = runner.invoke(cli.app, ["new", "widget", str(tmp_path)])
    assert result.exit_code == 2


def test_new_missing_directory(tmp_path: Path) -> None:
    assert runner.invoke(cli.app, ["new", "test", str(tmp_path / "nope")]).exit_code == 2


def test_new_record_makes_project_fail_until_filled(tmp_path: Path) -> None:
    shutil.copytree(MINIMAL, tmp_path / "p")
    root = tmp_path / "p"
    new_record(root, Kind.USER_NEED)
    diags = check(load_project(root), FixedChangeTimes(default=FIXTURE_CHANGED))
    assert {d.rule for d in diags} == {"R003", "R011"}
    assert minimal_records()  # fixture itself untouched
