"""When a record last changed, for the staleness rule R007.

The default source is git: the author time of the last commit that touched the file. A file
that is untracked or has uncommitted changes, or a project outside a git work tree, falls back to
the file's modification time. Tests inject a fixed source instead.

Author time, not committer time: a rebase, a cherry-pick or a rebase-merge rewrites the committer
time of every commit it moves but keeps the author time, so the change time of a record does not
jump forward (and its verification does not go stale) just because its commit was replayed. The
cost is that author time can predate the day a change landed: a change authored before a test
ran and merged after it is not flagged, and ``git commit --amend`` keeps the original author
time. A squash made with ``git merge --squash`` is a new commit with a new author time, so it
moves every squashed record's change time forward.

A shallow clone reports the boundary commit for every file, so CI should fetch full history.
"""

from __future__ import annotations

import datetime as dt
import os
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, Protocol

UTC = dt.UTC


class ChangeTimes(Protocol):
    """Anything that can say when a record file last changed."""

    def changed_at(self, path: Path) -> dt.datetime | None: ...


class MtimeChangeTimes:
    """File modification time, in UTC."""

    def changed_at(self, path: Path) -> dt.datetime | None:
        try:
            return dt.datetime.fromtimestamp(path.stat().st_mtime, UTC)
        except OSError:
            return None


class FixedChangeTimes:
    """A fixed answer per path, with a default. Used by tests and by ``--no-git`` callers."""

    def __init__(
        self,
        default: dt.datetime | None = None,
        times: Mapping[Path, dt.datetime] | None = None,
    ) -> None:
        self.default = default
        self.times = dict(times or {})

    def changed_at(self, path: Path) -> dt.datetime | None:
        return self.times.get(path, self.default)


def _git(cwd: Path, *args: str, env: Mapping[str, str] | None = None) -> str | None:
    try:
        proc = subprocess.run(  # noqa: S603 - fixed argv, no shell
            ["git", "-c", "core.quotepath=false", *args],  # noqa: S607
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, **env} if env else None,
        )
    except OSError:
        return None
    return proc.stdout if proc.returncode == 0 else None


class GitChangeTimes:
    """Last commit's author time per file, falling back to mtime for dirty, untracked or
    non-git files."""

    def __init__(self, root: Path, fallback: ChangeTimes | None = None) -> None:
        self.fallback: ChangeTimes = fallback or MtimeChangeTimes()
        self.toplevel: Path | None = None
        self.committed: dict[Path, dt.datetime] = {}
        self.dirty: set[Path] = set()
        self.shallow = False
        """True when the clone is shallow: every file then reads the boundary commit's time."""
        top = _git(root, "rev-parse", "--show-toplevel")
        if top is None:
            return
        toplevel = Path(top.strip()).resolve()
        self.toplevel = toplevel
        self.shallow = bool(is_shallow(toplevel))
        rel = root.resolve().relative_to(toplevel).as_posix() or "."
        self._read_log(toplevel, rel)
        self._read_status(toplevel, rel)

    def _read_log(self, toplevel: Path, rel: str) -> None:
        out = _git(toplevel, "log", "--format=@@%at", "--name-only", "--", rel)
        if out is None:
            return
        current: dt.datetime | None = None
        for line in out.splitlines():
            if line.startswith("@@"):
                current = dt.datetime.fromtimestamp(int(line[2:]), UTC)
            elif line and current is not None:
                # git log is newest first: keep the first time seen for each path.
                self.committed.setdefault(toplevel / line, current)

    def _read_status(self, toplevel: Path, rel: str) -> None:
        out = _git(toplevel, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", rel)
        if out is None:
            return
        parts = out.split("\0")
        i = 0
        while i < len(parts):
            entry = parts[i]
            i += 1
            if len(entry) < 4:
                continue
            status, name = entry[:2], entry[3:]
            self.dirty.add(toplevel / name)
            if "R" in status or "C" in status:
                i += 1  # skip the rename/copy source path

    def changed_at(self, path: Path) -> dt.datetime | None:
        resolved = path.resolve()
        if self.toplevel is None or resolved in self.dirty or resolved not in self.committed:
            return self.fallback.changed_at(path)
        return self.committed[resolved]


def change_times_from_source(root: Path, source: Literal["git", "mtime", "off"]) -> ChangeTimes:
    """The change-time source named by ``[staleness] source`` in ``qms.toml``.

    ``git`` reads commit times (falling back to mtime for dirty or untracked files), ``mtime``
    reads file modification times only, and ``off`` reports no change time, so R007 never fires.
    """
    match source:
        case "git":
            return GitChangeTimes(root)
        case "mtime":
            return MtimeChangeTimes()
        case "off":
            return FixedChangeTimes()


def is_shallow(root: Path) -> bool | None:
    """Whether the git repository holding ``root`` is a shallow clone; None outside git."""
    out = _git(root, "rev-parse", "--is-shallow-repository")
    return None if out is None else out.strip() == "true"


def records_tree(root: Path) -> str | None:
    """The git tree id of the files under ``root``, as ``git add -A`` would stage them.

    Once those files are committed, ``git rev-parse <commit>:<folder>`` prints the same id. It
    depends only on the content (names, modes and bytes, ``.gitignore`` respected), not on any
    commit, so it survives a squash, a rebase or an amend, and a report that names it can be
    committed in the same commit as the records. Computed in a temporary index with a temporary
    object store, so the repository's index and objects are not touched. None outside a git
    work tree or when there is nothing to name.
    """
    top = _git(root, "rev-parse", "--show-toplevel")
    objects = _git(root, "rev-parse", "--path-format=absolute", "--git-path", "objects")
    if top is None or objects is None:
        return None
    toplevel = Path(top.strip()).resolve()
    rel = root.resolve().relative_to(toplevel).as_posix()
    with tempfile.TemporaryDirectory(prefix="qms-tree-") as tmp:
        scratch = Path(tmp)
        (scratch / "objects").mkdir()
        env = {
            "GIT_INDEX_FILE": str(scratch / "index"),
            "GIT_OBJECT_DIRECTORY": str(scratch / "objects"),
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": objects.strip(),
        }
        if _git(toplevel, "add", "-A", "--", rel, env=env) is None:
            return None
        prefix = [] if rel == "." else [f"--prefix={rel}/"]
        out = _git(toplevel, "write-tree", *prefix, env=env)
    return out.strip() if out and out.strip() else None
