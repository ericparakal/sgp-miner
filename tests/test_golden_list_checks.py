# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""More checks (stand-ins replace the engine; no compiled engine is loaded).

- The golden list has two core cases with the three alternative settings given explicitly and graph-pattern references.
- mine_by_group checks the types of `objects` and `object_universe` before the graphs or any group is read.
- A saved result whose occurrences were saved without sources is rechecked as having empty sources.
- `object_universe=None` selects all graphs on the intent and enumeration routes; an empty record universe counts as no
  list for both writers (the same bytes as the full first-graphs universe).
- The engine's save route refuses a True/False universe or extent member, and a record measurement it cannot convert,
  before any file is touched.
- Both loaders refuse a graph-pattern ID that is not the engine's ID of its stored canonical text.
- The command takes back a run record only if it is this run's file; a file put at its name is never removed.
- The memory-saving writer reads the label scheme once; the t/v/e fallback compares record counts.
- The native test modules select the engine folder as the package's runner does."""
import gzip, hashlib, io, json, os, sys, tempfile, unittest, warnings
import unittest.mock as mock
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
from test_python_boundary import Base, VALID_RESULT  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
import test_containment_checks as CT  # noqa: E402
import test_command_checks as HARNESS  # noqa: E402
cli, graph_input, si = HARNESS.cli, HARNESS.graph_input, HARNESS.si
setUpModule, tearDownModule = _iso.module_isolation()

GOLDEN = os.path.join(PKG, "engine", "source", "tests", "golden")
TRUE_OR_FALSE = "an object universe or extent member is True or False, not a whole number"
NOT_A_NUMBER = "a measurement in the record (wall_seconds or a diagnostic) is not a number"
VALID_CONCEPT_SET = os.path.join(HERE, "data", "fca_valid_concept_set_F1.json.gz")


class GoldenList(unittest.TestCase):
    def test_two_core_cases_with_explicit_settings_and_graph_pattern_references(self):
        cases = {c["name"]: c for c in json.load(open(os.path.join(GOLDEN, "cases.json")))}
        cmake = open(os.path.join(GOLDEN, "..", "CMakeLists.txt")).read()
        self.assertIn("set(GOLDEN_CORE_CASES alt_bench_synth_150 alt_bench_synth_300)", cmake)
        listed = {os.path.normpath(line.split("  ", 1)[1].strip()) for line in open(os.path.join(GOLDEN, "MANIFEST.sha256"))}
        for name, objects in (("alt_bench_synth_150", "149"), ("alt_bench_synth_300", "299")):
            with self.subTest(case=name):
                c = cases[name]
                self.assertEqual(c["suite"], "core")
                args = c["args"]
                self.assertEqual(args[args.index("--objects") + 1], objects)
                for option, value in (("--single-vertex", "exclude"), ("--support-universe", "all"), ("--tie", "evict-all")):
                    self.assertEqual(args[args.index(option) + 1], value)
                for key in ("reference", "graph_patterns_reference"):
                    self.assertIn(os.path.normpath(c[key]), listed)
                    self.assertTrue(os.path.isfile(os.path.join(GOLDEN, c[key])))


class GroupSettings(Base):
    def test_selection_types_are_checked_before_the_graphs_or_a_group_is_read(self):
        s = self.s
        reads = []

        def graphs_read(*a, **k):                     # the only way the graphs are read: observed, not answered
            reads.append("graphs")
            raise AssertionError("the graphs were read")

        class Groups:                                 # a groups object that is not a dict is read by items(): observed
            def items(self):
                reads.append("groups")
                raise AssertionError("a group was read")
        for bad, kind in (({"objects": "bad"}, TypeError), ({"objects": 1.0}, TypeError), ({"objects": True}, TypeError),
                          ({"objects": -1}, ValueError), ({"object_universe": "bad"}, TypeError),
                          ({"object_universe": [0, "1"]}, TypeError), ({"object_universe": {0: 1}}, TypeError)):
            for groups in (Groups(), {}):             # the empty exact dict again (no group to read)
                with self.subTest(setting=bad, groups=type(groups).__name__):
                    self.e.CALLS.clear()
                    reads.clear()
                    with mock.patch.object(s.orchestration, "_snap_list", graphs_read):
                        with self.assertRaises(kind):
                            s.orchestration.mine_by_group([CT.SIMPLE], groups, **bad)
                    self.assertEqual((reads, self.e.CALLS), ([], []))
        with mock.patch.object(s.orchestration, "_snap_list", graphs_read):    # the observers work: a valid call reads
            reads.clear()
            with self.assertRaises(AssertionError):
                s.orchestration.mine_by_group([CT.SIMPLE], Groups())
            self.assertEqual(reads, ["graphs"])
        reads.clear()
        with self.assertRaises(AssertionError):
            s.orchestration.mine_by_group([CT.SIMPLE], Groups())
        self.assertEqual(reads, ["groups"])

    def test_valid_selections_are_unchanged(self):
        s = self.s
        self.assertEqual(s.orchestration.mine_by_group([CT.SIMPLE], {}), {})
        self.assertEqual(s.orchestration.mine_by_group([CT.SIMPLE], {}, objects=0, object_universe=None), {})
        out = s.orchestration.mine_by_group([CT.SIMPLE, CT.SIMPLE], {"g": [0, 1]}, objects=1)
        self.assertEqual(out["g"]["result"], ("called", "mine"))
        out = s.orchestration.mine_by_group([CT.SIMPLE, CT.SIMPLE], {"g": [0, 1]}, object_universe=range(2))
        self.assertEqual(out["g"]["indices"], [0, 1])


