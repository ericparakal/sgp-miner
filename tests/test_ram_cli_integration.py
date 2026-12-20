# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The CLI itself, run end to end under each serializer, must produce the same result.

The equivalence suite compares the two serializers on a shared mining result. This test
is coarser and closer to how the package is actually used: it runs `bin/sgp-miner`
twice, once with SGP_MINER_SERIALIZER=streaming and once with =engine, and compares the
exported interchange documents.

`non_scientific.wall_seconds` is EXCLUDED from the comparison, and so is the
`content_sha256` that covers it. Those two differ between any two runs because they
record how long the run took; they are not a property of the serializer. Every other
field, including every pattern, extent, stability value and object identifier, must
agree exactly.
"""
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
EXCLUDED = ("content_sha256", "wall_seconds")


def strip_timing(doc):
    out = {k: v for k, v in doc.items() if k not in EXCLUDED}
    ns = out.get("non_scientific")
    if isinstance(ns, dict):
        out["non_scientific"] = {k: v for k, v in ns.items() if k not in EXCLUDED}
    return out


class CliSerializerIntegration(unittest.TestCase):

    def run_cli(self, mode, out):
        env = dict(os.environ, SGP_MINER_SERIALIZER=mode)
        r = subprocess.run(
            [sys.executable, "-I", os.path.join(PKG, "bin", "sgp-miner"),
             "--input", os.path.join(HERE, "data", "generic_40.json"),
             "--min-support", "3", "--delta", "2",
             "--output", out, "--export-interchange"],
            capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0,
                         "sgp-miner failed with SGP_MINER_SERIALIZER=%s:\n%s"
                         % (mode, r.stderr[-2000:]))
        p = os.path.join(out, "mining_result.json.gz")
        self.assertTrue(os.path.exists(p), "no interchange document written")
        with gzip.open(p, "rb") as f:
            return json.loads(f.read().decode())

    def test_both_serializers_give_the_same_cli_result(self):
        tmp = tempfile.mkdtemp(prefix="sgpcli-")
        try:
            a = self.run_cli("streaming", os.path.join(tmp, "streaming"))
            b = self.run_cli("engine", os.path.join(tmp, "engine"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertEqual(sorted(a), sorted(b), "top-level keys differ")
        sa, sb = strip_timing(a), strip_timing(b)
        for key in sorted(sa):
            self.assertEqual(sa[key], sb.get(key),
                             "CLI field %r differs between the two serializers" % key)

    def test_the_mode_switch_changes_all_three_conventions(self):
        """The three options must change all three settings in the engine, and single-vertex
        patterns must be present with the defaults and absent with the other values --
        otherwise the options are cosmetic."""
        tmp = tempfile.mkdtemp(prefix="sgpmode-")
        try:
            got = {}
            for mode, options in (("scientific", ["--include-single-vertex", "true", "--support-universe", "scientific", "--tie-rule", "fail"]),
                                  ("alternative", ["--include-single-vertex", "false", "--support-universe", "all", "--tie-rule", "evict-all"])):
                out = os.path.join(tmp, mode)
                r = subprocess.run(
                    [sys.executable, "-I", os.path.join(PKG, "bin", "sgp-miner"),
                     "--input", os.path.join(HERE, "data", "ram", "synthetic_main.json"),
                     "--min-support", "12", "--delta", "5", *options,
                     "--output", out, "--export-interchange"],
                    capture_output=True, text=True, env=os.environ)
                self.assertEqual(r.returncode, 0,
                                 "%s failed:\n%s" % (options, r.stderr[-1500:]))
                with gzip.open(os.path.join(out, "mining_result.json.gz"), "rb") as f:
                    got[mode] = json.loads(f.read().decode())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        sci, alt = got["scientific"]["mining_parameters"], got["alternative"]["mining_parameters"]
        self.assertTrue(sci["include_single_vertex"])
        self.assertEqual(sci["support_universe"], "scientific")
        self.assertEqual(sci["tie_rule"], "fail-closed")
        self.assertFalse(alt["include_single_vertex"])
        self.assertEqual(alt["support_universe"], "all-transactions")
        self.assertEqual(alt["tie_rule"], "evict-all-tied")

        def single_vertex(doc):
            gp = (doc.get("scientific") or {}).get("graph_patterns") or doc.get("graph_patterns") or []
            return [g for g in gp
                    if len(g.get("vertex_labels") or []) == 1 and not (g.get("edges") or [])]

        self.assertGreater(len(single_vertex(got["scientific"])), 0,
                           "Scientific mode produced no single-vertex pattern, so the "
                           "comparison would be vacuous")
        self.assertEqual(len(single_vertex(got["alternative"])), 0,
                         "The alternative settings must exclude single-vertex patterns")

    def test_scientific_is_the_default_mode(self):
        tmp = tempfile.mkdtemp(prefix="sgpdef-")
        try:
            out = os.path.join(tmp, "default")
            r = subprocess.run(
                [sys.executable, "-I", os.path.join(PKG, "bin", "sgp-miner"),
                 "--input", os.path.join(HERE, "data", "ram", "synthetic_main.json"),
                 "--min-support", "12", "--delta", "5",
                 "--output", out, "--export-interchange"],
                capture_output=True, text=True, env=os.environ)
            self.assertEqual(r.returncode, 0, r.stderr[-1500:])
            with gzip.open(os.path.join(out, "mining_result.json.gz"), "rb") as f:
                mp = json.loads(f.read().decode())["mining_parameters"]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertTrue(mp["include_single_vertex"],
                        "with no option given, single-vertex patterns are included")
        self.assertEqual(mp["support_universe"], "scientific")
        self.assertEqual(mp["tie_rule"], "fail-closed")

    def test_serializer_selection_is_validated(self):
        env = dict(os.environ, SGP_MINER_SERIALIZER="nonsense")
        r = subprocess.run(
            [sys.executable, "-I", os.path.join(PKG, "bin", "sgp-miner"),
             "--input", os.path.join(HERE, "data", "generic_40.json"),
             "--min-support", "3", "--delta", "2",
             "--output", os.path.join(tempfile.mkdtemp(prefix="sgpbad-"), "o")],
            capture_output=True, text=True, env=env)
        self.assertNotEqual(r.returncode, 0,
                            "an unrecognised serializer name must not be ignored")
        self.assertIn("SGP_MINER_SERIALIZER", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
