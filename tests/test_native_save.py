# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""REAL engine: the engine the package would use is loaded (the bundled build, or the folder
named by SGP_MINER_ENGINE_DIR). Small fixed inputs only. Every test checks, at its start and end, that the engine in this
process was loaded from that folder.

- The requested Delta threshold applies also when the search finds no frequent pattern: the pattern of all objects
  (Delta = N) is returned only when N is at least the threshold, on mine, Miner, the facade and mine_by_group.
- The engine's save route refuses an occurrence that maps to a vertex outside its graph also when the graph has no
  vertex sources, and a measurement it cannot convert to a number, before the target file is touched.
- enumerate_frequent's expand and output, and mine_by_group's provenance, must be a dict or None.
- fca.load refuses a concept-set file whose explicit object universe list does not have `objects` entries.
- The rechecks of a run's graphs accept the same graphs with edge endpoints listed in the other order."""
import copy, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
import test_native_controls as N  # noqa: E402
from object_id_oracle import run_graphs_sha256  # noqa: E402  (Pass C: the removed _graphs_sha256)
sgpminer = N.sgpminer
SMALL, CFG = N.SMALL, N.CFG
OUTSIDE = "an occurrence maps to a vertex that is not in its graph"


def one(label):
    return {"vertex_labels": [label], "edges": []}


def summary(result):
    return [(p["extent"], p["delta"]) for p in result["patterns"]], result["arcs"], result["graph_patterns"]


class NoReport(N.Base):
    """Two one-vertex graphs with different labels: at support 2 nothing is frequent, so the search reports nothing."""
    AB = [one("A"), one("B")]

    def routes(self, graphs, **config):
        import sgp_miner_api
        from sgpminer.orchestration import mine_by_group
        n = len(graphs)
        yield "mine", sgpminer.mine(graphs, **config)
        yield "Miner", sgpminer.Miner(**config).mine(graphs)
        yield "facade", sgp_miner_api.mine(graphs, **config)
        yield "mine_by_group", mine_by_group(graphs, {"g": list(range(n))}, **config)["g"]["result"]

    def test_below_the_threshold_nothing_is_returned(self):
        for route, r in self.routes(self.AB, min_support=2, delta_threshold=3):
            with self.subTest(route=route):
                self.assertEqual(summary(r), ([], [], []))
                self.assertEqual(r["record"]["final_threshold"], 3)

    def test_at_the_threshold_the_pattern_of_all_objects_is_kept(self):
        for route, r in self.routes(self.AB, min_support=2, delta_threshold=2):
            with self.subTest(route=route):
                self.assertEqual(summary(r), ([([0, 1], 2)], [], []))

    def test_three_objects(self):
        abc = [one("A"), one("B"), one("C")]
        for delta, expected in ((3, [([0, 1, 2], 3)]), (4, []), (0, [([0, 1, 2], 3)])):
            for route, r in self.routes(abc, min_support=2, delta_threshold=delta):
                with self.subTest(route=route, delta=delta):
                    self.assertEqual(summary(r)[0], expected)

    def test_other_settings(self):
        cases = ((dict(adjust_threshold=False), [one("A"), one("B")], 3, []),
                 (dict(include_single_vertex=False), [one("A"), one("A")], 3, []),       # the only frequent pattern is excluded
                 (dict(include_single_vertex=False), [one("A"), one("A")], 2, [([0, 1], 2)]),
                 (dict(object_universe=[0, 1]), [one("A"), one("B"), one("A")], 3, []),
                 (dict(objects=2), [one("A"), one("B"), one("A")], 2, [([0, 1], 2)]),
                 (dict(support_universe="all"), [one("A"), one("B")], 3, []))
        for extra, graphs, delta, expected in cases:
            r = sgpminer.mine(graphs, min_support=2, delta_threshold=delta, **extra)
            with self.subTest(extra=extra, delta=delta):
                self.assertEqual(summary(r), (expected, [], []))

    def test_with_reports_every_returned_pattern_meets_the_threshold(self):
        for delta in range(0, 7):
            r = sgpminer.mine(SMALL, min_support=2, delta_threshold=delta, max_pattern_number=1000)
            with self.subTest(delta=delta):
                self.assertTrue(r["graph_patterns"], "the search reported patterns")
                self.assertTrue(all(p["delta"] >= delta for p in r["patterns"]))
        r = sgpminer.mine(SMALL, min_support=2, delta_threshold=0, max_pattern_number=1000)
        self.assertIn([0, 1, 2, 3, 4], [extent for extent, _ in summary(r)[0]])   # Delta is then the measure's value


