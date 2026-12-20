# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""REAL engine (the engine the package would use: the bundled build, or SGP_MINER_ENGINE_DIR), small fixed inputs only.
Intents on a result whose object universe is not the first graphs are refused (the engine's intent route enumerated over
another universe and gave wrong intents); first-graph intents equal the intents of those graphs mined alone; a
frequent-enumeration call with explicit objects is unchanged; the memory-saving writer still writes the engine writer's bytes. Every test checks
at its start and end that the engine in this process was loaded from that engine folder."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_native_controls import Base, path_graph, sgpminer, RAW  # noqa: E402

G = [path_graph("Q", "R"), path_graph("A", "B"), path_graph("A", "B", "Q", "R"), path_graph("X", "Y"), path_graph("C", "D")]
CFG = dict(min_support=1, delta_threshold=1, max_pattern_number=1000, include_single_vertex=False)
INTENT_PREFIX = "compute_intents and Miner.intents refuse an object universe that is not the first graphs (version 1.0)"
FREQUENT_PREFIX = "enumerate_frequent refuses an object universe that is not the first graphs (version 1.0)"


def intent_sets(ir):
    canon = [sgpminer.canonical_serialization({"vertex_labels": g["vertex_labels"], "edges": [tuple(e) for e in g["edges"]]})
             for g in ir["graph_patterns"]]
    return sorted(sorted(canon[j] for j in ints) for ints in ir["intents"])


class IntentUniverse(Base):
    def test_a_non_prefix_result_is_refused(self):
        full = sgpminer.mine(G, object_universe=[1, 2, 4], **CFG)
        for call in (lambda: sgpminer.compute_intents(G, full, **CFG), lambda: sgpminer.Miner(**CFG).intents(G, full),
                     lambda: sgpminer.compute_intents(G, full, object_universe=[1, 2, 4], **CFG)):
            with self.assertRaises(sgpminer.Error) as e:
                call()
            self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)

    def test_first_graph_intents_equal_those_graphs_mined_alone(self):
        for k in (3, 5):
            sub = G[:k]
            alone = sgpminer.compute_intents(sub, sgpminer.mine(sub, **CFG), **CFG)
            prefix = sgpminer.compute_intents(G, sgpminer.mine(G, objects=k, **CFG), objects=k, **CFG)
            self.assertEqual(intent_sets(prefix), intent_sets(alone))
            self.assertTrue(any(intent_sets(alone)), "no intents to compare")


class FrequentUniverse(Base):
    def test_an_explicit_objects_call_is_unchanged_and_non_prefix_is_refused(self):
        explicit = sgpminer.enumerate_frequent(G, None, None, objects=len(G), min_support=1, max_graph_size=-1,
                                           include_single_vertex=True)
        default = sgpminer.enumerate_frequent(G, None, None, min_support=1, max_graph_size=-1, include_single_vertex=True)
        self.assertEqual([(p["id"], p["extent"]) for p in explicit["patterns"]], [(p["id"], p["extent"]) for p in default["patterns"]])
        self.assertTrue(explicit["patterns"])
        with self.assertRaises(sgpminer.Error) as e:
            sgpminer.enumerate_frequent(G, None, None, object_universe=[1, 2, 4], min_support=1)
        self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
        # the binding takes no object_universe: a first-graphs universe is passed as `objects`, with the same result
        first = sgpminer.enumerate_frequent(G, None, None, object_universe=[2, 0, 1], min_support=1)
        self.assertEqual(first, sgpminer.enumerate_frequent(G, None, None, objects=3, min_support=1))
        self.assertTrue(first["patterns"])


class WriterBytes(Base):
    def test_memory_saving_writer_writes_the_engine_writers_bytes(self):
        import streaming_interchange as si
        mined = sgpminer.mine(G, **CFG)
        for name in ("r.json", "r.json.gz"):
            a, b = os.path.join(self.dir, "engine_" + name), os.path.join(self.dir, "stream_" + name)
            sgpminer.save_result(mined, G, a, **CFG)
            si.save_result_streaming(mined, G, b, label_scheme=RAW, **CFG)
            with open(a, "rb") as fa, open(b, "rb") as fb:
                ra, rb = fa.read(), fb.read()
            if name.endswith(".gz"):
                import gzip
                ra, rb = gzip.decompress(ra), gzip.decompress(rb)
            self.assertEqual(ra, rb)


if __name__ == "__main__":
    unittest.main()
