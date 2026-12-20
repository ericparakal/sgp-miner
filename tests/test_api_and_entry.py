# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Tests: public API, the command's mining options, engine-artifact provenance."""
import contextlib, io, json, os, tempfile, unittest, unittest.mock

import cli
import sgp_miner_api as api

HERE = os.path.dirname(os.path.abspath(__file__))
G40 = os.path.join(HERE, "..", "tests", "data", "generic_40")
EDGE = {"vertex_labels": ["C", "C"], "edges": [[0, 1, "s"]]}
PATH = {"vertex_labels": ["C", "C", "C"], "edges": [[0, 1, "s"], [1, 2, "s"]]}
TRI = {"vertex_labels": ["C", "C", "C"], "edges": [[0, 1, "s"], [1, 2, "s"], [0, 2, "s"]]}


class PublicApi(unittest.TestCase):
    def test_surface_is_exactly_the_api_2_contract(self):
        """The public surface is pinned, so it cannot grow by accident.

        `sgp-miner-api-1` exposed exactly two graph queries. `sgp-miner-api-2` adds
        mining and result saving, so that a Python caller gets the same serializer -- and
        so the same memory behaviour -- as the command-line tool, instead of reaching the
        engine's serializer directly. Anything added beyond this list is a deliberate
        contract change and must be recorded here.
        """
        self.assertEqual(sorted(n for n in api.__all__ if callable(getattr(api, n)) and not isinstance(getattr(api, n), type)),
                         ["contains_pattern", "find_occurrences", "mine", "save_result"])
        self.assertEqual(api.API_VERSION, "sgp-miner-api-2")
        self.assertIn(api.SERIALIZER, ("streaming", "engine"))

    def test_not_induced(self):
        self.assertTrue(api.contains_pattern(PATH, TRI))
        self.assertFalse(api.contains_pattern(TRI, PATH))

    def test_labels_are_respected(self):
        self.assertFalse(api.contains_pattern({"vertex_labels": ["C", "N"], "edges": [[0, 1, "s"]]}, TRI))
        self.assertFalse(api.contains_pattern({"vertex_labels": ["C", "C"], "edges": [[0, 1, "d"]]}, TRI))

    def test_occurrences_are_mappings_indexed_by_pattern_vertex(self):
        occ = api.find_occurrences(EDGE, {"vertex_labels": ["C", "C", "O"], "edges": [[0, 1, "s"], [1, 2, "d"]]})
        self.assertEqual(sorted(occ), [[0, 1], [1, 0]])            # one mapping per automorphic image
        self.assertEqual(len(api.find_occurrences(PATH, TRI)), 6)   # occurrence count, not induced

    def test_limit(self):
        self.assertEqual(len(api.find_occurrences(PATH, TRI, limit=2)), 2)
        for bad in (0, -1, 1.5, True, "2"):
            with self.assertRaises(ValueError):
                api.find_occurrences(PATH, TRI, limit=bad)

    def test_graph_contract_enforced_before_the_engine(self):
        bad = [{"vertex_labels": [], "edges": []},                                  # empty
               {"vertex_labels": ["C", "C"], "edges": [[0, 0, "s"]]},                # self-loop
               {"vertex_labels": ["C", "C"], "edges": [[0, 1, "s"], [1, 0, "d"]]},   # parallel edge
               {"vertex_labels": ["C"], "edges": [[0, 3, "s"]]},                     # out of range
               ["not", "a", "graph"]]
        for g in bad:
            with self.assertRaises(api.GraphContractError):
                api.contains_pattern(g, TRI)
            with self.assertRaises(api.GraphContractError):
                api.find_occurrences(EDGE, g)
        self.assertTrue(issubclass(api.GraphContractError, ValueError))

    def test_extra_keys_ignored(self):
        self.assertTrue(api.contains_pattern({**EDGE, "id": "x", "metadata": {"k": 1}}, {**TRI, "id": "h"}))
        for key in ("zzz", "label", "canonical"):          # E-rc25-01(c): a key that is not a graph key is refused
            with self.subTest(key=key), self.assertRaises(api.GraphContractError):
                api.contains_pattern({**EDGE, key: 1}, TRI)


