# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""rc25 Pass M: E-rc25-10, option (a). Stand-in engine only; no compiled engine is
loaded, and every invalid value below is given to the stand-in only.
- T-RD10: compute_intents, Miner.intents, fca.build and fca.save neither check the occurrence rows of a result that is
  not a loaded one nor pass them to the engine: a row outside its graph, a row naming a graph that is not given, a row
  that is not an embedding, a True position, a row that is not a pair and an `occurrences` value that is not a list are
  each accepted on every one of the four routes, and the engine receives exactly what it receives for the same result
  without rows (the condition of the preferred change, T-OCC-IGN, passed on the bundled engine).
- The R49 recheck of a LOADED result (one identified by its stored object ids) still reads and checks the rows on the
  three intent routes exactly as before (shape, positions, ranges, one-to-one, embedding, saved sources), and the rows
  still never reach the engine there (fca.save's loaded case: test_single_reader_checks)."""
import copy, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "lib")]
import test_python_boundary as PB  # noqa: E402
import test_rc25_rows as _rows  # noqa: E402
import standin_engine_writer as W  # noqa: E402

setUpModule, tearDownModule = PB.module_isolation()

FALLBACK = "fallback:as-supplied-serialization"
ROWS = {"outside its graph": [[0, [0, 99]]],
        "graph not given": [[7, [0, 1]]],
        "not an embedding": [[0, [1, 1]]],
        "True position": [[True, [0, 1]]],
        "not a pair": [[0]],
        "not a list": 5}


def graphs():
    return [PB.g(3, [(0, 1, "x")]) for _ in range(3)]


def result(rows=None, sources=None):
    r = PB.result([0, 1, 2], [[0, 1, 2]])
    shape = {"vertex_labels": ["A", "A"], "edges": [[0, 1, "x"]]}
    gp = dict(shape, extent=[0, 1, 2], id=PB.gp_id(shape), canonical=W.canonical_serialization(shape))
    if rows is not None:
        gp["occurrences"] = rows
    if sources is not None:
        gp["occurrence_sources"] = sources
    r["graph_patterns"] = [gp]
    return r


