# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks on a result's object universe that names the same object more than once (stand-in engine; no compiled engine
is loaded).

mine() never gives such a universe. A result or saved file that has one, with the right object count, is refused with
fixed text before any stand-in call and before any file is made; valid results and files reach the stand-in as before;
a wrong count keeps its own refusal."""
import os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "lib")]
import test_python_boundary as _iso  # noqa: E402
import test_rebind_checks as _rb  # noqa: E402
import test_load_result_checks as _lr  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

REPEATED = "the object selection names the same object more than once"
COUNT = "the record's object count does not match its object universe"
NOT_FIRST = "fca.build and fca.save refuse this result: its object universe is not the first 'objects' graphs (version 1.0)"
REPEATS = ([0, 0, 2], (2, 0, 2), [0, 2, 2])   # the run result's extent is [0, 2]


def outcome(call):
    """The class of the exception `call` raises, or None if it returns (wording not compared, RD v1.0 §0.2)."""
    try:
        call()
    except Exception as exc:
        return type(exc)
    return None


class Repeated(_rb.Routes):
    def save(self, r):
        return lambda: self.s.save_result(r, _rb.graphs(), os.path.join(self.dir, "r.json"), **_rb.RUN)

    def test_save_refuses_a_repeated_universe(self):
        for universe in REPEATS:
            r = self.run_result(object_universe=universe)
            with self.subTest(universe=universe):
                self.e.CALLS.clear()
                got = outcome(self.save(r))
                self.assertEqual([c[0] for c in self.e.CALLS if c[0] != "label_scheme_token"], [],
                                 "a repeated universe reached the stand-in")
                self.assertEqual(got, self.s.Error, "a repeated universe reached the stand-in")
                self.assertEqual(os.listdir(self.dir), [], "a file was made")

    def test_a_wrong_count_keeps_its_own_refusal(self):
        for universe in ([0, 2, 2, 0], [2, 0, 2, 2, 0]):
            with self.subTest(universe=universe):
                self.refused_as(self.s.Error, COUNT, self.save(self.run_result(object_universe=universe)))

    def test_valid_results_are_saved_as_before(self):
        for universe in ([0, 1, 2], [2, 0, 1], (0, 1, 2), range(3)):
            r = self.run_result(object_universe=universe)
            with self.subTest(universe=repr(universe)):
                self.e.CALLS.clear()
                got = outcome(self.save(r))
                self.assertIsNone(got, "a valid result was refused")
                self.assertEqual([c[0] for c in self.e.CALLS if c[0] != "label_scheme_token"], ["save_result"],
                                 "a valid result was refused")

    def test_intents_and_concept_routes_already_refuse_it(self):
        for universe in REPEATS:
            r = self.run_result(object_universe=universe)
            for name, call, _ in self.routes(r)[1:]:
                with self.subTest(route=name, universe=universe):
                    self.e.CALLS.clear()
                    got = outcome(lambda: call(_rb.graphs(), **_rb.RUN))
                    # E-rc25-03: refused by the one membership rule (T-REP) on every route, sgpminer.Error; wording and
                    # which of two faults is named first are not compared (RD §0.2)
                    self.assertIs(got, self.s.Error)
                    self.assertEqual([c[0] for c in self.e.CALLS if c[0] != "label_scheme_token"], [], "reached the stand-in")
        # fca.save's own refusal of a universe that is not the first graphs, without a repetition, keeps its text.
        r = self.run_result(objects=2, object_universe=[0, 2])
        name, call, _ = self.routes(r)[-1]
        self.assertEqual(name, "fca_save_concept_set")
        self.e.CALLS.clear()
        self.assertEqual(outcome(lambda: call(_rb.graphs(), **_rb.RUN)), self.s.Error)
        self.assertEqual([c[0] for c in self.e.CALLS if c[0] != "label_scheme_token"], [], "reached the stand-in")


class RepeatedWriter(_rb.Routes):
    def test_the_memory_saving_writer_refuses_a_repeated_universe(self):
        for universe in REPEATS:
            with self.subTest(universe=universe):
                got = outcome(lambda: self.streamed(self.run_result(object_universe=universe), _rb.graphs(), **_rb.RUN))
                self.assertEqual(os.listdir(self.dir), [], "the writer accepted a repeated universe")
                self.assertEqual(got, self.si.InterchangeError, "the writer accepted a repeated universe")
        got = outcome(lambda: self.streamed(self.run_result(object_universe=[0, 2, 2, 0]), _rb.graphs(), **_rb.RUN))
        self.assertEqual(got, self.si.InterchangeError)                        # a wrong count: as before

    def test_valid_results_are_written_as_before(self):
        for universe in ([0, 1, 2], [2, 0, 1], range(3)):
            with self.subTest(universe=repr(universe)):
                self.streamed(self.run_result(object_universe=universe), _rb.graphs(), **_rb.RUN)
                self.assertEqual(os.listdir(self.dir), ["s.json"])
                os.unlink(os.path.join(self.dir, "s.json"))


class RepeatedLoad(unittest.TestCase):
    def setUp(self):
        _lr.engine_not_loaded()
        self.s, self.stub, self.tmp = _lr.load_package()
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        _lr.engine_not_loaded()
        sys.path.remove(self.tmp)
        shutil.rmtree(self.tmp)
        shutil.rmtree(self.dir)

    def write(self, doc, name):
        p = os.path.join(self.dir, name)
        with open(p, "wb") as f:
            f.write(_lr.finish(doc))
        return p

    def test_load_refuses_a_repeated_universe(self):
        for at, universe in enumerate(([0, 2, 2], [3, 3, 3], [0, 0, 2])):
            doc = _lr.valid_doc()
            doc["universe"]["object_universe"] = universe
            doc["scientific"]["patterns"] = [{"extent": [universe[0]], "delta": 1}]
            doc["scientific"]["arcs"] = []
            doc["scientific"]["graph_patterns"][0]["extent"] = [universe[0]]
            p = self.write(doc, "r%d.json" % at)
            for graphs in (None, [{"vertex_labels": ["A"], "edges": []}] * 4):
                with self.subTest(universe=universe, graphs=graphs is not None):
                    del self.stub.CALLS[:]
                    got = outcome(lambda: self.s.load_result(p) if graphs is None else self.s.load_result(p, graphs))
                    self.assertEqual([c for c in self.stub.CALLS if c[0] != "canonical_serialization"], [],
                                     "a repeated universe was loaded")             # rc25 L-A: no compiled loader
                    self.assertEqual(got, self.stub.Error, "a repeated universe was loaded")

    def test_valid_files_load_as_before(self):
        p = self.write(_lr.valid_doc(), "ok.json")
        got = self.s.load_result(p)                                           # rc25 L-A: built from the file
        self.assertEqual(got["record"]["object_universe"], [0, 2, 3], "a valid file was refused")
        self.assertEqual([c[0] for c in self.stub.CALLS], ["canonical_serialization"])


if __name__ == "__main__":
    unittest.main()
