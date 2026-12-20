# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""REAL engine: the engine the package would use is loaded (the bundled build, or SGP_MINER_ENGINE_DIR). Small fixed
inputs only. Every test checks, at its start and end, that the engine in this process was loaded from that engine folder.

- Intents with a first-graphs object_universe setting equal those with `objects` set to its length.
- The memory-saving writer writes the engine writer's bytes for an explicit universe that is not the first graphs.
- A label scheme name the engine refuses is refused before the engine, and valid attributed mining is unchanged."""
import hashlib, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_native_controls as N  # noqa: E402
sgpminer = N.sgpminer
SMALL, CFG, RAW = N.SMALL, N.CFG, N.RAW


class Base(N.Base):
    pass


class Intents(Base):
    def test_a_first_graphs_universe_gives_the_intents_of_objects(self):
        r = sgpminer.mine(SMALL, objects=3, **CFG)
        expected = sgpminer.compute_intents(SMALL, r, objects=3, **CFG)
        for universe in ([0, 1, 2], (2, 0, 1), range(3), range(2, -1, -1)):
            with self.subTest(universe=universe):
                self.assertEqual(sgpminer.compute_intents(SMALL, r, object_universe=universe, **CFG), expected)
                self.assertEqual(sgpminer.Miner(object_universe=universe, **CFG).intents(SMALL, r), expected)
        listed = sgpminer.mine(SMALL, object_universe=[2, 0, 1], **CFG)
        self.assertEqual(sgpminer.compute_intents(SMALL, listed, object_universe=[2, 0, 1], **CFG),
                         sgpminer.compute_intents(SMALL, listed, objects=3, **CFG))


class WriterBytes(Base):
    def test_an_explicit_universe_is_saved_as_the_engine_writer_saves_it(self):
        from streaming_interchange import save_result_streaming
        for universe in ([1, 2, 4], [0, 2, 3], [0, 1, 2]):
            r = sgpminer.mine(SMALL, object_universe=universe, **CFG)
            for name in ("u.json", "u.json.gz"):
                with self.subTest(universe=universe, name=name):
                    a, b = os.path.join(self.dir, "engine_" + name), os.path.join(self.dir, "stream_" + name)
                    sgpminer.save_result(r, SMALL, a, label_scheme=RAW, object_universe=universe, **CFG)
                    save_result_streaming(r, SMALL, b, label_scheme=RAW, object_universe=universe, **CFG)
                    with open(a, "rb") as fa, open(b, "rb") as fb:
                        self.assertEqual(hashlib.sha256(fb.read()).hexdigest(), hashlib.sha256(fa.read()).hexdigest(),
                                         "the streaming bytes differ from the engine's")
                    self.assertEqual(len(sgpminer.load_result(b, SMALL)["patterns"]), len(r["patterns"]))


class Schemes(Base):
    def test_a_bad_scheme_name_is_refused_before_the_engine_and_valid_schemes_mine_as_before(self):
        graphs = [{"vertex_attributes": [{"element": x} for x in labels],
                   "edges": [[i, i + 1, {"order": "1"}] for i in range(len(labels) - 1)]}
                  for labels in (("C", "N", "O"), ("C", "N"), ("O", "S"), ("C", "N"), ("C", "N"))]
        scheme = {"name": "element", "vertex_attributes": ["element"], "edge_attributes": ["order"]}
        with self.assertRaises(sgpminer.Error) as cm:
            sgpminer.mine(graphs, label_scheme=dict(scheme, name="bad name"), **CFG)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        labelled = [{"vertex_labels": [v["element"] for v in g["vertex_attributes"]],
                     "edges": [[a, b, "1"] for a, b, _ in g["edges"]]} for g in graphs]
        a = sgpminer.mine(graphs, label_scheme=scheme, **CFG)
        b = sgpminer.mine(labelled, **CFG)
        self.assertEqual(sorted(p["extent"] for p in a["patterns"]), sorted(p["extent"] for p in b["patterns"]))


if __name__ == "__main__":
    unittest.main()
