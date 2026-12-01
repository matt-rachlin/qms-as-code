"""Pydantic models for every record kind.

One YAML file holds one record. The kind of a record is given by the prefix of its id
(``REQ-001`` is a requirement), so a file carries no separate ``kind`` key.
"""

from __future__ import annotations

import datetime as dt
import re
from enum import StrEnum
from typing import Annotated, ClassVar, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    computed_field,
    model_validator,
)

# Strict: a YAML ``4.0``, ``true`` or ``"4"`` is not a risk level, and ``yes`` or ``1`` is not a
# boolean. YAML already gives real ints and bools, so strict types refuse only the lookalikes.
RiskLevel = Annotated[StrictInt, Field(ge=1, le=5)]
RecordId = Annotated[str, Field(min_length=1)]
NonEmptyText = Annotated[str, Field(min_length=1)]


class Kind(StrEnum):
    """Record kinds, in trace order."""

    USER_NEED = "user_need"
    REQUIREMENT = "requirement"
    HAZARD = "hazard"
    RISK_CONTROL = "risk_control"
    TEST = "test"
    RESULT = "result"
    SOUP = "soup"
    DESIGN_REVIEW = "design_review"


class Record(BaseModel):
    """Fields and behaviour shared by every record."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    KIND: ClassVar[Kind]
    PREFIX: ClassVar[str]

    id: RecordId

    def references(self) -> list[tuple[str, str]]:
        """Return ``(field, target_id)`` for every outgoing reference."""
        return []


class UserNeed(Record):
    KIND: ClassVar[Kind] = Kind.USER_NEED
    PREFIX: ClassVar[str] = "UN"

    text: NonEmptyText
    source: NonEmptyText


class Requirement(Record):
    KIND: ClassVar[Kind] = Kind.REQUIREMENT
    PREFIX: ClassVar[str] = "REQ"

    text: NonEmptyText
    kind: Literal["functional", "performance", "safety", "software"]
    derives_from: list[RecordId] = Field(default_factory=list)
    software_class: Literal["A", "B", "C"] | None = None

    @model_validator(mode="after")
    def _software_has_class(self) -> Self:
        if self.kind == "software" and self.software_class is None:
            raise ValueError("a requirement of kind software needs software_class (A, B or C)")
        return self

    def references(self) -> list[tuple[str, str]]:
        return [("derives_from", t) for t in self.derives_from]


class Hazard(Record):
    KIND: ClassVar[Kind] = Kind.HAZARD
    PREFIX: ClassVar[str] = "HAZ"

    hazardous_situation: NonEmptyText
    harm: NonEmptyText
    severity: RiskLevel
    probability: RiskLevel
    controls: list[RecordId] = Field(default_factory=list)
    benefit_risk_justification: NonEmptyText | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def initial_risk(self) -> int:
        """Severity times probability, 1 to 25."""
        return self.severity * self.probability

    def references(self) -> list[tuple[str, str]]:
        return [("controls", t) for t in self.controls]


class RiskControl(Record):
    KIND: ClassVar[Kind] = Kind.RISK_CONTROL
    PREFIX: ClassVar[str] = "RC"

    text: NonEmptyText
    kind: Literal["inherent", "protective", "information"]
    implemented_by: list[RecordId] = Field(default_factory=list)
    residual_severity: RiskLevel
    residual_probability: RiskLevel

    @computed_field  # type: ignore[prop-decorator]
    @property
    def residual_risk(self) -> int:
        """Residual severity times residual probability, 1 to 25."""
        return self.residual_severity * self.residual_probability

    def references(self) -> list[tuple[str, str]]:
        return [("implemented_by", t) for t in self.implemented_by]


class Test(Record):
    __test__ = False  # not a pytest test class

    KIND: ClassVar[Kind] = Kind.TEST
    PREFIX: ClassVar[str] = "TST"

    text: NonEmptyText
    level: Literal["unit", "integration", "system", "validation"]
    verifies: list[RecordId] = Field(default_factory=list)
    protocol_ref: NonEmptyText

    def references(self) -> list[tuple[str, str]]:
        return [("verifies", t) for t in self.verifies]


class Result(Record):
    KIND: ClassVar[Kind] = Kind.RESULT
    PREFIX: ClassVar[str] = "RES"

    test: RecordId
    outcome: Literal["pass", "fail", "blocked"]
    date: dt.date
    executed_by: NonEmptyText
    evidence_ref: NonEmptyText
    software_version: NonEmptyText

    def references(self) -> list[tuple[str, str]]:
        return [("test", self.test)]


class Soup(Record):
    KIND: ClassVar[Kind] = Kind.SOUP
    PREFIX: ClassVar[str] = "SOUP"

    name: NonEmptyText
    version: NonEmptyText
    anomaly_list_reviewed: StrictBool
    hazards: list[RecordId] = Field(default_factory=list)

    def references(self) -> list[tuple[str, str]]:
        return [("hazards", t) for t in self.hazards]


class DesignReview(Record):
    KIND: ClassVar[Kind] = Kind.DESIGN_REVIEW
    PREFIX: ClassVar[str] = "DR"

    phase: NonEmptyText
    date: dt.date
    attendees: list[NonEmptyText] = Field(min_length=1)
    items_reviewed: list[RecordId] = Field(default_factory=list)
    open_actions: list[NonEmptyText] = Field(default_factory=list)

    def references(self) -> list[tuple[str, str]]:
        return [("items_reviewed", t) for t in self.items_reviewed]


MODELS: tuple[type[Record], ...] = (
    UserNeed,
    Requirement,
    Hazard,
    RiskControl,
    Test,
    Result,
    Soup,
    DesignReview,
)
MODEL_BY_KIND: dict[Kind, type[Record]] = {m.KIND: m for m in MODELS}
MODEL_BY_PREFIX: dict[str, type[Record]] = {m.PREFIX: m for m in MODELS}

# ASCII only: ``\d`` would also match other scripts' digits, such as Arabic-Indic or full width.
ID_RE = re.compile(r"^(?P<prefix>[A-Z]+)-(?P<num>[0-9]{3,})$")

# Which kinds each reference field may point at (rule R002).
ALLOWED_TARGETS: dict[tuple[Kind, str], frozenset[Kind]] = {
    (Kind.REQUIREMENT, "derives_from"): frozenset({Kind.USER_NEED, Kind.REQUIREMENT}),
    (Kind.HAZARD, "controls"): frozenset({Kind.RISK_CONTROL}),
    (Kind.RISK_CONTROL, "implemented_by"): frozenset({Kind.REQUIREMENT}),
    # A user need only through a validation-level test; R002 checks the level too.
    (Kind.TEST, "verifies"): frozenset({Kind.REQUIREMENT, Kind.RISK_CONTROL, Kind.USER_NEED}),
    (Kind.RESULT, "test"): frozenset({Kind.TEST}),
    (Kind.SOUP, "hazards"): frozenset({Kind.HAZARD}),
    (Kind.DESIGN_REVIEW, "items_reviewed"): frozenset(Kind),
}


def model_for_id(record_id: str) -> type[Record] | None:
    """Return the model whose prefix matches ``record_id``, or None."""
    m = ID_RE.match(record_id)
    if m is None:
        return None
    return MODEL_BY_PREFIX.get(m.group("prefix"))


def id_number(record_id: str) -> int:
    """Return the numeric part of a well-formed id, or -1."""
    m = ID_RE.match(record_id)
    return int(m.group("num")) if m else -1


def format_id(prefix: str, number: int) -> str:
    return f"{prefix}-{number:03d}"
