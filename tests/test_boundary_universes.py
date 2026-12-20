# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Python-boundary checks (stand-in engine; no compiled engine is loaded): object universes that are not the first
graphs on the intent and frequent-enumeration routes, numbers that are not whole (FCA objects and group members), edge
endpoints, the memory-saving writer's second pass and concept-set pattern extents. Each refusal happens before any
stand-in call, with fixed text; valid calls reach the stand-in with equal values, as before."""
import decimal, fractions, json, os, sys, tempfile, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
from test_python_boundary import Base, engine_not_loaded  # noqa: E402
from test_python_boundary import gp_id as PB_ID  # noqa: E402  (a valid pattern id for a graph)
import test_python_boundary as _iso  # noqa: E402
import test_fca_load_checks as FL  # noqa: E402
import test_command_checks as HARNESS  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

INTENT_PREFIX = "compute_intents and Miner.intents refuse an object universe that is not the first graphs (version 1.0)"
FREQUENT_PREFIX = "enumerate_frequent refuses an object universe that is not the first graphs (version 1.0)"
OBJECTS = "'objects' must be a whole number from 0 up, and not too large"
NOT_WHOLE = "a group member is not a whole number"
SECOND_PASS = ("the result read differently on the writer's second pass (use lists, not one-pass iterators); "
               "nothing was written")
REACHED = "a universe that is not the first graphs reached the engine"
CUT = "a number that is not whole was cut"


def edge_graph():
    return {"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}


def result(universe, extents, objects=None):
    rec = {"objects": len(universe) if objects is None else objects, "object_universe": list(universe),
           "final_threshold": 1, "engine_version": "x"}
    return {"record": rec, "patterns": [{"extent": list(e), "delta": 1} for e in extents], "arcs": [], "graph_patterns": []}


class Refusals(Base):
    def assert_refused(self, call, message, reason, error=None):
        try:
            call()
        except (error or self.s.Error) as e:
            self.assertTrue(str(e))  # wording not compared (RD v1.0 §0.2)
        else:
            self.fail(reason)
        self.assertEqual(self.e.CALLS, [], reason)

    def assert_passed(self, call, name):
        self.e.CALLS.clear()
        call()
        self.assertEqual(self.engine_calls()[0], [name])
        return self.engine_calls()[1][0]


class IntentUniverse(Refusals):
    G = [edge_graph() for _ in range(5)]

    def routes(self):
        return [lambda r, **c: self.s.compute_intents(self.G, r, **c),
                lambda r, **c: self.s.Miner(**c).intents(self.G, r)]

    def test_a_result_universe_that_is_not_the_first_graphs_is_refused(self):
        for r in (result([1, 2, 4], [[1, 2]]), result([1, 2, 4], [[1]], objects=0), result([0, 2], [[0]]),
                  result((1,), [[1]]), result(range(1, 3), [[1]])):
            for call in self.routes():
                self.e.CALLS.clear()
                self.assert_refused(lambda: call(r), INTENT_PREFIX, REACHED)

    def test_a_setting_universe_that_is_not_the_first_graphs_is_refused(self):
        for given in ([1, 3], (4,), range(2, 4), [0, 0]):
            for r in (result([], [[list(given)[0]]], objects=0), result([0, 1, 2, 3, 4], [[1]])):
                for call in self.routes():
                    self.e.CALLS.clear()
                    self.assert_refused(lambda: call(r, object_universe=given), INTENT_PREFIX, REACHED)

    def test_the_first_graphs_pass_as_before(self):
        for r, config in ((result([0, 1], [[0, 1]]), {}), (result([1, 0, 2], [[1]]), {}), (result([], [[0]], objects=2), {}),
                          (result([], [[1]], objects=0), {"object_universe": (1, 0)}),
                          (result(range(3), [[2]]), {"object_universe": range(3)}), (result([], [[0]], objects=1), {})):
            for call in self.routes():
                self.assert_passed(lambda: call(r, **config), "compute_intents")

    def test_values_that_are_not_whole_numbers_are_left_to_the_engine(self):
        for call in self.routes():
            self.assert_passed(lambda: call(result([0, "a"], [[0]])), "compute_intents")


class FrequentUniverse(Refusals):
    G = [edge_graph() for _ in range(5)]

    def test_a_universe_that_is_not_the_first_graphs_is_refused(self):
        for given in ([1, 2, 4], (3,), range(1, 4), [0, 0], [0, 2]):
            self.e.CALLS.clear()
            self.assert_refused(lambda: self.s.enumerate_frequent(self.G, None, None, object_universe=given, min_support=2),
                                FREQUENT_PREFIX, REACHED)

    def test_other_settings_reach_the_engine_unchanged(self):
        for config in ({"objects": 5, "min_support": 2, "max_graph_size": -1, "include_single_vertex": True},    # an explicit objects call
                       {"object_universe": None},
                       {"object_universe": [0, "a"]}, {}):
            name, args, kwargs = self.assert_passed(lambda: self.s.enumerate_frequent(self.G, None, None, **config),
                                                    "enumerate_frequent")
            sent = {k: v for k, v in config.items() if not (k == "object_universe" and v is None)}   # None: all graphs
            self.assertEqual(kwargs, sent, "the settings were changed")
            self.assertEqual((args[1], args[2]), ({}, {}))

    def test_a_first_graphs_universe_is_passed_as_objects(self):
        for config, sent in (({"object_universe": [2, 0, 1]}, {"objects": 3}), ({"object_universe": range(5)}, {"objects": 5}),
                             ({"object_universe": (0,), "min_support": 2}, {"objects": 1, "min_support": 2})):
            name, args, kwargs = self.assert_passed(lambda: self.s.enumerate_frequent(self.G, None, None, **config),
                                                    "enumerate_frequent")
            self.assertEqual(kwargs, sent)


class WholeNumbers(Refusals):
    def test_full_lattice_objects(self):
        pop = [{"id": "p", "vertex_labels": ["A"], "edges": [], "extent": [0]}]
        for bad in (decimal.Decimal("3.5"), fractions.Fraction(7, 2), decimal.Decimal("0.5")):
            self.e.CALLS.clear()
            self.assert_refused(lambda: self.s.fca.full_lattice(pop, bad), OBJECTS, CUT)
        for good, want in ((3, 3), (3.0, 3), (decimal.Decimal("3"), 3), (fractions.Fraction(6, 2), 3), ("3", 3), (True, 1)):
            name, args, _ = self.assert_passed(lambda: self.s.fca.full_lattice(pop, good), "fca_full_lattice")
            self.assertEqual((args[1], type(args[1])), (want, int))

    def test_group_members(self):
        G = [edge_graph() for _ in range(4)]
        for bad in (decimal.Decimal("2.5"), fractions.Fraction(3, 2)):
            self.e.CALLS.clear()
            self.assert_refused(lambda: self.s.orchestration.mine_by_group(G, {"a": [0, 1], "b": [0, bad]}), NOT_WHOLE, CUT)
        self.e.CALLS.clear()
        out = self.s.orchestration.mine_by_group(G, {"a": [0, decimal.Decimal("1"), 3.0, "2"]})
        self.assertEqual(out["a"]["indices"], [0, 1, 3, 2])
        self.assertEqual(self.engine_calls()[0], ["mine"])


class Endpoints(Base):
    def test_a_non_whole_endpoint_is_refused(self):
        import sgp_miner_api as api
        for bad in (1.7, decimal.Decimal("1.5"), fractions.Fraction(3, 2)):
            for role in ("pattern", "host"):
                try:
                    api._graph({"vertex_labels": ["A", "B", "C"], "edges": [[0, bad, "e"]]}, role)
                except api.GraphContractError as e:
                    self.assertTrue(str(e))  # wording not compared (RD v1.0 §0.2)
                else:
                    self.fail("a non-whole endpoint was cut")
        for good in (1, 1.0, decimal.Decimal("1"), "1"):
            g = api._graph({"vertex_labels": ["A", "B"], "edges": [[0, good, "e"]]}, "pattern")
            self.assertEqual(g["edges"], [(0, 1, "e")])
        for bad in (True, False):                     # E-rc25-02 (registered): not positions; read as 1/0 before
            with self.assertRaises(api.GraphContractError):
                api._graph({"vertex_labels": ["A", "B"], "edges": [[1, bad, "e"]]}, "pattern")
        self.assertEqual(self.e.CALLS, [])


class TwoPass(Base):
    def save(self, mined, path, exclusive):
        import streaming_interchange as si
        with mock.patch.dict(sys.modules, {"sgpminer": HARNESS.stand_in_engine()}):
            return si.save_result_streaming(mined, HARNESS.GRAPHS, path, label_scheme=HARNESS.RAW, exclusive=exclusive, **HARNESS.CFG)

    def test_a_result_that_reads_differently_is_not_published(self):
        import streaming_interchange as si
        d = tempfile.mkdtemp()
        for exclusive in (False, True):
            for part in ("patterns", "graph_patterns"):
                mined = HARNESS.tiny_result()
                mined["graph_patterns"] = [{"id": PB_ID({"vertex_labels": ["A"], "edges": []}), "vertex_labels": ["A"], "edges": [], "extent": [0],
                                            "occurrences": []}]
                mined[part] = (x for x in mined[part])                      # one-pass
                path = os.path.join(d, "r_%s_%s.json.gz" % (part, exclusive))
                try:
                    self.save(mined, path, exclusive)
                    message = None
                except si.InterchangeError as e:
                    message = str(e)
                self.assertFalse(os.path.exists(path), "a file whose second pass differs was published")
                # A one-pass iterator is outside the supported-input contract: it is refused before it is read and
                # before anything is staged, so the second-pass refusal (which stays) is not reached by it.
                self.assertIsNotNone(message, "a one-pass iterator was accepted")  # wording not compared (RD v1.0 §0.2)
        left = sorted(os.listdir(d))                # refused before staging: no staging file on either route
        self.assertEqual(left, [], "a partial file was left")

    def test_a_second_pass_that_differs_is_not_published(self):
        """The second-pass safeguard itself: a result that passes every input check, whose second pass is made to give
        other bytes (the document builder is patched for the second pass only). Nothing is published; a library save
        removes its staging file, an exclusive (command) save keeps it (nothing is removed by name)."""
        import streaming_interchange as si
        real = si._document

        def differing(req, content_sha256):
            doc = real(req, content_sha256)
            if content_sha256 is not None:                              # the second pass only
                doc["scientific"]["final_threshold"] = doc["scientific"]["final_threshold"] + 1
            return doc
        d = tempfile.mkdtemp()
        import shutil
        self.addCleanup(shutil.rmtree, d, True)
        for exclusive in (False, True):
            for suffix in (".json", ".json.gz"):
                path = os.path.join(d, "r_%s%s" % (exclusive, suffix))
                with mock.patch.object(si, "_document", differing):
                    with self.assertRaises(si.InterchangeError) as e:
                        self.save(HARNESS.tiny_result(), path, exclusive)
                self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertFalse(os.path.exists(path), "a file whose second pass differs was published")
        left = sorted(os.listdir(d))
        self.assertEqual(left, [], "a save left its staging file")       # rc25, E-rc25-23: exclusive saves too
        for name in ("r_False.json", "r_True.json"):                   # control: unpatched, the same saves publish
            path = os.path.join(d, "ok_" + name)
            self.save(HARNESS.tiny_result(), path, name.startswith("r_True"))
            self.assertTrue(os.path.exists(path))

    def test_plain_results_are_written_as_before(self):
        from test_rc25_loadsplit import _ref_canon as _canon      # v1.5's canonical form, verbatim
        import gzip, hashlib
        d = tempfile.mkdtemp()
        for name in ("r.json", "r.json.gz"):
            path = os.path.join(d, name)
            digest = self.save(HARNESS.tiny_result(), path, False)
            raw = open(path, "rb").read()
            self.assertEqual(digest, hashlib.sha256(raw).hexdigest())
            j = json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)
            stored = j.pop("content_sha256")
            self.assertEqual(hashlib.sha256((_canon(j) + "\n").encode()).hexdigest(), stored)
        self.assertEqual(sorted(os.listdir(d)), ["r.json", "r.json.gz"])


class ConceptSetPatterns(unittest.TestCase):
    def setUp(self):
        engine_not_loaded()
        self.s, self.e, _ = FL.load_package()
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        engine_not_loaded()

    def load(self, extent, name):
        doc = FL.valid_doc()
        doc["scientific"]["patterns"][0]["extent"] = extent
        p = os.path.join(self.d, name)
        with open(p, "wb") as f:
            f.write(FL.finish(doc))
        self.e.CALLS.clear()
        try:
            self.s.fca.load(p)
        except self.s.Error as e:
            return str(e)
        return None

    def test_a_pattern_extent_outside_the_universe_is_refused(self):
        for extent in ([3], [0, 4], [999], [2, 3]):              # the universe is 0, 1, 2 of 4 input graphs
            message = self.load(extent, "bad.json")
            self.assertEqual(self.e.CALLS, [], "the native loader was reached")
            self.assertIsNotNone(message, "an extent outside the universe was loaded")  # wording not compared (RD v1.0 §0.2)

    def test_extents_in_the_universe_load_as_before(self):
        for extent in ([0, 1], [2], [], [0, 1, 2]):
            self.assertIsNone(self.load(extent, "good.json"))
            self.assertEqual([c[0] for c in self.e.CALLS], ["fca_load_concept_set"])


class EngineNeverLoaded(unittest.TestCase):
    def test_engine_never_loaded(self):
        engine_not_loaded()


if __name__ == "__main__":
    unittest.main()
