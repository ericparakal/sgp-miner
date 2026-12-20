# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""REAL engine, for mining valid input only. Both save routes of this package (sgp_miner_api.save_result and the command's
export: the memory-saving writer, the default, and the engine's writer with SGP_MINER_SERIALIZER=engine) check every
occurrence before anything is written, with the rule and fixed texts of the engine package's save routes (its shared
check; rc25: rule R31 of the one save reader, sgpminer/_rules.py): the graph position must be one of the given graphs, and every host position must be below 2^32,
below that graph's vertex count (for an attributed graph, its number of vertex_attributes, as in mining) and, when it lists
vertex sources, below their number. Both routes also refuse a graph or host position that is not a whole number (a float,
a text, True or False, None, a list, a dict), and an occurrence that is not an embedding of its pattern (one different host
vertex per pattern vertex; for a labelled graph the same labels and edges, for an attributed graph the same edges). The
engine's writer route runs the engine package's own save-route checks before any folder is made and before its compiled
module (t20 shows this for every kind of range failure); a result of attributed graphs is refused there first.

Every edited result below is given only to the memory-saving writer, to this package's engine-writer route, or (parity) to
sgpminer.save_result, whose Python checks refuse it before the compiled module. The compiled engine mines only the valid
inputs. While an edited result is being saved, EngineGuard replaces every compiled function that the engine package and its
modules expose by a stand-in that never passes on a call carrying a result (a dict with graph patterns or occurrences), a
graph whose vertex sources do not match its vertices, or any call of the compiled result writer: such a call fails the test
instead of reaching the engine. While a refusal is checked, the writer's staging functions and every file-creating os.open
made through the writer modules are watched: none may happen. sgpminer._sgpminer.save_result is never called directly
here. Linux only, as the other real-engine tests."""
import copy, hashlib, os, sys, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_native_controls as N  # noqa: E402
sgpminer = N.sgpminer
import sgp_miner_api  # noqa: E402
import result_writer  # noqa: E402
import streaming_interchange as S  # noqa: E402

CFG, RAW, path_graph = N.CFG, N.RAW, N.path_graph
OCC_GRAPH = "an occurrence refers to a graph that is not given"
OCC_VERTEX = "an occurrence maps to a vertex that is not in its graph"
OCC_NOT_WHOLE = "an occurrence position is not a whole number"
OCC_NOT_ONE_TO_ONE = "an occurrence does not map each pattern vertex to its own vertex of the graph"
OCC_NOT_EMBEDDING = "an occurrence does not map the pattern's labels and edges onto its graph"
ATTRIBUTED_RESULT = ("sgpminer.save_result saves results of labelled graphs only (graphs with 'vertex_labels'); a result "
                     "mined from attributed graphs can be saved by the memory-saving writer (the default serializer of "
                     "sgp_miner_api.save_result) when the run used adapter object IDs")
ATTRIBUTED_CONCEPTS = ("fca.save saves concept sets of labelled graphs only (graphs with 'vertex_labels'); a concept set of "
                       "attributed graphs cannot be saved")
PLAIN = [path_graph("C", "N", "O"), path_graph("N", "O")]          # host 0 has 3 vertices
SOURCES = [dict(PLAIN[0], vertex_sources=["c0", "n0", "o0"]), dict(PLAIN[1], vertex_sources=["n1", "o1"])]
MALFORMED = (1.0, "1", True, False, None, [1], {"v": 1})
KEEP = object()                                                      # "leave this position as mined"
SOURCES_COUNT = "graph 0: 'vertex_sources' must be empty or have one entry per vertex"
OCC_SOURCES = "an occurrence's host sources are not its graph's vertex sources at its host vertices"


def attributed(graphs):
    """The attributed twin of labelled graphs (vertex_attributes, no vertex_labels; adapter object IDs g0, g1, ...)."""
    out = []
    for i, g in enumerate(graphs):
        t = {"vertex_attributes": [{"element": x} for x in g["vertex_labels"]],
             "edges": [[a, b, {"order": label}] for a, b, label in g["edges"]], "object_id": "g%d" % i}
        if "vertex_sources" in g:
            t["vertex_sources"] = list(g["vertex_sources"])
        out.append(t)
    return out


ATT_PLAIN, ATT_SOURCES = attributed(PLAIN), attributed(SOURCES)
SCHEME = {"name": "element", "vertex_attributes": ["element"], "edge_attributes": ["order"]}
ATT_RUN = dict(label_scheme=SCHEME, object_id_scheme="t")             # the run's (and every save's) own settings
LAB_RUN = dict(label_scheme=RAW)


def run_of(graphs):
    return ATT_RUN if any(graphs is g for g in (ATT_PLAIN, ATT_SOURCES)) or "vertex_attributes" in graphs[0] else LAB_RUN


def _carries_invalid(value, depth=0):
    """True for a result (a dict with graph patterns or occurrences) or a graph whose vertex sources do not match its
    vertices, at any level of lists, tuples and dicts (to a depth of 12)."""
    if depth > 12:
        return False
    if isinstance(value, dict):
        if {"graph_patterns", "occurrences", "host_vertex"} & set(k for k in value if isinstance(k, str)):
            return True
        sources, labels = value.get("vertex_sources"), value.get("vertex_labels")
        if isinstance(sources, list) and sources and isinstance(labels, list) and len(sources) != len(labels):
            return True
        return any(_carries_invalid(v, depth + 1) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(_carries_invalid(v, depth + 1) for v in value)
    return False


class EngineGuard:
    """See the module text. `refused` lists the compiled calls that were stopped; `calls` every compiled call made."""

    def __enter__(self):
        compiled = sys.modules["sgpminer._sgpminer"]
        real = {id(v): (k, v) for k, v in vars(compiled).items() if isinstance(v, types.BuiltinFunctionType)}
        self.calls, self.refused, self.saved = [], [], []
        modules = [compiled, sgpminer] + [m for m in (getattr(sgpminer, "fca", None), getattr(sgpminer, "orchestration", None)) if m]
        for module in modules:
            for name, value in list(vars(module).items()):
                if id(value) in real:
                    self.saved.append((module, name, value))
                    setattr(module, name, self._stand_in(*real[id(value)]))
        if not any(m is compiled and n == "save_result" for m, n, _ in self.saved):
            raise AssertionError("guard: the compiled result writer was not found")
        return self

    def _stand_in(self, name, function):
        def stand_in(*args, **kwargs):
            self.calls.append(name)
            if name == "save_result" or _carries_invalid(list(args)) or _carries_invalid(dict(kwargs)):
                self.refused.append(name)
                raise AssertionError("guard: an edited result or the compiled result writer reached the engine (%s)" % name)
            return function(*args, **kwargs)
        return stand_in

    def __exit__(self, *exc):
        for module, name, value in self.saved:
            setattr(module, name, value)
        return False


class _Watch:
    """A writer module's `os` during a refusal check: every os.open that creates a file is recorded."""

    def __init__(self, seen):
        self._seen = seen

    def __getattr__(self, name):
        return getattr(os, name)

    def open(self, path, flags, *args, **kwargs):
        if flags & os.O_CREAT:
            self._seen.append(("os.open", str(path)))
        return os.open(path, flags, *args, **kwargs)

    def mkdir(self, path, *args, **kwargs):
        self._seen.append(("os.mkdir", str(path)))
        return os.mkdir(path, *args, **kwargs)