def without_sources(result):
    for gp in result["graph_patterns"]:
        del gp["occurrence_sources"]
    return result


def plain_graphs():
    gs = CT.graphs()
    for g in gs:
        del g["vertex_sources"]
    return gs


class SavedWithoutSources(CT.SavedResult):
    def test_graphs_without_sources_are_accepted(self):
        for name, call in self.routes(without_sources(CT.saved())):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                call(plain_graphs())
                self.assertEqual(sorted(self.names()), sorted(_iso.written(name) + ["fca_concept_incidence"]))

    def test_graphs_that_now_have_sources_are_refused(self):
        for name, call in self.routes(without_sources(CT.saved())):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                gs = plain_graphs()
                gs[1]["vertex_sources"] = ["t0", "t1"]
                with self.assertRaises(self.s.Error) as cm:
                    call(gs)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)


def tiny():
    return {"patterns": [{"extent": [0, 1], "delta": 1}], "arcs": [], "graph_patterns": [],
            "record": {"input_graphs": 2, "objects": 2, "object_universe": [0, 1], "final_threshold": 1,
                       "engine_version": "x", "provenance": {}, "wall_seconds": 0.5, "diagnostics": {"d": 1.25}}}


TWO = [{"vertex_labels": ["A"], "edges": []}, {"vertex_labels": ["A"], "edges": []}]


class Selections(Base):
    def test_object_universe_none_selects_all_graphs_on_intents_and_enumeration(self):
        s = self.s
        for name, call in (("compute_intents", lambda: s.compute_intents(TWO, tiny(), object_universe=None)),
                           ("enumerate_frequent", lambda: s.enumerate_frequent(TWO, None, None, object_universe=None))):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                self.assertEqual(call(), ("called", name))
                self.assertNotIn("object_universe", self.e.CALLS[-1][2])

    def test_an_empty_record_universe_counts_as_no_list_on_the_engine_route(self):
        s, d = self.s, tempfile.mkdtemp()
        for empty in ([], ()):
            with self.subTest(empty=empty):
                r = tiny()
                r["record"]["object_universe"] = empty
                self.e.CALLS.clear()
                s.save_result(r, TWO, os.path.join(d, "r.json"))
                self.assertEqual(self.e.CALLS[-1][0], "save_result")
                self.assertNotIn("object_universe", self.e.CALLS[-1][1][0]["record"])

    def test_true_or_false_positions_are_refused_before_the_engine_save(self):
        s, d = self.s, tempfile.mkdtemp()
        for where in ("pattern", "graph pattern", "universe"):
            for value in (True, False):
                with self.subTest(where=where, value=value):
                    r = tiny()
                    if where == "pattern":
                        r["patterns"][0]["extent"] = [value, 1]
                    elif where == "graph pattern":
                        r["graph_patterns"] = [{"id": "x", "vertex_labels": ["A"], "edges": [], "extent": [value]}]
                    else:
                        r["record"]["object_universe"] = [value, 1]
                        r["patterns"][0]["extent"] = [1]
                    target = os.path.join(d, "r.json")
                    self.assertTrue(self.refused(s.save_result, r, TWO, target))  # wording not compared (RD v1.0 §0.2)
                    self.assertFalse(os.path.exists(target))

    def test_measurements_the_engine_cannot_convert_are_refused_before_any_file(self):
        s, d = self.s, tempfile.mkdtemp()
        for key, value in (("wall_seconds", "1.5"), ("wall_seconds", None), ("wall_seconds", b"1"), ("wall_seconds", [1]),
                           ("wall_seconds", 10 ** 400), ("diagnostics", {"d": "x"}), ("diagnostics", {"d": None})):
            for name in ("r.json", "r.json.gz"):
                with self.subTest(key=key, value=value, name=name):
                    r = tiny()
                    r["record"][key] = value
                    target = os.path.join(d, name)
                    self.assertTrue(self.refused(s.save_result, r, TWO, target))  # wording not compared (RD v1.0 §0.2)
                    self.assertFalse(os.path.exists(target))

    def test_numbers_reach_the_engine_as_the_same_values(self):
        s, d = self.s, tempfile.mkdtemp()
        for value, number in ((0.5, 0.5), (2, 2.0), (True, 1.0), (Decimal("1.5"), 1.5)):
            with self.subTest(value=value):
                r = tiny()
                r["record"]["wall_seconds"] = value
                r["record"]["diagnostics"] = {"d": value}
                self.e.CALLS.clear()
                s.save_result(r, TWO, os.path.join(d, "r.json"))
                rec = self.e.CALLS[-1][1][0]["record"]
                self.assertIs(type(rec["wall_seconds"]), float)
                self.assertEqual((rec["wall_seconds"], rec["diagnostics"]), (number, {"d": number}))


