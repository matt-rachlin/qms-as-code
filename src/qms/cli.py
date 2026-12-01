"""Command line: ``qms check``, ``qms new`` and the reports (``matrix``, ``risk``, ``graph``,
``report``)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from qms import __version__
from qms.changetimes import ChangeTimes, GitChangeTimes, change_times_from_source, records_tree
from qms.dot import render_dot
from qms.loader import Project, StalenessSource, load_project
from qms.matrix import build_matrix, render_csv, render_markdown
from qms.models import Kind
from qms.output import Format, display_path, escape_data, render
from qms.report import ReportInputs, render_report
from qms.risk import render_risk
from qms.rules import check as run_check
from qms.rules import has_errors
from qms.scaffold import new_record

app = typer.Typer(
    help="Quality-system records as code. Not regulatory advice.",
    no_args_is_help=True,
    add_completion=False,
)


def change_times_for(root: Path, source: StalenessSource = "git") -> ChangeTimes:
    """The change-time source the commands use, from ``[staleness] source``; replaced in tests."""
    return change_times_from_source(root, source)


def tree_for(root: Path) -> str | None:
    """The records tree id ``qms report`` shows; replaced in tests."""
    return records_tree(root)


SHALLOW_WARNING = (
    "shallow git clone: R007 reads the boundary commit's time for every record, so verified"
    " records can look stale; fetch full history (actions/checkout fetch-depth: 0)"
)


def _is_shallow(times: ChangeTimes) -> bool:
    return isinstance(times, GitChangeTimes) and times.shallow


ProjectArg = Annotated[Path, typer.Argument(help="Project folder (holds qms.toml).")]
OutOption = Annotated[
    Path | None, typer.Option("--out", "-o", help="Write to this file instead of stdout.")
]


class MatrixFormat(StrEnum):
    MARKDOWN = "markdown"
    CSV = "csv"


@contextmanager
def _internal_errors(fmt: Format = Format.TEXT) -> Iterator[None]:
    """Turn an unexpected exception into one line on stderr and exit status 2.

    Exit 1 means the records have errors; 2 means qms could not do its job (a usage error or a
    bug). With ``--format github`` the line is also printed as an error annotation.
    """
    try:
        yield
    except (typer.Exit, typer.Abort):
        raise
    except Exception as exc:
        message = " ".join(f"qms: internal error: {type(exc).__name__}: {exc}".split())
        if fmt is Format.GITHUB:
            typer.echo(f"::error title=qms internal error::{escape_data(message)}")
        typer.echo(message, err=True)
        raise typer.Exit(2) from None


def _load(path: Path) -> Project:
    if not path.is_dir():
        typer.echo(f"not a directory: {path}", err=True)
        raise typer.Exit(2)
    return load_project(path)


def _emit(text: str, out: Path | None) -> None:
    if out is None:
        typer.echo(text, nl=False)
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    typer.echo(f"wrote {display_path(out)}", err=True)


def _version(value: bool) -> None:
    if value:
        typer.echo(f"qms {__version__}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version,
            is_eager=True,
            metavar="",
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """qms-as-code."""


@app.command()
def check(
    path: Annotated[Path, typer.Argument(help="Project folder (holds qms.toml).")] = Path(),
    fmt: Annotated[Format, typer.Option("--format", "-f", help="Output format.")] = Format.TEXT,
    strict: Annotated[
        bool, typer.Option("--strict", metavar="", help="Fail on warnings as well as errors.")
    ] = False,
) -> None:
    """Run every rule. Exit 1 on any error (or any warning with --strict), 2 if qms fails."""
    with _internal_errors(fmt):
        project = _load(path)
        times = change_times_for(path, project.config.staleness_source)
        if _is_shallow(times):
            if fmt is Format.GITHUB:
                typer.echo(f"::warning title=qms shallow clone::{escape_data(SHALLOW_WARNING)}")
            typer.echo(f"warning: {SHALLOW_WARNING}", err=True)
        diags = run_check(project, times)
        typer.echo(render(fmt, diags, len(project.entries), project.skipped))
    if has_errors(diags) or (strict and diags):
        raise typer.Exit(1)


@app.command()
def new(
    kind: Annotated[Kind, typer.Argument(help="Record kind.")],
    path: Annotated[Path, typer.Argument(help="Project folder.")] = Path(),
) -> None:
    """Write the next record of KIND with the next free id, and print its path."""
    if not path.is_dir():
        typer.echo(f"not a directory: {path}", err=True)
        raise typer.Exit(2)
    with _internal_errors():
        created = new_record(path, kind)
    typer.echo(display_path(created))


@app.command()
def matrix(
    path: ProjectArg = Path(),
    fmt: Annotated[
        MatrixFormat, typer.Option("--format", "-f", help="Output format.")
    ] = MatrixFormat.MARKDOWN,
    out: OutOption = None,
) -> None:
    """Traceability matrix: UN -> REQ -> TST -> RES and HAZ -> RC -> REQ. Gaps read MISSING."""
    with _internal_errors():
        built = build_matrix(_load(path))
        _emit(render_csv(built) if fmt is MatrixFormat.CSV else render_markdown(built), out)


@app.command()
def risk(path: ProjectArg = Path(), out: OutOption = None) -> None:
    """Initial and residual risk on a 5x5 severity by probability grid, as Markdown."""
    with _internal_errors():
        _emit(render_risk(_load(path)), out)


@app.command()
def graph(path: ProjectArg = Path(), out: OutOption = None) -> None:
    """The trace graph as Graphviz DOT (render with: dot -Tsvg)."""
    with _internal_errors():
        _emit(render_dot(_load(path)), out)


@app.command()
def report(
    path: ProjectArg = Path(),
    out: OutOption = None,
    as_of: Annotated[
        str | None,
        typer.Option("--as-of", help="Date (YYYY-MM-DD) to print in the report. No date if unset."),
    ] = None,
) -> None:
    """Design and development file as Markdown: facts, rule results, open items, matrix, risk."""
    as_of_date = None
    if as_of is not None:
        try:
            as_of_date = dt.date.fromisoformat(as_of)
        except ValueError:
            typer.echo(f"--as-of must be a date as YYYY-MM-DD, not {as_of!r}", err=True)
            raise typer.Exit(2) from None
    with _internal_errors():
        project = _load(path)
        times = change_times_for(path, project.config.staleness_source)
        diags = run_check(project, times)
        inputs = ReportInputs(diags, tree_for(path), as_of_date, shallow=_is_shallow(times))
        _emit(render_report(project, inputs), out)