class Base(N.Base):
    def setUp(self):
        super().setUp()
        if os.environ.get("SGP_MINER_SERIALIZER", "streaming") != "streaming" or sgp_miner_api.SERIALIZER != "streaming":
            self.skipTest("SGP_MINER_SERIALIZER is overridden in this environment")
        self.mined = {}

    def mine(self, graphs):
        key = id(graphs)
        if key not in self.mined:
            extra = ATT_RUN if run_of(graphs) is ATT_RUN else {}            # labelled: exactly as in rc17
            self.mined[key] = sgpminer.mine(graphs, occurrences=True, **extra, **CFG)     # valid input only
        r = self.mined[key]
        self.assertTrue(any(g["occurrences"] for g in r["graph_patterns"]), "the fixture has no occurrence")
        return copy.deepcopy(r)

    def edited(self, graphs, graph=KEEP, host=KEEP, shape="pair", vertices=None, result=None):
        """A mined result (or `result`) whose first occurrence in host 0 of the two-vertex pattern (N-O, positions [1, 2])
        is changed: `vertices` replaces both positions, `host` the second one, `graph` the graph position."""
        r = self.mine(graphs) if result is None else result
        gp = next(g for g in r["graph_patterns"] if len(g["vertex_labels"]) == 2 and any(o[0] == 0 for o in g["occurrences"]))
        at = next(i for i, o in enumerate(gp["occurrences"]) if o[0] == 0)
        g0, v0 = gp["occurrences"][at]
        self.assertEqual(list(v0), [1, 2])
        g1 = g0 if graph is KEEP else graph
        v1 = list(vertices) if vertices is not None else ([1, 2] if host is KEEP else [1, host])
        if shape == "dict":
            gp["occurrences"][at] = {"graph": g1, "host_vertex": v1, "host_source": []}
        else:
            gp["occurrences"][at] = (g1, v1)
        return r

    def _save(self, result, graphs, target, route):
        kw = dict(run_of(graphs), occurrences=True, **CFG)
        if route == "api":
            return sgp_miner_api.save_result(result, graphs, target, **kw)
        if route == "api_engine":                       # this package's engine-writer route (SGP_MINER_SERIALIZER=engine)
            with mock.patch.object(result_writer, "SELECTED", "engine"):
                return sgp_miner_api.save_result(result, graphs, target, **kw)
        return sgpminer.save_result(result, graphs, target, **kw)

    def refused(self, result, graphs, text, error=S.InterchangeError, route="api"):
        """The save is refused with `text`; nothing is written or staged (watched while it runs); the compiled engine
        is not reached."""
        for name in ("r.json", "r.json.gz"):
            with self.subTest(route=route, name=name):
                folder = os.path.join(self.dir, "out_%d" % len(os.listdir(self.dir)))
                os.mkdir(folder)
                target = os.path.join(folder, name)
                seen = []
                import sgpminer as _sg
                at = _sg._publish.stage               # rc25: PUB's one staging function (every streaming route)

                def watched_at(*a, **k):
                    seen.append(("stage", sorted(os.listdir(folder))))
                    return at(*a, **k)
                with mock.patch.object(_sg._publish, "stage", watched_at), mock.patch.object(_sg._publish, "os", _Watch(seen)), \
                        mock.patch.object(S, "os", _Watch(seen)), mock.patch.object(result_writer, "os", _Watch(seen)):
                    with EngineGuard() as guard:
                        with self.assertRaises(error) as caught:
                            self._save(result, graphs, target, route)
                self.assertTrue(str(caught.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(guard.refused, [])
                self.assertNotIn("save_result", guard.calls)
                self.assertEqual(seen, [], "a file was created or staged during the refused save")
                self.assertEqual(os.listdir(folder), [], "a file or a staged .partial file was left")

    def saved_bytes(self, result, graphs, name, route):
        target = os.path.join(self.dir, "%s_%d_%s" % (route, len(os.listdir(self.dir)), name))   # the suffix is kept
        writer = self._save(result, graphs, target, route)
        if route in ("api", "api_engine"):
            self.assertEqual(writer, "streaming" if route == "api" else "engine")
        with open(target, "rb") as fh:
            data = fh.read()
        self.assertEqual(data[:2] == b"\x1f\x8b", name.endswith(".gz"), "gzip bytes if and only if the name ends in .gz")
        return hashlib.sha256(data).hexdigest()


class OutOfHost(Base):
    def test_t1_a_position_past_the_vertices_without_sources_is_refused(self):
        self.refused(self.edited(PLAIN, host=3 + 3), PLAIN, OCC_VERTEX)

    def test_t2_the_vertex_count_is_refused_and_the_last_vertex_saved(self):
        self.refused(self.edited(PLAIN, host=3), PLAIN, OCC_VERTEX)
        unmodified = self.mine(PLAIN)                       # it holds host position 2 = vertex count - 1 (pattern N-O)
        for name in ("b.json", "b.json.gz"):
            with self.subTest(name=name):
                self.assertEqual(self.saved_bytes(unmodified, PLAIN, name, "api"),
                                 self.saved_bytes(unmodified, PLAIN, name, "engine"))

    def test_t3_a_position_of_2_to_the_32_plus_1_is_refused(self):
        self.refused(self.edited(PLAIN, host=(1 << 32) + 1), PLAIN, OCC_VERTEX)

    def test_t4_a_negative_position_with_sources_is_refused(self):
        self.refused(self.edited(SOURCES, host=-1), SOURCES, OCC_VERTEX)

    def test_t5_a_graph_position_outside_the_graphs_is_refused(self):
        for graph in (-1, len(PLAIN)):
            with self.subTest(graph=graph):
                self.refused(self.edited(PLAIN, graph=graph), PLAIN, OCC_GRAPH)

    def test_t6_a_dict_shaped_occurrence_is_checked(self):
        self.refused(self.edited(PLAIN, host=3 + 3, shape="dict"), PLAIN, OCC_VERTEX)
        self.refused(self.edited(PLAIN, graph=len(PLAIN), shape="dict"), PLAIN, OCC_GRAPH)

    def test_t7_sources_shorter_than_the_vertices_are_refused_not_an_index_error(self):
        result = self.mine(SOURCES)
        del result["record"]["input_graphs_sha256"]        # a result without identity: the graphs are not compared
        short = copy.deepcopy(SOURCES)
        short[0]["vertex_sources"] = ["c0", "n0"]          # 3 vertices, 2 sources: refused with the graph rule of mine()
        self.refused(result, short, SOURCES_COUNT)


class Parity(Base):
    def test_t8_the_engine_package_route_refuses_with_the_same_text_before_the_compiled_module(self):
        cases = ((self.edited(PLAIN, host=3 + 3), PLAIN, OCC_VERTEX), (self.edited(PLAIN, host=(1 << 32) + 1), PLAIN, OCC_VERTEX),
                 (self.edited(SOURCES, host=-1), SOURCES, OCC_VERTEX), (self.edited(PLAIN, graph=-1), PLAIN, OCC_GRAPH),
                 (self.edited(PLAIN, graph=len(PLAIN)), PLAIN, OCC_GRAPH))
        for result, graphs, text in cases:
            self.refused(result, graphs, text, error=sgpminer.Error, route="engine")


class PositiveControl(Base):
    def test_t9_an_unmodified_result_is_saved_as_the_engine_writer_saves_it(self):
        for graphs in (PLAIN, SOURCES):
            result = self.mine(graphs)
            for name in ("p.json", "p.json.gz"):
                with self.subTest(sources="vertex_sources" in graphs[0], name=name):
                    self.assertEqual(self.saved_bytes(result, graphs, name, "api"),
                                     self.saved_bytes(result, graphs, name, "engine"))


class NotAWholeNumber(Base):
    def test_t10_a_host_position_that_is_not_a_whole_number_is_refused(self):
        for graphs in (PLAIN, SOURCES):
            for value in MALFORMED:
                for shape in ("pair", "dict"):
                    with self.subTest(sources=graphs is SOURCES, value=repr(value), shape=shape):
                        self.refused(self.edited(graphs, host=value, shape=shape), graphs, OCC_NOT_WHOLE)

    def test_t11_a_graph_position_that_is_not_a_whole_number_is_refused(self):
        for value in MALFORMED:
            for shape in ("pair", "dict"):
                with self.subTest(value=repr(value), shape=shape):
                    self.refused(self.edited(PLAIN, graph=value, shape=shape), PLAIN, OCC_NOT_WHOLE)


def occurrence_rows(result):
    """[(pattern labels, graph, host positions)] of a result, in order (pairs as mine() and load_result give them)."""
    return [(list(g["vertex_labels"]), o[0], list(o[1])) for g in result["graph_patterns"] for o in g["occurrences"]]


class Attributed(Base):
    """The vertex count of an attributed graph is its number of vertex_attributes, as in mining."""

    def test_t12_attributed_adapter_occurrences_are_saved(self):
        for graphs in (ATT_PLAIN, ATT_SOURCES):
            result = self.mine(graphs)
            for name in ("a.json", "a.json.gz"):
                with self.subTest(sources="vertex_sources" in graphs[0], name=name):
                    target = os.path.join(self.dir, "att_%d_%s" % (len(os.listdir(self.dir)), name))
                    self.assertEqual(self._save(result, graphs, target, "api"), "streaming")
                    loaded = sgpminer.load_result(target)
                    self.assertEqual(occurrence_rows(loaded), occurrence_rows(result))

    def test_t13_attributed_invalid_positions_are_refused(self):
        for graphs in (ATT_PLAIN, ATT_SOURCES):
            for kw, text in ((dict(host=3), OCC_VERTEX), (dict(host=-1), OCC_VERTEX), (dict(host=(1 << 32) + 1), OCC_VERTEX),
                             (dict(graph=2), OCC_GRAPH)):
                for shape in ("pair", "dict"):
                    with self.subTest(sources="vertex_sources" in graphs[0], case=repr(kw), shape=shape):
                        self.refused(self.edited(graphs, shape=shape, **kw), graphs, text)
            for value in MALFORMED:
                with self.subTest(sources="vertex_sources" in graphs[0], value=repr(value)):
                    self.refused(self.edited(graphs, host=value), graphs, OCC_NOT_WHOLE)
                    self.refused(self.edited(graphs, graph=value), graphs, OCC_NOT_WHOLE)
        short = copy.deepcopy(ATT_SOURCES)
        short[0]["vertex_sources"] = ["c0", "n0"]          # 3 vertices, 2 sources: refused with the graph rule of mine()
        self.refused(self.mine(ATT_SOURCES), short, SOURCES_COUNT)


# synthetic hosts for the pure-Python cases (the rc17 malformed probe's, and their attributed twins)
_L = {"vertex_labels": ["C", "N"], "edges": [[0, 1, "s"]]}
_LS = dict(_L, vertex_sources=["a", "b"])
_A = {"vertex_attributes": [{"element": "C"}, {"element": "N"}], "edges": [[0, 1, {"order": "s"}]], "object_id": "g0"}
_AS = dict(_A, vertex_sources=["a", "b"])


def _gp(labels, occurrences, edges=()):
    return {"graph_patterns": [{"vertex_labels": list(labels), "edges": [list(e) for e in edges], "occurrences": occurrences}]}


def streaming_check(mined, graphs):
    """The memory-saving writer's check of a result's rows, as its save makes it (rc25: the RULES reader's R31 on the
    graphs as R15-R21 read them, against the given graphs), refused in the writer's class."""
    r = sgpminer._r
    try:
        G = [r.read_graph(g, at, True, both_labelled=True, empty_attributed=True) for at, g in enumerate(graphs)]
        hosts, universe = r.Hosts(G), r.Universe({}, len(G))
        for d in mined["graph_patterns"]:
            r.graph_pattern(d, universe, hosts, None, True)
    except r.Refusal as e:
        raise S.InterchangeError(str(e)) from None


def on_engine_route(graphs, text):
    """The text the facade's engine-writer route gives: a result of attributed graphs is refused first."""
    return ATTRIBUTED_RESULT if "vertex_attributes" in graphs[0] else text


def true_sources(result, graphs):
    """Every dict occurrence row of `result` given its graph's own vertex sources at its host vertices (or [] when the
    graph lists none), so that only the rule under test is broken."""
    for g in result["graph_patterns"]:
        for o in g["occurrences"]:
            if type(o) is dict:
                sources = graphs[o["graph"]].get("vertex_sources") or []
                o["host_source"] = [sources[v] for v in o["host_vertex"]] if sources else []
    return result


class BothRoutesPurePython(Base):
    """No engine function is called: the occurrence rule (R31) of the one save reader is called directly on synthetic
    results. rc25 (Fix 1): both save routes run this same rule through the one reader (ARCH 2.1), so the former second
    half, the engine-writer route's own copy of the check (v1.5's sgpminer._check_save_inputs, removed in rc25), is gone;
    that route's decision and class (sgpminer.Error) are tested through its public path on mined results: t15-t17,
    t19-t21 (route api_engine) and t8, t20 (sgpminer.save_result)."""

    def routes(self, mined, graphs):
        """[the memory-saving writer's check]: [None] if accepted, else [the exception type]."""
        with EngineGuard() as guard:
            try:
                streaming_check(mined, graphs)
                out = [None]
            except S.InterchangeError as e:
                out = [type(e)]  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(guard.calls, [])
        return out

    def test_t14_malformed_positions_are_refused_on_both_routes(self):
        cases = 0
        for kind, (h, hs) in (("labelled", (_L, _LS)), ("attributed", (_A, _AS))):
            for value in MALFORMED:
                rows = []
                for host in (h, hs):
                    rows.append(([host], [(0, [value])]))
                    rows.append(([host], [{"graph": 0, "host_vertex": [value], "host_source": []}]))
                rows.append(([h, h], [(value, [0])]))
                rows.append(([h, h], [{"graph": value, "host_vertex": [0], "host_source": []}]))
                for graphs, occ in rows:
                    cases += 1
                    with self.subTest(kind=kind, value=repr(value), occ=repr(occ)):
                        self.assertEqual(self.routes(_gp(["C"], occ), graphs), [S.InterchangeError])
            # a malformed position next to a range failure is refused (which fault is named is not compared, RD 0.2)
            for graphs, occ in (([h], [(5, [True])]), ([h], [(0, [99, True])]), ([h], [(-1, ["1"])])):
                with self.subTest(kind=kind, mixed=repr(occ)):
                    self.assertEqual(self.routes(_gp(["C"] * len(occ[0][1]), occ), graphs), [S.InterchangeError])
            # valid boundary rows are accepted on both routes
            for graphs, labels, occ in (([h], ["C"], [(0, [0])]), ([hs], ["N"], [(0, [1])]), ([h], ["C", "N"], [(0, [0, 1])]),
                                        ([hs], ["C"], [{"graph": 0, "host_vertex": [0], "host_source": ["a"]}])):
                with self.subTest(kind=kind, valid=repr(occ)):
                    edges = [(0, 1, "s" if kind == "labelled" else "x")] if len(labels) == 2 else ()
                    self.assertEqual(self.routes(_gp(labels, occ, edges), graphs), [None])
        self.assertEqual(cases, 84)

    def test_t14b_non_embeddings_are_refused_on_both_routes(self):
        both = lambda text: [S.InterchangeError]  # wording not compared (RD v1.0 §0.2)
        L3 = {"vertex_labels": ["N", "O", "N"], "edges": [[0, 1, "e"]]}
        A3 = {"vertex_attributes": [{"element": "N"}, {"element": "O"}, {"element": "N"}], "edges": [[0, 1, {"order": "e"}]],
              "object_id": "g0"}
        for graphs, labels, edges, occ, text in (
                ([_L], ["C", "N"], [(0, 1, "s")], [(0, [0, 0])], OCC_NOT_ONE_TO_ONE),
                ([_A], ["C", "N"], [(0, 1, "x")], [(0, [1, 1])], OCC_NOT_ONE_TO_ONE),
                ([_L], ["C", "N"], [(0, 1, "s")], [(0, [0])], OCC_NOT_ONE_TO_ONE),
                ([_L], ["C", "N"], [(0, 1, "s")], [(0, [0, 1, 0])], OCC_NOT_ONE_TO_ONE),
                ([_L], ["C", "N"], [(0, 1, "s")], [(0, [1, 0])], OCC_NOT_EMBEDDING),                 # labels swapped
                ([_L], ["C"], [], [(0, [1])], OCC_NOT_EMBEDDING),                                    # label differs
                ([L3], ["N", "O"], [(0, 1, "e")], [(0, [2, 1])], OCC_NOT_EMBEDDING),                 # no host edge, labelled
                ([dict(L3, edges=[[0, 1, "x"]])], ["N", "O"], [(0, 1, "e")], [(0, [0, 1])], OCC_NOT_EMBEDDING),  # edge label
                ([A3], ["n", "o"], [(0, 1, "x")], [(0, [2, 1])], OCC_NOT_EMBEDDING)):                # no host edge, attributed
            with self.subTest(occ=repr(occ), text=text):
                self.assertEqual(self.routes(_gp(labels, occ, edges), graphs), both(text))
        self.assertEqual(self.routes(_gp(["N", "O"], [(0, [0, 1])], [(0, 1, "e")]), [L3]), [None])


class Embedding(Base):
    """Rows that are not embeddings, on real mined results, on both routes of sgp_miner_api.save_result."""

    def test_t15_a_repeated_host_vertex_is_refused(self):
        for graphs in (PLAIN, SOURCES, ATT_PLAIN, ATT_SOURCES):
            for vertices in ([1, 1], [2, 2]):
                for shape in ("pair", "dict"):
                    with self.subTest(graphs=graphs is PLAIN, vertices=vertices, shape=shape):
                        # a dict row carries its graph's true host sources, so that one-to-one is what is tested
                        self.refused(true_sources(self.edited(graphs, vertices=vertices, shape=shape), graphs), graphs,
                                     OCC_NOT_ONE_TO_ONE)
                        self.refused(true_sources(self.edited(graphs, vertices=vertices, shape=shape), graphs), graphs,
                                     on_engine_route(graphs, OCC_NOT_ONE_TO_ONE), error=sgpminer.Error, route="api_engine")
        # host sources that are not the graph's: refused by the sources rule, which comes before one-to-one
        self.refused(self.edited(SOURCES, vertices=[1, 1], shape="dict"), SOURCES, OCC_SOURCES)
        self.refused(self.edited(SOURCES, vertices=[1, 1], shape="dict"), SOURCES, OCC_SOURCES, error=sgpminer.Error,
                     route="api_engine")

    def test_t16_a_row_of_the_wrong_length_is_refused(self):
        for graphs in (PLAIN, ATT_PLAIN):
            for vertices in ([1], [1, 2, 0]):
                with self.subTest(attributed=graphs is ATT_PLAIN, vertices=vertices):
                    self.refused(self.edited(graphs, vertices=vertices), graphs, OCC_NOT_ONE_TO_ONE)
                    self.refused(self.edited(graphs, vertices=vertices), graphs, on_engine_route(graphs, OCC_NOT_ONE_TO_ONE),
                                 error=sgpminer.Error, route="api_engine")

    def test_t17_labels_and_edges_are_checked(self):
        for graphs, vertices in ((PLAIN, [2, 1]), (SOURCES, [2, 1]), (ATT_PLAIN, [0, 2]), (ATT_SOURCES, [0, 2])):
            with self.subTest(graphs=repr(graphs[0])[:40], vertices=vertices):
                self.refused(self.edited(graphs, vertices=vertices), graphs, OCC_NOT_EMBEDDING)
                self.refused(self.edited(graphs, vertices=vertices), graphs, on_engine_route(graphs, OCC_NOT_EMBEDDING),
                             error=sgpminer.Error, route="api_engine")


class LoadedResult(Base):
    def test_t18_a_loaded_result_is_refused_with_the_position_text(self):
        """Every occurrence is checked before any engine function is called (the run check could call one)."""
        result = self.mine(PLAIN)
        path = os.path.join(self.dir, "mined.json")
        self.assertEqual(self._save(result, PLAIN, path, "api"), "streaming")
        loaded = sgpminer.load_result(path)
        for kw, text in ((dict(host=6), OCC_VERTEX), (dict(graph=2), OCC_GRAPH)):
            with self.subTest(case=repr(kw)):
                edited = self.edited(PLAIN, result=copy.deepcopy(loaded), **kw)
                with EngineGuard() as guard:
                    with self.assertRaises(S.InterchangeError) as caught:
                        sgp_miner_api.save_result(edited, PLAIN, os.path.join(self.dir, "never.json"), **LAB_RUN,
                                                  occurrences=True, **CFG)
                self.assertTrue(str(caught.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertNotIn("fca_concept_incidence", guard.calls)
                self.assertNotIn("label_scheme_token", guard.calls)
                self.assertNotIn("save_result", guard.calls)
                self.refused(self.edited(PLAIN, result=copy.deepcopy(loaded), **kw), PLAIN, text)
        for name in ("l.json", "l.json.gz"):                # positive control: the unedited loaded result
            with self.subTest(name=name):
                self.assertEqual(self.saved_bytes(copy.deepcopy(loaded), PLAIN, name, "api"),
                                 self.saved_bytes(copy.deepcopy(loaded), PLAIN, name, "engine"))


class EngineWriterRoute(Base):
    """This package's engine-writer route (SGP_MINER_SERIALIZER=engine)."""

    def test_t19_malformed_positions_are_refused_on_the_engine_writer_route(self):
        for graphs in (PLAIN, SOURCES, ATT_PLAIN, ATT_SOURCES):
            for value in MALFORMED:
                for shape in ("pair", "dict"):
                    with self.subTest(graphs=repr(graphs[0])[:40], value=repr(value), shape=shape):
                        text = on_engine_route(graphs, OCC_NOT_WHOLE)
                        self.refused(self.edited(graphs, host=value, shape=shape), graphs, text, error=sgpminer.Error,
                                     route="api_engine")
                        self.refused(self.edited(graphs, graph=value, shape=shape), graphs, text,
                                     error=sgpminer.Error, route="api_engine")
        # a malformed position in a row that also has a range failure: still refused as malformed, here
        for vertices in ([True, 9], [9, True], [-1, False]):
            with self.subTest(vertices=vertices):
                self.refused(self.edited(PLAIN, vertices=vertices), PLAIN, OCC_NOT_WHOLE, error=sgpminer.Error,
                             route="api_engine")
        self.refused(self.edited(PLAIN, graph=7, host=True), PLAIN, OCC_NOT_WHOLE, error=sgpminer.Error, route="api_engine")

    def test_t20_range_failures_are_refused_by_the_engine_package_before_its_compiled_module(self):
        """Every kind of range failure is refused by the engine package's own save-route checks, with the same text,
        before any folder is made and before its compiled module (through this package's route and through
        sgpminer.save_result)."""
        cases = [(self.edited(PLAIN, host=3), PLAIN, OCC_VERTEX), (self.edited(PLAIN, host=6), PLAIN, OCC_VERTEX),
                 (self.edited(PLAIN, host=-1), PLAIN, OCC_VERTEX), (self.edited(PLAIN, host=1 << 32), PLAIN, OCC_VERTEX),
                 (self.edited(PLAIN, host=(1 << 32) + 1), PLAIN, OCC_VERTEX), (self.edited(SOURCES, host=-1), SOURCES, OCC_VERTEX),
                 (self.edited(SOURCES, host=3), SOURCES, OCC_VERTEX), (self.edited(PLAIN, vertices=[-1, 2]), PLAIN, OCC_VERTEX),
                 (self.edited(PLAIN, graph=-1), PLAIN, OCC_GRAPH), (self.edited(PLAIN, graph=len(PLAIN)), PLAIN, OCC_GRAPH),
                 (self.edited(PLAIN, graph=-1, host=6), PLAIN, OCC_GRAPH),
                 # attributed hosts: the engine package refuses attributed graphs first, with its
                 # function-specific text, before any occurrence row is read and before its compiled module
                 (self.edited(ATT_PLAIN, host=3), ATT_PLAIN, ATTRIBUTED_RESULT),
                 (self.edited(ATT_PLAIN, graph=2), ATT_PLAIN, ATTRIBUTED_RESULT),
                 (self.edited(ATT_SOURCES, host=-1), ATT_SOURCES, ATTRIBUTED_RESULT)]
        result = self.mine(SOURCES)
        del result["record"]["input_graphs_sha256"]        # a result without identity: the graphs are not compared
        short = copy.deepcopy(SOURCES)
        short[0]["vertex_sources"] = ["c0", "n0"]          # 3 vertices, 2 sources: refused with the graph rule of mine()
        cases.append((result, short, SOURCES_COUNT))
        for at, (result, graphs, text) in enumerate(cases):
            with self.subTest(case=at):
                self.refused(result, graphs, text, error=sgpminer.Error, route="api_engine")
                self.refused(result, graphs, text, error=sgpminer.Error, route="engine")

    def test_t21_valid_results_are_saved_by_the_engine_writer_route(self):
        for graphs in (PLAIN, SOURCES):
            result = self.mine(graphs)
            for name in ("v.json", "v.json.gz"):
                with self.subTest(sources="vertex_sources" in graphs[0], name=name):
                    via_route = self.saved_bytes(result, graphs, name, "api_engine")
                    self.assertEqual(via_route, self.saved_bytes(result, graphs, name, "engine"))
                    self.assertEqual(via_route, self.saved_bytes(result, graphs, name, "api"))
        # an attributed result: valid positions, but the engine package's writer reads labelled graphs only, so it refuses
        # the result before its compiled module (its own text; documented: only the memory-saving writer
        # saves it)
        self.refused(self.mine(ATT_PLAIN), ATT_PLAIN, ATTRIBUTED_RESULT, error=sgpminer.Error, route="api_engine")


# ---- the engine package's own save and load routes ----
# Every edited result or edited file below is refused by the engine package's Python checks. StrictGuard (EngineGuard plus
# the compiled writers and loaders) stops any compiled save or load call while a refusal is checked, so no edited value
# reaches the compiled engine. Only valid inputs are mined, saved and loaded by the real engine (positive controls).
import gzip, json, tempfile  # noqa: E402

RESULT_MSG = "the result file is not a valid SGP-Miner mining result; nothing was loaded"
CONCEPT_MSG = "the concept-set file is not a valid SGP-Miner concept set; nothing was loaded"
TRUE_OR_FALSE = "an object universe or extent member is True or False, not a whole number"
_BLOCKED = {"save_result", "fca_save_concept_set", "load_result", "fca_load_concept_set"}


class StrictGuard(EngineGuard):
    """EngineGuard, and every call of the compiled result and concept-set writers and loaders is stopped as well."""

    def _stand_in(self, name, function):
        inner = super()._stand_in(name, function)

        def stand_in(*args, **kwargs):
            if name in _BLOCKED:
                self.calls.append(name)
                self.refused.append(name)
                raise AssertionError("guard: the compiled %s was reached" % name)
            return inner(*args, **kwargs)
        return stand_in


class RowGuard(StrictGuard):
    """StrictGuard, and the arguments of the stopped compiled concept-set writer are kept (rc25 Pass M, E-rc25-10)."""

    def _stand_in(self, name, function):
        inner = super()._stand_in(name, function)

        def stand_in(*args, **kwargs):
            if name == "fca_save_concept_set":
                self.args = args
            return inner(*args, **kwargs)
        return stand_in


class _Int(int):
    pass


def _cstr(s):
    out = []
    for ch in s:
        out.append("\\" + ch if ch in '"\\' else {"\n": "\\n", "\t": "\\t", "\r": "\\r"}.get(ch) or
                   ("\\u%04x" % ord(ch) if ord(ch) < 0x20 else ch))
    return '"' + "".join(out) + '"'


def _canon(v):
    """The interchange canonical text (docs/OUTPUTS.md; written here as v1.5's fca._canon writes it: keys by UTF-8 bytes,
    no spaces, whole numbers 0..2^64-1). rc25 (Fix 1): the package no longer has fca._canon, so the test writes its own."""
    if type(v) is dict:
        return "{" + ",".join(_cstr(k) + ":" + _canon(v[k]) for k in sorted(v, key=lambda k: k.encode("utf-8"))) + "}"
    if type(v) is list:
        return "[" + ",".join(_canon(x) for x in v) + "]"
    if type(v) is str:
        return _cstr(v)
    if type(v) is bool:
        return "true" if v else "false"
    if type(v) is int and 0 <= v < 1 << 64:
        return str(v)
    raise ValueError("not an interchange value: %r" % (v,))


def _rehash(doc):
    """The canonical text of an edited interchange document with a matching content_sha256."""
    canon = _canon
    rest = {k: v for k, v in doc.items() if k != "content_sha256"}
    doc = dict(rest, content_sha256=hashlib.sha256((canon(rest) + "\n").encode("utf-8")).hexdigest())
    return (canon(doc) + "\n").encode("utf-8")


TRI = [{"vertex_labels": ["A", "B", "C"], "edges": [[0, 1, "e"], [1, 2, "e"], [0, 2, "f"]],
        "vertex_sources": ["a%d" % i, "b%d" % i, "c%d" % i]} for i in range(3)] + [path_graph("A", "B")]


class EnginePackageRoutes(Base):
    def tmp_entries(self):
        return {e for e in os.listdir(tempfile.gettempdir()) if e.startswith("sgpminer-")}

    def pkg_refused(self, call, text, error=None):
        """call(target) is refused with `text` before any compiled save or load; no file, staged or private, is left."""
        for name in ("r.json", "r.json.gz"):
            with self.subTest(name=name):
                folder = os.path.join(self.dir, "pkg_%d" % len(os.listdir(self.dir)))
                os.mkdir(folder)
                before = self.tmp_entries()
                with StrictGuard() as guard:
                    with self.assertRaises(error or sgpminer.Error) as caught:
                        call(os.path.join(folder, name))
                self.assertTrue(str(caught.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(guard.refused, [])
                self.assertFalse(_BLOCKED & set(guard.calls))
                self.assertEqual(os.listdir(folder), [])
                self.assertEqual(self.tmp_entries(), before)

    def engine(self, result, graphs):
        kw = dict(run_of(graphs), occurrences=True, **CFG)
        return lambda target: sgpminer.save_result(result, graphs, target, **kw)

    def test_t22_save_result_refuses_positions_that_are_not_whole_numbers(self):
        for graphs in (PLAIN, SOURCES):
            for value in MALFORMED:
                with self.subTest(sources=graphs is SOURCES, value=repr(value)):
                    self.pkg_refused(self.engine(self.edited(graphs, host=value), graphs), OCC_NOT_WHOLE)
                    self.pkg_refused(self.engine(self.edited(graphs, graph=value), graphs), OCC_NOT_WHOLE)
        # the order of the checks is the same on both writers: every position a whole number first (graph and host
        # positions, True and False refused), then the ranges; a range failure alone keeps its own text
        for kw, text in ((dict(vertices=[True, 9]), OCC_NOT_WHOLE), (dict(vertices=[9, True]), OCC_NOT_WHOLE),
                         (dict(graph=7, host=True), OCC_NOT_WHOLE), (dict(graph=True, host=9), OCC_NOT_WHOLE),
                         (dict(vertices=[9, 2]), OCC_VERTEX), (dict(graph=7), OCC_GRAPH)):
            with self.subTest(order=repr(kw)):
                self.pkg_refused(self.engine(self.edited(PLAIN, **kw), PLAIN), text)
                self.refused(self.edited(PLAIN, **kw), PLAIN, text)          # the memory-saving writer: the same text

    def test_t23_an_int_subclass_position_is_read_by_its_value(self):
        plain = self.mine(PLAIN)
        edited = self.edited(PLAIN, graph=_Int(0), vertices=[_Int(1), _Int(2)])
        for name in ("i.json", "i.json.gz"):
            with self.subTest(name=name):
                self.assertEqual(self.saved_bytes(edited, PLAIN, name, "engine"), self.saved_bytes(plain, PLAIN, name, "engine"))

    def test_t24_save_result_refuses_rows_that_are_not_embeddings(self):
        for graphs in (PLAIN, SOURCES):
            for vertices, text in (([1, 1], OCC_NOT_ONE_TO_ONE), ([2, 2], OCC_NOT_ONE_TO_ONE), ([1], OCC_NOT_ONE_TO_ONE),
                                   ([1, 2, 0], OCC_NOT_ONE_TO_ONE), ([2, 1], OCC_NOT_EMBEDDING)):
                with self.subTest(sources=graphs is SOURCES, vertices=vertices):
                    self.pkg_refused(self.engine(self.edited(graphs, vertices=vertices), graphs), text)
        # synthetic labelled cases (a result built by hand: no run identity), the same texts as the memory-saving writer
        L3 = {"vertex_labels": ["N", "O", "N"], "edges": [[0, 1, "e"]]}
        for graphs, labels, edges, occ, text in (
                ([_L], ["C", "N"], [(0, 1, "s")], [(0, [0, 0])], OCC_NOT_ONE_TO_ONE),
                ([_L], ["C", "N"], [(0, 1, "s")], [(0, [1, 0])], OCC_NOT_EMBEDDING),
                ([_L], ["C"], [], [(0, [1])], OCC_NOT_EMBEDDING),
                ([L3], ["N", "O"], [(0, 1, "e")], [(0, [2, 1])], OCC_NOT_EMBEDDING),
                ([dict(L3, edges=[[0, 1, "x"]])], ["N", "O"], [(0, 1, "e")], [(0, [0, 1])], OCC_NOT_EMBEDDING)):
            with self.subTest(synthetic=repr(occ), text=text):
                result = _gp(labels, occ, edges)
                # a complete result of one graph: every part the writers always read is given (docs/MANUAL.md,
                # 'Supported input types'), so the occurrence row is its only fault
                result["graph_patterns"][0]["extent"] = [0]
                result.update(patterns=[], arcs=[], record={
                    "input_graphs": 1, "objects": 1, "object_universe": [0], "final_threshold": 1, "engine_version": "x",
                    "provenance": {}, "wall_seconds": 0.0, "diagnostics": {}})
                with StrictGuard():
                    with self.assertRaises(S.InterchangeError) as caught:
                        streaming_check(result, graphs)
                self.assertTrue(str(caught.exception))  # wording not compared (RD v1.0 §0.2)
                self.pkg_refused(lambda target: sgpminer.save_result(result, graphs, target, label_scheme=RAW), text)

    def test_t25_attributed_graphs_are_refused_by_both_engine_package_writers(self):
        for occurrences in (True, False):
            result = sgpminer.mine(ATT_PLAIN, occurrences=occurrences, **ATT_RUN, **CFG)    # valid input only
            kw = dict(ATT_RUN, occurrences=occurrences, **CFG)
            with self.subTest(occurrences=occurrences):
                self.pkg_refused(lambda t: sgpminer.save_result(result, ATT_PLAIN, t, **kw), ATTRIBUTED_RESULT)
                self.pkg_refused(lambda t: sgpminer.fca.save(ATT_PLAIN, result, t, **kw), ATTRIBUTED_CONCEPTS)
        mixed = [PLAIN[0], ATT_PLAIN[1]]
        self.pkg_refused(lambda t: sgpminer.save_result({}, mixed, t), ATTRIBUTED_RESULT)
        self.pkg_refused(lambda t: sgpminer.fca.save(mixed, {}, t), ATTRIBUTED_CONCEPTS)

    def test_t26_fca_save_refuses_true_or_false_extent_and_universe_members(self):
        mined = sgpminer.mine(PLAIN, **CFG)
        kw = dict(LAB_RUN, **CFG)
        self.assertTrue(mined["patterns"] and mined["patterns"][0]["extent"])
        for where in ("pattern", "graph_pattern", "universe"):
            for value in (True, False):
                r = copy.deepcopy(mined)
                if where == "pattern":
                    r["patterns"][0]["extent"][0] = value
                elif where == "graph_pattern":
                    r["graph_patterns"] = [{"vertex_labels": ["N"], "edges": [], "extent": [value]}]
                else:
                    r["record"]["object_universe"] = [value] + list(range(1, len(PLAIN)))
                with self.subTest(where=where, value=value):
                    self.pkg_refused(lambda t: sgpminer.fca.save(PLAIN, r, t, **kw), TRUE_OR_FALSE)
        # named where its range is checked (true_false=True), so before a later member that is out of range
        for value in (True, False):
            r = copy.deepcopy(mined)
            r["patterns"][0]["extent"] = [value, len(PLAIN) + 5]
            with self.subTest(order=value):
                self.pkg_refused(lambda t: sgpminer.fca.save(PLAIN, r, t, **kw), TRUE_OR_FALSE)
        target = os.path.join(self.dir, "control.json")                  # positive control: the unedited result
        sgpminer.fca.save(PLAIN, mined, target, **kw)
        self.assertTrue(sgpminer.fca.load(target))

    def test_t27_fca_save_neither_checks_nor_passes_the_rows_it_does_not_write(self):
        kw = dict(LAB_RUN, occurrences=True, **CFG)
        # rc25 Pass M, E-rc25-10 (option (a)): fca.save does not check
        # the occurrence rows of a result that is not a loaded one and does not pass them to the engine (a loaded result's
        # recheck still reads them: test_rc25_passm, test_single_reader_checks). Each edited row below (outside its
        # graph's vertices, outside the graphs, a True position, not one-to-one, too short) passes the Python checks;
        # RowGuard then stops the compiled concept-set writer, so nothing reaches the engine, and the writer's result
        # argument carries no occurrence row.
        edits = (dict(host=6), dict(graph=2), dict(host=True), dict(vertices=[1, 1]), dict(vertices=[1]))
        results = [(repr(e), self.edited(PLAIN, **e)) for e in edits]              # mined before any guard is active
        for name, r in results:
            with self.subTest(row=name):
                with RowGuard() as guard:
                    with self.assertRaises(AssertionError) as caught:
                        sgpminer.fca.save(PLAIN, r, os.path.join(self.dir, "row_%d.json" % len(os.listdir(self.dir))), **kw)
                self.assertIn("guard:", str(caught.exception))
                self.assertEqual(guard.refused, ["fca_save_concept_set"])
                gps = guard.args[1]["graph_patterns"]
                self.assertTrue(gps and all("occurrences" not in d and "occurrence_sources" not in d for d in gps))

    def edited_file(self, path, gz, change):
        raw = open(path, "rb").read()
        doc = json.loads(gzip.decompress(raw) if gz else raw)
        change(doc)
        data = _rehash(doc)
        return gzip.compress(data) if gz else data

    def test_t28_load_result_checks_occurrence_rows_against_the_file(self):
        result = self.mine(SOURCES)
        for gz in (False, True):
            name = "s.json.gz" if gz else "s.json"
            saved = os.path.join(self.dir, name)
            sgpminer.save_result(result, SOURCES, saved, label_scheme=RAW, occurrences=True, **CFG)

            def rows(doc):
                gp = next(g for g in doc["scientific"]["graph_patterns"] if len(g["vertex_labels"]) == 2 and g["occurrences"])
                return gp["occurrences"]
            same = self.write("same_" + name, self.edited_file(saved, gz, lambda d: None))    # control of the edit method
            self.assertEqual(sgpminer.load_result(same)["graph_patterns"], sgpminer.load_result(saved)["graph_patterns"])
            for label, change in (("short", lambda d: rows(d)[0].update(host_vertex=rows(d)[0]["host_vertex"][:1],
                                                                        host_source=rows(d)[0]["host_source"][:1])),
                                  ("long", lambda d: rows(d)[0].update(host_vertex=rows(d)[0]["host_vertex"] + [0],
                                                                       host_source=rows(d)[0]["host_source"] + ["c0"])),
                                  ("repeated", lambda d: rows(d)[0].update(host_vertex=[rows(d)[0]["host_vertex"][0]] * 2)),
                                  ("sources", lambda d: rows(d)[0].update(host_source=rows(d)[0]["host_source"][:1]))):
                with self.subTest(gz=gz, case=label):
                    bad = self.write("%s_%s" % (label, name), self.edited_file(saved, gz, change))
                    for graphs in (None, SOURCES):
                        with StrictGuard() as guard:
                            with self.assertRaises(sgpminer.Error) as caught:
                                sgpminer.load_result(bad) if graphs is None else sgpminer.load_result(bad, graphs)
                        self.assertTrue(str(caught.exception))  # wording not compared (RD v1.0 §0.2)
                        self.assertEqual(guard.calls, [])

    def test_t29_fca_load_checks_occurrence_rows_against_the_file(self):
        mined = sgpminer.mine(PLAIN, **CFG)
        for gz in (False, True):
            name = "c.json.gz" if gz else "c.json"
            saved = os.path.join(self.dir, name)
            sgpminer.fca.save(PLAIN, mined, saved, **LAB_RUN, **CFG)

            def two(doc):
                return next(p for p in doc["scientific"]["patterns"] if len(p["vertex_labels"]) == 2)
            same = self.write("same_" + name, self.edited_file(saved, gz, lambda d: None))    # control of the edit method
            self.assertEqual(len(sgpminer.fca.load(same).concepts), len(sgpminer.fca.load(saved).concepts))
            for label, row in (("short", {"graph": 0, "host_vertex": [1], "host_source": []}),
                               ("long", {"graph": 0, "host_vertex": [0, 1, 2], "host_source": []}),
                               ("repeated", {"graph": 0, "host_vertex": [1, 1], "host_source": []}),
                               ("sources", {"graph": 0, "host_vertex": [1, 2], "host_source": ["n0"]})):
                with self.subTest(gz=gz, case=label):
                    bad = self.write("%s_%s" % (label, name),
                                     self.edited_file(saved, gz, lambda d: two(d)["occurrences"].append(dict(row))))
                    with StrictGuard() as guard:
                        with self.assertRaises(sgpminer.Error) as caught:
                            sgpminer.fca.load(bad)
                    self.assertTrue(str(caught.exception))  # wording not compared (RD v1.0 §0.2)
                    self.assertEqual(guard.calls, [])

    def test_t30_valid_results_with_occurrences_are_saved_and_loaded_by_the_engine_package(self):
        for graphs in (PLAIN, SOURCES, TRI):
            result = sgpminer.mine(graphs, occurrences=True, **CFG)                        # valid input only
            kinds = {(len(g["vertex_labels"]), len(g["edges"])) for g in result["graph_patterns"] if g["occurrences"]}
            if graphs is TRI:
                self.assertTrue(any(e >= 3 for _v, e in kinds), kinds)            # a pattern with a cycle (3 edges)
            self.assertTrue(any(v == 1 for v, _e in kinds), kinds)                # single-vertex patterns
            for name in ("v.json", "v.json.gz"):
                with self.subTest(graphs=len(graphs), name=name):
                    target = os.path.join(self.dir, "%d_%s" % (len(os.listdir(self.dir)), name))
                    sgpminer.save_result(result, graphs, target, label_scheme=RAW, occurrences=True, **CFG)
                    for loaded in (sgpminer.load_result(target), sgpminer.load_result(target, graphs)):
                        self.assertEqual(occurrence_rows(loaded), occurrence_rows(result))
                    concepts = os.path.join(self.dir, "c%d_%s" % (len(os.listdir(self.dir)), name))
                    sgpminer.fca.save(graphs, result, concepts, label_scheme=RAW, occurrences=True, **CFG)
                    self.assertTrue(sgpminer.fca.load(concepts).concepts)


if __name__ == "__main__":
    unittest.main()
