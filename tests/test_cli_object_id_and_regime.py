# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Tests: --object-id-scheme and the pattern-free effective-regime record (engine on PYTHONPATH)."""
import contextlib, io, json, os, tempfile, unittest

import cli

HERE = os.path.dirname(os.path.abspath(__file__))
G40 = os.path.join(HERE, "..", "tests", "data", "generic_40")


# The three mining settings, given explicitly, for each of the two combinations these tests compare.
MODES = {"scientific": ["--include-single-vertex", "true", "--support-universe", "scientific", "--tie-rule", "fail"],
         "alternative": ["--include-single-vertex", "false", "--support-universe", "all", "--tie-rule", "evict-all"]}


def run(*extra, fmt="json", mode="scientific"):
    out = os.path.join(tempfile.mkdtemp(), "out")
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rc = cli.main(["--input", f"{G40}.{fmt}", *MODES[mode], "--min-support", "3", "--delta", "2",
                       "--output", out, *extra])
    path = os.path.join(out, "run_record.json")
    return rc, (json.load(open(path)) if os.path.exists(path) else None)


class ObjectIdScheme(unittest.TestCase):
    def test_default_is_raw_and_engine_confirms_it(self):
        rc, r = run()
        self.assertEqual(rc, 0)
        self.assertEqual(r["object_ids"]["requested_scheme"], "raw")
        self.assertEqual(r["object_ids"]["requested_scheme_source"], "default")
        self.assertEqual(r["object_ids"]["effective_scheme"], "raw")
        self.assertIsNone(r["object_ids"]["effective_method"])   # null in record version 7

    def test_explicit_scheme_is_recorded_requested_and_effective(self):
        for form in (["--object-id-scheme", "my-object-id-v1"], ["--object-id-scheme=my-object-id-v1"]):
            rc, r = run(*form)
            self.assertEqual(rc, 0)
            self.assertEqual(r["object_ids"]["requested_scheme_source"], "--object-id-scheme")
            self.assertEqual(r["object_ids"]["effective_scheme"], "my-object-id-v1")
            self.assertIsNone(r["object_ids"]["effective_method"])   # null in record version 7

    def test_scheme_never_changes_results(self):
        out = {}
        for scheme in ("raw", "my-object-id-v1"):
            o = os.path.join(tempfile.mkdtemp(), "out")
            with contextlib.redirect_stdout(io.StringIO()):
                cli.main(["--input", f"{G40}.json", "--min-support", "3", "--delta", "2", "--output", o,
                          "--object-id-scheme", scheme])
            out[scheme] = open(os.path.join(o, "patterns.json"), "rb").read()
        self.assertEqual(out["raw"], out["my-object-id-v1"])

    def test_non_raw_scheme_refused_for_tve(self):
        rc, r = run("--object-id-scheme", "my-object-id-v1", fmt="tve")
        self.assertEqual(rc, 2)
        self.assertIsNone(r)

    def test_invalid_scheme_names_refused(self):
        for bad in ("", "has space", "x" * 65, "é-scheme"):
            rc, r = run("--object-id-scheme=" + bad)
            self.assertEqual(rc, 2, bad)
            self.assertIsNone(r)


class PatternFreeRegimeRecord(unittest.TestCase):
    def test_effective_regime_fields_come_from_engine(self):
        for mode, universe, tie, single in (("scientific", "scientific", "fail-closed", True),
                                            ("alternative", "all-transactions", "evict-all-tied", False)):
            rc, r = run(mode=mode)
            self.assertEqual((r["regime"]["requested_support_universe"], r["regime"]["requested_tie_policy"],
                              r["regime"]["requested_include_single_vertex"], r["single_vertex_patterns"]),
                             {"scientific": ("scientific", "fail", True, "included"),
                              "alternative": ("all", "evict-all", False, "excluded")}[mode])
            self.assertEqual(r["run_record_version"], "sgp-miner-run-record-7")
            self.assertEqual(r["output_contract_version"], "sgp-miner-output-2")
            self.assertNotIn("mode", r["regime"])
            self.assertEqual(sorted(r["regime"]), ["effective", "requested_include_single_vertex",   # exactly these: no
                                                   "requested_support_universe", "requested_tie_policy"])  # other key
            self.assertNotIn("mode", r)
            self.assertEqual(sorted(r["entry_point"]), ["name"])
            e = r["regime"]["effective"]
            self.assertTrue(e["derived"])
            self.assertIn("pattern-free", e["source"])
            self.assertEqual((e["support_universe"], e["tie_policy"], e["include_single_vertex"]), (universe, tie, single))
            self.assertEqual((e["min_support"], e["delta_threshold_requested"], e["final_threshold"]), (3, 2, 2))
            self.assertEqual((e["max_pattern_number"], e["adjust_threshold"], e["max_graph_size"]), (100000, True, -1))
            self.assertEqual((e["input_graph_count"], e["objects"], e["object_universe_size"]), (40, 40, 40))

    def test_regime_serialisation_is_small(self):
        rc, r = run()
        self.assertLess(r["regime"]["effective"]["serialised_bytes"], 64 * 1024)

    def test_fail_closed_tie_is_not_guessed(self):
        o = os.path.join(tempfile.mkdtemp(), "out")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = cli.main(["--input", f"{G40}.json", "--min-support", "2", "--delta", "1", "--max-patterns", "5", "--output", o])
        r = json.load(open(os.path.join(o, "run_record.json")))
        self.assertEqual((rc, r["status"]), (1, "failed_closed_on_boundary_tie"))
        self.assertFalse(r["regime"]["effective"]["derived"])
        self.assertIsNone(r["object_ids"]["effective_scheme"])


if __name__ == "__main__":
    unittest.main()
