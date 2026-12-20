# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Tests: output contract v3 (engine on PYTHONPATH)."""
import contextlib, hashlib, io, json, os, tempfile, unittest

import cli
import sgpminer

HERE = os.path.dirname(os.path.abspath(__file__))
G40 = os.path.join(HERE, "..", "tests", "data", "generic_40")


# The three mining settings, given explicitly, for each of the two combinations these tests compare.
MODES = {"scientific": ["--include-single-vertex", "true", "--support-universe", "scientific", "--tie-rule", "fail"],
         "alternative": ["--include-single-vertex", "false", "--support-universe", "all", "--tie-rule", "evict-all"]}


def run(*extra, mode="scientific", fmt="json"):
    out = os.path.join(tempfile.mkdtemp(), "out")
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rc = cli.main(["--input", f"{G40}.{fmt}", *MODES[mode], "--min-support", "3", "--delta", "2", "--output", out, *extra])
    return rc, out


def load(out, name):
    return json.load(open(os.path.join(out, name)))


class AlwaysWritten(unittest.TestCase):
    def test_default_files(self):
        for mode in ("scientific", "alternative"):
            rc, out = run(mode=mode)
            self.assertEqual(rc, 0)
            self.assertEqual(sorted(os.listdir(out)), ["arcs.json", "graph_patterns.json", "patterns.json", "run_record.json"])

    def test_arcs_point_general_to_specific(self):
        rc, out = run()
        ext = [set(p["extent"]) for p in load(out, "patterns.json")["patterns"]]
        arcs = load(out, "arcs.json")["arcs"]
        self.assertTrue(arcs)
        for s, d in arcs:
            self.assertLess(ext[d], ext[s])

    def test_graph_pattern_identity_is_the_engines(self):
        rc, out = run()
        self.assertEqual(rc, 0)
        found = load(out, "graph_patterns.json")["graph_patterns"]
        self.assertTrue(found)                            # not vacuous: the run has graph patterns to check
        for g in found:
            topo = {"vertex_labels": g["vertex_labels"], "edges": [tuple(e) for e in g["edges"]]}
            self.assertEqual(g["id"], sgpminer.pattern_id(topo))
            self.assertEqual(g["canonical"], sgpminer.canonical_serialization(topo))
            self.assertEqual(g["extent_size"], len(g["extent"]))

    def test_record_lists_outputs_with_hashes(self):
        rc, out = run()
        rr = load(out, "run_record.json")
        self.assertEqual(rr["export_options"], {"frequent_population": False, "interchange": False})
        for name, entry in rr["outputs"].items():
            self.assertEqual(entry["sha256"], hashlib.sha256(open(os.path.join(out, name), "rb").read()).hexdigest())

    def test_fail_closed_writes_no_result_files(self):
        out = os.path.join(tempfile.mkdtemp(), "out")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = cli.main(["--input", f"{G40}.json", "--min-support", "2", "--delta", "1", "--max-patterns", "5",
                           "--export-frequent-population", "--export-interchange", "--output", out])
        self.assertEqual(rc, 1)
        self.assertEqual(os.listdir(out), ["run_record.json"])


class OptionalExports(unittest.TestCase):
    def test_frequent_population_equals_engine_enumeration(self):
        for mode in ("scientific", "alternative"):
            rc, out = run("--export-frequent-population", mode=mode)
            self.assertEqual(rc, 0)
            fp = load(out, "frequent_population.json")
            self.assertLessEqual(set(fp["configuration_passed_to_engine"]), set(sgpminer._DEFAULTS))   # settings only
            graphs = [{"vertex_labels": g["vertex_labels"], "edges": [tuple(e) for e in g["edges"]], "object_id": g["id"]}
                      for g in json.load(open(f"{G40}.json"))["graphs"]]
            direct = sgpminer.enumerate_frequent(graphs, None, None, **fp["configuration_passed_to_engine"])["patterns"]
            ids = [g["id"] for g in json.load(open(f"{G40}.json"))["graphs"]]
            self.assertEqual(sorted((p["id"], tuple(sorted(ids[i] for i in p["extent"]))) for p in direct),
                             sorted((p["id"], tuple(sorted(p["extent"]))) for p in fp["patterns"]))
            self.assertEqual(fp["output_contract_version"], "sgp-miner-frequent-population-4")
            self.assertEqual((fp["configuration_passed_to_engine"]["include_single_vertex"], fp["configuration_passed_to_engine"]["support_universe"]),
                             (mode == "scientific", {"scientific": "scientific", "alternative": "all"}[mode]))
            if mode == "alternative":
                self.assertFalse(any(len(p["vertex_labels"]) == 1 for p in fp["patterns"]))

    def test_interchange_reloads_to_the_written_result(self):
        rc, out = run("--export-interchange")
        L = sgpminer.load_result(os.path.join(out, "mining_result.json.gz"))
        ids = load(out, "patterns.json")["objects"]
        P = load(out, "patterns.json")["patterns"]
        self.assertEqual([sorted(ids[i] for i in p["extent"]) for p in L["patterns"]], [sorted(p["extent"]) for p in P])
        self.assertEqual([list(a) for a in L["arcs"]], load(out, "arcs.json")["arcs"])

    def test_exports_do_not_change_the_default_files(self):
        _, a = run()
        _, b = run("--export-frequent-population", "--export-interchange")
        for name in ("patterns.json", "arcs.json", "graph_patterns.json"):
            self.assertEqual(open(os.path.join(a, name), "rb").read(), open(os.path.join(b, name), "rb").read(), name)


if __name__ == "__main__":
    unittest.main()
