# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Python-boundary checks (stand-in engine; no compiled engine is loaded). Each refusal happens before any
stand-in call, with fixed text; valid calls reach the stand-in with equal values."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_python_boundary import Base, engine_not_loaded, g  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

NOT_A_GRAPH = "a group member is not a position of the graphs"
NOT_WHOLE = "a group member is not a whole number"
COUNT = "the record's object count does not match its object universe"
GP_OUTSIDE = "a graph pattern's extent has a member that is not in the object universe"
INPUT_COUNT = "the graphs given are not the run's graphs: their number differs from the result's input graph count"
PREFIX = "fca.full_lattice refuses this population: its object universe does not start at the first graph (version 1.0)"
FCA_PREFIX = "fca.build and fca.save refuse this result: its object universe is not the first 'objects' graphs (version 1.0)"
CAP = "'max_pattern_number' must be from 0 to 18446744073709551615"


def edge_graph():
    return {"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}


def result(universe, extents, objects=None, gp_extents=(), input_graphs=None, listed=True):
    rec = {"objects": len(universe) if objects is None else objects, "final_threshold": 1, "engine_version": "x"}
    if listed:
        rec["object_universe"] = list(universe)
    if input_graphs is not None:
        rec["input_graphs"] = input_graphs
    gps = [{"id": _iso.gp_id({"vertex_labels": ["A"], "edges": []}), "vertex_labels": ["A"], "edges": [], "extent": list(e)}
           for i, e in enumerate(gp_extents)]
    return {"record": rec, "patterns": [{"extent": list(e), "delta": 1} for e in extents], "arcs": [], "graph_patterns": gps}


class Mine(Base):
    def test_a_change_after_the_check_does_not_reach_the_engine(self):
        for call in (lambda gs: self.s.mine(gs), lambda gs: self.s.Miner().mine(gs)):
            self.e.CALLS.clear()
            first = edge_graph()
            call([first])
            passed = self.engine_calls()[1][0][1][0]
            first["edges"].append([0, 9, "y"])                        # a change after the check
            first["vertex_labels"].append("Z")
            self.assertEqual(passed[0], edge_graph(), "a graph changed after the check reached the engine")

    def test_settings_are_passed_as_checked_copies(self):
        scheme = {"name": "a", "vertex_attributes": ["x"]}
        prov = {"k": "v"}
        self.s.mine([{"vertex_attributes": [{"x": "A"}]}], label_scheme=scheme, provenance=prov, object_universe=[0])
        passed = self.engine_calls()[1][0][2]
        self.assertEqual((passed["label_scheme"], passed["provenance"], passed["object_universe"]), (scheme, prov, [0]))
        for name, given in (("label_scheme", scheme), ("provenance", prov)):
            self.assertIsNot(passed[name], given, name)

    def test_max_pattern_number_must_fit_the_engine(self):
        for bad in (-1, 2 ** 64, 2 ** 70, -(2 ** 64)):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError) as e:
                    self.s.mine([edge_graph()], max_pattern_number=bad)
                self.assertEqual(str(e.exception), CAP)
        self.assertEqual(self.e.CALLS, [])
        for good in (1, 2 ** 64 - 1):                                # a zero cap is not tested in this package
            self.s.mine([edge_graph()], max_pattern_number=good)
        self.assertEqual([c[2]["max_pattern_number"] for c in self.e.CALLS], [1, 2 ** 64 - 1])
        for flag in (True, False):                                   # not pattern caps: refused before the engine
            with self.subTest(flag=flag):
                with self.assertRaises(TypeError) as e:
                    self.s.mine([edge_graph()], max_pattern_number=flag)
                # R03's True/False text (E-rc25-04; docs/MANUAL.md section 3)
                self.assertEqual(str(e.exception), "'max_pattern_number' is True or False, not a whole number")
        self.assertEqual(len(self.e.CALLS), 2)