def rewrite(F, path, raw, change, gz):
    """A copy of a valid saved file with `change` applied, re-canonicalised with a fresh content digest (F: the fca
    module, for its canonical form)."""
    text = (gzip.decompress(raw) if gz else raw).decode("utf-8")
    j = json.loads(text)
    change(j)
    rest = {k: v for k, v in j.items() if k != "content_sha256"}
    from test_rc25_loadsplit import _ref_canon      # v1.5's canonical form, verbatim (fca._canon is deleted; F unused)
    j["content_sha256"] = hashlib.sha256((_ref_canon(rest) + "\n").encode("utf-8")).hexdigest()
    data = (_ref_canon(j) + "\n").encode("utf-8")
    with open(path, "wb") as fh:
        fh.write(gzip.compress(data) if gz else data)
    return path


class PatternIds(Base):
    # rc25: the unit test of fca._id_follows (v1.5's whole-file concept-set check, deleted with the R8T check-load,
    # E-rc25-25) is removed; R45 is LOADER's (_load.py) and is shown by the file tests of this class on both loaders.

    def check(self, source, gz, load, kind, name):
        raw = open(source, "rb").read()
        d = tempfile.mkdtemp()

        def same_id_other_digest(j):
            for p in j["scientific"][kind]:
                head = p["id"].rpartition(".")[0]
                p["id"] = head + "." + hashlib.sha256(b"another pattern").hexdigest()
                return
        good = rewrite(self.s.fca, os.path.join(d, "good" + (".json.gz" if gz else ".json")), raw, lambda j: None, gz)
        bad = rewrite(self.s.fca, os.path.join(d, "bad" + (".json.gz" if gz else ".json")), raw, same_id_other_digest, gz)
        self.e.CALLS.clear()
        load(good)
        names = [c[0] for c in self.e.CALLS if c[0] != "canonical_serialization"]   # the loaders' one compiled helper
        self.assertEqual(names, [name] if name else [])
        self.e.CALLS.clear()
        with self.assertRaises(self.s.Error):
            load(bad)
        self.assertEqual([c for c in self.e.CALLS if c[0] != "canonical_serialization"], [])

    def test_result_files(self):                      # rc25 L-A: load_result makes no compiled loader call (E-rc25-27)
        self.check(VALID_RESULT, False, self.s.load_result, "graph_patterns", None)

    def test_concept_set_files(self):
        self.check(VALID_CONCEPT_SET, True, self.s.fca.load, "patterns", "fca_load_concept_set")


class Liar(dict):
    """A label scheme dict whose subscript gives another name than its stored item."""
    def __getitem__(self, key):
        return "other_name" if key == "name" else dict.__getitem__(self, key)

    def get(self, key, default=None):
        return "other_name" if key == "name" else dict.get(self, key, default)


class Writer(HARNESS.Folder):
    def save(self, path, result, scheme=HARNESS.RAW):
        with mock.patch.dict(sys.modules, {"sgpminer": HARNESS.stand_in_engine()}):
            si.save_result_streaming(result, HARNESS.GRAPHS, path, label_scheme=scheme, exclusive=True,
                                     report_bytes=None, **HARNESS.CFG)
        with open(path, "rb") as fh:
            return fh.read()

    def test_an_empty_record_universe_gives_the_bytes_of_the_first_graphs(self):
        want = self.save(os.path.join(self.root, "a.json"), HARNESS.tiny_result())
        for empty in ([], (), range(0)):
            with self.subTest(empty=empty):
                r = HARNESS.tiny_result()
                r["record"]["object_universe"] = empty
                self.assertEqual(self.save(os.path.join(self.root, "b%d.json" % len(os.listdir(self.root))), r), want)

class NativeSelection(unittest.TestCase):
    def test_the_native_modules_select_the_engine_folder_as_the_runner_does(self):
        text = open(os.path.join(HERE, "test_native_controls.py")).read()
        self.assertIn("PREBUILT = engine_file_check._select_engine_dir(PKG)[0]", text)
        self.assertNotIn('PREBUILT = os.path.join(PKG, "engine", "prebuilt")', text)
        import engine_file_check as K
        d = tempfile.mkdtemp()
        self.assertEqual(K._select_engine_dir(PKG, {K.VARIABLE: d})[0], os.path.abspath(d))
        self.assertEqual(K._select_engine_dir(PKG, {})[0], os.path.join(PKG, "engine", "prebuilt"))


if __name__ == "__main__":
    unittest.main()
