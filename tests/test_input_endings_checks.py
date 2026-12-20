# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Input file endings, the engine-source hygiene and architecture checks, and the golden case list (no compiled engine
is loaded).

Only the `.tve` and `.txt` endings select the t/v/e reader; every other ending is read as JSON unless a format is
given. The engine-source checks run on this package's own engine source tree."""
import contextlib, hashlib, io, json, os, runpy, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "lib")]
import graph_input  # noqa: E402

ENGINE_TESTS = os.path.join(ROOT, "engine", "source", "tests")
TVE = b"t # 0\nv 0 0\nv 1 1\ne 0 1 0\n"


class Endings(unittest.TestCase):
    def chosen(self, name, fmt=None):
        seen = []
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, name)
            with open(p, "wb") as f:
                f.write(TVE)
            with mock.patch.object(graph_input, "_read_tve", lambda path: (seen.append("tve"), ({"graphs": []}, b""))[1]), \
                    mock.patch.object(graph_input, "_read_json", lambda path: (seen.append("json"), ({"graphs": []}, b""))[1]):
                graph_input.read_graphs(p, fmt)
        return seen

    def test_tve_and_txt_select_the_tve_reader(self):
        for name in ("g.tve", "g.txt"):
            with self.subTest(name=name):
                self.assertEqual(self.chosen(name), ["tve"])

    def test_every_other_ending_is_read_as_json(self):
        for name in ("g.json", "g.dat", "g", "g.TVE", "g.tve.bak", "g.gst"):
            with self.subTest(name=name):
                self.assertEqual(self.chosen(name), ["json"])

    def test_an_explicit_format_is_followed(self):
        self.assertEqual(self.chosen("g.dat", "tve"), ["tve"])
        self.assertEqual(self.chosen("g.tve", "json"), ["json"])

    def test_the_tve_ending_list_is_exactly_two(self):
        src = open(graph_input.__file__, encoding="utf-8").read()
        self.assertIn('path.endswith((".tve", ".txt"))', src)
        self.assertEqual(src.count("path.endswith(("), 1)

    def test_an_unknown_ending_with_tve_text_gives_the_json_readers_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "g.gst")
            with open(p, "wb") as f:
                f.write(TVE)
            with self.assertRaises(graph_input.GraphInputError) as e:
                graph_input.read_graphs(p)
        self.assertNotIn("t/v/e", str(e.exception))


class EngineSourceChecks(unittest.TestCase):
    def run_script(self, path, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(sys, "argv", [path, *args]):
            with self.assertRaises(SystemExit) as e:
                runpy.run_path(path, run_name="__main__")
        return e.exception.code, out.getvalue()

    def test_repository_hygiene_passes(self):
        code, out = self.run_script(os.path.join(ENGINE_TESTS, "unit", "test_repository_hygiene.py"))
        self.assertEqual(code, 0, out)
        self.assertIn("OK: no prohibited identifiers found", out)

    def test_the_hygiene_check_holds_digests_only(self):
        src = open(os.path.join(ENGINE_TESTS, "unit", "test_repository_hygiene.py"), encoding="utf-8").read()
        ns = {"__file__": os.path.join(ENGINE_TESTS, "unit", "test_repository_hygiene.py")}
        exec(compile(src.split("def iter_source_files")[0], "hygiene", "exec"), ns)
        self.assertEqual(len(ns["PROHIBITED_IDENTIFIER_DIGESTS"]), 7)
        for n, d in ns["PROHIBITED_IDENTIFIER_DIGESTS"] + ns["PROHIBITED_FILE_NAME_DIGESTS"]:
            self.assertEqual(len(d), 64)
            self.assertTrue(n > 0)

    def test_architecture_guard_passes(self):
        code, out = self.run_script(os.path.join(ENGINE_TESTS, "architecture", "architecture_guard.py"),
                                    os.path.join(ROOT, "engine", "source"))
        self.assertIn(code, (0, None), out)
        self.assertIn("0 violations", out)


class GoldenCases(unittest.TestCase):
    def test_every_case_has_a_verified_reference(self):
        g = os.path.join(ENGINE_TESTS, "golden")
        cases = json.load(open(os.path.join(g, "cases.json")))
        listed = {}
        for line in open(os.path.join(g, "MANIFEST.sha256")):
            h, p = line.rstrip("\n").split("  ", 1)
            listed[os.path.normpath(p)] = h
        self.assertEqual(len(cases), 8)
        core = sorted(c["name"] for c in cases if c["suite"] == "core")
        self.assertEqual(core, ["alt_bench_synth_150", "alt_bench_synth_300"])      # the explicit settings
        for c in cases:
            if c["suite"] == "core":
                self.assertIn("graph_patterns_reference", c)
        for c in cases:
            with self.subTest(case=c["name"]):
                for key in ("reference", "graph_patterns_reference"):
                    if key in c:
                        ref = os.path.normpath(c[key])
                        self.assertIn(ref, listed)
                        self.assertEqual(hashlib.sha256(open(os.path.join(g, ref), "rb").read()).hexdigest(), listed[ref])
        for p, h in listed.items():
            self.assertTrue(os.path.isfile(os.path.join(g, p)), p)


if __name__ == "__main__":
    unittest.main()
