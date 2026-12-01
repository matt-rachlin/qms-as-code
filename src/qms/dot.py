"""The trace graph as Graphviz DOT.

Nodes are grouped by kind in trace order and sorted by id; edges are sorted by source, field
and target. An edge points from the record that holds the reference to the record it names. A
reference to a record that does not exist gets a dashed red node, so a dangling link shows up in
the picture.
"""

from __future__ import annotations

from qms.graph import RefGraph
from qms.loader import Project
from qms.models import Kind, Result

SHAPES: dict[Kind, str] = {
    Kind.USER_NEED: 'shape=box, style="rounded"',
    Kind.REQUIREMENT: "shape=box",
    Kind.HAZARD: "shape=octagon",
    Kind.RISK_CONTROL: "shape=hexagon",
    Kind.TEST: "shape=parallelogram",
    Kind.RESULT: "shape=note",
    Kind.SOUP: "shape=component",
    Kind.DESIGN_REVIEW: "shape=folder",
}


def _esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _quote(text: str) -> str:
    return f'"{_esc(text)}"'


def _label(*lines: str) -> str:
    """A quoted label; each part is escaped and the parts are joined by DOT line breaks."""
    return '"' + "\\n".join(_esc(line) for line in lines) + '"'


def render_dot(project: Project, graph: RefGraph | None = None) -> str:
    graph = graph or RefGraph.build(project)
    lines = [
        "digraph qms {",
        "  rankdir=LR;",
        '  node [fontname="Helvetica", fontsize=10];',
        '  edge [fontname="Helvetica", fontsize=8];',
    ]
    for kind in Kind:
        ids = sorted(i for i, r in graph.records.items() if r.KIND is kind)
        if not ids:
            continue
        lines.append(f"  // {kind.value}")
        for record_id in ids:
            rec = graph.records[record_id]
            attrs = SHAPES[kind]
            label = _label(record_id)
            if isinstance(rec, Result):
                label = _label(record_id, rec.outcome)
                if rec.outcome != "pass":
                    attrs += ", color=red"
            lines.append(f"  {_quote(record_id)} [{attrs}, label={label}];")
    missing = sorted({e.target for e in graph.edges if e.target not in graph.records})
    if missing:
        lines.append("  // referenced but not found")
        lines.extend(
            f"  {_quote(m)} [shape=box, style=dashed, color=red, label={_label(m, '(not found)')}];"
            for m in missing
        )
    lines.append("  // references")
    lines.extend(
        f"  {_quote(e.source)} -> {_quote(e.target)} [label={_quote(e.field)}];"
        for e in sorted(set(graph.edges))
    )
    lines.append("}")
    return "\n".join(lines) + "\n"
