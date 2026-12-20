# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The public Python API must get the same serializer, and the same result, as the CLI.

Qualifying the command-line tool is not the same as qualifying the product. A caller who
imports the package and writes results from Python is using a different code path, and
before `sgp-miner-api-2` that path reached the engine's serializer directly and so got
none of the memory benefit. These tests pin the public API's behaviour:

  * `sgp_miner_api.save_result` uses the streaming serializer by default;
  * what it writes is byte-identical to what the engine's serializer writes;
  * that holds in both mining conventions and with either object identity scheme;
  * `SGP_MINER_SERIALIZER=engine` is honoured from Python, not only from the CLI;
  * the API and the CLI produce the same document for the same run.
"""
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PKG, "lib"))
import engine_file_check                                               # noqa: E402
# The engine the commands would use: the bundled folder, or the one SGP_MINER_ENGINE_DIR names (this process and its child).
ENGINE_DIR = engine_file_check._select_engine_dir(PKG)[0]
sys.path.insert(0, ENGINE_DIR)

import sgpminer                                                        # noqa: E402
import sgp_miner_api                                                   # noqa: E402

CORPUS = os.path.join(HERE, "data", "ram", "synthetic_main.json")
SCIENTIFIC = dict(min_support=12, delta_threshold=5, max_pattern_number=100000,
                  include_single_vertex=True, support_universe="scientific",
                  tie_rule="fail", adjust_threshold=True)
ALTERNATIVE = dict(SCIENTIFIC, include_single_vertex=False, support_universe="all", tie_rule="evict-all")


def graphs():
    with open(CORPUS) as f:
        return json.load(f)["graphs"]


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class PublicApiSerializer(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sgpapi-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def out(self, name):
        return os.path.join(self.tmp, name + ".json.gz")

    def test_api_version_advertises_mining_and_saving(self):
        self.assertEqual(sgp_miner_api.API_VERSION, "sgp-miner-api-2")
        for name in ("mine", "save_result", "SERIALIZER"):
            self.assertIn(name, sgp_miner_api.__all__)
            self.assertTrue(hasattr(sgp_miner_api, name))

    def test_api_uses_the_streaming_serializer_by_default(self):
        """Unless the environment says otherwise, a Python caller gets the optimized
        serializer -- which is the whole point of the product being one package rather
        than an optimized CLI wrapped around an unoptimized library."""
        if os.environ.get("SGP_MINER_SERIALIZER", "streaming") != "streaming":
            self.skipTest("SGP_MINER_SERIALIZER is overridden in this environment")
        self.assertEqual(sgp_miner_api.SERIALIZER, "streaming")
        mined = sgp_miner_api.mine(graphs(), **SCIENTIFIC)
        used = sgp_miner_api.save_result(mined, graphs(), self.out("api"), **SCIENTIFIC)
        self.assertEqual(used, "streaming")
        self.assertTrue(os.path.exists(self.out("api")))

    def test_api_output_matches_the_engine_serializer(self):
        for tag, cfg in (("scientific", SCIENTIFIC), ("alternative", ALTERNATIVE)):
            gs = graphs()
            mined = sgp_miner_api.mine(gs, **cfg)
            api = self.out("api_" + tag)
            eng = self.out("eng_" + tag)
            sgp_miner_api.save_result(mined, gs, api, **cfg)
            sgpminer.save_result(mined, gs, eng,
                                 label_scheme=sgpminer.RAW_LABEL_SCHEME, **cfg)
            self.assertEqual(sha(api), sha(eng),
                             "public API output differs from the engine's in %s mode"
                             % tag)

    def test_api_output_matches_with_supplied_object_identifiers(self):
        gs = [dict(g, object_id="OBJ-%04d" % i) for i, g in enumerate(graphs())]
        cfg = dict(SCIENTIFIC, object_id_scheme="test-scheme")
        mined = sgp_miner_api.mine(gs, **cfg)
        api, eng = self.out("api_sup"), self.out("eng_sup")
        sgp_miner_api.save_result(mined, gs, api, **cfg)
        sgpminer.save_result(mined, gs, eng,
                             label_scheme=sgpminer.RAW_LABEL_SCHEME, **cfg)
        self.assertEqual(sha(api), sha(eng))
        with gzip.open(api, "rb") as f:
            doc = json.loads(f.read().decode())
        self.assertEqual(doc["universe"]["object_id_method"], "adapter:test-scheme")

    def test_engine_selection_is_honoured_from_python(self):
        """A subprocess, because the selection is read once at import."""
        script = (
            "import sys, json, hashlib\n"
            "sys.path[:0] = [%r, %r]\n"
            "import sgp_miner_api, sgpminer\n"
            "cfg = %r\n"
            "gs = json.load(open(%r))['graphs']\n"
            "m = sgp_miner_api.mine(gs, **cfg)\n"
            "used = sgp_miner_api.save_result(m, gs, %r, **cfg)\n"
            "print(sgp_miner_api.SERIALIZER + ' ' + used)\n"
            % (ENGINE_DIR, os.path.join(PKG, "lib"),
               SCIENTIFIC, CORPUS, self.out("api_engine")))
        env = dict(os.environ, SGP_MINER_SERIALIZER="engine")
        r = subprocess.run([sys.executable, "-I", "-B", "-c", script],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertEqual(r.stdout.strip(), "engine engine",
                         "SGP_MINER_SERIALIZER=engine must be honoured from Python")

    def test_api_and_cli_agree(self):
        """The two public entry points must not drift apart. The whole `non_scientific` block (run time and
        diagnostics) and the content hash that covers it are excluded; every other top-level key of either file is
        compared."""
        cli_dir = os.path.join(self.tmp, "cli")
        r = subprocess.run(
            [sys.executable, "-I", os.path.join(PKG, "bin", "sgp-miner"),
             "--input", CORPUS, "--min-support", "12", "--delta", "5",
             "--output", cli_dir, "--export-interchange"],
            capture_output=True, text=True, env=os.environ)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        with gzip.open(os.path.join(cli_dir, "mining_result.json.gz"), "rb") as f:
            cli = json.loads(f.read().decode())

        # Replicate what the CLI does to object identity, or the comparison is between
        # two different configurations rather than two entry points. graph_input takes
        # each graph's "id" as its object_id and the CLI defaults to
        # --object-id-scheme raw, so the CLI's normal path uses the SGPO1A. adapter
        # identity, not the fallback. (Worth stating plainly: the adapter path is the
        # CLI's DEFAULT, which is why test_modes_and_identity.py covers it.)
        gs = [{"vertex_labels": g["vertex_labels"], "edges": g["edges"],
               "object_id": g["id"]} for g in graphs()]
        cfg = dict(SCIENTIFIC, min_support=12, delta_threshold=5,
                   object_id_scheme="raw")
        mined = sgp_miner_api.mine(gs, **cfg)
        sgp_miner_api.save_result(mined, gs, self.out("api_cmp"), **cfg)
        with gzip.open(self.out("api_cmp"), "rb") as f:
            api = json.loads(f.read().decode())

        self.assertEqual(cli["universe"]["object_id_method"], "adapter:raw",
                         "the CLI's default object identity is expected to be the "
                         "adapter scheme; if this changes the comparison below must too")
        skip = {"content_sha256", "non_scientific"}
        self.assertEqual(set(cli) - skip, set(api) - skip, "CLI and public API have different top-level keys")
        for key in sorted(set(cli) - skip):
            self.assertEqual(cli[key], api[key], "CLI and public API disagree on %r" % key)


if __name__ == "__main__":
    unittest.main(verbosity=2)