def run_command(*extra):
    """(exit code, output folder or None if it was not made, what was written to stderr)"""
    out = os.path.join(tempfile.mkdtemp(), "out"); err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        try:
            rc = cli.main(["--input", f"{G40}.json", "--min-support", "3", "--delta", "2", "--output", out, *extra],
                          entry_name="sgp-miner", engine_located_by="test")
        except SystemExit as e:                              # argparse refuses with exit code 2
            rc = e.code
    return rc, out if os.path.exists(out) else None, err.getvalue()


class MiningOptions(unittest.TestCase):
    def test_every_form_of_mode_is_refused(self):
        for form in (["--mode", "scientific"], ["--mode", "other"], ["--mode=scientific"], ["--mode=other"], ["--mode"],
                     ["--mode="], ["--mod", "other"], ["--mod=other"], ["--mo=scientific"]):
            with self.subTest(form=form):
                rc, out, err = run_command(*form)
                self.assertEqual(rc, 2)
                self.assertIn("unrecognized arguments: " + form[0], err)
                self.assertIsNone(out)                       # nothing was written, not even the folder

    def test_the_options_set_the_effective_settings(self):
        for single in ("true", "false"):
            for u, universe in (("scientific", "scientific"), ("all", "all-transactions"), ("all_transactions", "all-transactions")):
                for t, tie in (("fail", "fail-closed"), ("evict", "evict-all-tied"), ("evict-all", "evict-all-tied")):
                    with self.subTest(single=single, universe=u, tie=t):
                        rc, out, _ = run_command("--include-single-vertex", single, "--support-universe", u, "--tie-rule", t)
                        r = json.load(open(os.path.join(out, "run_record.json")))
                        e = r["regime"]["effective"]
                        self.assertEqual((rc, e["include_single_vertex"], e["support_universe"], e["tie_policy"]),
                                         (0, single == "true", universe, tie))
                        self.assertEqual((r["regime"]["requested_support_universe"], r["regime"]["requested_tie_policy"]), (u, t))
                        self.assertEqual(r["entry_point"], {"name": "sgp-miner"})

    def test_wrong_values_and_ambiguous_names_are_refused(self):
        for options, text in ((["--support-universe", "everything"], "support_universe: unknown value 'everything'; accepted values: 'scientific'"),
                              (["--tie-rule", "FAIL"], "tie_rule: unknown value 'FAIL'; accepted values: 'fail'"),
                              (["--support-universe", ""], "support_universe: unknown value ''"),
                              (["--include-single-vertex", "True"], "argument --include-single-vertex: invalid choice: 'True'"),
                              (["--support", "10"], "ambiguous option: --support could match")):
            with self.subTest(options=options):
                rc, out, err = run_command(*options)
                self.assertEqual(rc, 2)
                self.assertIn(text, err)
                self.assertIsNone(out)

    # Written results: (exit code, stable patterns as (support, delta, extent), labels of the graph patterns).
    # Objects 1, 2 and 4 of these graphs: A-B is in four graphs but only in two of the objects.
    POPULATION = [["A", "B", "C"], ["A", "B"], ["C", "D"], ["A", "B"], ["A", "B"]]
    TIE = [["A", "B"], ["C", "D"], ["A", "B"], ["C", "D"]]

    def mined(self, paths, *extra):
        d = tempfile.mkdtemp()
        data, out = os.path.join(d, "in.json"), os.path.join(d, "out")
        with open(data, "w", encoding="utf-8") as f:
            json.dump({"graphs": [{"id": "g%d" % i, "vertex_labels": p, "edges": [[k, k + 1, "e"] for k in range(len(p) - 1)]}
                                  for i, p in enumerate(paths)]}, f)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = cli.main(["--input", data, "--output", out, "--delta", "1", *extra], entry_name="sgp-miner", engine_located_by="test")
        if rc:
            with open(os.path.join(out, "run_record.json"), encoding="utf-8") as f:
                return rc, sorted(os.listdir(out)), json.load(f)["status"]
        with open(os.path.join(out, "patterns.json"), encoding="utf-8") as f:
            stable = [(p["support"], p["delta"], sorted(p["extent"])) for p in json.load(f)["patterns"]]
        with open(os.path.join(out, "graph_patterns.json"), encoding="utf-8") as f:
            doc = json.load(f)
        return rc, stable, sorted("".join(g["vertex_labels"]) for g in doc.get("graph_patterns", doc.get("patterns")))

    def test_each_option_changes_what_is_mined(self):
        """The results themselves are checked, not the recorded settings: an option that only reached the record fails here."""
        base = ["--object-universe", "1,2,4", "--min-support", "3", "--include-single-vertex", "false"]
        top = (3, 1, ["g1", "g2", "g4"])
        for u in ("scientific", None, "all", "all-transactions", "all_transactions"):
            with self.subTest(support_universe=u):
                got = self.mined(self.POPULATION, *base, *([] if u is None else ["--support-universe", u]))
                self.assertEqual(got, (0, [(3, 3, ["g1", "g2", "g4"])], []) if u in ("scientific", None)
                                 else (0, [top, (2, 2, ["g1", "g4"])], ["AB"]))
        for single, labels in (("true", ["A", "AB", "B"]), (None, ["A", "AB", "B"]), ("false", ["AB"])):
            with self.subTest(include_single_vertex=single):
                got = self.mined(self.POPULATION, "--object-universe", "1,2,4", "--min-support", "3", "--support-universe", "all",
                                 *([] if single is None else ["--include-single-vertex", single]))
                self.assertEqual((got[0], got[2]), (0, labels))
        cap = ["--min-support", "1", "--include-single-vertex", "false", "--max-patterns", "1"]
        for t in ("fail", "fail-closed", None, "evict", "evict-all", "evict-all-tied"):
            with self.subTest(tie_rule=t):
                got = self.mined(self.TIE, *cap, *([] if t is None else ["--tie-rule", t]))
                self.assertEqual(got, (1, ["run_record.json"], "failed_closed_on_boundary_tie") if t in ("fail", "fail-closed", None) else (0, [], ["AB", "CD"]))
        got = self.mined(self.TIE, *cap[:-1], "100")           # with a higher cap, three patterns have the same Delta: a real tie
        self.assertEqual([(s, x) for s, x, _ in got[1]], [(4, 2), (2, 2), (2, 2)])

    def test_the_help_shows_the_names_and_defaults_in_use(self):
        import sgpminer, streaming_interchange as si
        options = {a.dest: a for a in cli.build_parser("sgp-miner")._actions}
        for name, table in (("support_universe", sgpminer._r.SUPPORT_SPELLINGS), ("tie_rule", sgpminer._r.TIE_SPELLINGS)):
            words = set(options[name].help.replace(";", " ").replace(":", " ").replace("(", " ").replace(")", " ").split())
            self.assertLessEqual(set(table), words)
            self.assertIn("(default %s)" % sgpminer._DEFAULTS[name], options[name].help)
        self.assertIn("(default true)", options["include_single_vertex"].help)
        with unittest.mock.patch.dict(sgpminer._r.TIE_SPELLINGS, {"another": "fail-closed"}), \
                unittest.mock.patch.dict(sgpminer._DEFAULTS, tie_rule="another"):
            text = next(a.help for a in cli.build_parser("sgp-miner")._actions if a.dest == "tie_rule")
        self.assertIn("fail or fail-closed or another = the run stops", text)
        self.assertIn("(default another)", text)

    def test_engine_artifact_recorded(self):
        rc, out, _ = run_command()
        e = json.load(open(os.path.join(out, "run_record.json")))["engine_artifact"]
        self.assertEqual(e["located_by"], "test")
        self.assertEqual(len(e["extension_sha256"]), 64)
        self.assertEqual(e["engine_version"], "SGP-Miner O10 (library boundary v1)")


if __name__ == "__main__":
    unittest.main()