def no_rows(value):
    """True if no dict inside `value` carries an occurrence key."""
    if isinstance(value, dict):
        return "occurrences" not in value and "occurrence_sources" not in value and all(no_rows(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return all(no_rows(v) for v in value)
    return True


class Routes(PB.Base):
    def setUp(self):
        super().setUp()
        import tempfile
        self.dir = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.dir, True)

    def engine_call(self, name, call, gs, r):
        """The one compiled call the route makes, as the (graphs, result) arguments the stand-in received."""
        self.e.CALLS.clear()
        call(gs, r)
        made = [c for c in self.e.CALLS if c[0] == name]
        self.assertEqual(len(made), 1, [c[0] for c in self.e.CALLS])
        a = made[0][1]
        return (a[0], a[1]) if name != "fca_save_concept_set" else (a[0], a[1], a[2])


class OccurrenceRowsNotReadOnTheFourRoutes(Routes):
    """T-RD10 (E-rc25-10), on a result that is not a loaded one."""

    def routes(self):
        s = self.s
        return [("compute_intents", "compute_intents", lambda gs, r: s.compute_intents(gs, r)),
                ("Miner.intents", "compute_intents", lambda gs, r: s.Miner().intents(gs, r)),
                ("fca.build", "fca_build", lambda gs, r: s.fca.build(gs, r)),
                ("fca.build(intents=False)", "fca_build", lambda gs, r: s.fca.build(gs, r, False)),
                ("fca.save", "fca_save_concept_set",
                 lambda gs, r: s.fca.save(gs, r, os.path.join(self.dir, "c%d.json" % len(os.listdir(self.dir))))),
                ("fca.save(intents=False)", "fca_save_concept_set",
                 lambda gs, r: s.fca.save(gs, r, os.path.join(self.dir, "c%d.json.gz" % len(os.listdir(self.dir))),
                                          False))]

    def test_rows_of_any_form_are_accepted_and_not_passed_on(self):
        for label, name, call in self.routes():
            reference = self.engine_call(name, call, graphs(), result())
            self.assertTrue(no_rows(reference))
            for case, rows in ROWS.items():
                with self.subTest(route=label, rows=case):
                    got = self.engine_call(name, call, graphs(), result(rows))
                    self.assertTrue(no_rows(got), "the occurrence rows reached the engine")
                    self.assertEqual(repr(got), repr(reference))

    def test_valid_rows_and_their_sources_are_not_passed_on_either(self):
        for label, name, call in self.routes():
            reference = self.engine_call(name, call, graphs(), result())
            with self.subTest(route=label):
                got = self.engine_call(name, call, graphs(), result([[0, [0, 1]], [1, [1, 0]]], [["a", "b"], ["b", "a"]]))
                self.assertTrue(no_rows(got))
                self.assertEqual(repr(got), repr(reference))

    def test_the_caller_result_is_not_changed(self):
        r = result([[0, [0, 99]]], [["a", "b"]])
        before = copy.deepcopy(r)
        for label, name, call in self.routes():
            with self.subTest(route=label):
                self.engine_call(name, call, graphs(), r)
                self.assertEqual(r, before)

    def test_the_other_checks_of_the_graph_patterns_stay(self):
        """Only the rows are not read: a graph-pattern extent member outside the graphs is still refused."""
        for label, name, call in self.routes():
            r = result([[0, [0, 1]]])
            r["graph_patterns"][0]["extent"] = [0, 9]
            with self.subTest(route=label):
                self.e.CALLS.clear()
                with self.assertRaises(Exception):
                    call(graphs(), r)
                self.assertEqual([c[0] for c in self.e.CALLS if c[0] == name], [])

    def test_the_result_saves_still_check_the_rows(self):
        """E-rc25-10 changes the four intent/FCA routes only: sgpminer.save_result still refuses a row outside its
        graph before its compiled writer."""
        self.e.CALLS.clear()
        with self.assertRaises(self.s.Error):
            self.s.save_result(result([[0, [0, 99]]]), graphs(), os.path.join(self.dir, "r.json"))
        self.assertEqual([c[0] for c in self.e.CALLS if c[0] == "save_result"], [])


def _incidence(patterns, hosts):
    """A faithful containment pass (0/1 per host and pattern), as the compiled fca_concept_incidence gives it."""
    import itertools

    def contains(p, h):
        pl, hl = p["vertex_labels"], h["vertex_labels"]
        he = {(min(a, b), max(a, b)): x for a, b, x in h["edges"]}
        return any(all(hl[m[i]] == pl[i] for i in range(len(pl))) and
                   all(he.get((min(m[a], m[b]), max(m[a], m[b]))) == x for a, b, x in p["edges"])
                   for m in itertools.permutations(range(len(hl)), len(pl)))
    return [[int(contains(p[0], h)) for p in patterns] for h in hosts]


class LoadedResultRecheckStillReadsTheRows(Routes):
    """Option (a): on compute_intents, Miner.intents and fca.build the R49 recheck of a loaded result reads and checks
    its rows exactly as before; the rows are then not passed to the engine."""
    shape = {"vertex_labels": ["A"], "edges": []}
    good = [[0, [0]], [1, [0]], [2, [2]]]        # graph 0: A-B, graph 1: A, graph 2: B-C-A

    def routes(self):
        s, k = self.s, _rows.RUN
        return [("compute_intents", "compute_intents", lambda gs, r: s.compute_intents(gs, r, **k)),
                ("Miner.intents", "compute_intents", lambda gs, r: s.Miner(**k).intents(gs, r)),
                ("fca.build", "fca_build", lambda gs, r: s.fca.build(gs, r, **k)),
                ("fca.build(intents=False)", "fca_build", lambda gs, r: s.fca.build(gs, r, False, **k))]

    def loaded(self, rows, sources=None, ids=True):
        gs = _rows.graphs()
        r = _rows.Rows.result(self, gs)
        if ids:                                       # identified by the stored object ids: the recheck runs (R49)
            del r["record"]["input_graphs_sha256"]
            r["object_id_method"] = FALLBACK
            r["object_stable_ids"] = list(self.s._object_ids(gs, FALLBACK, "raw"))
        gp = dict(self.shape, extent=[0, 1, 2], id=PB.gp_id(self.shape), canonical=W.canonical_serialization(self.shape),
                  occurrences=rows)
        if sources is not None:
            gp["occurrence_sources"] = sources
        r["graph_patterns"] = [gp]
        return gs, r

    def test_valid_rows_are_rechecked_and_not_passed_on(self):
        with mock.patch.object(self.e, "fca_concept_incidence", _incidence):
            for label, name, call in self.routes():
                with self.subTest(route=label):
                    got = self.engine_call(name, call, *self.loaded(copy.deepcopy(self.good)))
                    self.assertTrue(no_rows(got), "the occurrence rows reached the engine")

    def test_invalid_rows_of_a_loaded_result_are_still_refused(self):
        bad = {"outside the graphs": [[5, [0]]] + self.good[1:], "outside its graph": [[0, [7]]] + self.good[1:],
               "True position": [[True, [0]]] + self.good[1:], "not a pair": [[0]] + self.good[1:],
               "not one-to-one": [[0, [0, 0]]] + self.good[1:], "not an embedding": [[0, [1]]] + self.good[1:],
               "not a list": 5}
        with mock.patch.object(self.e, "fca_concept_incidence", _incidence):
            for label, name, call in self.routes():
                for case, rows in bad.items():
                    with self.subTest(route=label, rows=case):
                        self.e.CALLS.clear()
                        with self.assertRaises((self.s.Error, TypeError)):
                            call(*self.loaded(rows))
                        self.assertEqual([c[0] for c in self.e.CALLS if c[0] == name], [])
                with self.subTest(route=label, rows="saved sources differ"):
                    self.e.CALLS.clear()
                    with self.assertRaises(self.s.Error):
                        call(*self.loaded(copy.deepcopy(self.good), [["zz"]] * 3))
                    self.assertEqual([c[0] for c in self.e.CALLS if c[0] == name], [])

    def test_the_same_rows_without_stored_ids_are_not_read(self):
        """Control: the same invalid rows in a result identified by its digest (not a loaded one) are accepted."""
        with mock.patch.object(self.e, "fca_concept_incidence", _incidence):
            for label, name, call in self.routes():
                with self.subTest(route=label):
                    got = self.engine_call(name, call, *self.loaded([[5, [0]]], ids=False))
                    self.assertTrue(no_rows(got))


def text(*rel):
    with open(os.path.join(ROOT, *rel), encoding="utf-8") as fh:
        return re.sub(r"\s+", " ", fh.read())


class Documents(unittest.TestCase):
    def test_e_rc25_10_statements(self):
        manual, changes = text("docs", "MANUAL.md"), text("CHANGELOG.md")
        self.assertIn("**`fca.save`** does not check the occurrence rows of a result and does not pass them to the engine "
                      "(E-rc25-10)", manual)
        self.assertIn("These four routes read a result's occurrence rows for this recheck only (E-rc25-10).", manual)
        self.assertIn("**E-rc25-10:** on `fca.save` the cells of the occurrence-row fields (R9 to R12s) apply only to a "
                      "loaded result", manual)
        self.assertNotIn("checks the occurrence rows of a result for their shape", manual)
        self.assertIn("**Occurrence rows on the intent and FCA routes (E-rc25-10).**", changes)


if __name__ == "__main__":
    unittest.main()
