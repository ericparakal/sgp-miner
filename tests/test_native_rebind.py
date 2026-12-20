# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""REAL engine: the engine the package would use is loaded (the bundled build, or SGP_MINER_ENGINE_DIR). Small fixed
inputs only. Every test checks, at its start and end, that the engine in this process was loaded from that engine folder.

A mine() result carries a digest of its labelled graphs; saving it, its intents and its concept sets refuse other graphs of
the same number and settings that differ from the run's, with the engine's writer and with the memory-saving writer. A
loaded result is compared through its stored object identities. With the run's own graphs and settings, every output is
the same as for the same result with its digest removed (the digest is never saved). A result of attributed graphs also
carries the digest, computed over the labels resolved under the run's scheme (E25; rc25 registered difference E-rc25-18)."""
import gzip, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_native_controls as N  # noqa: E402
from object_id_oracle import run_graphs_sha256  # noqa: E402  (Pass C: the removed _graphs_sha256)
sgpminer = N.sgpminer
SMALL, CFG, RAW = N.SMALL, N.CFG, N.RAW
NOT_GRAPHS = "the graphs given are not the run's graphs: they do not match the result's graph identity"
NOT_COUNT = "the graphs given are not the run's graphs: their number differs from the result's input graph count"
SETTING = "a setting differs from the run's setting: '%s'"


def other_graphs():
    gs = [dict(g) for g in SMALL]
    gs[2] = N.path_graph("C", "E")                      # the same number of graphs; one label differs
    return gs


def without_digest(result):
    out = dict(result)
    out["record"] = {k: v for k, v in result["record"].items() if k != "input_graphs_sha256"}
    return out


class Base(N.Base):
    def path(self, name):
        return os.path.join(self.dir, name)

    def read(self, name):
        with open(self.path(name), "rb") as f:
            return f.read()

    def refused(self, text, fn, *a, **k):
        with self.assertRaises(Exception) as cm:
            fn(*a, **k)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)


class RunIdentity(Base):
    def test_mine_records_the_graph_digest_and_nothing_else_changes(self):
        r = sgpminer.mine(SMALL, **CFG)
        self.assertRegex(r["record"]["input_graphs_sha256"], "^[0-9a-f]{64}$")
        self.assertEqual(r["record"]["input_graphs_sha256"], run_graphs_sha256(sgpminer, SMALL))
        self.assertEqual(sgpminer.Miner(**CFG).mine(SMALL)["record"]["input_graphs_sha256"], r["record"]["input_graphs_sha256"])
        from sgpminer.orchestration import mine_by_group
        group = mine_by_group(SMALL, {"x": [0, 1, 3]}, **CFG)["x"]["result"]
        self.assertEqual(group["record"]["input_graphs_sha256"], run_graphs_sha256(sgpminer, [SMALL[0], SMALL[1], SMALL[3]]))
        att = [{"vertex_attributes": [{"e": x} for x in g["vertex_labels"]],
                "edges": [[a, b, {"o": lab}] for a, b, lab in g["edges"]]} for g in SMALL]
        ra = sgpminer.mine(att, label_scheme={"name": "el", "vertex_attributes": ["e"], "edge_attributes": ["o"]}, **CFG)
        # E-rc25-18 (E25): an attributed run records exactly one extra key, the digest of its resolved graphs; its equality
        # with the A+ oracle digest is qualification item QS-5 (the oracle is not part of the package)
        self.assertRegex(ra["record"]["input_graphs_sha256"], "^[0-9a-f]{64}$")
        rb = sgpminer.mine(att, label_scheme={"name": "el", "vertex_attributes": ["e"], "edge_attributes": ["o"]}, **CFG)
        self.assertEqual(ra["record"]["input_graphs_sha256"], rb["record"]["input_graphs_sha256"])

    def test_the_digest_does_not_change_the_outputs(self):
        # Both results come from this package: one with the digest, one without it. This shows that the digest changes no
        # output.
        from streaming_interchange import save_result_streaming
        r = sgpminer.mine(SMALL, **CFG)
        plain = without_digest(r)
        for name in ("a.json", "a.json.gz"):
            sgpminer.save_result(r, SMALL, self.path("with_" + name), **CFG)
            sgpminer.save_result(plain, SMALL, self.path("without_" + name), **CFG)
            save_result_streaming(r, SMALL, self.path("stream_" + name), label_scheme=RAW, **CFG)
            self.assertEqual(self.read("with_" + name), self.read("without_" + name))
            self.assertEqual(self.read("with_" + name), self.read("stream_" + name))
            sgpminer.fca.save(SMALL, r, self.path("cs_with_" + name), **CFG)
            sgpminer.fca.save(SMALL, plain, self.path("cs_without_" + name), **CFG)
            self.assertEqual(self.read("cs_with_" + name), self.read("cs_without_" + name))
        self.assertEqual(sgpminer.compute_intents(SMALL, r, **CFG), sgpminer.compute_intents(SMALL, plain, **CFG))
        self.assertEqual(sgpminer.fca.build(SMALL, r, **CFG).to_json(), sgpminer.fca.build(SMALL, plain, **CFG).to_json())
        doc = json.loads(gzip.decompress(self.read("with_a.json.gz")))
        self.assertNotIn("input_graphs_sha256", json.dumps(doc))        # never saved

    def test_other_graphs_of_the_same_number_are_refused_on_every_route(self):
        from streaming_interchange import save_result_streaming
        import sgp_miner_api
        r, gs = sgpminer.mine(SMALL, **CFG), other_graphs()
        calls = [lambda: sgpminer.save_result(r, gs, self.path("x.json"), **CFG),
                 lambda: sgpminer.compute_intents(gs, r, **CFG),
                 lambda: sgpminer.Miner(**CFG).intents(gs, r),
                 lambda: sgpminer.fca.build(gs, r, **CFG),
                 lambda: sgpminer.fca.save(gs, r, self.path("c.json"), **CFG),
                 lambda: save_result_streaming(r, gs, self.path("s.json"), label_scheme=RAW, **CFG),
                 lambda: sgp_miner_api.save_result(r, gs, self.path("f.json"), **CFG)]
        for i, call in enumerate(calls):
            with self.subTest(route=i):
                self.refused(NOT_GRAPHS, call)
        self.assertEqual(sorted(os.listdir(self.dir)), [])

    def test_a_loaded_result_is_compared_with_its_stored_identities(self):
        r = sgpminer.mine(SMALL, **CFG)
        sgpminer.save_result(r, SMALL, self.path("a.json"), **CFG)
        loaded = sgpminer.load_result(self.path("a.json"))
        sgpminer.save_result(loaded, SMALL, self.path("b.json"), **CFG)
        self.assertEqual(self.read("a.json"), self.read("b.json"))
        self.refused(NOT_GRAPHS, sgpminer.save_result, loaded, other_graphs(), self.path("c.json"), **CFG)
        self.refused(NOT_GRAPHS, sgpminer.compute_intents, other_graphs(), loaded, **CFG)
        named = [dict(g, object_id="o%d" % i) for i, g in enumerate(SMALL)]
        rn = sgpminer.mine(named, object_id_scheme="s", **CFG)
        sgpminer.save_result(rn, named, self.path("n.json"), object_id_scheme="s", **CFG)
        ln = sgpminer.load_result(self.path("n.json"))
        sgpminer.save_result(ln, named, self.path("n2.json"), object_id_scheme="s", **CFG)
        self.assertEqual(self.read("n.json"), self.read("n2.json"))
        renamed = [dict(g, object_id="p%d" % i) for i, g in enumerate(SMALL)]
        self.refused(NOT_GRAPHS, sgpminer.save_result, ln, renamed, self.path("n3.json"), object_id_scheme="s", **CFG)

    def test_intents_and_concept_sets_refuse_another_number_of_graphs(self):
        r = sgpminer.mine(SMALL, **CFG)
        more = SMALL + [N.path_graph("A")]
        self.refused(NOT_COUNT, sgpminer.compute_intents, more, r, **CFG)
        self.refused(NOT_COUNT, sgpminer.fca.build, more, r, **CFG)
        self.refused(NOT_COUNT, sgpminer.fca.save, more, r, self.path("c.json"), **CFG)


