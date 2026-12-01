"""Small helpers for writing deterministic Markdown."""

from __future__ import annotations

from collections.abc import Iterable, Sequence


def cell(value: object) -> str:
    """One table cell: pipes escaped, line breaks folded into spaces."""
    text = " ".join(str(value).split())
    return text.replace("|", "\\|")


def table(header: Sequence[str], rows: Iterable[Sequence[object]]) -> list[str]:
    """A GitHub-flavoured Markdown table as lines."""
    lines = [
        "| " + " | ".join(cell(h) for h in header) + " |",
        "|" + "---|" * len(header),
    ]
    lines.extend("| " + " | ".join(cell(v) for v in row) + " |" for row in rows)
    return lines


def heading(level: int, text: str) -> str:
    return f"{'#' * level} {text}"


def join(blocks: Iterable[Iterable[str]]) -> str:
    """Join blocks of lines with one blank line between blocks, ending in a newline."""
    return "\n\n".join("\n".join(b) for b in blocks) + "\n"