class Groups(Base):
    def graphs(self):
        return [edge_graph(), edge_graph(), edge_graph()]

    def group(self, groups, **config):
        return self.s.orchestration.mine_by_group(self.graphs(), groups, **config)

    def refused_before_any_mining(self, groups, message, **config):
        self.e.CALLS.clear()
        with self.assertRaises(self.s.Error) as e:
            self.group(groups, **config)
        self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [], "a group was mined before a later group was refused")

    def test_members_outside_the_graphs_are_refused_before_any_group_is_mined(self):
        for bad in (-1, -3, 3, 99):
            with self.subTest(bad=bad):
                self.refused_before_any_mining({"a": [0, 1], "b": [bad]}, NOT_A_GRAPH)

    def test_fractions_are_refused(self):
        for bad in (0.5, 1.25, float("nan"), float("inf")):
            with self.subTest(bad=bad):
                self.refused_before_any_mining({"a": [0], "b": [bad]}, NOT_WHOLE)

    def test_a_later_group_that_mine_would_refuse_is_refused_before_any_mining(self):
        graphs = self.graphs() + [{"vertex_labels": [], "edges": []}]
        self.e.CALLS.clear()
        with self.assertRaises(self.s.Error):
            self.s.orchestration.mine_by_group(graphs, {"a": [0], "b": [3]})
        self.assertEqual(self.e.CALLS, [], "a group was mined before a later group was refused")

    def test_valid_groups_are_mined_as_before(self):
        out = self.group({"a": [0, 2], "b": (1,), "c": [1.0, True]})
        self.assertEqual({k: v["indices"] for k, v in out.items()}, {"a": [0, 2], "b": [1], "c": [1, 1]})
        self.assertEqual(self.engine_calls()[0], ["mine"] * 3)
        self.assertEqual([c[2]["provenance"]["sgpminer.group"] for c in self.e.CALLS], ["a", "b", "c"])

    def test_names_are_checked_first(self):
        with self.assertRaises(TypeError) as e:
            self.s.orchestration.mine_by_group(self.graphs(), {}, **{type("T", (str,), {})("min_support"): 1})
        self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)


class Intents(Base):
    def test_the_checked_settings_reach_the_engine(self):
        r = result([0, 1], [[0, 1]])
        scheme = {"name": "a", "vertex_attributes": ("x",), "edge_attributes": ()}
        for call in (lambda: self.s.compute_intents([edge_graph(), edge_graph()], r, object_universe=(1, 0), label_scheme=scheme),
                     lambda: self.s.Miner(object_universe=(1, 0), label_scheme=scheme).intents([edge_graph(), edge_graph()], r)):
            self.e.CALLS.clear()
            call()
            passed = self.engine_calls()[1][0][2]
            self.assertEqual((passed["objects"], "object_universe" in passed), (2, False),   # the first graphs, as objects
                             "the checked settings did not reach the engine")
            self.assertEqual(passed["label_scheme"], {"name": "a", "vertex_attributes": ["x"], "edge_attributes": []},
                             "the checked settings did not reach the engine")


class Targets(Base):
    def test_an_empty_first_target_is_reported_before_a_later_malformed_one(self):
        with self.assertRaises(self.s.Error) as e:
            self.s.enumerate_frequent([edge_graph()], {"extent_contains_any": [[], 5]}, None)
        self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_an_outside_first_target_is_reported_before_a_later_empty_one(self):
        with self.assertRaises(self.s.Error) as e:
            self.s.enumerate_frequent([edge_graph()], {"extent_contains_any": [[3], []]}, None)
        self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)

    def test_valid_targets_pass_as_before(self):
        self.s.enumerate_frequent([edge_graph(), edge_graph()], {"extent_contains_any": ((1,), [0, 1])}, None)
        self.assertEqual(self.engine_calls()[1][0][1][1]["extent_contains_any"], [[1], [0, 1]])