class RunSettings(Base):
    def test_settings_that_differ_from_the_run_are_refused(self):
        from streaming_interchange import save_result_streaming
        r = sgpminer.mine(SMALL, **CFG)
        cases = [("min_support", lambda c: sgpminer.save_result(r, SMALL, self.path("x.json"), **c)),
                 ("delta_threshold", lambda c: sgpminer.fca.save(SMALL, r, self.path("c.json"), **c)),
                 ("include_single_vertex", lambda c: sgpminer.compute_intents(SMALL, r, **c)),
                 ("support_universe", lambda c: sgpminer.fca.build(SMALL, r, **c)),
                 ("max_pattern_number", lambda c: save_result_streaming(r, SMALL, self.path("s.json"), label_scheme=RAW, **c))]
        other = {"min_support": 3, "delta_threshold": 2, "include_single_vertex": False, "support_universe": "all",
                 "max_pattern_number": 999}
        for key, call in cases:
            with self.subTest(setting=key):
                self.refused(SETTING % key, call, dict(CFG, **{key: other[key]}))
        self.refused(SETTING % "label_scheme", sgpminer.save_result, r, SMALL, self.path("y.json"),
                     label_scheme={"name": "other", "vertex_attributes": ["label"], "edge_attributes": ["label"]}, **CFG)
        self.assertEqual(sorted(os.listdir(self.dir)), [])

    def test_the_run_settings_in_other_spellings_are_accepted(self):
        r = sgpminer.mine(SMALL, support_universe="all", tie_rule="evict", **CFG)
        sgpminer.save_result(r, SMALL, self.path("a.json"), support_universe="all-transactions", tie_rule="evict-all-tied",
                             label_scheme=dict(RAW), **CFG)
        sgpminer.save_result(r, SMALL, self.path("b.json"), support_universe="all", tie_rule="evict", **CFG)
        self.assertEqual(self.read("a.json"), self.read("b.json"))
        sgpminer.compute_intents(SMALL, r, support_universe="all_transactions", delta_threshold=4, **{
            k: v for k, v in CFG.items() if k != "delta_threshold"})           # Delta is not read by the intents


if __name__ == "__main__":
    unittest.main()
