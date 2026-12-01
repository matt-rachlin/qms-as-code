from __future__ import annotations

import datetime as dt
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from qms.changetimes import FixedChangeTimes, GitChangeTimes, MtimeChangeTimes

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")

COMMIT_TIME = "2026-03-04T05:06:07+00:00"


def git(
    cwd: Path, *args: str, when: str = COMMIT_TIME, extra_env: dict[str, str] | None = None
) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": when,
        "GIT_COMMITTER_DATE": when,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        **(extra_env or {}),
    }
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=cwd,
        env=env,
        check=True,
        capture_output=True,
    )


def test_commit_time_is_used_for_clean_files(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "REQ-001.yaml").write_text("id: REQ-001\n", encoding="utf-8")
    (proj / "REQ-002.yaml").write_text("id: REQ-002\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "first")
    (proj / "REQ-002.yaml").write_text("id: REQ-002\ntext: x\n", encoding="utf-8")
    git(tmp_path, "commit", "-q", "-am", "second", when="2026-05-06T00:00:00+00:00")
    (proj / "REQ-003.yaml").write_text("id: REQ-003\n", encoding="utf-8")

    times = GitChangeTimes(proj)
    assert times.changed_at(proj / "REQ-001.yaml") == dt.datetime(
        2026, 3, 4, 5, 6, 7, tzinfo=dt.UTC
    )
    assert times.changed_at(proj / "REQ-002.yaml") == dt.datetime(2026, 5, 6, tzinfo=dt.UTC)
    # Untracked: falls back to mtime, which is now.
    untracked = times.changed_at(proj / "REQ-003.yaml")
    assert untracked is not None
    assert untracked > dt.datetime(2026, 5, 6, tzinfo=dt.UTC)


def test_dirty_file_falls_back_to_mtime(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    f = tmp_path / "UN-001.yaml"
    f.write_text("id: UN-001\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "first")
    f.write_text("id: UN-001\ntext: changed\n", encoding="utf-8")
    os.utime(f, (1_900_000_000, 1_900_000_000))
    assert GitChangeTimes(tmp_path).changed_at(f) == dt.datetime.fromtimestamp(
        1_900_000_000, dt.UTC
    )


def test_renamed_file_is_dirty(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    (tmp_path / "a.yaml").write_text("id: UN-001\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "first")
    git(tmp_path, "mv", "a.yaml", "UN-001.yaml")
    times = GitChangeTimes(tmp_path)
    assert (tmp_path / "UN-001.yaml").resolve() in times.dirty


def test_outside_git_uses_mtime(tmp_path: Path) -> None:
    f = tmp_path / "UN-001.yaml"
    f.write_text("id: UN-001\n", encoding="utf-8")
    os.utime(f, (1_800_000_000, 1_800_000_000))
    times = GitChangeTimes(tmp_path, fallback=MtimeChangeTimes())
    assert times.toplevel is None
    assert times.changed_at(f) == dt.datetime.fromtimestamp(1_800_000_000, dt.UTC)


def test_mtime_of_missing_file_is_none(tmp_path: Path) -> None:
    assert MtimeChangeTimes().changed_at(tmp_path / "missing.yaml") is None


def test_fixed_change_times() -> None:
    t0 = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    t1 = dt.datetime(2026, 2, 1, tzinfo=dt.UTC)
    clock = FixedChangeTimes(default=t0, times={Path("a"): t1})
    assert clock.changed_at(Path("a")) == t1
    assert clock.changed_at(Path("b")) == t0
    assert FixedChangeTimes().changed_at(Path("b")) is None


def _log_time(cwd: Path, fmt: str) -> dt.datetime:
    out = subprocess.run(
        ["git", "log", "-1", f"--format={fmt}"], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout
    return dt.datetime.fromtimestamp(int(out), dt.UTC)


SEPT_9 = dt.datetime(2026, 9, 9, tzinfo=dt.UTC)
MARCH_4 = dt.datetime(2026, 3, 4, 5, 6, 7, tzinfo=dt.UTC)


def test_author_time_is_used_not_committer_time(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    f = tmp_path / "REQ-001.yaml"
    f.write_text("id: REQ-001\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    env_dates = {"GIT_COMMITTER_DATE": "2026-09-09T00:00:00+00:00"}
    git(tmp_path, "commit", "-q", "-m", "first", extra_env=env_dates)
    assert _log_time(tmp_path, "%ct") == SEPT_9
    assert GitChangeTimes(tmp_path).changed_at(f) == MARCH_4


def test_change_time_survives_a_rebase(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "base.txt").write_text("base\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "base", when="2026-01-01T00:00:00+00:00")
    git(tmp_path, "checkout", "-q", "-b", "feature")
    req = tmp_path / "REQ-001.yaml"
    req.write_text("id: REQ-001\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "requirement")  # authored and committed 2026-03-04
    before = GitChangeTimes(tmp_path).changed_at(req)
    git(tmp_path, "checkout", "-q", "main")
    (tmp_path / "other.txt").write_text("other\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "other", when="2026-03-05T00:00:00+00:00")
    git(tmp_path, "checkout", "-q", "feature")
    git(tmp_path, "rebase", "-q", "main", when="2026-09-09T00:00:00+00:00")
    # The rebase rewrote the commit: new committer time, same author time.
    assert _log_time(tmp_path, "%ct") == SEPT_9
    assert _log_time(tmp_path, "%at") == MARCH_4
    assert GitChangeTimes(tmp_path).changed_at(req) == before == MARCH_4
