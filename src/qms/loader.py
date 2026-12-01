"""Load a project: ``qms.toml`` plus one YAML file per record.

YAML is read with a safe loader only, and a mapping with a repeated or unhashable key is refused
rather than silently keeping the last value or crashing. Record files end in ``.yaml`` or
``.yml`` in any letter case; a record file that is a symbolic link is refused, and other files are
listed as skipped. Problems found while loading are reported under rule R000.
"""

from __future__ import annotations

import tomllib
from collections.abc import Hashable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError

from qms.diagnostics import Diagnostic, Severity
from qms.models import Record, model_for_id

CONFIG_FILE = "qms.toml"
LOAD_RULE = "R000"
YAML_SUFFIXES = (".yaml", ".yml")


StalenessSource = Literal["git", "mtime", "off"]


class Config(BaseModel):
    """Project settings read from ``qms.toml``.

    ``[risk] acceptability_threshold`` and ``[staleness] source`` are the two settings. They are
    kept flat here; :func:`load_config` maps the TOML tables onto them.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    acceptability_threshold: int = Field(default=6, ge=1, le=25)
    """Residual risk (severity x probability) above this needs a benefit-risk justification."""

    staleness_source: StalenessSource = "git"
    """Where R007 reads a record's last change: git commit time, file mtime, or off."""


class _RiskTable(BaseModel):
    """The ``[risk]`` table of ``qms.toml``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    acceptability_threshold: StrictInt = Field(default=6, ge=1, le=25)


class _StalenessTable(BaseModel):
    """The ``[staleness]`` table of ``qms.toml``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source: StalenessSource = "git"


class _ConfigFile(BaseModel):
    """The whole of ``qms.toml``: an unknown table or key is an error, not a silent default."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    risk: _RiskTable = Field(default_factory=_RiskTable)
    staleness: _StalenessTable = Field(default_factory=_StalenessTable)


@dataclass(frozen=True)
class Document:
    """A parsed YAML file before it is validated as a record."""

    path: Path
    data: Any


@dataclass
class Project:
    """Every record that loaded, where it came from, and what went wrong while loading."""

    root: Path
    config: Config = field(default_factory=Config)
    entries: list[tuple[Path, Record]] = field(default_factory=list)
    load_diagnostics: list[Diagnostic] = field(default_factory=list)
    skipped: list[Path] = field(default_factory=list)
    """Files under the root that are not read as records (not YAML, or a linked non-record)."""

    @property
    def records(self) -> dict[str, Record]:
        """Records by id; the first file wins when an id is duplicated (R001 reports it)."""
        out: dict[str, Record] = {}
        for _, rec in self.entries:
            out.setdefault(rec.id, rec)
        return out

    @property
    def paths(self) -> dict[str, Path]:
        out: dict[str, Path] = {}
        for path, rec in self.entries:
            out.setdefault(rec.id, path)
        return out

    def of_type[R: Record](self, model: type[R]) -> list[R]:
        """Records of one kind, in id order."""
        found = [r for r in self.records.values() if isinstance(r, model)]
        return sorted(found, key=lambda r: r.id)


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that refuses duplicate mapping keys."""


def _construct_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode) -> dict[Any, Any]:
    seen: set[Any] = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=True)
        if not isinstance(key, Hashable):
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                "found unhashable key",
                key_node.start_mark,
            )
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, f"duplicate key {key!r}", key_node.start_mark
            )
        seen.add(key)
    return loader.construct_mapping(node)


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_mapping,
)


def safe_load(text: str) -> Any:
    """Parse YAML with the safe loader, refusing duplicate keys."""
    return yaml.load(text, Loader=_UniqueKeyLoader)  # noqa: S506 - SafeLoader subclass


def _err(message: str, path: Path | None, record_id: str | None = None) -> Diagnostic:
    return Diagnostic(LOAD_RULE, Severity.ERROR, message, path, record_id)


