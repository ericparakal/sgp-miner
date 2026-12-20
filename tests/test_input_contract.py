# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""One Python input contract before the engine. No engine is loaded: a stand-in `_sgpminer`
records calls. Every test proves at the start and the end that no compiled engine is loaded. A refusal must happen
before any stand-in call; a valid input must reach the stand-in with the same content, as plain lists and dicts."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_python_boundary import Base, engine_not_loaded, g  # noqa: E402  (the same stand-in and engine proof)
import test_python_boundary as _iso  # noqa: E402  (stand-in isolation: the sgpminer modules are put back afterwards)
setUpModule, tearDownModule = _iso.module_isolation()


class Sub(dict):
    def __getitem__(self, k):                     # the binding reads a dict's own storage, not this
        return "WRONG"


class Flip:
    """An iterable that gives different items each time it is read."""
    def __init__(self, first, later):
        self.first, self.later, self.n = first, later, 0
    def __iter__(self):
        self.n += 1
        return iter(self.first if self.n == 1 else self.later)


VALID_RESULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "interchange_1x", "all_all_fail_streaming.json")


def gen(items):
    return (x for x in items)


def result(extents, universe=(), objects=None, arcs=(), gps=()):
    return {"patterns": [{"extent": list(e), "delta": 1} for e in extents], "arcs": [list(a) for a in arcs],
            "graph_patterns": list(gps),
            "record": {"objects": len(extents) if objects is None else objects,
                       # a record as mine() gives it: the universe listed (the first `objects` graphs if none is given)
                       "object_universe": list(universe) or list(range(len(extents) if objects is None else objects)),
                       "final_threshold": 1, "engine_version": "x"}}


