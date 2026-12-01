"""The report commands on the command line, and the checked-in example report.

The example report in ``docs/examples/`` must match what ``qms report`` produces now. When it
does not, regenerate it from the repository root with::

    uv run qms report examples/halcyon-1 --out docs/examples/halcyon-1-report.md
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from qms import cli
from qms.changetimes import records_commit
from tests.support import EXAMPLES, ROOT, minimal_records, write_records
from tests.test_changetimes import git

runner = CliRunner()

DOCS_REPORT = ROOT / "docs" / "examples" / "halcyon-1-report.md"
REGENERATE = "uv run qms report examples/halcyon-1 --out docs/examples/halcyon-1-report.md"


def test_checked_in_example_report_is_current() -> None:
    result = runner.invoke(cli.app, ["report", str(EXAMPLES / "halcyon-1")])
    assert result.exit_code == 0, result.output
    assert DOCS_REPORT.is_file(), f"missing {DOCS_REPORT}; run: {REGENERATE}"
    assert result.stdout == DOCS_REPORT.read_text(encoding="utf-8"), (
        f"docs/examples/halcyon-1-report.md is out of date; run: {REGENERATE}"
    )


@pytest.mark.parametrize(
    ("args", "starts"),
    [
        (["matrix"], "# Traceability matrix\n"),
        (["matrix", "--format", "csv"], "trace,user_need,requirement,"),
        (["risk"], "# Risk matrix\n"),
        (["graph"], "digraph qms {\n"),
        (["report", "--as-of", "2026-12-01"], "---\ngenerated_by: qms-as-code "),
    ],
)
def test_commands_print_to_stdout(args: list[str], starts: str) -> None:
    result = runner.invoke(cli.app, [*args, str(EXAMPLES / "halcyon-1-broken")])
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith(starts)


@pytest.mark.parametrize("command", ["matrix", "risk", "graph", "report"])
def test_out_writes_a_file(tmp_path: Path, command: str) -> None:
    out = tmp_path / "sub" / f"{command}.txt"
    result = runner.invoke(cli.app, [command, str(EXAMPLES / "halcyon-1"), "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert result.stdout == ""
    assert "wrote " in result.stderr
    printed = runner.invoke(cli.app, [command, str(EXAMPLES / "halcyon-1")]).stdout
    assert out.read_text(encoding="utf-8") == printed


@pytest.mark.parametrize("command", ["matrix", "risk", "graph", "report"])
def test_missing_directory(tmp_path: Path, command: str) -> None:
    assert runner.invoke(cli.app, [command, str(tmp_path / "nope")]).exit_code == 2


def test_report_rejects_a_bad_date() -> None:
    result = runner.invoke(cli.app, ["report", str(EXAMPLES / "halcyon-1"), "--as-of", "Dec 1"])
    assert result.exit_code == 2
    assert "YYYY-MM-DD" in result.stderr


def test_report_shows_as_of_and_no_other_date() -> None:
    result = runner.invoke(
        cli.app, ["report", str(EXAMPLES / "halcyon-1"), "--as-of", "2027-01-02"]
    )
    assert "| As of | 2027-01-02 |" in result.stdout
    plain = runner.invoke(cli.app, ["report", str(EXAMPLES / "halcyon-1")]).stdout
    assert "As of" not in plain


def test_report_uses_the_staleness_source(tmp_path: Path) -> None:
    root = tmp_path / "broken"
    shutil.copytree(EXAMPLES / "halcyon-1-broken", root)
    toml = (root / "qms.toml").read_text(encoding="utf-8")
    (root / "qms.toml").write_text(toml + '\n[staleness]\nsource = "off"\n', encoding="utf-8")
    text = runner.invoke(cli.app, ["report", str(root)]).stdout
    assert "| Staleness source (R007) | off |" in text
    assert "| Check result | FAIL: 11 error(s), 0 warning(s) |" in text


# --- records_commit --------------------------------------------------------------------------


@pytest.fixture
def needs_git() -> None:
    if shutil.which("git") is None:
        pytest.skip("git not installed")


def test_records_commit_outside_git(tmp_path: Path, needs_git: None) -> None:
    assert records_commit(tmp_path) is None


def test_records_commit_names_the_last_commit_under_root(tmp_path: Path, needs_git: None) -> None:
    proj = tmp_path / "proj"
    write_records(proj, minimal_records())
    git(tmp_path, "init", "-q")
    assert records_commit(proj) is None  # nothing committed yet
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "records")
    first = records_commit(proj)
    assert first is not None
    sha, dirty = first
    assert len(sha) == 40
    assert not dirty
    # A commit outside the project folder does not change the answer.
    (tmp_path / "elsewhere.txt").write_text("x", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "other")
    assert records_commit(proj) == (sha, False)
    (proj / "UN-001.yaml").write_text("id: UN-001\n", encoding="utf-8")
    assert records_commit(proj) == (sha, True)


def test_cli_commit_source_is_records_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "commit_for", lambda _: ("f" * 40, True))
    text = runner.invoke(cli.app, ["report", str(EXAMPLES / "halcyon-1")]).stdout
    assert f"`{'f' * 40}`" in text
    assert "uncommitted changes" in text
