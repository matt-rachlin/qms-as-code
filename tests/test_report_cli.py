"""The report commands on the command line, and the checked-in example report.

The example report in ``docs/examples/`` must match what ``qms report`` produces now. When it
does not, regenerate it from the repository root with::

    uv run qms report examples/halcyon-1 --out docs/examples/halcyon-1-report.md

The report names the git tree id of the project folder's files, which depends only on their
content, so it can be regenerated and committed together with the records in one commit, and it
stays current through a squash or a rebase.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from qms import cli
from qms.changetimes import GitChangeTimes, is_shallow, records_tree
from tests.support import EXAMPLES, ROOT, broken_summary, minimal_records, write_records
from tests.test_changetimes import git

runner = CliRunner()

DOCS_REPORT = ROOT / "docs" / "examples" / "halcyon-1-report.md"
REGENERATE = "uv run qms report examples/halcyon-1 --out docs/examples/halcyon-1-report.md"


def test_checked_in_example_report_is_current() -> None:
    if is_shallow(ROOT):
        pytest.skip(
            "shallow clone: R007 would read the boundary commit's time for every record, so the"
            " report cannot match; fetch full history (git fetch --unshallow) to run this test"
        )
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
    errors, warnings, _ = broken_summary(skip_rules=["R007"])
    assert f"| Check result | FAIL: {errors} error(s), {warnings} warning(s) |" in text


# --- records_tree and shallow clones -------------------------------------------------------


@pytest.fixture
def needs_git() -> None:
    if shutil.which("git") is None:
        pytest.skip("git not installed")


def _out(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout.strip()


def _objects(repo: Path) -> list[str]:
    return sorted(p.as_posix() for p in (repo / ".git" / "objects").rglob("*") if p.is_file())


def test_records_tree_outside_git(tmp_path: Path, needs_git: None) -> None:
    assert records_tree(tmp_path) is None


def test_records_tree_is_the_folder_tree_before_and_after_commit(
    tmp_path: Path, needs_git: None
) -> None:
    proj = tmp_path / "proj"
    write_records(proj, minimal_records())
    (tmp_path / ".gitignore").write_text("*.tmp\n", encoding="utf-8")
    (proj / "scratch.tmp").write_text("ignored\n", encoding="utf-8")
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", ".gitignore")
    git(tmp_path, "commit", "-q", "-m", "ignore")
    objects = _objects(tmp_path)
    before = records_tree(proj)
    assert before is not None
    assert len(before) == 40
    assert _objects(tmp_path) == objects, "computing the tree must not write to the repository"
    assert _out(tmp_path, "status", "--porcelain") == "?? proj/"
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "records")
    assert _out(tmp_path, "rev-parse", "HEAD:proj") == before
    assert records_tree(proj) == before
    # A commit outside the folder, or rewriting the commit, does not change it.
    (tmp_path / "elsewhere.txt").write_text("x", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "--amend", "-m", "squashed", when="2026-09-09T00:00:00+00:00")
    assert records_tree(proj) == before
    # Changing a record does.
    (proj / "UN-001.yaml").write_text("id: UN-001\n", encoding="utf-8")
    assert records_tree(proj) not in (None, before)


def test_records_tree_of_the_repository_root(tmp_path: Path, needs_git: None) -> None:
    write_records(tmp_path, minimal_records())
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "records")
    assert records_tree(tmp_path) == _out(tmp_path, "rev-parse", "HEAD^{tree}")


def test_cli_tree_source_is_records_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "tree_for", lambda _: "f" * 40)
    text = runner.invoke(cli.app, ["report", str(EXAMPLES / "halcyon-1")]).stdout
    assert f"| Records tree | `{'f' * 40}` (git tree id of the project folder's files" in text


@pytest.fixture
def shallow_clone(tmp_path: Path, needs_git: None) -> Path:
    origin = tmp_path / "origin"
    write_records(origin / "proj", minimal_records())
    git(origin, "init", "-q")
    git(origin, "add", ".")
    git(origin, "commit", "-q", "-m", "records")
    (origin / "later.txt").write_text("x", encoding="utf-8")
    git(origin, "add", ".")
    git(origin, "commit", "-q", "-m", "later")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", "--depth", "1", origin.as_uri(), str(clone))
    return clone


def test_shallow_clone_is_detected(shallow_clone: Path, tmp_path: Path) -> None:
    assert is_shallow(shallow_clone / "proj") is True
    assert is_shallow(tmp_path / "origin") is False
    assert is_shallow(tmp_path) is None  # not a git work tree
    assert GitChangeTimes(shallow_clone / "proj").shallow is True


def test_shallow_clone_is_named_by_check_and_report(shallow_clone: Path) -> None:
    proj = str(shallow_clone / "proj")
    checked = runner.invoke(cli.app, ["check", proj])
    assert "warning: shallow git clone" in checked.stderr
    github = runner.invoke(cli.app, ["check", "--format", "github", proj])
    assert github.stdout.startswith("::warning title=qms shallow clone::")
    report = runner.invoke(cli.app, ["report", proj]).stdout
    assert "| Staleness source (R007) | git (shallow clone: " in report