class Containers(Base):
    def test_generator_edges_out_of_range_is_refused(self):
        self.refused(self.s.pattern_id, {"vertex_labels": ["A", "B"], "edges": gen([(0, 2, "x")])})

    def test_tuple_of_generator_graphs_out_of_range_is_refused(self):
        self.refused(self.s.maximal_elements, tuple(gen([g(2, [(0, 1, "x")]), {"vertex_labels": gen(["A"]), "edges": [(0, 1, "x")]}])))

    def test_set_and_str_labels_are_read_like_the_engine(self):
        self.s.canonical_serialization({"vertex_labels": "AB", "edges": [(0, 1, "x")]})
        (_, (graph,), _), = self.e.CALLS
        self.assertEqual(graph, {"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]})

    def test_changing_iterable_is_read_once(self):
        edges = Flip([(0, 1, "x")], [(0, 9, "x")])
        self.s.find_occurrences(g(2, []) | {"edges": edges}, g(2, [(0, 1, "x")]))
        (_, (p, _h, _l), _), = self.e.CALLS
        self.assertEqual(p["edges"], [[0, 1, "x"]])
        self.assertEqual(edges.n, 1)

    def test_load_result_graphs_are_read_by_the_rules_reader(self):   # rc25 L-A (was: ..._reaches_the_engine_unchanged;
        label, a = "lbl", 1                                              # no compiled loader receives graphs, E-rc25-27)
        graphs = (g(2, [(0, a, label)]), g(3, [(1, 2, label)]))
        # load_result's graphs follow the save routes' contract: a generator is refused before it is read
        self.assertTrue(self.refused(self.s.load_result, VALID_RESULT, gen(graphs)))  # wording not compared (RD v1.0 §0.2)
        with self.assertRaises(self.s.Error):                     # valid graphs, but not the saved run's graphs
            self.s.load_result(VALID_RESULT, graphs)
        self.assertNotIn("fca_concept_incidence", [c[0] for c in self.e.CALLS])

    def test_bool_endpoints_are_refused(self):
        self.refused(self.s.pattern_id, g(2, [(False, True, "x")]))      # E-rc25-02: True/False is not an endpoint

    def test_not_a_dict_keeps_the_engine_message(self):
        with self.assertRaises(TypeError) as cm:
            self.s.pattern_id(["A"])
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_not_iterable_keeps_the_engine_message(self):
        with self.assertRaises(TypeError) as cm:
            self.s.pattern_id({"vertex_labels": ["A"], "edges": 5})
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_endpoint_boundaries(self):
        self.s.pattern_id(g(3, [(0, 2, "x")]))
        self.e.CALLS.clear()
        self.refused(self.s.pattern_id, g(3, [(0, 3, "x")]))


class Results(Base):
    G = [g(1, []), g(1, []), g(1, [])]

    def test_generator_extent_outside_graphs_is_refused(self):
        r = result([[0]]); r["patterns"][0]["extent"] = gen([0, 3])
        self.refused(self.s.compute_intents, self.G, r)

    def test_extent_outside_universe_is_refused(self):
        self.refused(self.s.fca.build, self.G, result([[0, 2]], universe=(0, 1)))

    def test_arc_with_three_items_is_refused(self):
        self.refused(self.s.save_result, result([[0], [1]], arcs=[(0, 1, 5)]), self.G, "out")

    def test_arc_with_one_item_is_refused(self):
        self.refused(self.s.fca.save, self.G, result([[0], [1]], arcs=[(0,)]), "out")

    def test_arc_past_the_patterns_is_refused(self):
        self.refused(self.s.save_result, result([[0], [1]], arcs=[(0, 2)]), self.G, "out")

    def test_occurrence_checks(self):
        gp = lambda occ: [{"id": "p", "vertex_labels": ["A"], "edges": [], "extent": [0], "occurrences": occ}]
        self.refused(self.s.save_result, result([[0]], gps=gp([(0,)])), self.G, "out")
        self.refused(self.s.save_result, result([[0]], gps=gp([(3, [0])])), self.G, "out")
        self.refused(self.s.save_result, result([[0]], gps=gp([(0, [1])])), self.G, "out")
        # a generator host-vertex mapping is outside the save routes' contract: refused before it is read
        self.assertTrue(self.refused(self.s.save_result, result([[0]], gps=gp([(0, gen([0]))])), self.G, "out"))  # wording not compared (RD v1.0 §0.2)

    def test_record_universe_that_is_not_a_sequence_is_refused(self):
        r = result([[0]]); r["record"]["object_universe"] = {0}
        with self.assertRaises(TypeError):
            self.s.compute_intents(self.G, r)
        self.assertEqual(self.e.CALLS, [])

    def test_record_objects_more_than_graphs_is_refused(self):
        r = result([[0]], objects=4); del r["record"]["object_universe"]
        self.refused(self.s.save_result, r, self.G, "out")

    def test_settings_universe_outside_graphs_is_refused(self):
        self.refused(self.s.fca.build, self.G, result([[0]]), object_universe=gen([0, 3]))

    def test_valid_result_reaches_the_engine_unchanged(self):
        r = result([[0, 1], [1]], universe=(0, 1), arcs=[(0, 1)])
        self.s.Miner().intents(tuple(self.G), r)
        (_, (gs, sent), _), = self.e.CALLS
        self.assertEqual(sent, result([[0, 1], [1]], universe=(0, 1), arcs=[(0, 1)]))
        self.assertEqual(gs, self.G)


class Others(Base):
    def test_full_lattice_objects_and_extents(self):
        pop = [{"id": "a", "vertex_labels": ["A"], "edges": [], "extent": [0, 1]}]
        self.s.fca.full_lattice(pop, 2)
        self.e.CALLS.clear()
        self.refused(self.s.fca.full_lattice, pop, 1)
        self.refused(self.s.fca.full_lattice, pop, -1)
        self.refused(self.s.fca.full_lattice, pop, 1 << 63)

    def test_equivalence_classes_population_is_checked(self):
        self.refused(self.s.fca.equivalence_classes, gen([{"id": "a", "vertex_labels": ["A"], "edges": [(0, 1, "x")], "extent": [0]}]))

    def test_enumerate_vertex_limits(self):
        self.s.enumerate_frequent([g(1, [])], {"max_vertices": (1 << 32) - 1}, {"min_vertices": 0})
        self.e.CALLS.clear()
        self.refused(self.s.enumerate_frequent, [g(1, [])], {"max_vertices": 1 << 32})
        self.e.CALLS.clear()
        self.refused(self.s.enumerate_frequent, [g(1, [])], None, {"min_vertices": 1 << 32})

    def test_enumerate_extent_contains_any_is_snapshotted(self):
        self.s.enumerate_frequent([g(1, [])], {"extent_contains_any": gen([gen([0])])})
        self.assertEqual(self.engine_calls()[1][0][1][1]["extent_contains_any"], [[0]])

    def test_concept_set_routes(self):
        cs = self.s.fca.ConceptSet({"concepts": [{"description": [0]}], "patterns": [g(2, [(0, 1, "x")])], "sgp_arcs": [],
                                    "stable_poset_covers": [], "object_ids": [], "object_id_method": "", "object_universe_id": "",
                                    "universe_declaration": "", "has_intents": True})
        cs.incidence(gen([g(2, [(0, 1, "x")])]))
        self.e.CALLS.clear()
        self.refused(cs.incidence, [g(2, [(0, 5, "x")])])
        self.refused(cs.concept_occurrences, 0, g(2, [(0, 5, "x")]))

    def test_engine_never_loaded(self):
        engine_not_loaded()


if __name__ == "__main__":
    unittest.main()