class SaveConsistency(Base):
    G = [edge_graph(), edge_graph(), edge_graph()]

    def save(self, r):
        self.e.CALLS.clear()
        self.s.save_result(r, self.G, os.path.join(tempfile.gettempdir(), "never_written.json"))

    def refused(self, r, message):
        with self.assertRaises(self.s.Error) as e:
            self.save(r)
        self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_object_count_must_match_the_universe_the_writer_takes(self):
        self.save(result([], [], objects=2))                           # a present, empty universe counts as no list
        self.refused(result([0, 1], [[0]], objects=1), COUNT)
        self.save(result([], [[0, 1]], objects=2, listed=False))      # without the key: the first 2 graphs
        self.save(result([0, 2], [[0, 2]]))
        self.assertEqual(self.engine_calls()[0], ["save_result"])

    def test_graph_pattern_extents_must_be_in_the_universe(self):
        self.refused(result([0, 2], [[0, 2]], gp_extents=[[0, 1]]), GP_OUTSIDE)
        self.refused(result([], [[0]], objects=1, listed=False, gp_extents=[[1]]), GP_OUTSIDE)
        self.save(result([0, 2], [[0, 2]], gp_extents=[[0, 2], [2]]))
        self.assertEqual(self.engine_calls()[0], ["save_result"])

    def test_the_graph_count_must_be_the_runs(self):
        self.refused(result([0, 1], [[0, 1]], input_graphs=5), INPUT_COUNT)
        self.refused(result([0, 1], [[0, 1]], input_graphs=2), INPUT_COUNT)
        self.save(result([0, 1], [[0, 1]], input_graphs=3))
        self.assertEqual(self.engine_calls()[0], ["save_result"])

    def test_graph_pattern_extents_must_be_graphs_on_every_route(self):
        r = result([0, 1], [[0]], gp_extents=[[7]])
        for call in (lambda: self.s.compute_intents(self.G, r), lambda: self.s.fca.build(self.G, r)):
            with self.assertRaises(self.s.Error) as e:
                call()
            self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)


class FullLatticeUniverse(Base):
    def lattice(self, *a, **k):
        self.e.CALLS.clear()
        return self.s.fca.full_lattice(*a, **k)

    def pop(self, *extents):
        return [{"vertex_labels": ["A"], "edges": [], "extent": list(e)} for e in extents]

    def test_a_declared_universe_that_is_not_the_first_graphs_is_refused(self):
        for declared in ([1, 2], (1, 2), range(1, 3), [0, 2]):
            with self.subTest(declared=declared):
                with self.assertRaises(self.s.Error) as e:
                    self.lattice(self.pop([1]), 2, object_universe=declared)
                self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(self.e.CALLS, [])

    def test_a_declared_universe_of_the_first_graphs_is_used_as_before(self):
        for declared in ([0, 1], (1, 0), range(2)):
            with self.subTest(declared=declared):
                self.lattice(self.pop([1]), 2, 4, object_universe=declared)
                (name, (sent, objects, limit), _), = self.e.CALLS
                self.assertEqual((name, objects, limit), ("fca_full_lattice", 2, 4))
        self.lattice(self.pop([1]), 2, 4)                              # no declaration: as before
        self.assertEqual(self.engine_calls()[1][0][1][1:], (2, 4))

    def test_a_badly_formed_declaration_is_refused(self):
        with self.assertRaises(self.s.Error) as e:
            self.lattice(self.pop([0]), 2, object_universe=[0])
        self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
        for bad in ({0, 1}, "01", [0, 1.0], [0, True], iter([0, 1])):
            with self.subTest(bad=bad), self.assertRaises(TypeError) as e:
                self.lattice(self.pop([0]), 2, object_universe=bad)
            self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_a_fractional_object_count_is_refused(self):
        with self.assertRaises(self.s.Error):
            self.lattice(self.pop([0]), 2.5)
        self.lattice(self.pop([0]), 2.0)                               # a whole float, as before
        self.assertEqual(self.engine_calls()[1][0][1][1], 2)