class NativeSave(N.Base):
    def mined(self):
        return sgpminer.mine(SMALL, occurrences=True, **CFG)

    def save(self, result, name, earlier=None):
        path = os.path.join(self.dir, name)
        if earlier is not None:
            with open(path, "wb") as fh:
                fh.write(earlier)
        with self.assertRaises(Exception) as cm:
            sgpminer._sgpminer.save_result(result, SMALL, path, occurrences=True, **CFG)
        if earlier is None:
            self.assertFalse(os.path.lexists(path), "the target was written")
        else:
            with open(path, "rb") as fh:
                self.assertEqual(fh.read(), earlier, "the target was replaced")
        return cm.exception

    def test_an_occurrence_outside_its_graph_is_refused_without_vertex_sources(self):
        bad = copy.deepcopy(self.mined())
        g, mapping = bad["graph_patterns"][0]["occurrences"][0]
        bad["graph_patterns"][0]["occurrences"][0] = (g, [len(SMALL[g]["vertex_labels"])] * len(mapping))
        for earlier in (None, b"EARLIER"):
            with self.subTest(earlier=earlier):
                e = self.save(bad, "occ.json", earlier)
                self.assertIs(type(e), ValueError)  # wording not compared (RD v1.0 §0.2)

    def test_a_measurement_that_is_not_a_number_is_refused_before_writing(self):
        class Bad:
            def __float__(self):
                raise ValueError("not a number here")
        for where, value in (("wall_seconds", "x"), ("wall_seconds", Bad()), ("diagnostics", {"k": "x"}), ("diagnostics", {"k": Bad()})):
            for earlier in (None, b"EARLIER"):
                bad = copy.deepcopy(self.mined())
                bad["record"][where] = value
                bad["record"].pop("object_universe")                 # the binding then takes the first `objects` graphs
                with self.subTest(where=where, value=type(value).__name__, earlier=earlier):
                    e = self.save(bad, "m_%s_%s_%s.json" % (where, type(value).__name__, earlier is None), earlier)   # one target per case
                    self.assertIn(type(e), (TypeError, ValueError))

    def test_a_valid_save_is_written(self):
        r = self.mined()
        path = os.path.join(self.dir, "ok.json")
        sgpminer._sgpminer.save_result(r, SMALL, path, occurrences=True, **CFG)
        self.assertEqual(summary(sgpminer.load_result(path, SMALL))[0], summary(r)[0])


class DictOrNone(N.Base):
    def test_expand_and_output(self):
        for name in ("expand", "output"):
            for value in ([], (), 0, "", [("max_vertices", 3)], False):
                with self.subTest(name=name, value=value):
                    with self.assertRaises(TypeError) as cm:
                        sgpminer.enumerate_frequent(SMALL, **{name: value}, min_support=2)
                    self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        a = sgpminer.enumerate_frequent(SMALL, None, None, min_support=2)
        b = sgpminer.enumerate_frequent(SMALL, {}, {}, min_support=2)
        self.assertEqual(a, b)

    def test_mine_by_group_provenance(self):
        from sgpminer.orchestration import mine_by_group
        for value in ([], (), 0, "", [("k", "v")]):
            with self.subTest(value=value):
                with self.assertRaises(TypeError) as cm:
                    mine_by_group(SMALL, {"g": [0, 1]}, provenance=value, **CFG)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        for value in (None, {}, {"k": "v"}):
            out = mine_by_group(SMALL, {"g": [0, 1]}, provenance=value, **CFG)["g"]["result"]
            self.assertEqual(out["record"]["provenance"]["sgpminer.group"], "g")


class ConceptSetUniverse(N.Base):
    def test_a_universe_list_of_another_length_is_refused(self):
        import gzip
        import test_fca_load_checks as F
        for objects, universe in ((2, [0, 1, 2]), (3, [0, 1])):
            doc = F.valid_doc()
            doc["universe"]["objects"], doc["universe"]["object_universe"] = objects, universe
            path = self.write("c.json.gz", gzip.compress(F.finish(doc)))
            with self.subTest(objects=objects, universe=universe):
                with self.assertRaises(Exception) as cm:
                    sgpminer.fca.load(path)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual([k["extent"] for k in sgpminer.fca.load(self.write("v.json.gz", gzip.compress(F.finish(F.valid_doc())))).concepts],
                         [[0, 1], [0]])


class ReversedEndpoints(N.Base):
    """Only that the rechecks do not refuse the same graphs written with reversed endpoints (no other digest question)."""
    def reversed_graphs(self):
        return [dict(g, edges=[[b, a, label] for a, b, label in g["edges"]]) for g in SMALL]

    def test_the_rechecks_accept_reversed_endpoints(self):
        rev = self.reversed_graphs()
        self.assertNotEqual(rev, SMALL)
        r = sgpminer.mine(SMALL, **CFG)
        self.assertEqual(run_graphs_sha256(sgpminer, rev), r["record"]["input_graphs_sha256"])
        for name in ("r.json", "r.json.gz"):
            path = os.path.join(self.dir, name)
            sgpminer.save_result(r, rev, path, **CFG)
            with self.subTest(file=name):
                self.assertEqual(summary(sgpminer.load_result(path, rev))[0], summary(r)[0])
                self.assertEqual(summary(sgpminer.load_result(path, SMALL))[0], summary(r)[0])
        self.assertEqual(sgpminer.compute_intents(rev, r, **CFG), sgpminer.compute_intents(SMALL, r, **CFG))
        self.assertEqual(sgpminer.Miner(**CFG).intents(rev, r), sgpminer.Miner(**CFG).intents(SMALL, r))
        self.assertEqual(sgpminer.fca.build(rev, r, **CFG).to_json(), sgpminer.fca.build(SMALL, r, **CFG).to_json())
        cpath = os.path.join(self.dir, "c.json")
        sgpminer.fca.save(rev, r, cpath, **CFG)
        loaded = sgpminer.load_result(os.path.join(self.dir, "r.json"))
        self.assertEqual(summary(sgpminer.load_result(os.path.join(self.dir, "r.json"), rev))[0], summary(loaded)[0])
        self.assertEqual(sgpminer.compute_intents(rev, loaded, **CFG), sgpminer.compute_intents(SMALL, loaded, **CFG))


if __name__ == "__main__":
    unittest.main()