def parse_record(doc: Document) -> Record | Diagnostic:
    """Validate one document as a record, or explain why it is not one."""
    if not isinstance(doc.data, dict):
        return _err("file is not a YAML mapping", doc.path)
    raw_id = doc.data.get("id")
    if not isinstance(raw_id, str):
        return _err("missing or non-string 'id'", doc.path)
    model = model_for_id(raw_id)
    if model is None:
        return _err(
            f"id {raw_id!r} does not match a known pattern (UN-, REQ-, HAZ-, RC-, TST-, RES-,"
            " SOUP-, DR- followed by three or more digits)",
            doc.path,
            raw_id,
        )
    try:
        return model.model_validate(doc.data)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or '<record>'}: {e['msg']}" for e in exc.errors()
        )
        return _err(f"{raw_id} is not a valid {model.KIND.value}: {problems}", doc.path, raw_id)


def build_project(
    root: Path,
    documents: Iterable[Document],
    config: Config | None = None,
    diagnostics: Iterable[Diagnostic] = (),
) -> Project:
    """Build a project from already-parsed documents (no file access)."""
    project = Project(root=root, config=config or Config(), load_diagnostics=list(diagnostics))
    for doc in documents:
        parsed = parse_record(doc)
        if isinstance(parsed, Diagnostic):
            project.load_diagnostics.append(parsed)
        else:
            project.entries.append((doc.path, parsed))
    return project


def _is_yaml(path: Path) -> bool:
    return path.suffix.lower() in YAML_SUFFIXES


@dataclass(frozen=True)
class Scan:
    """What a walk of the project folder found."""

    records: list[Path]
    linked: list[Path]
    skipped: list[Path]


def scan(root: Path) -> Scan:
    """Walk ``root`` in sorted order, skipping hidden files and folders.

    ``records`` are regular YAML files. ``linked`` are YAML files that are symbolic links, which
    are refused. ``skipped`` are the other files (and linked folders), except ``qms.toml``.
    """
    records: list[Path] = []
    linked: list[Path] = []
    skipped: list[Path] = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if any(part.startswith(".") for part in rel.parts):
            continue
        if path.is_symlink():
            (linked if _is_yaml(path) else skipped).append(path)
        elif path.is_file():
            if _is_yaml(path):
                records.append(path)
            elif rel != Path(CONFIG_FILE):
                skipped.append(path)
    return Scan(records, linked, skipped)


def record_files(root: Path) -> Iterator[Path]:
    """Record files under ``root``, sorted: regular ``.yaml``/``.yml`` files, any letter case."""
    yield from scan(root).records


def load_config(root: Path) -> tuple[Config, list[Diagnostic]]:
    path = root / CONFIG_FILE
    if not path.is_file():
        return Config(), []
    try:
        parsed = _ConfigFile.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    except (tomllib.TOMLDecodeError, ValidationError, UnicodeDecodeError) as exc:
        return Config(), [_err(f"invalid {CONFIG_FILE}: {exc}", path)]
    config = Config(
        acceptability_threshold=parsed.risk.acceptability_threshold,
        staleness_source=parsed.staleness.source,
    )
    return config, []


def load_project(root: Path) -> Project:
    """Read ``qms.toml`` and every record file under ``root``."""
    config, diags = load_config(root)
    found = scan(root)
    diags.extend(
        _err("record file is a symbolic link; record files must be regular files", path)
        for path in found.linked
    )
    if not found.records and not found.linked:
        diags.append(_err(f"no record files (*.yaml or *.yml) under {root.as_posix()}", root))
    documents: list[Document] = []
    for path in found.records:
        try:
            data = safe_load(path.read_text(encoding="utf-8"))
        except (yaml.YAMLError, UnicodeDecodeError, OSError) as exc:
            diags.append(_err(f"cannot parse YAML: {exc}", path))
            continue
        documents.append(Document(path, data))
    project = build_project(root, documents, config, diags)
    project.skipped = list(found.skipped)
    return project
