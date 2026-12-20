# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""record["effective_config"]: the settings the engine used, in the form of a saved file's mining_parameters: every
spelling gives the engine's name, every entry point gives the same record, and each result has its own copy.

These tests were moved unchanged, with the helpers they use, from an earlier test module that is not distributed.
"""
import copy
import gzip
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.environ.get("SGP_MINER_ENGINE_DIR") or os.path.join(ROOT, "engine", "prebuilt"), os.path.join(ROOT, "lib")]

import sgpminer                                                        # noqa: E402
import sgp_miner_api as api                                            # noqa: E402
import streaming_interchange as si                                     # noqa: E402

RAW = sgpminer.RAW_LABEL_SCHEME
KEYS = {"objects", "object_universe", "min_support", "delta_threshold", "max_pattern_number", "adjust_threshold",
        "max_graph_size", "include_single_vertex", "support_universe", "tie_rule", "backend", "measure",
        "collect_occurrences", "object_id_scheme", "label_scheme"}


def path(*labels):
    return {"vertex_labels": list(labels), "edges": [[i, i + 1, "e"] for i in range(len(labels) - 1)]}


GRAPHS = [path("A", "B", "C"), path("A", "B"), path("C", "D"), path("A", "B"), path("A", "B")]
TIED = [path("A", "B"), path("C", "D"), path("A", "B"), path("C", "D")]
BASE = dict(min_support=2, delta_threshold=1, max_pattern_number=1000)
UNIVERSE = {"scientific": ("scientific",), "all-transactions": ("all", "all-transactions", "all_transactions")}
TIE = {"fail-closed": ("fail", "fail-closed"), "evict-all-tied": ("evict", "evict-all", "evict-all-tied")}


def same(a, b):
    """Equal in value and in type, at every level (True is not 1, and 5 is not 5.0)."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(map(same, a, b))
    return a == b


TRIPLE = dict(include_single_vertex=False, support_universe="all", tie_rule="evict-all")


class EffectiveConfig(unittest.TestCase):
    def save(self, writer, result, graphs, config, suffix=".json"):
        f = {"engine": sgpminer.save_result, "streaming": si.save_result_streaming}[writer]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "o" + suffix)
            f(result, graphs, p, label_scheme=RAW, **config)
            with open(p, "rb") as fh:
                data = fh.read()
            loaded = sgpminer.load_result(p)
        doc = json.loads(gzip.decompress(data) if suffix.endswith(".gz") else data)
        self.assertNotIn(b"effective_config", gzip.decompress(data) if suffix.endswith(".gz") else data)
        return data, doc["mining_parameters"], loaded

    def check(self, config, graphs=GRAPHS, writers=("engine", "streaming")):
        result = sgpminer.mine(graphs, **config)
        carried = result["record"]["effective_config"]
        self.assertEqual(set(carried), KEYS)
        for writer in writers:
            for suffix in (".json", ".json.gz"):
                with self.subTest(writer=writer, suffix=suffix):
                    _, saved, loaded = self.save(writer, result, graphs, config, suffix)
                    self.assertTrue(same(carried, saved), (carried, saved))
                    self.assertTrue(same(loaded["record"]["effective_config"], saved))
        return carried

    def test_every_spelling_gives_the_engine_name(self):
        for universe, us in UNIVERSE.items():
            for tie, ts in TIE.items():
                for u in us:
                    for t in ts:
                        with self.subTest(support_universe=u, tie_rule=t):
                            carried = self.check(dict(BASE, objects=3, support_universe=u, tie_rule=t))
                            self.assertEqual((carried["support_universe"], carried["tie_rule"]), (universe, tie))
                            preset = self.check(dict(BASE, objects=3, include_single_vertex=False, support_universe=u, tie_rule=t))
                            self.assertEqual((preset["support_universe"], preset["tie_rule"], preset["include_single_vertex"]), (universe, tie, False))

    def test_every_entry_point(self):
        for more in ({}, TRIPLE):
            config = dict(BASE, **more)
            want = sgpminer.mine(GRAPHS, **config)["record"]["effective_config"]
            got = {"Miner.mine": sgpminer.Miner(**config).mine(GRAPHS), "api.mine": api.mine(GRAPHS, **config),
                   "mine_by_group": sgpminer.orchestration.mine_by_group(GRAPHS, {"g": range(5)}, **config)["g"]["result"]}
            for name, result in got.items():
                with self.subTest(name=name, **more):
                    self.assertTrue(same(result["record"]["effective_config"], want))
        groups = sgpminer.orchestration.mine_by_group(GRAPHS, {"x": [0, 1, 3], "y": [1, 2]}, min_support=1, delta_threshold=1)
        self.assertEqual({k: v["result"]["record"]["effective_config"]["objects"] for k, v in groups.items()}, {"x": 3, "y": 2})
        for k, rows in {"x": [0, 1, 3], "y": [1, 2]}.items():
            direct = sgpminer.mine([GRAPHS[i] for i in rows], min_support=1, delta_threshold=1)
            self.assertTrue(same(groups[k]["result"]["record"]["effective_config"], direct["record"]["effective_config"]))

    def test_each_result_has_its_own_copy(self):
        r = sgpminer.mine(GRAPHS, object_universe=[1, 2, 4], **BASE)["record"]
        self.assertIsNot(r["effective_config"]["object_universe"], r["object_universe"])
        r["effective_config"]["object_universe"].append(9)
        self.assertEqual(r["object_universe"], [1, 2, 4])
        a, b = sgpminer.mine(GRAPHS, **BASE)["record"], sgpminer.mine(GRAPHS, **BASE)["record"]
        before = copy.deepcopy(b["effective_config"])
        a["effective_config"]["object_universe"].append(1)
        a["effective_config"]["label_scheme"]["vertex_attributes"].append("x")
        a["effective_config"]["min_support"] = 0
        self.assertTrue(same(b["effective_config"], before))
        self.assertTrue(same(sgpminer.mine(GRAPHS, **BASE)["record"]["effective_config"], before))


if __name__ == "__main__":
    unittest.main()
