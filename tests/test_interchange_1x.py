# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Tests: result files in interchange format 1.x, written by an earlier engine, still load with the same content.

The files are fixed. They are never written again by a newer engine: MANIFEST.json holds their digests, and what was in them when
they were written. Only load_result is used. Concept-set files are not covered here.

For the files named list_*_streaming*, these tests show only that they still load, not that their saved settings are valid.
"""
import gzip, hashlib, json, os, unittest

import sgpminer

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "interchange_1x")
with open(os.path.join(DATA, "MANIFEST.json"), encoding="utf-8") as _f:
    MANIFEST = json.load(_f)


def same(a, b):
    """Equal in value and in exact type at every level: a tuple is not a list, True is not 1, and 5 is not 5.0.
    Dictionary keys must be ordinary strings (exactly `str`, not a subclass) on both sides, as in a JSON document."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        if not all(type(k) is str for k in a) or not all(type(k) is str for k in b):
            return False
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(map(same, a, b))
    return a == b


def content(path):
    with open(path, "rb") as f:
        return f.read()


class Interchange1x(unittest.TestCase):
    def test_the_files_are_the_ones_first_written(self):
        names = sorted(f for f in os.listdir(DATA) if f != "MANIFEST.json")
        self.assertEqual(names, sorted(e["file"] for e in MANIFEST["files"]))
        self.assertEqual(len(names), 48)
        for e in MANIFEST["files"]:
            with self.subTest(file=e["file"]):
                data = content(os.path.join(DATA, e["file"]))
                self.assertEqual(hashlib.sha256(data).hexdigest(), e["sha256"])
                doc = json.loads(gzip.decompress(data) if e["file"].endswith(".gz") else data)
                self.assertTrue(doc["format_version"].startswith("1."), doc["format_version"])

    def test_every_support_universe_tie_rule_and_selection_is_covered(self):
        seen = {(e["effective_config"]["support_universe"], e["effective_config"]["tie_rule"],
                 e["effective_config"]["include_single_vertex"]) for e in MANIFEST["files"]}
        self.assertEqual(seen, {("scientific", "fail-closed", True), ("all-transactions", "evict-all-tied", False),
                                ("all-transactions", "fail-closed", True), ("scientific", "evict-all-tied", True)})
        self.assertEqual({e["file"].split("_")[0] for e in MANIFEST["files"]}, {"all", "first3", "list"})
        self.assertEqual(sorted(e["file"] for e in MANIFEST["files"]), sorted("%s_%s_%s.json%s" % c for c in __import__("itertools").product(("all", "first3", "list"), ("all_fail", "default", "scientific_evict", "three_settings"), ("engine", "streaming"), ("", ".gz"))))

    def test_every_file_loads_with_its_graphs_and_the_same_content(self):
        for e in MANIFEST["files"]:
            path = os.path.join(DATA, e["file"])
            for graphs in (None, MANIFEST["graphs"]):
                with self.subTest(file=e["file"], with_graphs=graphs is not None):
                    r = sgpminer.load_result(path) if graphs is None else sgpminer.load_result(path, graphs)
                    self.assertEqual([{k: p[k] for k in ("delta", "extent", "support")} for p in r["patterns"]], e["patterns"])
                    self.assertEqual([list(a) for a in r["arcs"]], e["arcs"])
                    self.assertEqual(list(r["record"]["object_universe"]), e["object_universe"])
                    self.assertEqual(json.dumps(r["record"]["effective_config"], sort_keys=True), json.dumps(e["effective_config"], sort_keys=True))
                    self.assertTrue(same(r["record"]["effective_config"], e["effective_config"]),    # exact types too
                                    "effective_config differs in a value or a type (for example a tuple for a list)")
                    got = json.loads(json.dumps([{k: g[k] for k in ("id", "canonical", "vertex_labels", "edges", "extent")}
                                                 for g in r["graph_patterns"]]))
                    self.assertEqual(got, e["graph_patterns"])
                    self.assertGreater(len(got), 0)
                    self.assertEqual(r["record"]["final_threshold"], e["final_threshold"])
                    self.assertEqual(list(r["object_stable_ids"]), e["object_stable_ids"])
                    self.assertEqual(r["object_id_method"], e["object_id_method"])
                    self.assertEqual(hashlib.sha256(content(path)).hexdigest(), e["sha256"])      # reading changed nothing


if __name__ == "__main__":
    unittest.main()
