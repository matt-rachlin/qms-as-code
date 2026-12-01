"""The reference graph: every outgoing reference of every record, and its reverse."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from qms.loader import Project
from qms.models import Kind, Record, Requirement, Result, id_number


@dataclass(frozen=True, order=True)
class Edge:
    source: str
    field: str
    target: str


@dataclass
class RefGraph:
    """Edges between records, built from the records' reference fields."""

    records: dict[str, Record]
    edges: list[Edge] = field(default_factory=list)
    incoming: dict[str, list[Edge]] = field(default_factory=lambda: defaultdict(list))
    outgoing: dict[str, list[Edge]] = field(default_factory=lambda: defaultdict(list))

    @classmethod
    def build(cls, project: Project) -> RefGraph:
        graph = cls(records=project.records)
        for rec in graph.records.values():
            for fld, target in rec.references():
                edge = Edge(rec.id, fld, target)
                graph.edges.append(edge)
                graph.outgoing[rec.id].append(edge)
                graph.incoming[target].append(edge)
        return graph

    def kind_of(self, record_id: str) -> Kind | None:
        rec = self.records.get(record_id)
        return rec.KIND if rec else None

    def referrers(self, record_id: str, field_name: str | None = None) -> list[Record]:
        """Records that reference ``record_id`` (optionally through one field), in id order."""
        ids = {
            e.source
            for e in self.incoming.get(record_id, [])
            if field_name is None or e.field == field_name
        }
        return [self.records[i] for i in sorted(ids) if i in self.records]

    def results_for(self, test_id: str) -> list[Result]:
        """Results of one test, oldest first (date, then id number)."""
        found = [r for r in self.referrers(test_id, "test") if isinstance(r, Result)]
        return sorted(found, key=lambda r: (r.date, id_number(r.id), r.id))

    def latest_result(self, test_id: str) -> Result | None:
        results = self.results_for(test_id)
        return results[-1] if results else None

    def derivation_cycles(self) -> list[list[str]]:
        """Cycles through requirement ``derives_from`` edges, each as a list of ids."""
        adj: dict[str, list[str]] = {
            r.id: sorted(t for t in r.derives_from if isinstance(self.records.get(t), Requirement))
            for r in self.records.values()
            if isinstance(r, Requirement)
        }
        cycles: list[list[str]] = []
        seen_keys: set[frozenset[str]] = set()
        state: dict[str, int] = {}  # 1 = on stack, 2 = done
        stack: list[str] = []

        def visit(node: str) -> None:
            state[node] = 1
            stack.append(node)
            for nxt in adj.get(node, []):
                if state.get(nxt) == 1:
                    cycle = stack[stack.index(nxt) :]
                    key = frozenset(cycle)
                    if key not in seen_keys:
                        seen_keys.add(key)
                        cycles.append([*cycle, nxt])
                elif nxt not in state:
                    visit(nxt)
            stack.pop()
            state[node] = 2

        for node in sorted(adj):
            if node not in state:
                visit(node)
        return cycles
