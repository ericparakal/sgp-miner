# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""More checks (stand-ins replace the engine; no compiled engine is loaded).

- Both loaders require a graph-pattern ID to be exactly 'SGP1.' + the file's label-scheme token + '.' + the digest.
- A concept set whose `objects` is larger than its input graph count is refused.
- enumerate_frequent refuses a key of `expand` or `output` that is not one of its keys.
- The memory-saving writer copies the label scheme's lists, leaves an ambiguous scheme to the package's refusal, and
  counts an empty list subclass as no object list.
- The engine's save route converts a measurement as the binding does and names a True/False position first.
- The command leaves an entry at the run record's name that is not its own file in place.
- The golden check compares whole graph-pattern rows; stablegraph_run's output failures have a source test.
- The writer descriptions and the output-folder limits are stated as they are."""
import gzip, hashlib, json, os, sys, tempfile, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
from test_python_boundary import Base, VALID_RESULT  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
import test_golden_list_checks as GL  # noqa: E402
import test_command_checks as HARNESS  # noqa: E402
cli, si = HARNESS.cli, HARNESS.si
setUpModule, tearDownModule = _iso.module_isolation()

GOLDEN = os.path.join(PKG, "engine", "source", "tests", "golden")
NEW_KEY = "'{}' has a key that is not one of its keys"


class PatternIdToken(Base):
    # rc25: the unit test of fca._id_follows (v1.5's whole-file concept-set check, deleted with the R8T check-load,
    # E-rc25-25) is removed; R45 is LOADER's (_load.py) and is shown by the file tests of this class on both loaders.

    def refused_file(self, source, gz, load, kind):
        raw = open(source, "rb").read()
        d = tempfile.mkdtemp()
        for middle in ("", "other"):
            def change(j):
                for p in j["scientific"][kind]:
                    p["id"] = "SGP1." + middle + "." + p["id"].rpartition(".")[2]
            path = GL.rewrite(self.s.fca, os.path.join(d, "f%s.json%s" % (middle, ".gz" if gz else "")), raw, change, gz)
            with self.subTest(middle=middle):
                self.e.CALLS.clear()
                with self.assertRaises(self.s.Error):
                    load(path)
                self.assertEqual(self.e.CALLS, [])

    def test_result_files(self):
        self.refused_file(VALID_RESULT, False, self.s.load_result, "graph_patterns")

    def test_concept_set_files(self):
        self.refused_file(GL.VALID_CONCEPT_SET, True, self.s.fca.load, "patterns")


class ConceptSetCounts(Base):
    def test_objects_larger_than_the_input_graph_count_is_refused(self):
        raw = open(GL.VALID_CONCEPT_SET, "rb").read()
        d = tempfile.mkdtemp()

        def counts(objects):
            def change(j):
                u = j["universe"]
                u["input_graph_count"], u["object_universe"], u["objects"] = 5, [], objects
            return change
        good = GL.rewrite(self.s.fca, os.path.join(d, "good.json.gz"), raw, counts(5), True)
        bad = GL.rewrite(self.s.fca, os.path.join(d, "bad.json.gz"), raw, counts(6), True)
        self.e.CALLS.clear()
        self.s.fca.load(good)
        self.assertEqual(self.engine_calls()[0], ["fca_load_concept_set"])
        self.e.CALLS.clear()
        with self.assertRaises(self.s.Error):
            self.s.fca.load(bad)
        self.assertEqual(self.e.CALLS, [])


class FilterKeys(Base):
    def test_unknown_keys_are_refused_before_the_engine(self):
        s = self.s
        for name, expand, output in (("expand", {"support_at_leest": 2}, None), ("expand", {"min_support": 2}, None),
                                     ("output", None, {"max_vertice": 3}), ("output", None, {"support_at_least": 1}),
                                     ("expand", {5: 1}, None), ("output", None, {None: 1})):
            with self.subTest(expand=expand, output=output):
                self.e.CALLS.clear()
                with self.assertRaises(TypeError) as cm:
                    s.enumerate_frequent(GL.TWO, expand, output)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(self.e.CALLS, [])

    def test_every_listed_key_is_accepted(self):
        s = self.s
        self.e.CALLS.clear()
        out = s.enumerate_frequent(GL.TWO, {"support_at_least": 1, "max_vertices": 3, "extent_contains_any": [[0]]},
                                   {"min_support": 1, "max_support": 2, "min_vertices": 1, "max_vertices": 3})
        self.assertEqual(out, ("called", "enumerate_frequent"))


def _scheme_request():
    """rc25: every save route reads the label scheme by RULES' R09 (sgpminer._rules.scheme), refused in v1.5's class by
    the reader's own mapping (_refused: R09 type, TypeError). `fail` is not used (the route's class is the reader's)."""
    g = HARNESS.engine_package_functions()["_read_save"].__globals__

    def read(scheme, fail):
        try:
            return g["_r"].scheme(scheme)
        except g["_r"].Refusal as e:
            raise g["_refused"](g["_R7"], e) from None
    return read


