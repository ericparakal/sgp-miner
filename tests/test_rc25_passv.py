# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass V: two cost fixes with unchanged outcomes. Stand-in engine only (no compiled engine is loaded).

- R49 at the save of a loaded result: load_result(path, graphs) runs the containment recheck; a save of THAT SAME
  returned object, unchanged, with graphs that give the same hosts, does not run the same containment pass again. The
  load remembers a key over everything the check reads (universe, host labels and edges, pattern labels, edges and
  extents) together with the containment function, for the returned object and its graph_patterns list only. Any
  change (in place, by replacing the list, a copy of the result, other graphs, another containment function) makes the
  save run the recheck exactly as before, and its verdict decides. The saved bytes are the same either way.
- After mining, the C library's freed heap memory is given back to the operating system (glibc malloc_trim(0)) once
  the result is complete; values are not read or changed, and without the function nothing happens."""
import copy, os, sys, tempfile, unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
from test_python_boundary import Base  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
from test_containment_checks import contains, graphs, saved, edited, CHANGED  # noqa: E402
from test_rebind_checks import RUN  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

INCIDENCE = "fca_concept_incidence"


class LoadedResave(Base):
    def setUp(self):
        super().setUp()
        calls = self.e.CALLS

        def incidence(descriptions, hosts):
            calls.append((INCIDENCE, (descriptions, hosts), {}))
            return [[int(all(contains(p, h) for p in members)) for members in descriptions] for h in hosts]
        self.e.fca_concept_incidence = incidence
        self.dir = tempfile.mkdtemp()
        self.n = 0

    def path(self, name):
        self.n += 1
        return os.path.join(self.dir, "%s_%d.json" % (name, self.n))

    def load(self, result=None, gs=None):
        import standin_engine_writer as W
        p = self.path("written")
        W.save_result(copy.deepcopy(result or saved()), graphs(), p, self.e.Error, object_id_scheme="s", **RUN)
        return self.s.load_result(p, graphs() if gs is None else gs)

    def counted(self, call):
        self.e.CALLS.clear()
        try:
            return call(), sum(c[0] == INCIDENCE for c in self.e.CALLS)
        except self.s.Error as e:
            return e, sum(c[0] == INCIDENCE for c in self.e.CALLS)

    def save(self, result, gs=None, route="save_result"):
        p = self.path(route)
        if route == "save_result":
            self.s.save_result(result, graphs() if gs is None else gs, p, object_id_scheme="s", **RUN)
        else:
            self.s.fca.save(graphs() if gs is None else gs, result, p, object_id_scheme="s", **RUN)
        with open(p, "rb") as f:
            return f.read()

    def test_the_load_runs_the_recheck_once(self):
        _, n = self.counted(lambda: self.load())
        self.assertEqual(n, 1)

    def test_an_unchanged_loaded_result_is_saved_without_a_second_containment_pass(self):
        for route in ("save_result", "fca_save"):
            with self.subTest(route=route):
                loaded = self.load()
                out, n = self.counted(lambda: self.save(loaded, route=route))
                self.assertEqual(n, 0, "the containment pass ran again on the unchanged loaded result")
                again, m = self.counted(lambda: self.save(copy.deepcopy(loaded), route=route))
                self.assertEqual(m, 1, "control: a copy of the loaded result must be rechecked")
                self.assertEqual(out, again, "the saved bytes differ with and without the recheck")
                out2, k = self.counted(lambda: self.save(loaded, route=route))
                self.assertEqual((out2, k), (out, 0), "a second save of the same unchanged object")

    def changes(self):
        """(name, change(loaded) -> graphs for the save or None, refused?) — every change the recheck could see."""
        def extent(r):
            r["graph_patterns"][1]["extent"].remove(2)
            r["graph_patterns"][1]["occurrences"] = r["graph_patterns"][1]["occurrences"][:2]
            r["graph_patterns"][1]["occurrence_sources"] = r["graph_patterns"][1]["occurrence_sources"][:2]

        def replaced_list(r):
            r["graph_patterns"] = list(r["graph_patterns"])

        def replaced_item(r):
            r["graph_patterns"][1] = copy.deepcopy(r["graph_patterns"][1])
            r["graph_patterns"][1]["extent"].remove(2)
            r["graph_patterns"][1]["occurrences"] = r["graph_patterns"][1]["occurrences"][:2]
            r["graph_patterns"][1]["occurrence_sources"] = r["graph_patterns"][1]["occurrence_sources"][:2]
        return [("an extent changed in place", lambda r: extent(r) or None, True),
                ("the graph_patterns list replaced (same content)", lambda r: replaced_list(r) or None, False),
                ("a graph pattern replaced by a changed copy", lambda r: replaced_item(r) or None, True),
                ("other graphs (graph 2 now holds the A-B pattern)",
                 lambda r: edited(lambda gs: gs[2].update(vertex_labels=["B", "A"], edges=[[0, 1, "e"]])), True),
                ("other graphs (a label no saved pattern covers)",
                 lambda r: edited(lambda gs: gs[2].update(vertex_labels=["B", "Z"])), False)]

    def test_any_change_makes_the_save_recheck_and_decide_as_before(self):
        for name, change, refused in self.changes():
            for route in ("save_result", "fca_save"):
                with self.subTest(change=name, route=route):
                    loaded = self.load()
                    gs = change(loaded)
                    out, n = self.counted(lambda: self.save(loaded, gs, route))
                    self.assertEqual(n, 1, "the recheck did not run after: " + name)
                    self.assertEqual(isinstance(out, self.s.Error), refused, repr(out))
                    fresh = self.load()                  # the same change on a copy: the outcome without the fix
                    twin = copy.deepcopy(fresh)
                    gs2 = change(twin)
                    out2, n2 = self.counted(lambda: self.save(twin, gs2, route))
                    self.assertEqual((type(out), n), (type(out2), n2))

    def test_graphs_refused_before_the_recheck_are_refused_as_before(self):
        for route in ("save_result", "fca_save"):
            with self.subTest(route=route):
                loaded = self.load()
                out, n = self.counted(lambda: self.save(loaded, edited(CHANGED["an edge label"]), route))
                twin = copy.deepcopy(self.load())
                out2, n2 = self.counted(lambda: self.save(twin, edited(CHANGED["an edge label"]), route))
                self.assertIsInstance(out, self.s.Error)
                self.assertEqual((type(out), n), (type(out2), n2))

    def test_another_containment_function_makes_the_save_recheck(self):
        loaded = self.load()
        old = self.e.fca_concept_incidence
        self.e.fca_concept_incidence = lambda d, h: old(d, h)
        _, n = self.counted(lambda: self.save(loaded))
        self.assertEqual(n, 1)

    def test_a_load_without_graphs_records_nothing(self):
        import standin_engine_writer as W
        p = self.path("nographs")
        W.save_result(copy.deepcopy(saved()), graphs(), p, self.e.Error, object_id_scheme="s", **RUN)
        loaded = self.s.load_result(p)
        _, n = self.counted(lambda: self.save(loaded))
        self.assertEqual(n, 1)


class Key(Base):
    """RULES' recheck directly: every input the check reads is in the key."""
    def setUp(self):
        super().setUp()
        self.R = self.s._r
        self.R._VERIFIED[:] = []
        self.calls = []
        self.containment = self.count                 # one function object (a bound method is new on each access)

    def count(self, pats, hosts):
        self.calls.append(1)
        return [[int(contains(p[0], h)) for p in pats] for h in hosts]

    def inputs(self):
        G = [{k: g[k] for k in ("vertex_labels", "edges")} for g in graphs()]
        P = [{"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]], "extent": [0, 1]},
             {"vertex_labels": ["B"], "edges": [], "extent": [0, 1, 2]}]
        return G, P, [0, 1, 2]

    def recorded(self):
        G, P, U = self.inputs()
        key = self.R.recheck(G, P, U, self.containment, record=True)
        self.assertIsNotNone(key)
        res = {"graph_patterns": P}
        self.R.remember(res, key)
        self.calls.clear()
        return G, P, U, res

    def test_the_same_inputs_skip_and_each_change_rechecks(self):
        G, P, U, res = self.recorded()
        self.R.recheck(G, P, U, self.containment, source=res)
        self.assertEqual(self.calls, [], "unchanged: skipped")
        mutations = {
            "universe": lambda G, P, U: (G, P, [0, 1]),
            "host label": lambda G, P, U: (G[:2] + [dict(G[2], vertex_labels=["B", "D"])], P, U),
            "host edge": lambda G, P, U: ([dict(G[0], edges=[[0, 1, "e"], [1, 2, "x"]])] + G[1:], P, U),
            "pattern label": lambda G, P, U: (G, [dict(P[0], vertex_labels=["A", "C"])] + P[1:], U),
            "pattern edge": lambda G, P, U: (G, [dict(P[0], edges=[[0, 1, "x"]])] + P[1:], U),
            "extent": lambda G, P, U: (G, P[:1] + [dict(P[1], extent=[0, 1])], U),
            "extent order": lambda G, P, U: (G, P[:1] + [dict(P[1], extent=[2, 1, 0])], U),
            "an int label instead of text": lambda G, P, U: (G, [dict(P[1], vertex_labels=[1])] + P[1:], U),
        }
        for name, m in mutations.items():
            with self.subTest(change=name):
                g, p, u = m(*copy.deepcopy((G, P, U)))
                self.calls.clear()
                try:
                    self.R.recheck(g, p, u, self.containment, source=res)
                except self.R.Refusal:
                    pass
                self.assertEqual(self.calls, [1], "not rechecked after: " + name)

    def test_identity_is_required(self):
        G, P, U, res = self.recorded()
        for name, src in (("a copy of the result", copy.deepcopy(res)), ("the list replaced", {"graph_patterns": list(P)}),
                          ("not a dict", [P])):
            with self.subTest(source=name):
                self.calls.clear()
                self.R.recheck(G, P, U, self.containment, source=src)
                self.assertEqual(self.calls, [1])
        self.calls.clear()
        self.R.recheck(G, P, U, lambda p, h: self.containment(p, h), source=res)
        self.assertEqual(self.calls, [1], "another containment function")

    def test_a_failed_check_records_nothing_and_the_record_is_bounded(self):
        G, P, U = self.inputs()
        bad = [dict(P[0], extent=[0])] + P[1:]
        with self.assertRaises(self.R.Refusal):
            self.R.recheck(G, bad, U, self.containment, record=True)
        G, P, U, res = self.recorded()
        keep = [{"graph_patterns": []} for _ in range(self.R._VERIFIED_MAX)]
        for r in keep:
            self.R.remember(r, ("x",))
        self.calls.clear()
        self.R.recheck(G, P, U, self.containment, source=res)
        self.assertEqual(self.calls, [1], "an entry older than the bound must not skip")
        self.assertEqual(len(self.R._VERIFIED), self.R._VERIFIED_MAX)

    def test_control_the_counter_observes_the_pass(self):
        G, P, U = self.inputs()
        self.R.recheck(G, P, U, self.containment)
        self.assertEqual(self.calls, [1])


class FreedMemory(Base):
    def test_mining_returns_freed_memory_once_after_the_result(self):
        seen = []
        self.s._TRIM = lambda pad: seen.append(pad)
        self.e.CALLS.clear()
        self.s.mine([{"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]]}] * 2, min_support=2)
        self.s.Miner(min_support=2).mine([{"vertex_labels": ["A"], "edges": []}] * 2)
        self.assertEqual(len(seen), 2)
        self.assertFalse(any(seen), "malloc_trim(0): keep no padding")
        self.assertEqual([c[0] for c in self.e.CALLS if c[0] == "mine"], ["mine", "mine"])

    def test_without_the_function_nothing_happens(self):
        self.s._TRIM = False
        self.s.mine([{"vertex_labels": ["A"], "edges": []}] * 2, min_support=2)

    def test_the_c_library_function_is_found_here(self):
        self.s._TRIM = None
        self.s._return_freed_memory()
        self.assertTrue(callable(self.s._TRIM) or self.s._TRIM is False)

    def test_control_trim_is_not_called_by_other_routes(self):
        seen = []
        self.s._TRIM = lambda pad: seen.append(pad)
        self.s.pattern_id({"vertex_labels": ["A"], "edges": []})
        self.assertEqual(seen, [])


class FreedMemoryLookupFailure(Base):
    """Pass V2: where the C library function cannot be looked up (Windows: ctypes.CDLL(None) raises TypeError; no
    handle: OSError; musl/macOS: no malloc_trim, AttributeError; no ctypes: ImportError), mine() and Miner.mine still
    return their result, the same as when the function is absent, and the lookup is not repeated."""
    GRAPHS = [{"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]]}] * 2

    def mined(self):
        self.e.CALLS.clear()
        r = self.s.mine(self.GRAPHS, min_support=2)
        m = self.s.Miner(min_support=2).mine(self.GRAPHS)
        self.assertEqual([c[0] for c in self.e.CALLS if c[0] == "mine"], ["mine", "mine"])
        return r, m

    def test_mining_completes_when_the_lookup_fails(self):
        import ctypes
        import unittest.mock as mock
        self.s._TRIM = False
        expected = self.mined()
        for exc in (TypeError("LoadLibrary() argument 1 must be str, not None"), OSError("no handle"),
                    AttributeError("malloc_trim"), ValueError("other")):
            with self.subTest(exc=type(exc).__name__):
                self.s._TRIM = None
                with mock.patch.object(ctypes, "CDLL", side_effect=exc) as cdll:
                    self.assertEqual(self.mined(), expected)
                    self.assertEqual(cdll.call_count, 1, "looked up once, then remembered as absent")
                self.assertIs(self.s._TRIM, False)

    def test_mining_completes_without_ctypes(self):
        import unittest.mock as mock
        self.s._TRIM = False
        expected = self.mined()
        self.s._TRIM = None
        with mock.patch.dict(sys.modules, {"ctypes": None}):
            self.assertEqual(self.mined(), expected)
        self.assertIs(self.s._TRIM, False)


if __name__ == "__main__":
    unittest.main()
