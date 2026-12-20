# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks (stand-ins replace the engine; no compiled engine is loaded).

- The command writes its run record once, by exclusive create; after a failure nothing is renamed, replaced or removed.
- The memory-saving writer refuses an ambiguous label scheme at once.
- The engine's save route names a True/False member in its snapshot and does not replace another error with that text.
- enumerate_frequent checks the stored spellings of its filter keys first.
- Measurements are converted only by a float or index conversion, as the binding converts them.
- Miner.intents refuses a setting name that is not exactly text also when its settings are not a dict.
- output_error_check.py does not report success when its /dev/full cases were skipped.
- The documents state the loader rules, the test counts and the run-record publication."""
import collections.abc, os, subprocess, sys, tempfile, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
from test_python_boundary import Base  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
import test_golden_list_checks as GL  # noqa: E402
import test_command_checks as HARNESS  # noqa: E402
import test_new_output_folder as _out  # noqa: E402
import test_settings_snapshot as SS  # noqa: E402
cli, si = HARNESS.cli, HARNESS.si
setUpModule, tearDownModule = _iso.module_isolation()

GOLDEN = os.path.join(PKG, "engine", "source", "tests", "golden")
KEPT = ("the output folder was moved or replaced during the run; a run record may remain in the moved folder; "
        "do not use it")
SAME_TEXT = "a dict has two keys with the same text"
NOT_TEXT = "a setting or argument name is not an ordinary text string"


class RunRecordWrite(_out.Base):
    def after_the_record(self, action):
        """Runs the command; `action(folder_path)` runs right after run_record.json is written."""
        real = cli._dump

        def dump(path, obj, folder=None, identity=None, **options):
            entry = real(path, obj, folder=folder, identity=identity, **options)
            if os.path.basename(path) == "run_record.json":
                action(self.out)
            return entry
        with mock.patch.object(cli, "_dump", dump):
            return self.run_command()

    def test_a_completed_run(self):
        code, _, err = self.run_command()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(sorted(os.listdir(self.out)), _out.DEFAULT_FILES + ["run_record.json"])
        self.assertEqual(self.record()["status"], "completed")

    def test_after_a_move_nothing_is_renamed_replaced_or_removed(self):
        moved = os.path.join(self.root, "moved")
        calls = []
        real = {name: getattr(os, name) for name in ("unlink", "rename", "replace", "rmdir", "link")}

        def spy(name):
            return lambda *a, **k: calls.append(name) or real[name](*a, **k)

        def move(path):
            real["rename"](path, moved)
            for name in real:                         # from here on, any rename, replace, link or removal is recorded
                self.enterContext(mock.patch.object(os, name, spy(name)))
        code, _, err = self.after_the_record(move)
        self.assertEqual((code, err), (1, _out.STOPPED % KEPT))
        self.assertEqual(calls, [], "an entry was renamed, replaced or removed after the failure")
        self.assertEqual(sorted(os.listdir(moved)), _out.DEFAULT_FILES + ["run_record.json"])

    def test_entries_put_at_the_name_during_the_run_stay(self):
        for kind in ("file", "folder"):
            with self.subTest(kind=kind):
                self.out = os.path.join(self.root, kind)

                def put():
                    target = os.path.join(self.out, "run_record.json")
                    if kind == "file":
                        with open(target, "x", encoding="utf-8") as fh:
                            fh.write("OTHER")
                    else:
                        os.mkdir(target)
                code, out, err = self.run_command(during=put)
                self.assertEqual((code, err), (1, _out.STOPPED % _out.APPEARED))
                target = os.path.join(self.out, "run_record.json")
                if kind == "file":
                    with open(target, encoding="utf-8") as fh:
                        self.assertEqual(fh.read(), "OTHER")
                else:
                    self.assertTrue(os.path.isdir(target))
                    self.assertEqual(os.listdir(target), [])
                self.assertNotIn("written  :", out)

    def test_no_take_back_remains(self):
        self.assertFalse(hasattr(cli, "_take_back_record"))
        self.assertFalse(hasattr(cli, "_same_bytes"))


class SchemeAmbiguity(unittest.TestCase):
    def test_refused_at_the_snapshot(self):
        class H(str):
            def __hash__(self):
                return id(self)

            def __eq__(self, other):
                return self is other
        two = {"vertex_attributes": ["label"]}
        dict.__setitem__(two, H("name"), "raw")
        dict.__setitem__(two, H("name"), "other")
        import test_pattern_id_checks as PI          # the save reader's label-scheme rule is mine()'s: text keys only
        scheme_request = PI._scheme_request()
        with self.assertRaises(TypeError) as cm:
            scheme_request(two, TypeError)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)


class TrueFalseInSnapshot(Base):
    def test_a_member_of_another_iterable_is_named(self):
        r = GL.tiny()
        r["record"].update({"input_graphs": 1, "objects": 1, "object_universe": [0]})
        r["patterns"][0]["extent"] = iter([True])                      # outside the contract: refused before it is read
        target = os.path.join(tempfile.mkdtemp(), "r.json")
        self.assertTrue(self.refused(self.s.save_result, r, [GL.TWO[0]], target))  # wording not compared (RD v1.0 §0.2)
        self.assertFalse(os.path.exists(target))

    def test_another_error_is_not_replaced(self):
        r = GL.tiny()
        r["record"]["object_universe"] = [0, True]                     # the shared check names True/False first
        r["arcs"] = [[0, 5]]
        target = os.path.join(tempfile.mkdtemp(), "r.json")
        self.assertTrue(self.refused(self.s.save_result, r, GL.TWO, target))  # wording not compared (RD v1.0 §0.2)
        r = GL.tiny()                                                   # the arc defect alone keeps its own text
        r["arcs"] = [[0, 5]]
        self.assertTrue(self.refused(self.s.save_result, r, GL.TWO, target))  # wording not compared (RD v1.0 §0.2)
        self.assertFalse(os.path.exists(target))

    def test_single_members_are_named_as_before(self):
        for where in ("universe", "extent", "graph pattern"):
            with self.subTest(where=where):
                r = GL.tiny()
                r["record"].update({"input_graphs": 1, "objects": 1, "object_universe": [0]})
                r["patterns"][0]["extent"] = [0]
                if where == "universe":
                    r["record"]["object_universe"] = [True]
                elif where == "extent":
                    r["patterns"][0]["extent"] = [True]
                else:
                    r["graph_patterns"] = [{"vertex_labels": ["A"], "edges": [], "extent": [True]}]
                target = os.path.join(tempfile.mkdtemp(), "r.json")
                self.assertTrue(self.refused(self.s.save_result, r, [GL.TWO[0]], target))  # wording not compared (RD v1.0 §0.2)


class FilterSpelling(Base):
    def test_two_keys_with_one_unknown_spelling_get_the_filter_text(self):
        class H(str):
            def __hash__(self):
                return id(self)

            def __eq__(self, other):
                return self is other
        for name in ("expand", "output"):
            given = {}
            dict.__setitem__(given, H("not_a_key"), 1)
            dict.__setitem__(given, H("not_a_key"), 2)
            with self.subTest(name=name):
                self.e.CALLS.clear()
                with self.assertRaises(TypeError) as cm:
                    self.s.enumerate_frequent(GL.TWO, given if name == "expand" else None,
                                              given if name == "output" else None)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(self.e.CALLS, [])
        allowed = {}
        dict.__setitem__(allowed, H("max_vertices"), 1)
        dict.__setitem__(allowed, H("max_vertices"), 2)
        with self.assertRaises(TypeError) as cm:                        # two keys with an allowed spelling: as before
            self.s.enumerate_frequent(GL.TWO, allowed, None)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)


class MeasurementSlots(Base):
    def saved(self, value):
        r = GL.tiny()
        r["record"]["wall_seconds"] = value
        self.e.CALLS.clear()
        self.s.save_result(r, GL.TWO, os.path.join(tempfile.mkdtemp(), "r.json"))
        return self.e.CALLS[-1][1][0]["record"]["wall_seconds"]

    def test_text_and_bytes_subclasses_with_a_number_conversion(self):
        class F(str):
            def __float__(self):
                return 1.25

        class I(bytes):
            def __index__(self):
                return 3
        self.assertEqual(self.saved(F("x")), 1.25)
        self.assertEqual(self.saved(I(b"x")), 3.0)

    def test_values_without_a_conversion_and_every_failure_get_the_fixed_text(self):
        class Stop(BaseException):
            pass

        class Bad:
            def __float__(self):
                raise Stop()
        for value in ("1.5", b"1.5", memoryview(b"1.5"), Bad()):
            with self.subTest(kind=type(value).__name__):
                r = GL.tiny()
                r["record"]["wall_seconds"] = value
                self.assertTrue(self.refused(self.s.save_result, r, GL.TWO, os.path.join(tempfile.mkdtemp(), "r.json")))  # wording not compared (RD v1.0 §0.2)


class Settings(collections.abc.Mapping):
    def __init__(self, items):
        self.stored = list(items)

    def __getitem__(self, key):
        for k, v in self.stored:
            if k == key:
                return v
        raise KeyError(key)

    def __iter__(self):
        return iter([k for k, _ in self.stored])

    def __len__(self):
        return len(self.stored)

    def items(self):
        return list(self.stored)


class MinerSettingsNames(Base):
    def test_a_name_that_is_not_exactly_text_is_refused(self):
        class K(str):
            pass
        m = self.s.Miner(min_support=1)
        m.config = Settings([(K(k) if k == "min_support" else k, v) for k, v in m.config.items()])
        self.e.CALLS.clear()
        with self.assertRaises(TypeError) as cm:
            m.intents(SS.graphs(), SS.mined())
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_a_mapping_with_exact_names_is_read_as_before(self):
        m = self.s.Miner(min_support=1)
        m.config = Settings(m.config.items())
        self.e.CALLS.clear()
        m.intents(SS.graphs(), SS.mined())
        self.assertEqual(self.engine_calls()[0], ["compute_intents"])
        self.assertEqual(self.engine_calls()[1][0][2]["min_support"], 1)


class OutputErrorCheck(unittest.TestCase):
    def test_skipped_device_cases_are_not_success(self):
        sys.path.insert(0, GOLDEN)
        try:
            import output_error_check as O
        finally:
            sys.path.remove(GOLDEN)
        real = os.path.exists

        def run(cmd, **k):
            target = cmd[cmd.index("--out") + 1:][0]
            for opt in ("--out", "--patterns", "--stats"):
                if "no_such_folder" in cmd[cmd.index(opt) + 1]:
                    target = cmd[cmd.index(opt) + 1]
            return subprocess.CompletedProcess(cmd, 1, "", "cannot write %s\n" % target)
        with mock.patch.object(O.os.path, "exists", lambda p: False if p == "/dev/full" else real(p)), \
                mock.patch.object(O.subprocess, "run", run):
            self.assertEqual(O.main(["x", "runner"]), 77)
        cmake = open(os.path.join(GOLDEN, "..", "CMakeLists.txt")).read()
        self.assertIn("set_tests_properties(golden_output_errors PROPERTIES LABELS core SKIP_RETURN_CODE 77)", cmake)


class Docs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(PKG, *parts), encoding="utf-8") as fh:
            return " ".join(fh.read().split())

    def test_loader_rules_counts_and_publication(self):
        manual, install, outputs = self.read("docs", "MANUAL.md"), self.read("INSTALL.md"), self.read("docs", "OUTPUTS.md")
        self.assertIn("`SGP1.` + the file's own label-scheme token", manual)
        self.assertIn("a file whose `objects` is larger than a recorded (non-zero) `input_graph_count`", manual)
        # Pass L (continued), F15: the label-scheme check is made in Python now; two checks are left to the loader.
        self.assertIn("except two that are left to the engine's loader: that each canonical text", manual)
        self.assertNotIn("every field, range and cross-reference the loader relies on", manual)
        self.assertIn("They were not run in the qualification of version 1.0.0 and are not part of verifying the package", install)
        self.assertIn("41 CTest entries", install)
        self.assertIn("(34 core, 7 extended)", install)
        self.assertIn("and 40 (33 core) if they are not found", install)
        self.assertNotIn("36/36", install)
        self.assertNotIn("run_record.FAILED", outputs)
        self.assertIn("After any failure the command replaces nothing in the output folder and removes nothing it has published", outputs)   # E-rc25-44
        self.assertNotIn("withdrawn", outputs)


if __name__ == "__main__":
    unittest.main()