class SchemeSnapshot(unittest.TestCase):
    """The save boundary's label scheme: mine()'s contract, read once into the request."""

    def test_lists_are_copied(self):
        vertex, edge = ["label"], ("label",)
        scheme = {"name": "raw", "vertex_attributes": vertex, "edge_attributes": edge}
        snap = _scheme_request()(scheme, TypeError)
        vertex.append("other")
        self.assertEqual(snap["vertex_attributes"], ("label",))
        self.assertEqual(snap["edge_attributes"], ("label",))          # an exact tuple of exact text cannot change

    def test_text_subclass_keys_are_refused(self):
        class K(str):
            pass
        scheme = {"vertex_attributes": ["label"]}
        dict.__setitem__(scheme, K("name"), "raw")
        with self.assertRaises(TypeError) as cm:
            _scheme_request()(scheme, TypeError)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_an_ambiguous_scheme_is_refused_before_any_file(self):
        class H(str):
            def __hash__(self):
                return id(self)

            def __eq__(self, other):
                return self is other
        two = {"vertex_attributes": ["label"], "edge_attributes": ["label"]}
        dict.__setitem__(two, H("name"), "raw")
        dict.__setitem__(two, H("name"), "other")
        engine = HARNESS.stand_in_engine()
        d = tempfile.mkdtemp()
        with mock.patch.dict(sys.modules, {"sgpminer": engine}):
            with self.assertRaises(TypeError) as cm:
                si.save_result_streaming(HARNESS.tiny_result(), HARNESS.GRAPHS, os.path.join(d, "r.json"),
                                         label_scheme=two, exclusive=True, report_bytes=None, **HARNESS.CFG)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(os.listdir(d), [])


class EmptyListSubclass(GL.Writer):
    def test_an_empty_list_subclass_counts_as_no_list(self):
        class L(list):
            pass

        class T(tuple):
            pass
        want = self.save(os.path.join(self.root, "a.json"), HARNESS.tiny_result())
        for empty in (L(), T()):
            with self.subTest(kind=type(empty).__name__):
                r = HARNESS.tiny_result()
                r["record"]["object_universe"] = empty
                self.assertEqual(self.save(os.path.join(self.root, "b%d.json" % len(os.listdir(self.root))), r), want)


class Measurements(Base):
    def test_any_failed_conversion_gives_the_fixed_text(self):
        s, d = self.s, tempfile.mkdtemp()

        class Bad:
            def __float__(self):
                raise RuntimeError("its own text")
        for key, value in (("wall_seconds", Bad()), ("diagnostics", {"d": Bad()})):
            with self.subTest(key=key):
                r = GL.tiny()
                r["record"][key] = value
                target = os.path.join(d, "r.json")
                self.assertTrue(self.refused(s.save_result, r, GL.TWO, target))  # wording not compared (RD v1.0 §0.2)
                self.assertFalse(os.path.exists(target))


class TrueFalseFirst(Base):
    def test_a_true_or_false_position_is_named_before_a_range_error(self):
        s, d = self.s, tempfile.mkdtemp()
        one = [GL.TWO[0]]
        for where in ("universe", "extent"):
            with self.subTest(where=where):
                r = GL.tiny()
                r["record"].update({"input_graphs": 1, "objects": 1})
                if where == "universe":
                    r["record"]["object_universe"] = [True]
                    r["patterns"][0]["extent"] = [0]
                else:
                    r["record"]["object_universe"] = [0]
                    r["patterns"][0]["extent"] = [True]
                target = os.path.join(d, "r.json")
                self.assertTrue(self.refused(s.save_result, r, one, target))  # wording not compared (RD v1.0 §0.2)
                self.assertFalse(os.path.exists(target))

    def test_other_range_errors_are_as_before(self):
        s, d = self.s, tempfile.mkdtemp()
        r = GL.tiny()
        r["record"]["object_universe"] = [0, 5]
        self.assertTrue(self.refused(s.save_result, r, GL.TWO, os.path.join(d, "r.json")))  # wording not compared (RD v1.0 §0.2)


class GoldenRows(unittest.TestCase):
    def test_a_repeated_id_is_a_difference(self):
        sys.path.insert(0, GOLDEN)
        try:
            import golden_check as G
        finally:
            sys.path.remove(GOLDEN)
        ref = {"id_version": "SGP1", "label_scheme": "raw", "graph_patterns": [["a", [0, 1]], ["b", [1]]]}
        got = dict(ref, graph_patterns=[["a", [0]], ["a", [0, 1]], ["b", [1]]])
        self.assertEqual(G.compare_graph_patterns(ref, ref), [])
        self.assertNotEqual(G.compare_graph_patterns(ref, got), [])

    def test_the_output_failure_check_is_registered(self):
        cmake = open(os.path.join(GOLDEN, "..", "CMakeLists.txt")).read()
        self.assertIn("add_test(NAME golden_output_errors COMMAND python3 ${GOLDEN_DIR}/output_error_check.py "
                      "$<TARGET_FILE:stablegraph_run>)", cmake)
        self.assertTrue(os.path.isfile(os.path.join(GOLDEN, "output_error_check.py")))
        listed = {os.path.normpath(line.split("  ", 1)[1].strip()) for line in open(os.path.join(GOLDEN, "MANIFEST.sha256"))}
        self.assertIn("output_error_check.py", listed)


class Wording(unittest.TestCase):
    def test_the_writer_descriptions(self):
        for path in (os.path.join(PKG, "lib", "result_writer.py"), os.path.join(PKG, "docs", "RAM_OPTIMIZATION.md")):
            text = " ".join(open(path).read().split())
            with self.subTest(path=os.path.basename(path)):
                self.assertNotIn("writer now checks", text)
                self.assertNotIn("bytes are as before", text)
                self.assertIn("records the occurrence setting given to the save", text)

    def test_the_output_folder_interval_is_stated(self):
        text = " ".join(open(os.path.join(PKG, "docs", "OUTPUTS.md")).read().split())
        self.assertIn("Making the folder and recording it are two separate steps", text)


if __name__ == "__main__":
    unittest.main()
