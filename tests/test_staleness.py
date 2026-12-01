"""``[staleness] source`` in qms.toml: git (default), mtime or off, as R007 sees it."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from qms import cli
from qms.changetimes import (
    FixedChangeTimes,
    GitChangeTimes,
    MtimeChangeTimes,
    change_times_from_source,
)
from qms.loader import Config, load_config, load_project
from tests.support import (
    EXAMPLES,
    broken_summary,
    minimal_records,
    rules_fired,
    run_dir,
    write_records,
)
from tests.test_changetimes import git

runner = CliRunner()

# A time long after every fixture result date (2033-05-18).
LATE = 2_000_000_000
# Commit time well before every fixture result date.
EARLY_COMMIT = "2025-06-01T00:00:00+00:00"


def test_default_source_is_git(tmp_path: Path) -> None:
    assert load_config(tmp_path) == (Config(), [])
    assert Config().staleness_source == "git"


@pytest.mark.parametrize("source", ["git", "mtime", "off"])
def test_source_is_read_from_toml(tmp_path: Path, source: str) -> None:
    (tmp_path / "qms.toml").write_text(f'[staleness]\nsource = "{source}"\n', encoding="utf-8")
    config, diags = load_config(tmp_path)
    assert diags == []
    assert config.staleness_source == source
    assert config.acceptability_threshold == 6


def test_risk_and_staleness_together(tmp_path: Path) -> None:
    (tmp_path / "qms.toml").write_text(
        '[risk]\nacceptability_threshold = 8\n[staleness]\nsource = "off"\n', encoding="utf-8"
    )
    assert load_config(tmp_path)[0] == Config(acceptability_threshold=8, staleness_source="off")


@pytest.mark.parametrize(
    "toml",
    [
        '[staleness]\nsource = "svn"\n',
        '[staleness]\nsource = "git"\nextra = 1\n',
        'staleness = "git"\n',
    ],
)
def test_invalid_staleness_is_r000(tmp_path: Path, toml: str) -> None:
    write_records(tmp_path, minimal_records(), toml=toml)
    assert rules_fired(run_dir(tmp_path)) == {"R000"}


def test_factory_returns_the_named_source(tmp_path: Path) -> None:
    assert isinstance(change_times_from_source(tmp_path, "git"), GitChangeTimes)
    assert isinstance(change_times_from_source(tmp_path, "mtime"), MtimeChangeTimes)
    off = change_times_from_source(tmp_path, "off")
    assert isinstance(off, FixedChangeTimes)
    assert off.changed_at(tmp_path / "anything.yaml") is None


@pytest.fixture
def committed_early(tmp_path: Path) -> Path:
    """The minimal fixture committed before its results, with every file's mtime far later."""
    if shutil.which("git") is None:
        pytest.skip("git not installed")
    root = tmp_path / "proj"
    write_records(root, minimal_records())
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "records", when=EARLY_COMMIT)
    for path in root.iterdir():
        os.utime(path, (LATE, LATE))
    return root


def _set_source(root: Path, source: str) -> None:
    # qms.toml is not a record, so writing it does not make any record dirty.
    (root / "qms.toml").write_text(f'[staleness]\nsource = "{source}"\n', encoding="utf-8")


def test_git_source_uses_commit_time(committed_early: Path) -> None:
    _set_source(committed_early, "git")
    result = runner.invoke(cli.app, ["check", str(committed_early)])
    assert result.exit_code == 0, result.output


def test_mtime_source_ignores_git(committed_early: Path) -> None:
    _set_source(committed_early, "mtime")
    result = runner.invoke(cli.app, ["check", str(committed_early)])
    assert result.exit_code == 1
    assert " R007 error: " in result.output
    assert "changed on 2033-05-18" in result.output


def test_off_source_disables_r007(tmp_path: Path) -> None:
    root = tmp_path / "broken"
    shutil.copytree(EXAMPLES / "halcyon-1-broken", root)
    for path in root.rglob("*.yaml"):
        os.utime(path, (LATE, LATE))
    with_mtime = runner.invoke(cli.app, ["check", str(root)])
    assert " R007 error: " in with_mtime.output
    toml = (root / "qms.toml").read_text(encoding="utf-8")
    (root / "qms.toml").write_text(toml + '\n[staleness]\nsource = "off"\n', encoding="utf-8")
    assert load_project(root).config.staleness_source == "off"
    off = runner.invoke(cli.app, ["check", str(root)])
    assert off.exit_code == 1
    assert " R007 " not in off.output
    errors, warnings, records = broken_summary(skip_rules=["R007"])
    assert off.output.strip().endswith(
        f"{errors} error(s), {warnings} warning(s) in {records} record(s)"
    )
