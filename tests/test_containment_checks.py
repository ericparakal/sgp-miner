# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Containment routes and graphs with two edges between the same pair of vertices, and a saved result reused with supplied
graphs (stand-in engine; no compiled engine is loaded).

The containment search keeps one edge per vertex pair, so every route that reaches it refuses such a graph in Python,
with the graph reader's text, before any stand-in call; mining is unchanged. A saved result reused with supplied graphs
is rechecked: each saved pattern's extent must equal its containment in the saved object universe (the stand-in's
containment pass is answered here by a small exhaustive search), and each saved occurrence must still be a valid map."""
import copy, hashlib, itertools, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
from test_python_boundary import Base, VALID_RESULT  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
from object_id_oracle import run_graphs_sha256  # noqa: E402  (Pass C: the removed _graphs_sha256)
from test_rebind_checks import EFFECTIVE, RUN  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

PARALLEL = ("duplicate edge between 0 and 1: the contract is a SIMPLE graph. Encode bond order or multiplicity in the "
            "edge LABEL, never as a second edge — ")
NOT_SAVED = "the supplied graphs do not match the saved result"
TWO_EDGES = {"different labels": [[0, 1, "e"], [0, 1, "f"]], "same label": [[0, 1, "e"], [0, 1, "e"]],
             "reversed": [[0, 1, "e"], [1, 0, "e"]], "reversed, different labels": [[0, 1, "e"], [1, 0, "f"]]}
SIMPLE = {"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]]}


def concept_set(s, pattern):
    return s.fca.ConceptSet({"concepts": [{"extent": [0], "description": [0]}], "patterns": [pattern], "sgp_arcs": [],
                             "stable_poset_covers": [], "object_ids": [], "object_id_method": "", "object_universe_id": "",
                             "universe_declaration": "", "has_intents": True, "json": ""})


class Parallel(Base):
    def routes(self, graph):
        s, d = self.s, tempfile.mkdtemp()
        result = {"patterns": [], "arcs": [], "record": {"objects": 1, "final_threshold": 1, "engine_version": "e"}}
        return [("contains_pattern", "host", lambda: s.contains_pattern(SIMPLE, graph)),
                ("contains_pattern", "pattern", lambda: s.contains_pattern(graph, SIMPLE)),
                ("find_occurrences", "host", lambda: s.find_occurrences(SIMPLE, graph)),
                ("find_occurrences", "pattern", lambda: s.find_occurrences(graph, SIMPLE)),
                ("maximal_elements", "pattern at position 1", lambda: s.maximal_elements([SIMPLE, graph])),
                ("fca_equivalence_classes", "pattern at position 0",
                 lambda: s.fca.equivalence_classes([dict(graph, id="p", extent=[0])])),
                ("fca_concept_incidence", "graph at position 1",
                 lambda: concept_set(s, SIMPLE).incidence([SIMPLE, graph])),
                ("fca_concept_incidence", "concept-set pattern at position 0",
                 lambda: concept_set(s, graph).incidence([SIMPLE])),
                ("find_occurrences", "host", lambda: concept_set(s, SIMPLE).concept_occurrences(0, graph)),
                ("find_occurrences", "concept-set pattern at position 0",
                 lambda: concept_set(s, graph).concept_occurrences(0, SIMPLE)),
                ("fca_build", "graph at position 0", lambda: s.fca.build([graph], result, False)),
                ("fca_save_concept_set", "graph at position 0",
                 lambda: s.fca.save([graph], result, os.path.join(d, "c.json"), False))]

    def test_two_edges_on_one_pair_are_refused_on_every_containment_route(self):
        for kind, edges in TWO_EDGES.items():
            graph = {"vertex_labels": ["A", "B"], "edges": edges}
            for name, where, call in self.routes(graph):
                with self.subTest(kind=kind, route=name, where=where):
                    self.e.CALLS.clear()
                    with self.assertRaises(self.s.Error) as cm:
                        call()
                    self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                    self.assertEqual(self.e.CALLS, [], "reached the stand-in")

    def test_simple_graphs_reach_the_engine_as_before(self):
        for name, where, call in self.routes({"vertex_labels": ["A", "B", "C"], "edges": [[0, 1, "e"], [1, 2, "e"]]}):
            with self.subTest(route=name, where=where):
                self.e.CALLS.clear()
                call()
                self.assertEqual([c[0] for c in self.e.CALLS if c[0] != "label_scheme_token"], [name])

    def test_mining_is_unchanged(self):
        graph = {"vertex_labels": ["A", "B"], "edges": TWO_EDGES["different labels"]}
        self.e.CALLS.clear()
        self.s.mine([graph, graph], min_support=2)
        self.assertEqual(self.engine_calls()[0], ["mine"])


def contains(pattern, host):
    """Exhaustive subgraph containment for the small graphs used here (not induced)."""
    pl, hl = pattern["vertex_labels"], host["vertex_labels"]
    he = {(min(a, b), max(a, b)): x for a, b, x in host["edges"]}
    for m in itertools.permutations(range(len(hl)), len(pl)):
        if all(hl[m[i]] == pl[i] for i in range(len(pl))) and all(
                he.get((min(m[a], m[b]), max(m[a], m[b]))) == x for a, b, x in pattern["edges"]):
            return True
    return False


def graphs():
    return [{"vertex_labels": ["A", "B", "A"], "edges": [[0, 1, "e"], [1, 2, "e"]], "object_id": "o0",
             "vertex_sources": ["s0", "s1", "s2"]},
            {"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]], "object_id": "o1", "vertex_sources": ["t0", "t1"]},
            {"vertex_labels": ["B", "C"], "edges": [[0, 1, "f"]], "object_id": "o2", "vertex_sources": ["u0", "u1"]}]


def saved(universe=(0, 1, 2), extent_b=(0, 1, 2)):
    """A result in the form load_result gives (adapter object IDs, occurrences collected)."""
    rec = {"objects": len(universe), "object_universe": list(universe), "input_graphs": 3, "final_threshold": 1,
           "engine_version": "e", "wall_seconds": 0.0, "diagnostics": {}, "provenance": {}, "label_scheme_token": "raw",
           "effective_config": dict(EFFECTIVE, objects=len(universe), object_id_scheme="s")}   # the run's adapter scheme
    ab = {"id": _iso.gp_id({"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]]}), "vertex_labels": ["A", "B"],
          "edges": [[0, 1, "e"]], "extent": [0, 1],
          "occurrences": [[0, [0, 1]], [0, [2, 1]], [1, [0, 1]]],
          "occurrence_sources": [["s0", "s1"], ["s2", "s1"], ["t0", "t1"]]}
    b = {"id": _iso.gp_id({"vertex_labels": ["B"], "edges": []}), "vertex_labels": ["B"], "edges": [],
         "extent": list(extent_b),
         "occurrences": [[i, [v]] for i, v in ((0, 1), (1, 1), (2, 0)) if i in extent_b],
         "occurrence_sources": [[s] for i, s in ((0, "s1"), (1, "t1"), (2, "u0")) if i in extent_b]}
    return {"patterns": [{"extent": [0, 1], "delta": 1}], "arcs": [], "graph_patterns": [ab, b], "record": rec,
            "object_id_method": "adapter:s",
            "object_stable_ids": ["SGPO1A." + hashlib.sha256(("1:s2:o%d" % i).encode()).hexdigest() for i in range(3)]}


def edited(change):
    gs = graphs()
    change(gs)
    return gs


CHANGED = {   # each still has the run's object IDs
    "an edge label": lambda gs: gs[1].update(edges=[[0, 1, "x"]]),
    "vertex numbering (same containment)": lambda gs: gs[0].update(
        vertex_labels=["B", "A", "A"], edges=[[1, 0, "e"], [0, 2, "e"]], vertex_sources=["s1", "s0", "s2"]),
    "a vertex source": lambda gs: gs[1].update(vertex_sources=["t0", "tX"])}
UNSEEN = lambda gs: gs[2].update(vertex_labels=["B", "Z"])   # a label no saved pattern covers: cannot be seen


class SavedResult(Base):
    def setUp(self):
        super().setUp()
        calls = self.e.CALLS

        def incidence(descriptions, hosts):
            calls.append(("fca_concept_incidence", (descriptions, hosts), {}))
            return [[int(all(contains(p, h) for p in members)) for members in descriptions] for h in hosts]
        self.e.fca_concept_incidence = incidence
        self.dir = tempfile.mkdtemp()

    def run_graphs(self, result):
        """The saved run's graphs: without vertex sources when the saved occurrences carry none."""
        gs = graphs()
        if not any(gp.get("occurrence_sources") for gp in result.get("graph_patterns", [])):
            for g in gs:
                del g["vertex_sources"]
        return gs

    def load(self, result, gs):
        """rc25 L-A: the result is written by the faithful writer (tests/standin_engine_writer.py) and loaded from that
        file; "load_result" is recorded as the route's marker (there is no compiled loader call, E-rc25-27)."""
        import standin_engine_writer as W
        p = os.path.join(self.dir, "saved.json")
        if os.path.exists(p):
            os.unlink(p)
        W.save_result(copy.deepcopy(result), self.run_graphs(result), p, self.e.Error, object_id_scheme="s", **RUN)
        self.e.CALLS.append(("load_result", (p,), {}))
        return self.s.load_result(p, gs)

    def routes(self, result):
        s, d = self.s, self.dir
        return [("load_result", lambda gs: self.load(result, gs)),
                ("compute_intents", lambda gs: s.compute_intents(gs, result, **RUN)),
                ("compute_intents", lambda gs: s.Miner(**RUN).intents(gs, result)),
                ("fca_build", lambda gs: s.fca.build(gs, result, **RUN)),
                ("fca_save_concept_set", lambda gs: s.fca.save(gs, result, os.path.join(d, "c.json"), object_id_scheme="s",
                                                               **RUN)),
                ("save_result", lambda gs: s.save_result(result, gs, os.path.join(d, "r.json"), object_id_scheme="s",
                                                         **RUN))]

    def names(self):
        return [c[0] for c in self.e.CALLS if c[0] not in ("label_scheme_token", "canonical_serialization")]

    def test_the_run_graphs_are_accepted_after_one_containment_pass(self):
        for name, call in self.routes(saved()):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                call(graphs())
                self.assertEqual(sorted(self.names()), sorted(_iso.written(name) + ["fca_concept_incidence"]))

    def test_graphs_that_no_longer_give_the_saved_patterns_are_refused(self):
        for change, how in CHANGED.items():
            for name, call in self.routes(saved()):
                with self.subTest(change=change, route=name):
                    self.e.CALLS.clear()
                    with self.assertRaises(self.s.Error) as cm:
                        call(edited(how))
                    self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                    if name != "load_result":                    # the loader reads the file first, as before
                        self.assertNotIn(name, self.names())

    def test_a_change_no_saved_pattern_covers_cannot_be_seen(self):
        for name, call in self.routes(saved()):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                call(edited(UNSEEN))
                self.assertIn(name, self.names())

    def test_extents_are_over_the_saved_object_universe(self):
        result = saved(universe=(0, 1), extent_b=(0, 1))       # graph 2 holds B but is outside the object universe
        self.e.CALLS.clear()
        self.load(result, graphs())
        self.assertEqual(self.names(), ["load_result", "fca_concept_incidence"])
        with self.assertRaises(self.s.Error) as cm:            # an extent that leaves out a universe graph holding B
            self.load(saved(extent_b=(0, 1)), graphs())
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_two_edges_on_one_pair_in_the_supplied_graphs_are_refused(self):
        gs = edited(lambda gs: gs[2].update(edges=[[0, 1, "f"], [1, 0, "g"]]))
        for name, call in self.routes(saved()):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                with self.assertRaises(self.s.Error) as cm:
                    call(gs)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertNotIn("fca_concept_incidence", self.names())

    def test_nothing_is_rechecked_without_graphs_or_without_saved_patterns(self):
        self.e.CALLS.clear()
        self.load(saved(), None)
        self.assertEqual(self.names(), ["load_result"])
        empty = saved()
        empty["graph_patterns"] = []
        for name, call in self.routes(empty):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                call(edited(CHANGED["an edge label"]))              # cannot be seen: nothing saved to compare
                self.assertEqual(self.names(), _iso.written(name))

    def test_a_mined_result_is_compared_by_its_digest_only(self):
        result = saved()
        result["record"]["input_graphs_sha256"] = run_graphs_sha256(self.s, graphs())
        self.e.CALLS.clear()
        self.s.compute_intents(graphs(), result, **RUN)
        self.assertEqual(self.names(), ["compute_intents"])


if __name__ == "__main__":
    unittest.main()