class FcaPrefix(Base):
    G = [edge_graph(), edge_graph(), edge_graph()]

    def routes(self):
        return [lambda r, **c: self.s.fca.build(self.G, r, **c),
                lambda r, **c: self.s.fca.save(self.G, r, os.path.join(tempfile.gettempdir(), "never.json"), **c)]

    def test_a_universe_that_is_not_the_first_graphs_is_refused(self):
        # The last result also has an object count that does not match its universe: fca.save runs the save routes'
        # shared check first, so its count text comes before the FCA text there; the first three have only the FCA
        # defect and keep the FCA text on both routes.
        for r, config, on_save in ((result([1, 2], [[1, 2]]), {}, FCA_PREFIX), (result([0, 2], [[0]]), {}, FCA_PREFIX),
                                   (result([], [[1]], objects=2), {"object_universe": [1, 2]}, FCA_PREFIX),
                                   (result([0, 1], [[0]], objects=1), {}, COUNT)):
            for call, want in zip(self.routes(), (FCA_PREFIX, on_save)):
                self.e.CALLS.clear()
                with self.assertRaises(self.s.Error) as e:
                    call(r, **config)
                self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(self.e.CALLS, [])

    def test_the_first_graphs_are_accepted(self):
        for r, config in ((result([0, 1], [[0, 1], [1]]), {}), (result([], [[0]], objects=2), {}),
                          (result([], [[1]], objects=2), {"object_universe": [1, 0]})):
            for call, name in zip(self.routes(), ("fca_build", "fca_save_concept_set")):
                self.e.CALLS.clear()
                call(r, **config)
                self.assertEqual(self.engine_calls()[0], _iso.written(name))


class Scheme(Base):
    def test_label_scheme_token_gets_a_plain_snapshot(self):
        class Names(list):
            pass
        scheme = {"name": "a", "vertex_attributes": Names(["x"]), "edge_attributes": ("y",), "token": "ignored"}
        self.s.label_scheme_token(scheme)
        (name, (passed,), _), = self.e.CALLS
        self.assertIsNot(passed, scheme, "the caller's scheme object reached the engine")
        self.assertEqual(passed, {"name": "a", "vertex_attributes": ["x"], "edge_attributes": ["y"]})
        self.assertEqual((type(passed["vertex_attributes"]), type(passed["edge_attributes"])), (list, list))

    def test_other_values_go_to_the_engine_for_its_own_refusal(self):
        for bad in (None, [], "raw"):
            self.e.CALLS.clear()
            self.s.label_scheme_token(bad)
            self.assertIs(self.engine_calls()[1][0][1][0], bad)
        with self.assertRaises(TypeError) as e:
            self.s.label_scheme_token({"name": "a", "vertex_attributes": 5})
        self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)         # the binding's own text for this case

    def test_rebuild_routes_pass_a_snapshot(self):
        scheme = {"name": "a", "vertex_attributes": ("x",)}
        r = result([0], [[0]])
        self.s.save_result(r, [edge_graph()], os.path.join(tempfile.gettempdir(), "never.json"), label_scheme=scheme)
        passed = self.engine_calls()[1][0][2]["label_scheme"]
        self.assertIsNot(passed, scheme, "the caller's scheme object reached the engine")
        self.assertEqual(passed, {"name": "a", "vertex_attributes": ("x",), "edge_attributes": ()})   # always held


class OpenErrors(Base):
    def test_a_path_with_a_nul_gives_the_fixed_messages(self):
        for call, message in ((lambda: self.s.load_result("a\x00b"), "cannot open or read the result file"),
                              (lambda: self.s.fca.load("a\x00b"),
                               "the concept-set file is not a valid SGP-Miner concept set; nothing was loaded")):
            with self.assertRaises(self.s.Error) as e:
                call()
            self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
            self.assertTrue(e.exception.__suppress_context__)
        self.assertEqual(self.e.CALLS, [])

    def test_engine_never_loaded(self):
        engine_not_loaded()


if __name__ == "__main__":
    unittest.main()
