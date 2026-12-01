"""``qms new <kind>``: write the next record of a kind with the next free id."""

from __future__ import annotations

import datetime as dt
from collections import Counter
from pathlib import Path

from qms.loader import record_files
from qms.models import ID_RE, MODEL_BY_KIND, Kind, format_id, id_number

DEFAULT_DIRS: dict[Kind, str] = {
    Kind.USER_NEED: "user_needs",
    Kind.REQUIREMENT: "requirements",
    Kind.HAZARD: "hazards",
    Kind.RISK_CONTROL: "risk_controls",
    Kind.TEST: "tests",
    Kind.RESULT: "results",
    Kind.SOUP: "soup",
    Kind.DESIGN_REVIEW: "design_reviews",
}

TEMPLATES: dict[Kind, str] = {
    Kind.USER_NEED: "text: TODO what the user needs\nsource: TODO where the need came from\n",
    Kind.REQUIREMENT: (
        "text: TODO the requirement, testable and unambiguous\n"
        "kind: functional  # functional | performance | safety | software\n"
        "derives_from: []  # UN-nnn or REQ-nnn\n"
        "# software_class: B  # A | B | C, for software requirements\n"
    ),
    Kind.HAZARD: (
        "hazardous_situation: TODO\n"
        "harm: TODO\n"
        "severity: 1  # 1 (negligible) to 5 (catastrophic)\n"
        "probability: 1  # 1 (improbable) to 5 (frequent)\n"
        "controls: []  # RC-nnn\n"
    ),
    Kind.RISK_CONTROL: (
        "text: TODO the control measure\n"
        "kind: protective  # inherent | protective | information\n"
        "implemented_by: []  # REQ-nnn\n"
        "residual_severity: 1\n"
        "residual_probability: 1\n"
    ),
    Kind.TEST: (
        "text: TODO what the test shows\n"
        "level: system  # unit | integration | system | validation\n"
        "verifies: []  # REQ-nnn or RC-nnn\n"
        "protocol_ref: TODO\n"
    ),
    Kind.RESULT: (
        "test: TST-000  # TODO the test this result belongs to\n"
        "outcome: blocked  # pass | fail | blocked\n"
        "date: {today}\n"
        "executed_by: TODO\n"
        "evidence_ref: TODO\n"
        "software_version: TODO\n"
    ),
    Kind.SOUP: (
        "name: TODO\nversion: TODO\nanomaly_list_reviewed: false\nhazards: []  # HAZ-nnn\n"
    ),
    Kind.DESIGN_REVIEW: (
        "phase: TODO\n"
        "date: {today}\n"
        "attendees:\n  - TODO\n"
        "items_reviewed: []  # any record ids\n"
        "open_actions: []\n"
    ),
}


def next_id(root: Path, kind: Kind) -> str:
    """The next free id of ``kind``: one more than the highest number used by any file name."""
    prefix = MODEL_BY_KIND[kind].PREFIX
    highest = 0
    for path in record_files(root):
        m = ID_RE.match(path.stem)
        if m and m.group("prefix") == prefix:
            highest = max(highest, id_number(path.stem))
    return format_id(prefix, highest + 1)


def target_dir(root: Path, kind: Kind) -> Path:
    """Where records of this kind already live (the most common folder), or the default."""
    prefix = MODEL_BY_KIND[kind].PREFIX
    dirs: Counter[Path] = Counter()
    for path in record_files(root):
        m = ID_RE.match(path.stem)
        if m and m.group("prefix") == prefix:
            dirs[path.parent] += 1
    if dirs:
        return sorted(dirs.items(), key=lambda kv: (-kv[1], str(kv[0])))[0][0]
    return root / DEFAULT_DIRS[kind]


def new_record(root: Path, kind: Kind, today: dt.date | None = None) -> Path:
    """Write a template record with the next free id and return its path."""
    record_id = next_id(root, kind)
    folder = target_dir(root, kind)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{record_id}.yaml"
    day = (today or dt.datetime.now(dt.UTC).date()).isoformat()
    body = TEMPLATES[kind].replace("{today}", day)
    path.write_text(f"id: {record_id}\n{body}", encoding="utf-8")
    return path
