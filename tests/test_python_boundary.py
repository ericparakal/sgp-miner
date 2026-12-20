# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Python-boundary checks for graph endpoints, universes and extents. No engine is loaded: a stand-in `_sgpminer` records calls.

Every test proves at the start and the end that no compiled engine is loaded. Refusals must happen before any stand-in call.
"""
import importlib, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "engine", "prebuilt", "sgpminer")
VALID_RESULT = os.path.join(HERE, "data", "interchange_1x", "all_all_fail_streaming.json")
CALLS = []

STANDIN = '''
CALLS = []
class Error(RuntimeError): pass
class TieUnresolvedError(Error): pass
class ResourceError(Error): pass
ENGINE_VERSION = "stand-in"
RAW = object()
import standin_engine_writer as _W
def _save(r, g, p, **k):
    _W.save_result(r, g, p, Error, **k)
    return ("called", "save_result")
def _save_concepts(g, r, i, p, **k):
    _W.fca_save_concept_set(g, r, i, p, Error, **k)
    return ("called", "fca_save_concept_set")
# the token, the canonical text and the two writers are faithful (tests/standin_engine_writer.py), so that a
# staged engine write can be read back; every call is still recorded.
FAITHFUL = {"label_scheme_token": lambda s: _W.label_scheme_token(s, Error) if isinstance(s, dict) else
            ("called", "label_scheme_token"),
            "canonical_serialization": lambda g: _W.canonical_serialization(g) if isinstance(g, dict) else
            ("called", "canonical_serialization"),
            "save_result": _save, "fca_save_concept_set": _save_concepts,
            # with graphs, the engine's loader gives a loaded result (a dict); this one has no saved patterns
            "load_result": lambda path, *graphs: {"graph_patterns": [], "record": {}} if graphs else
            ("called", "load_result")}
def _rec(name):
    def f(*a, **k):
        CALLS.append((name, a, k))
        if name == "fca_load_concept_set" and name in FAITHFUL:     # a test that gives the faithful loader
            return FAITHFUL[name](*a, **k)
        if name in ("fca_build", "fca_load_concept_set"):
            return {"concepts": [], "patterns": [], "sgp_arcs": [], "stable_poset_covers": [], "object_ids": [],
                    "object_id_method": "", "object_universe_id": "", "universe_declaration": "", "has_intents": False}
        if name in FAITHFUL:
            return FAITHFUL[name](*a, **k)
        return ("called", name)
    f.__doc__ = "stand-in " + name
    return f
for _n in ("read_graph_file", "label_scheme_token", "pattern_id", "canonical_serialization", "contains_pattern",
           "find_occurrences", "load_result", "maximal_elements", "enumerate_frequent", "compute_intents", "mine",
           "save_result", "fca_build", "fca_save_concept_set", "fca_load_concept_set", "fca_concept_incidence",
           "fca_equivalence_classes", "fca_full_lattice"):
    globals()[_n] = _rec(_n)
'''


def _compiled_engine_mapped():
    if not sys.platform.startswith("linux"):
        raise unittest.SkipTest("Linux only: this check reads /proc/self/maps")
    with open("/proc/self/maps") as f:
        return "_sgpminer.cpython" in f.read()


# A runner may have loaded the real engine before these stand-in tests (tests/run_tests.py does). Then "no compiled
# engine is mapped" can't be shown; the stand-in package still never reaches it, and the module found here is left
# in place for later tests (module_isolation below).
PRELOADED = _compiled_engine_mapped() if sys.platform.startswith("linux") else None   # elsewhere the checks are skipped
BEFORE = sys.modules.get("sgpminer._sgpminer")


def engine_not_loaded():
    if not PRELOADED:
        assert not _compiled_engine_mapped(), "a compiled engine is mapped"
    m = sys.modules.get("sgpminer._sgpminer")
    assert m is None or m is BEFORE or m.__file__.endswith("_sgpminer.py"), "the real engine module is loaded"


def module_isolation():
    """(setUpModule, tearDownModule): the `sgpminer` modules and sys.path found before a stand-in module's tests are put
    back exactly afterwards, so a real engine loaded by the runner is not lost for later tests."""
    saved = {}

    def setUp():
        saved["modules"] = {k: v for k, v in sys.modules.items() if k == "sgpminer" or k.startswith("sgpminer.")}
        saved["path"] = list(sys.path)

    def tearDown():
        for k in [k for k in sys.modules if k == "sgpminer" or k.startswith("sgpminer.")]:
            del sys.modules[k]
        sys.modules.update(saved["modules"])
        sys.path[:] = saved["path"]
    return setUp, tearDown


setUpModule, tearDownModule = module_isolation()


def load_package():
    tmp = tempfile.mkdtemp()
    pkg = os.path.join(tmp, "sgpminer")
    os.mkdir(pkg)
    for name in ("__init__.py", "fca.py", "orchestration.py", "_rules.py", "_loadsplit.py", "_load.py", "_publish.py"):
        shutil.copy(os.path.join(SRC, name), pkg)
    with open(os.path.join(pkg, "_sgpminer.py"), "w") as f:
        f.write(STANDIN)
    sys.path.insert(0, tmp)
    sys.dont_write_bytecode = True
    for k in [k for k in sys.modules if k == "sgpminer" or k.startswith("sgpminer.")]:
        del sys.modules[k]
    s = importlib.import_module("sgpminer")
    return s, sys.modules["sgpminer._sgpminer"]


def written(name):
    """The stand-in calls a save on this route makes once its request is built: the writer only (rc25, E-rc25-25: no
    per-save check-load of a concept set with intents)."""
    return [name]


def gp_id(graph, token="raw"):
    """The pattern id the save routes require of a graph pattern: 'SGP1.' + token + '.' + sha256 of its canonical text
    (the faithful stand-in's text)."""
    import hashlib
    import standin_engine_writer as writer
    return "SGP1.%s.%s" % (token, hashlib.sha256(writer.canonical_serialization(graph).encode("utf-8")).hexdigest())


def g(n, edges):
    return {"vertex_labels": ["A"] * n, "edges": [list(e) for e in edges]}


class Base(unittest.TestCase):
    def setUp(self):
        engine_not_loaded()
        self.s, self.e = load_package()
        self.e.CALLS.clear()
        engine_not_loaded()
        # an accepted save writes (staged, read back, published); a relative path lands in a private folder
        self._cwd = os.getcwd()
        self._tmp = tempfile.mkdtemp()
        os.chdir(self._tmp)

    def tearDown(self):
        os.chdir(self._cwd)
        shutil.rmtree(self._tmp, ignore_errors=True)
        engine_not_loaded()

    def engine_calls(self):
        """(names, calls) of the stand-in after a save's request derivations are checked and set aside: the one
        token cross-check first, then only canonical calls (one per graph pattern), then the rest."""
        calls = [c[0] for c in self.e.CALLS]
        if len(calls) > 1 and calls[0] == "label_scheme_token":
            k = 1
            while k < len(calls) and calls[k] == "canonical_serialization":
                k += 1
            return calls[k:], list(self.e.CALLS[k:])
        return calls, list(self.e.CALLS)

    def refused(self, fn, *a, **k):
        with self.assertRaises(self.s.Error) as cm:
            fn(*a, **k)
        self.assertEqual(self.e.CALLS, [], "the engine stand-in was called after a refusal")
        for v in ("4294967296", "-1", "99"):
            self.assertNotIn(v, str(cm.exception), "the message shows a value")
        return str(cm.exception)

    def passed(self, name, fn, *a, **k):
        out = fn(*a, **k)
        want = self.e.FAITHFUL[name](*a) if name in ("canonical_serialization", "label_scheme_token") else ("called", name)
        self.assertEqual(out if not isinstance(out, self.s.fca.ConceptSet) else ("called", name), want)
        calls = [c[0] for c in self.e.CALLS]
        if name in ("save_result", "fca_save_concept_set"):
            # a save makes the request's one token cross-check, then one canonical call per graph pattern, then
            # the writer (whose staged file is read back); nothing else.
            result = a[0] if name == "save_result" else a[1]
            table = result.get("graph_patterns", []) if isinstance(result, dict) else []
            count = len(table) if isinstance(table, (list, tuple)) else len(calls) - 2
            self.assertEqual(calls, ["label_scheme_token"] + ["canonical_serialization"] * count + [name])
            return self.e.CALLS[-1]
        self.assertEqual(calls, [name])
        return self.e.CALLS[0]


def same(a, b):
    """Deep equality with exact types at every level."""
    if type(a) is not type(b):
        return False
    if type(a) is dict:
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if type(a) in (list, tuple):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


SAVE_ROUTES = ("save_result", "fca_save_concept_set", "load_result")


def plain(x):
    """A save request's read-only dicts and tuples as plain dicts and lists (the save routes pass the request's own
    containers to the engine)."""
    if isinstance(x, dict):
        return {k: plain(v) for k, v in dict.items(x)}
    if type(x) in (list, tuple):
        return [plain(y) for y in x]
    return x


def result(universe, extents, objects=None):
    rec = {"object_universe": universe, "objects": len(universe) if objects is None else objects,
           "engine_version": "x", "final_threshold": 0}          # what the engine's writers read (faithful stand-in)
  # a retained delta is at or above the final threshold; the empty extent's delta 0 needs final_threshold 0
    # Pass N (E-rc25-37): delta at most the extent's size (the empty extent: 0)
    return {"record": rec, "patterns": [{"extent": e, "delta": min(1, len(e))} for e in extents], "arcs": [],
            "graph_patterns": []}


class Endpoints(Base):
    BAD = (3, -1, 4294967296, 4294967296 + 1, 99)

    def graph_routes(self):
        s = self.s
        r = result([0, 1, 2], [[0, 1]])
        return [("compute_intents", lambda gs: s.compute_intents(gs, r)),
                ("compute_intents", lambda gs: s.Miner().intents(gs, r)),
                ("enumerate_frequent", lambda gs: s.enumerate_frequent(gs)),
                ("save_result", lambda gs: s.save_result(r, gs, "x.json")),
                ("load_result", lambda gs: s.load_result(VALID_RESULT, gs)),
                ("maximal_elements", lambda gs: s.maximal_elements(gs)),
                ("fca_build", lambda gs: s.fca.build(gs, r)),
                ("fca_save_concept_set", lambda gs: s.fca.save(gs, r, "x.json")),
                ("fca_equivalence_classes", lambda gs: s.fca.equivalence_classes(gs)),
                ("fca_full_lattice", lambda gs: s.fca.full_lattice(gs, 3))]

    def test_every_graph_list_route_refuses_out_of_range(self):
        for name, call in self.graph_routes():
            for bad in self.BAD:
                with self.subTest(route=name, value="bad"):
                    self.e.CALLS.clear()
                    self.refused(call, [g(3, [(0, 1, "x")]), g(3, [(0, bad, "x")]), g(3, [])])

    def test_every_graph_list_route_passes_valid_graphs_unchanged(self):
        for name, call in self.graph_routes():
            if name == "load_result":                    # rc25 L-A: no compiled loader receives graphs (E-rc25-27);
                continue                                 # the route's graph reading is tested in test_rc25_load
            with self.subTest(route=name):
                self.e.CALLS.clear()
                graphs = [g(3, [(0, 1, "x"), (1, 2, "y")]), g(3, [(2, 0, "z")]), g(3, [])]
                call(graphs)
                names, calls = self.engine_calls()
                self.assertEqual(names, written(name))
                sent = calls[0][1]
                if name in SAVE_ROUTES:                  # the request's tuples and read-only dicts, same values
                    self.assertTrue(any(plain(x) == graphs for x in sent if type(x) in (list, tuple)),
                                    "graphs were not passed unchanged")
                else:
                    self.assertTrue(any(x == graphs for x in sent if isinstance(x, list)), "graphs were not passed unchanged")

    def test_load_result_missing_file_is_refused_before_the_engine(self):
        missing = os.path.join(HERE, "data", "interchange_1x", "no_such_result_file.json")
        self.assertFalse(os.path.exists(missing))
        self.e.CALLS.clear()
        with self.assertRaises(self.s.Error) as cm:
            self.s.load_result(missing, [g(3, [(0, 1, "x")])])
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_single_graph_routes(self):
        s = self.s
        good, bad = g(2, [(0, 1, "x")]), g(2, [(0, 4294967297, "x")])
        cases = [("pattern_id", lambda x: s.pattern_id(x)), ("pattern_id", lambda x: s.pattern_id(graph=x)),
                 ("canonical_serialization", lambda x: s.canonical_serialization(x)),
                 ("contains_pattern", lambda x: s.contains_pattern(x, good)),
                 ("contains_pattern", lambda x: s.contains_pattern(good, x)),
                 ("find_occurrences", lambda x: s.find_occurrences(x, good)),
                 ("find_occurrences", lambda x: s.find_occurrences(good, x, 0)),
                 ("find_occurrences", lambda x: s.find_occurrences(pattern=x, host=good)),
                 ("find_occurrences", lambda x: s.find_occurrences(pattern=good, host=x))]
        for name, call in cases:
            with self.subTest(route=name):
                self.e.CALLS.clear()
                self.refused(call, bad)
                self.e.CALLS.clear()
                call(good)
                self.assertEqual(self.engine_calls()[0], written(name))

    def test_concept_set_methods(self):
        s = self.s
        data = {"concepts": [{"description": [0]}], "patterns": [g(2, [(0, 1, "x")])], "sgp_arcs": [], "stable_poset_covers": [],
                "object_ids": [], "object_id_method": "", "object_universe_id": "", "universe_declaration": "", "has_intents": True}
        cs = s.fca.ConceptSet(data)
        self.refused(cs.incidence, [g(2, [(0, 2, "x")])])
        self.refused(cs.concept_occurrences, 0, g(2, [(5, 0, "x")]))
        bad = dict(data, patterns=[g(2, [(0, 7, "x")])])
        cs2 = s.fca.ConceptSet(bad)
        self.refused(cs2.incidence, [g(2, [(0, 1, "x")])])
        self.refused(cs2.concept_occurrences, 0, g(2, [(0, 1, "x")]))
        self.e.CALLS.clear()
        cs.incidence([g(2, [(0, 1, "x")])])
        cs.concept_occurrences(0, g(2, [(1, 0, "x")]))
        self.assertEqual(self.engine_calls()[0], ["fca_concept_incidence", "find_occurrences"])

    def test_booleans_and_fractions_are_left_as_before(self):
        s = self.s
        self.refused(s.canonical_serialization, g(2, [(True, 0, "x")]))     # E-rc25-02: True/False is not a position
        self.e.CALLS.clear()
        self.passed("canonical_serialization", s.canonical_serialization, g(2, [(1.9, 0, "x")]))
        self.e.CALLS.clear()
        self.refused(s.canonical_serialization, g(1, [(True, 0, "x")]))

    def test_containers_that_are_not_lists_are_read_and_checked(self):
        edges = (e for e in [[0, 4294967296, "x"]])
        graph = {"vertex_labels": ["A", "A"], "edges": edges}
        self.refused(self.s.canonical_serialization, graph)

class Positions(Base):
    def routes(self):
        s = self.s
        return [("compute_intents", lambda gs, r: s.compute_intents(gs, r)),
                ("compute_intents", lambda gs, r: s.Miner().intents(gs, r)),
                ("save_result", lambda gs, r: s.save_result(r, gs, "x.json")),
                ("fca_build", lambda gs, r: s.fca.build(gs, r)),
                ("fca_save_concept_set", lambda gs, r: s.fca.save(gs, r, "x.json"))]

    def graphs(self):
        return [g(1, []) for _ in range(4)]

    def test_universe_member_not_a_graph(self):
        for name, call in self.routes():
            for bad in (4, -1, 2 ** 64):
                with self.subTest(route=name):
                    self.e.CALLS.clear()
                    self.refused(call, self.graphs(), result([0, bad], [[0]]))

    def test_extent_member_not_a_graph(self):
        for name, call in self.routes():
            with self.subTest(route=name):
                self.e.CALLS.clear()
                self.refused(call, self.graphs(), result([0, 1, 2, 3], [[0, 4]]))

    def test_extent_member_not_in_universe(self):
        for name, call in self.routes():
            with self.subTest(route=name):
                self.e.CALLS.clear()
                self.refused(call, self.graphs(), result([1, 3], [[1, 2]]))

    def test_prefix_universe_from_objects(self):
        for name, call in self.routes():
            with self.subTest(route=name):
                self.e.CALLS.clear()
                self.refused(call, self.graphs(), result([], [[0, 2]], objects=2))
                self.e.CALLS.clear()
                self.refused(call, self.graphs(), result([], [[0]], objects=5))
                self.e.CALLS.clear()
                r = result([], [[0, 1]], objects=2)
                if name == "save_result":
                    # A present, empty universe counts as no list: it is left out of the copy the engine's writer
                    # gets, so the writer takes the first 2 graphs, 0 and 1, as without the key.
                    call(self.graphs(), r)
                    names, calls = self.engine_calls()
                    self.assertEqual(names, written(name))
                    self.assertNotIn("object_universe", calls[0][1][0]["record"])
                    self.e.CALLS.clear()
                    del r["record"]["object_universe"]
                call(self.graphs(), r)
                self.assertEqual(self.engine_calls()[0], written(name))

    def test_universe_from_the_setting(self):
        s = self.s
        r = result([], [[1, 3]], objects=0)
        self.refused(s.compute_intents, self.graphs(), r, object_universe=[1, 2])
        self.e.CALLS.clear()
        s.compute_intents(self.graphs(), r, object_universe=[3, 1, 0, 2])     # the first graphs only (version 1.0)
        self.assertEqual(self.engine_calls()[0], ["compute_intents"])

    def test_valid_results_pass_unchanged(self):
        for name, call in self.routes():
            with self.subTest(route=name):
                self.e.CALLS.clear()
                r = result([1, 3], [[1, 3], [3], []])
                before = result([1, 3], [[1, 3], [3], []])
                if name.startswith("fca") or name == "compute_intents":
                    r = result([0, 1], [[0, 1], [1], []])           # version 1.0: the FCA and intent routes take the first graphs only
                    before = result([0, 1], [[0, 1], [1], []])
                call(self.graphs(), r)
                if name.startswith("fca"):                 # fca.build and fca.save record the final threshold
                    before["record"]["provenance"] = {"sgpminer.final_threshold": "0"}
                self.assertEqual(self.engine_calls()[0], written(name))
                sent = [plain(x) for x in self.engine_calls()[1][0][1]] if name in SAVE_ROUTES else self.engine_calls()[1][0][1]
                self.assertTrue(any(same(x, before) for x in sent), "the result was not passed unchanged")
                before["record"].pop("provenance", None)
                self.assertTrue(same(r, before), "the caller's result was changed")

    def test_values_that_are_not_whole_numbers_are_left_to_the_engine(self):
        self.passed("compute_intents", self.s.compute_intents, self.graphs(), result([0, "a"], [[3]]))   # 3 is a graph; the universe can't be read

    def test_unreadable_containers_are_read_and_checked(self):
        extent = (x for x in [9])
        r = {"record": {"object_universe": [0, 1], "objects": 2}, "patterns": [{"extent": extent}], "arcs": []}
        self.refused(self.s.compute_intents, self.graphs(), r)


class BoolPositions(Base):
    """E-rc25-02 (T-RD02): True or False as a position is refused, in sgpminer.Error, before any compiled call, on the
    intent/FCA routes, enumerate_frequent and the pattern functions (the saves and load_result: test_rc25_rules). Each
    case is otherwise valid when True is read as 1, so only the new rule refuses it."""

    def test_an_edge_endpoint(self):
        s, bad, good = self.s, g(2, [(True, 0, "x")]), g(2, [(0, 1, "x")])
        r = result([0, 1], [[0, 1]])
        calls = [lambda: s.canonical_serialization(bad), lambda: s.pattern_id(bad),
                 lambda: s.contains_pattern(bad, good), lambda: s.contains_pattern(good, bad),
                 lambda: s.find_occurrences(good, bad), lambda: s.maximal_elements([bad]),
                 lambda: s.enumerate_frequent([good, bad]), lambda: s.compute_intents([good, bad], r),
                 lambda: s.Miner().intents([good, bad], r), lambda: s.fca.build([good, bad], r),
                 lambda: s.fca.equivalence_classes([dict(bad, id="x", extent=[0])]),
                 lambda: s.fca.full_lattice([dict(bad, id="x", extent=[0])], 3)]
        for at, call in enumerate(calls):
            with self.subTest(call=at):
                self.e.CALLS.clear()
                self.refused(call)

    def test_a_result_or_population_position(self):
        s, gs = self.s, [g(2, [(0, 1, "x")]) for _ in range(3)]
        gp = {"vertex_labels": ["A", "A"], "edges": [[0, 1, "x"]], "extent": [0, 1], "occurrences": [[0, [0, 1]]]}

        def res(universe=(0, 1, 2), extents=([0, 1],), arcs=(), gps=()):
            r = result(list(universe), [list(e) for e in extents])
            r["arcs"], r["graph_patterns"] = [list(a) for a in arcs], [dict(d) for d in gps]
            return r
        cases = {"universe member": res(universe=(True, 2), extents=([2],)), "extent member": res(extents=([True],)),
                 "arc": res(extents=([0, 1], [0]), arcs=([True, 0],)),
                 "graph-pattern extent": res(gps=(dict(gp, extent=[True]),))}
        for name, r in cases.items():
            for route, call in (("compute_intents", s.compute_intents), ("fca.build", s.fca.build)):
                with self.subTest(position=name, route=route):
                    self.e.CALLS.clear()
                    self.refused(call, gs, r)
        # rc25 Pass M, E-rc25-10: the occurrence rows of a result that is not a loaded one are not read on these routes
        # (not checked, not passed to the engine), so True or False in a row is accepted and never reaches the stand-in
        # (a loaded result's recheck still refuses it: test_rc25_passm).
        rows = {"occurrence graph": res(gps=(dict(gp, occurrences=[[True, [0, 1]]]),)),
                "occurrence vertex": res(gps=(dict(gp, occurrences=[[0, [True, 0]]]),))}
        for name, r in rows.items():
            for route, call, engine in (("compute_intents", s.compute_intents, "compute_intents"),
                                        ("fca.build", s.fca.build, "fca_build")):
                with self.subTest(position=name, route=route):
                    self.e.CALLS.clear()
                    call(gs, r)
                    made = [c for c in self.e.CALLS if c[0] == engine]
                    self.assertEqual(len(made), 1)
                    self.assertNotIn("occurrences", made[0][1][1]["graph_patterns"][0])
        for route, call in (("equivalence_classes", lambda p: s.fca.equivalence_classes(p)),
                            ("full_lattice", lambda p: s.fca.full_lattice(p, 3))):
            with self.subTest(position="population extent", route=route):
                self.e.CALLS.clear()
                self.refused(call, [dict(g(1, []), id="x", extent=[True])])

    def test_an_enumerate_frequent_universe_member(self):
        gs = [g(2, [(0, 1, "x")]) for _ in range(2)]
        for universe in ([0, True], [False, 1], (0, True)):
            with self.subTest(universe=universe):
                self.e.CALLS.clear()
                self.refused(self.s.enumerate_frequent, gs, object_universe=universe)
        self.e.CALLS.clear()
        self.assertEqual(self.s.enumerate_frequent(gs, object_universe=[0, 1]), ("called", "enumerate_frequent"))


if __name__ == "__main__":
    unittest.main()
