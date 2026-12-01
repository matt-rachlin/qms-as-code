"""Command line: ``qms check`` and ``qms new``."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from qms import __version__
from qms.changetimes import ChangeTimes, change_times_from_source
from qms.loader import StalenessSource, load_project
from qms.models import Kind
from qms.output import Format, display_path, render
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


def _version(value: bool) -> None:
    if value:
        typer.echo(f"qms {__version__}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show version.")
    ] = False,
) -> None:
    """qms-as-code."""


@app.command()
def check(
    path: Annotated[Path, typer.Argument(help="Project folder (holds qms.toml).")] = Path(),
    fmt: Annotated[Format, typer.Option("--format", "-f", help="Output format.")] = Format.TEXT,
) -> None:
    """Run every rule. Exit 1 if any error is found."""
    if not path.is_dir():
        typer.echo(f"not a directory: {path}", err=True)
        raise typer.Exit(2)
    project = load_project(path)
    diags = run_check(project, change_times_for(path, project.config.staleness_source))
    typer.echo(render(fmt, diags, len(project.entries)))
    if has_errors(diags):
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
    created = new_record(path, kind)
    typer.echo(display_path(created))
