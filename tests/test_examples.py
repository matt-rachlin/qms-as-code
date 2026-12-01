"""The shipped examples: halcyon-1 passes, halcyon-1-broken fails once per rule.

These use the real change-time source (git, falling back to mtime), as ``qms check`` does.
"""

from __future__ import annotations

from qms.changetimes import GitChangeTimes
from qms.loader import load_project
from qms.rules import ALL_RULE_IDS, check, count_by_rule
from tests.support import EXAMPLES


def test_halcyon_passes() -> None:
    root = EXAMPLES / "halcyon-1"
    assert check(load_project(root), GitChangeTimes(root)) == []


def test_halcyon_broken_fails_once_per_rule() -> None:
    root = EXAMPLES / "halcyon-1-broken"
    counts = count_by_rule(check(load_project(root), GitChangeTimes(root)))
    assert dict(counts) == dict.fromkeys(ALL_RULE_IDS, 1)
