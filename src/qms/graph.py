"""The reference graph: every outgoing reference of every record, and its reverse.

Walks over ``derives_from`` are iterative (an explicit stack or queue), never one Python call
per level, so a derivation chain thousands of requirements deep neither overflows the stack nor
enumerates paths.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field

from qms.loader import Project
from qms.models import Kind, Record, Requirement, Result, RiskControl, Test, UserNeed, id_number

Chains = dict[str, dict[str, tuple[str, ...]]]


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
    _chains: Chains | None = field(default=None, repr=False, compare=False)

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

    def tests_verifying(self, record_id: str) -> list[Test]:
        """Tests that name ``record_id`` in ``verifies``, in id order."""
        return [t for t in self.referrers(record_id, "verifies") if isinstance(t, Test)]

    def verification(self, rec: Record) -> list[Test]:
        """The tests that verify ``rec``, in id order.

        For a risk control: the tests that verify it directly and the tests of every requirement
        that implements it, since a control is verified when the requirement implementing it is.
        For any other record: the tests that name it in ``verifies``.
        """
        tests = {t.id: t for t in self.tests_verifying(rec.id)}
        if isinstance(rec, RiskControl):
            for req_id in rec.implemented_by:
                if isinstance(self.records.get(req_id), Requirement):
                    tests.update((t.id, t) for t in self.tests_verifying(req_id))
        return [tests[i] for i in sorted(tests)]

    def results_for(self, test_id: str) -> list[Result]:
        """Results of one test, oldest first (date, then id number)."""
        found = [r for r in self.referrers(test_id, "test") if isinstance(r, Result)]
        return sorted(found, key=lambda r: (r.date, id_number(r.id), r.id))

    def latest_result(self, test_id: str) -> Result | None:
        results = self.results_for(test_id)
        return results[-1] if results else None

    def derivation_cycles(self) -> list[list[str]]:
        """Cycles through requirement ``derives_from`` edges, each as a list of ids.

        A depth-first search in id order with an explicit stack; each cycle is reported once
        (by its set of ids), starting where the search first closed it.
        """
        adj: dict[str, list[str]] = {
            r.id: sorted(t for t in r.derives_from if isinstance(self.records.get(t), Requirement))
            for r in self.records.values()
            if isinstance(r, Requirement)
        }
        cycles: list[list[str]] = []
        seen_keys: set[frozenset[str]] = set()
        done: set[str] = set()
        for root in sorted(adj):
            if root in done:
                continue
            path: list[str] = [root]
            on_path: dict[str, int] = {root: 0}
            pending: list[Iterator[str]] = [iter(adj[root])]
            while pending:
                nxt = next(pending[-1], None)
                if nxt is None:
                    pending.pop()
                    node = path.pop()
                    del on_path[node]
                    done.add(node)
                elif nxt in on_path:
                    cycle = path[on_path[nxt] :]
                    key = frozenset(cycle)
                    if key not in seen_keys:
                        seen_keys.add(key)
                        cycles.append([*cycle, nxt])
                elif nxt not in done:
                    on_path[nxt] = len(path)
                    path.append(nxt)
                    pending.append(iter(adj.get(nxt, [])))
        return cycles

    def user_need_chains(self) -> Chains:
        """For each requirement, the user needs it reaches through ``derives_from``, each with
        the shortest chain of requirements in between (top down, the requirement nearest the
        user need first; empty when it derives from the user need directly).

        Among equally short chains the first in sort order is kept. Computed once, by a
        breadth-first search down from each user need, layer by layer: a requirement's chain is
        its best parent's chain plus that parent, so comparing (rank of the parent's chain,
        parent id) orders the chains of one layer without building them. Cycles are cut because
        each requirement is placed once, at its shortest distance.
        """
        if self._chains is not None:
            return self._chains
        children: dict[str, set[str]] = defaultdict(set)
        for rec in self.records.values():
            if not isinstance(rec, Requirement):
                continue
            for parent in rec.derives_from:
                if isinstance(self.records.get(parent), (UserNeed, Requirement)):
                    children[parent].add(rec.id)
        chains: Chains = defaultdict(dict)
        for un in sorted(i for i, r in self.records.items() if isinstance(r, UserNeed)):
            best_parent: dict[str, str | None] = dict.fromkeys(children.get(un, ()))
            rank = dict.fromkeys(best_parent, 0)
            layer = sorted(best_parent)
            while layer:
                offers: dict[str, tuple[int, str]] = {}
                for parent in layer:
                    key = (rank[parent], parent)
                    for child in children.get(parent, ()):
                        if child not in best_parent and (
                            child not in offers or key < offers[child]
                        ):
                            offers[child] = key
                order = {key: i for i, key in enumerate(sorted(set(offers.values())))}
                layer = sorted(offers)
                for child in layer:
                    best_parent[child] = offers[child][1]
                    rank[child] = order[offers[child]]
            for req in best_parent:
                up: list[str] = []
                step = best_parent[req]
                while step is not None:
                    up.append(step)
                    step = best_parent[step]
                chains[req][un] = tuple(reversed(up))
        self._chains = dict(chains)
        return self._chains
