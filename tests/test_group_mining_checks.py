# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks on group mining, setting names, true/false settings, the first-graphs selection of frequent enumeration, the
memory-saving writer and the command's run record (stand-in engine; no compiled engine is loaded).

Refusals use fixed text with no values and happen before any stand-in call; inputs that were accepted before reach the
stand-in as before."""
import builtins, os, sys, tempfile, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
from test_python_boundary import Base  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
import test_rebind_checks as _rb  # noqa: E402
import test_new_output_folder as _out  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

SAME_TEXT = "a dict has two keys with the same text"
NOT_TEXT = "a setting or argument name is not an ordinary text string"
TRUE_OR_FALSE = "an object universe or extent member is True or False, not a whole number"
ARC = "an arc must have exactly 2 items"
COUNT = "the record's object count does not match its object universe"
OUTSIDE = "a target extent names an object outside the selected objects — target at position 0"
KEPT = ("the output folder was moved or replaced during the run; a run record may remain in the moved folder; "
        "do not use it")
TAKEN_BACK = "the output folder was moved or replaced during the run; no run record was written"


def labelled(n=3):
    return [{"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]} for _ in range(n)]


class Recorder:
    """An object whose own methods record that they ran."""
    def __init__(self, ran, truth=True):
        self.ran, self.truth = ran, truth

    def __str__(self):
        self.ran.append("str")
        return "g"

    def __bool__(self):
        self.ran.append("bool")
        return self.truth

    def __iter__(self):
        self.ran.append("iter")
        return iter(())


class OwnHash(str):
    """A str subclass that a dict keeps apart from the exact str with the same text."""
    def __hash__(self):
        return 7

    def __eq__(self, other):
        return other is self

    def __ne__(self, other):
        return other is not self


class IterList(list):
    """A list whose iteration gives other items than it stores."""
    def __iter__(self):
        return iter(labelled(1))


class Names(Base):
    def test_miner_config_names_must_be_exact_text(self):
        m = self.s.Miner(min_support=1)
        m.config[OwnHash("min_support")] = 2
        with self.assertRaises(TypeError) as cm:
            m.intents(labelled(), {"patterns": []})
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_two_subclass_keys_with_the_same_text_are_refused(self):
        with self.assertRaises(TypeError) as cm:
            self.s.compute_intents(labelled(), {"patterns": []}, provenance={OwnHash("k"): "a", OwnHash("k"): "b"})
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_labelled_routes_do_not_read_vertex_attributes(self):
        ran = []
        marker = Recorder(ran)
        graph = {"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]], "vertex_attributes": marker}
        for name, call in (("canonical_serialization", lambda: self.s.canonical_serialization(graph)),
                           ("compute_intents", lambda: self.s.compute_intents([graph], {"patterns": []}))):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                call()
                self.assertEqual(ran, [], "vertex_attributes was read")
                sent = self.engine_calls()[1][0][1][0]
                sent = sent[0] if isinstance(sent, list) else sent
                self.assertIs(sent["vertex_attributes"], marker)


class Flags(_rb.Routes):
    def test_a_flag_whose_truth_differs_is_refused(self):
        result = self.run_result()
        for name in ("include_single_vertex", "adjust_threshold"):
            for route, call, compared in self.routes(result):
                if name not in compared:
                    continue
                ran = []
                with self.subTest(route=route, setting=name):
                    self.refused_as(self.s.Error, _rb.SETTING % name, call, _rb.graphs(),
                                    **dict(_rb.RUN, **{name: Recorder(ran, truth=False)}))
                    # E-rc25-04(b): a value that is not exactly True or False is refused; how often its truth is read
                    # is not compared (H3 removed, E-rc25-28)

    def test_a_flag_is_read_once_and_passed_as_true_or_false(self):
        # E-rc25-04(b): only exactly True or False is accepted for a true/false setting, on every route (v1.5 read
        # 1 and an object with a truth value by their truth on these routes).
        for route, call, _ in self.routes(self.run_result()):
            with self.subTest(route=route):
                self.reached(route, call, _rb.graphs(), **dict(_rb.RUN, occurrences=True, include_single_vertex=True))
                kwargs = [c for c in self.e.CALLS if c[0] != "label_scheme_token"][0][2]
                self.assertIs(kwargs["occurrences"], True)
                self.assertIs(kwargs["include_single_vertex"], True)
                for name, value in (("occurrences", Recorder([], truth=True)), ("include_single_vertex", 1),
                                    ("occurrences", 1), ("include_single_vertex", "false"), ("occurrences", None)):
                    with self.subTest(route=route, setting=name, value=repr(value)):
                        self.e.CALLS.clear()
                        with self.assertRaises(self.s.Error):
                            call(_rb.graphs(), **dict(_rb.RUN, **{name: value}))
                        self.assertEqual([c for c in self.e.CALLS if c[0] != "label_scheme_token"], [],
                                         "a compiled call was made before the refusal")

    def test_fca_save_reads_intents_once(self):
        seen = []

        def save(graphs, result, intents, path, **config):
            seen.append(intents)
            import standin_engine_writer
            standin_engine_writer.fca_save_concept_set(graphs, result, intents, path, self.e.Error, **config)
        self.e.fca_save_concept_set = save
        ran = []
        self.s.fca.save(_rb.graphs(), self.run_result(), os.path.join(self.dir, "c.json.gz"), Recorder(ran, truth=True),
                        **_rb.RUN)
        self.assertEqual((ran, seen), (["bool"], [True, True]))

    def test_the_memory_saving_writer_reads_a_flag_once(self):
        # E-rc25-04(b): on the memory-saving writer a true/false setting that is not exactly True or False is refused
        # (InterchangeError); v1.5 accepted `occurrences` given as an object with a false truth value.
        for name in ("occurrences", "include_single_vertex"):
            with self.subTest(setting=name):
                with self.assertRaises(self.si.InterchangeError) as cm:
                    self.streamed(self.run_result(), _rb.graphs(), **dict(_rb.RUN, **{name: Recorder([], truth=False)}))
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(os.listdir(self.dir), [], "a file was left")


class Frequent(Base):
    def test_a_first_graphs_universe_selects_the_first_graphs(self):
        graphs = labelled(5)
        self.s.enumerate_frequent(graphs, {"extent_contains_any": [[1]]}, None, object_universe=[1, 0], min_support=1)
        name, args, kwargs = self.engine_calls()[1][0]
        self.assertEqual((name, kwargs), ("enumerate_frequent", {"objects": 2, "min_support": 1}))
        self.e.CALLS.clear()
        with self.assertRaises(self.s.Error) as cm:
            self.s.enumerate_frequent(graphs, {"extent_contains_any": [[4]]}, None, object_universe=range(2))
        self.assertEqual(self.e.CALLS, [])  # wording not compared (RD v1.0 §0.2)


class Writer(_rb.Routes):
    def refused_by_writer(self, text, result):
        with self.assertRaises(self.si.InterchangeError) as cm:
            self.streamed(result, _rb.graphs(), **_rb.RUN)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(os.listdir(self.dir), [], "a file was left")

    def test_a_range_universe_of_the_wrong_length_is_refused(self):
        r = self.run_result(objects=2)
        r["record"]["object_universe"] = range(3)
        del r["record"]["effective_config"]
        self.refused_by_writer(COUNT, r)

    def test_true_or_false_members_are_refused(self):
        r = self.run_result(object_universe=[0, True, 2])
        self.refused_by_writer(TRUE_OR_FALSE, r)
        r = self.run_result()
        r["patterns"] = [{"extent": [0, False], "delta": 1}]
        self.refused_by_writer(TRUE_OR_FALSE, r)

    def test_an_arc_with_other_than_two_items_is_refused(self):
        r = self.run_result()
        r["patterns"] = [{"extent": [0, 2], "delta": 1}, {"extent": [0], "delta": 1}]
        r["arcs"] = [[0, 1, 1]]
        self.refused_by_writer(ARC, r)
        r["arcs"] = [[0, 1]]
        self.streamed(r, _rb.graphs(), **_rb.RUN)


class RecordRollback(_out.Base):
    def moved_after_the_record(self, replace):
        import cli
        real, moved = cli._dump, os.path.join(self.root, "moved")

        def dump(path, obj, folder=None, identity=None, **options):
            entry = real(path, obj, folder=folder, identity=identity, **options)
            if os.path.basename(path) == "run_record.json":
                os.rename(self.out, moved)
                if replace:                               # another file takes the name (made first: a new inode)
                    other = os.path.join(moved, "other")
                    with open(other, "x", encoding="utf-8") as fh:
                        fh.write("OTHER")
                    os.replace(other, os.path.join(moved, "run_record.json"))
            return entry
        with mock.patch.object(cli, "_dump", dump):
            code, _, err = self.run_command()
        return code, err, moved

    def test_another_file_under_the_record_name_is_never_removed(self):
        code, err, moved = self.moved_after_the_record(replace=True)
        self.assertEqual((code, err), (1, _out.STOPPED % KEPT))
        with open(os.path.join(moved, "run_record.json"), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "OTHER")

    def test_the_record_stays_in_a_moved_folder(self):
        code, err, moved = self.moved_after_the_record(replace=False)
        self.assertEqual((code, err), (1, _out.STOPPED % KEPT))            # nothing is taken back
        self.assertIn("run_record.json", os.listdir(moved))


class UniverseBounds(unittest.TestCase):
    def test_positions_outside_the_input_are_found_before_a_range_is_expanded(self):
        import cli
        made = []

        def spy(*a):
            r = builtins.range(*a)
            made.append(len(r))
            return r
        for spec, n in (("5..2000000", 10), ("0..3,12,30..3000000", 10), ("7,0..2", 5)):
            with self.subTest(spec=spec):
                made.clear()
                with mock.patch.object(cli, "range", spy, create=True), self.assertRaises(ValueError) as cm:
                    cli.parse_object_universe(spec, n)
                self.assertLessEqual(max(made), 5, "a range was expanded before the bound check")
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(cli.parse_object_universe("0..2,5,4", 6), [0, 1, 2, 4, 5])


if __name__ == "__main__":
    unittest.main()
