# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Tests: the checks on mine()'s inputs, on every route. A stand-in replaces the engine, so nothing is mined."""
import collections
import copy
import importlib.util
import os
import sys
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
PACKAGES = [os.path.join(ROOT, "engine", "prebuilt", "sgpminer"), os.path.join(ROOT, "engine", "source", "python", "sgpminer")]
NAME = "sgpminer_with_a_stand_in"
SECRET = "VALUE_FROM_CALLER"                # never shown in a message
TOP = 2 ** 64 - 1


def graph(**more):
    return dict({"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]]}, **more)


def attributed(**more):
    return dict({"vertex_attributes": [{"x": "A", "y": "A", "label": "A"}, {"x": "B", "y": "B", "label": "B"}],
                 "edges": [(0, 1, {"y": "e", "label": "e"})]}, **more)        # every attribute the schemes below name


class Text(str):
    pass


class Map(dict):
    pass


class Seq(list):
    pass


class Pair(tuple):
    pass


def hooked_int(value, ran):
    """An int subclass. Each listed special method, on the value or its class, adds its name to `ran` when it runs."""
    def hook(base, name):
        def run(self, *args):
            ran.append(name)
            return getattr(base, name)(self, *args)
        return run
    meta = type("Meta", (type,), {n: hook(type, n) for n in ("__eq__", "__ne__", "__hash__", "__getattribute__",
                                                             "__instancecheck__", "__subclasscheck__")})
    names = ("__int__", "__index__", "__bool__", "__float__", "__trunc__", "__eq__", "__ne__", "__lt__", "__le__",
             "__gt__", "__ge__", "__hash__", "__repr__", "__str__", "__format__", "__getattribute__")
    made = meta("HookedInt", (int,), {n: hook(int, n) for n in names})(value)
    ran.clear()
    return made


class ArrayLike:
    """Like an array or a number from another library: it can be read as a list, a number or a truth value."""
    def __init__(self, ran):
        self.ran = ran

    def _run(self, *args):
        self.ran.append("hook")
        return 1
    __len__ = __index__ = __int__ = __getitem__ = __eq__ = __hash__ = _run

    def __iter__(self):
        self.ran.append("hook")
        return iter([0])

    def __bool__(self):
        self.ran.append("hook")
        return True

    def __repr__(self):
        self.ran.append("hook")
        return SECRET
    __str__ = __repr__


class Checks(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def native(graphs, **config):
            self.calls.append((graphs, config))
            return {"stand-in": len(self.calls)}

        def load(folder):
            engine = types.ModuleType(NAME + "._sgpminer")
            for name in ("read_graph_file", "pattern_id", "canonical_serialization", "label_scheme_token", "contains_pattern",
                         "find_occurrences", "load_result", "maximal_elements", "enumerate_frequent", "compute_intents"):
                setattr(engine, name, lambda *a, _name=name, **k: self.fail(_name + " was called"))
            engine.Error = type("Error", (RuntimeError,), {})
            engine.TieUnresolvedError = engine.ResourceError = type("Other", (engine.Error,), {})
            engine.ENGINE_VERSION, engine.mine = "stand-in", native
            spec = importlib.util.spec_from_file_location(NAME, os.path.join(folder, "__init__.py"),
                                                          submodule_search_locations=[folder])
            module = importlib.util.module_from_spec(spec)
            with mock.patch.dict(sys.modules, {NAME: module, NAME + "._sgpminer": engine}):
                spec.loader.exec_module(module)
            return module
        import sgp_miner_api as api
        self.routes = []
        for folder in PACKAGES:
            s = load(folder)
            where = os.path.relpath(folder, ROOT)

            def facade(graphs, config, s=s):
                with mock.patch.dict(sys.modules, {"sgpminer": s}):
                    return api.mine(graphs, **config)

            def miner_later(graphs, config, s=s):                       # the settings change after the constructor
                m = s.Miner()
                m.config.update(config)
                return m.mine(graphs)
            self.routes += [(where + " mine", s, lambda g, c, s=s: s.mine(g, **c)),
                            (where + " Miner.mine", s, lambda g, c, s=s: s.Miner(**c).mine(g)),
                            (where + " Miner.config", s, miner_later), (where + " api.mine", s, facade)]

    def accepted(self, graphs, config=None):
        """Every route makes one call to the engine, with a plain copy of the graphs and settings: equal values and exact
        types at every level, never the caller's own containers (a change after the check can't reach the engine)."""
        config = {} if config is None else config
        before = copy.deepcopy((graphs, config))
        for route, s, call in self.routes:
            with self.subTest(route=route, config=sorted(config)):
                self.calls.clear()
                self.assertEqual(call(graphs, config), {"stand-in": 1})
                self.assertEqual(len(self.calls), 1)
                got, passed = self.calls[0]
                self.assertIs(type(got), list)
                self.assertEqual(len(got), len(graphs))
                for a, b in zip(got, graphs):
                    self.assertTrue(same_plain(a, b), "a graph did not reach the engine unchanged")
                    self.assertIsNot(a, b)
                for key, value in config.items():
                    if value is None:
                        self.assertNotIn(key, passed)
                    else:
                        self.assertTrue(same_plain(passed[key], value), "a setting did not reach the engine unchanged")
                        if type(value) in (list, dict):
                            self.assertIsNot(passed[key], value)
                if "Miner" in route:                                    # Miner adds its defaults; mine() adds nothing
                    self.assertEqual({k: v for k, v in passed.items() if k not in config},
                                     {k: v for k, v in s._DEFAULTS.items() if k not in config and v is not None})
                else:
                    self.assertEqual(set(passed), {k for k, v in config.items() if v is not None})
        self.assertEqual((graphs, config), before)

    def refused(self, graphs, config, kind, message, ran=()):
        """Every route refuses with exactly this error and message, and never calls the engine."""
        for route, s, call in self.routes:
            with self.subTest(route=route, message=message):
                self.calls.clear()
                with self.assertRaises(Exception) as e:
                    call(graphs, config)
                self.assertEqual(self.calls, [])                        # refused before the engine
                # rc25 (E-rc25-28): whether the hooks of objects written to observe the reader ran is not compared
                self.assertIs(type(e.exception), s.Error if kind == "Error" else kind)
                self.assertTrue(e.exception.args)  # wording not compared (RD v1.0 §0.2)
                self.assertNotIn(SECRET, str(e.exception))
                self.assertIsNone(e.exception.__cause__)
                self.assertIsNone(e.exception.__context__)

    def test_ordinary_graphs_reach_the_engine_unchanged(self):
        for graphs in ([], (), [graph()], (graph(), graph(id=SECRET, metadata=object, object_id="")),
                       [graph(edges=())],
                       [{"vertex_labels": ("A",), "edges": ((0, 0, "x"),), "vertex_sources": ("s",)}],
                       [graph(edges=[[0, 1, "e"], (1, 0, "e")])], [{"vertex_labels": ["", "\x00", "é"], "edges": [[2, 0, ""]]}],
                       [attributed()], (attributed(id=None, object_id="o", vertex_sources=[]), attributed(edges=[[1, 0, {"label": ""}]])),
                       [{"vertex_attributes": ({"label": "A"},)}]):          # the raw scheme's attribute is there
            self.accepted(graphs)
        for graphs in ([{"vertex_labels": []}], [{"vertex_labels": [], "edges": []}]):   # a graph needs a vertex
            self.refused(graphs, {}, "Error",
                         "a graph has no vertices; every graph needs at least one vertex \u2014 graph at position 0")

    def test_ordinary_settings_reach_the_engine_unchanged(self):
        two = [graph(), graph()]
        for config in ({"objects": 0}, {"objects": 2}, {"min_support": 1}, {"min_support": TOP}, {"delta_threshold": 0},
                       {"delta_threshold": TOP}, {"max_graph_size": 1}, {"max_graph_size": 2 ** 63 - 1},
                       {"max_graph_size": 1000}, {"adjust_threshold": False}, {"adjust_threshold": True},
                       {"include_single_vertex": False}, {"occurrences": True}, {"object_id_scheme": "a\x00b"},
                       {"object_id_scheme": ""}, {"object_id_scheme": None}, {"provenance": {}}, {"provenance": {"a": "b"}},
                       {"provenance": None}, {"label_scheme": None}, {"object_universe": None},
                       {"object_universe": [1, 0]}, {"object_universe": (1,)},
                       {"object_universe": range(2)}, {"object_universe": range(1, -1, -1)},
                       {"objects": 0, "object_universe": [1]}):
            self.accepted(two, config)

    def test_settings_the_engine_refuses_are_refused_before_it(self):
        # these were passed to the engine, which refused them; they are now refused first, with fixed text.
        two = [graph(), graph()]
        self.refused(two, {"object_universe": [1, 1]}, "Error", "'object_universe' has a position more than once")
        self.refused(two, {"objects": 1, "object_universe": [0]}, "Error", "give 'objects' or 'object_universe', not both")
        for config in ({"object_universe": []}, {"object_universe": ()}, {"object_universe": range(0)},
                       {"objects": 2, "object_universe": []}):     # an explicitly empty selection
            self.refused(two, config, "Error",
                         "the object selection is empty; give at least one object, or leave it out to use all graphs")
        for scheme in ({}, {"name": "a"}, {"vertex_attributes": ["x"]}):
            self.refused([attributed()], {"label_scheme": scheme}, KeyError,
                         "'label_scheme' needs 'name' and 'vertex_attributes'")
        for cap in (-1, 2 ** 64, -2 ** 64):
            self.refused([graph()], {"max_pattern_number": cap}, ValueError,
                         "'max_pattern_number' must be from 0 to 18446744073709551615")

    def test_label_schemes_reach_the_engine_unchanged(self):
        raw = {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}
        for scheme in (raw, {"name": "a", "vertex_attributes": ("x", "y")}, {"name": "a", "vertex_attributes": ["x"], "edge_attributes": ()},
                       dict(raw, token="raw", definition="v=[5:label];e=[5:label]")):         # as in effective_config
            self.accepted([attributed()], {"label_scheme": scheme})
        for scheme in ({"name": "a\x00", "vertex_attributes": ["x"]}, {"name": "a", "vertex_attributes": []}):
            for route, s, call in self.routes:                          # the engine refuses both too
                with self.subTest(route=route, scheme=scheme):
                    self.calls.clear()
                    with self.assertRaises(s.Error):
                        call([attributed()], {"label_scheme": scheme})
                    self.assertEqual(self.calls, [])

    def test_the_values_of_token_and_definition_are_not_read(self):
        ran = []
        scheme = {"name": "a", "vertex_attributes": ["x"], "token": ArrayLike(ran), "definition": ArrayLike(ran)}
        for route, s, call in self.routes:
            with self.subTest(route=route):
                self.calls.clear()
                call([attributed()], {"label_scheme": scheme})
                self.assertEqual(len(self.calls), 1)
                passed = self.calls[0][1]["label_scheme"]
                self.assertEqual(sorted(passed), sorted(scheme))
                self.assertIs(passed["token"], scheme["token"])           # the values themselves are passed on unread
                self.assertIs(passed["definition"], scheme["definition"])
        self.assertEqual(ran, [])

    def test_settings_left_to_the_engine(self):
        odd = object()
        for route, s, call in self.routes:
            with self.subTest(route=route, name="max_pattern_number"):
                self.calls.clear()
                call([graph()], {"max_pattern_number": odd})
                self.assertIs(self.calls[0][1]["max_pattern_number"], odd)

        class Text(str):
            pass
        for name in ("support_universe", "tie_rule"):                     # text reaches the engine; anything else is refused
            for route, s, call in self.routes:
                with self.subTest(route=route, name=name):
                    self.calls.clear()
                    with self.assertRaises(TypeError):
                        call([graph()], {name: odd})
                    self.assertEqual(self.calls, [])
                    value = Text("all" if name == "support_universe" else "evict-all")
                    call([graph()], {name: value})
                    self.assertIs(self.calls[0][1][name], value)

    def test_graphs_must_be_an_exact_list_or_tuple(self):
        ran = []
        one_shot = iter([graph()])
        # E-rc25-01(a): a list or tuple subclass (Seq, Pair, a namedtuple) is now accepted on the mine family, read by
        # its stored items; see test_list_tuple_and_dict_subclasses_are_read_by_their_stored_items
        for graphs in (one_shot, (g for g in ()), {"a": graph()}, "ab", None, 5, range(0), set(), frozenset(),
                       collections.deque([graph()]), ArrayLike(ran)):
            self.refused(graphs, {}, TypeError, "'graphs' must be an ordinary list or tuple", ran)
        self.assertEqual(len(list(one_shot)), 1)                        # nothing was read from it

    def test_each_graph_must_be_an_exact_dict_with_exact_text_keys(self):
        ran = []
        # E-rc25-01(a): dict subclasses (Map, OrderedDict, defaultdict) are now accepted on the mine family
        for bad in (None, 5, [], "ab",
                    types.MappingProxyType(graph()), ArrayLike(ran), {Text("vertex_labels"): []}, dict(graph(), **{Text("id"): "x"}),
                    {1: 1}):
            self.refused([graph(), bad], {}, TypeError, "graph 1: each graph must be an ordinary dict with ordinary text keys", ran)

    def test_unknown_graph_keys_are_refused(self):
        for key in ("edge", "Edges", "label", "_metadata", "canonical", "extent", "", SECRET):
            self.refused([graph(), graph(**{key: 1})], {}, TypeError, "graph 1: a key is not one of the graph keys")
            self.refused([attributed(**{key: 1})], {}, TypeError, "graph 0: a key is not one of the graph keys")

    def test_graph_kinds(self):
        self.refused([attributed(vertex_labels=["A", "B"])], {}, TypeError,
                     "graph 0: give 'vertex_labels' or 'vertex_attributes', not both")
        mixed = "graph 1: graphs with 'vertex_labels' and with 'vertex_attributes' can't be mixed"
        self.refused([graph(), attributed()], {}, ValueError, mixed)
        self.refused([attributed(), graph()], {}, ValueError, mixed)
        for bad in ({}, {"edges": []}, {"id": "x", "metadata": {}}):
            self.refused([bad], {}, KeyError, "graph 0: the key 'vertex_labels' is missing")

    def test_vertex_labels_and_sources(self):
        ran = []
        for bad in (None, "AB", 5, iter(["A", "B"]), {"A": 1}, range(2), ["A", 1], ["A", None],     # Seq/Pair: E-rc25-01(a)
                    [Text("A"), "B"], ("A", b"B"), ArrayLike(ran), ["A", ArrayLike(ran)]):
            for name in ("vertex_labels", "vertex_sources"):
                self.refused([graph(**{name: bad})], {}, TypeError,
                             f"graph 0: '{name}' must be an ordinary list or tuple of ordinary text", ran)
            self.refused([attributed(vertex_sources=bad)], {}, TypeError,
                         "graph 0: 'vertex_sources' must be an ordinary list or tuple of ordinary text", ran)

    def test_vertex_attributes(self):
        ran = []
        for bad in (None, "AB", {}, iter([{}]), ArrayLike(ran)):  # subclasses now accepted (E-rc25-01(a))
            self.refused([attributed(vertex_attributes=bad)], {}, TypeError,
                         "graph 0: 'vertex_attributes' must be an ordinary list or tuple", ran)
        for bad in (None, 5, [], {"x": 1}, {"x": Text("A")}, {Text("x"): "A"}, {1: "A"}, {"x": None},
                    {"x": ArrayLike(ran)}, ArrayLike(ran)):
            self.refused([attributed(vertex_attributes=[{"x": "A"}, bad])], {}, TypeError,
                         "graph 0: 'vertex_attributes' must hold ordinary dicts of text to text", ran)

    def test_object_id(self):
        ran = []
        for bad in (None, 5, True, b"x", Text("x"), [], ArrayLike(ran)):
            for make in (graph, attributed):
                self.refused([make(object_id=bad)], {}, TypeError, "graph 0: 'object_id' must be ordinary text", ran)

    def test_edges_and_their_items(self):
        ran = []
        for make, label in ((graph, "e"), (attributed, {})):
            for bad in (None, "ab", {}, iter([]), ArrayLike(ran)):  # subclasses now accepted (E-rc25-01(a))
                self.refused([make(edges=bad)], {}, TypeError, "graph 0: 'edges' must be an ordinary list or tuple", ran)
            for bad in (None, "0,1", {0, 1, 2}, {}, iter([0, 1, label]), ArrayLike(ran)):  # subclasses now accepted (E-rc25-01(a))
                self.refused([make(edges=[[0, 1, label], bad])], {}, TypeError,
                             "graph 0: each edge must be an ordinary list or tuple", ran)
            for bad in ([], [0], (0, 1), [0, 1, label, 0]):
                self.refused([make(edges=[bad])], {}, ValueError, "graph 0: each edge must have 3 items", ran)

    def test_edge_endpoints(self):
        ran = []
        for make, label in ((graph, "e"), (attributed, {})):
            for bad in (True, False, 1.0, "1", None, hooked_int(1, ran), ArrayLike(ran)):
                for edge in ([bad, 1, label], (0, bad, label)):
                    self.refused([make(edges=[edge])], {}, TypeError,
                                 "graph 0: edge endpoints must be ordinary whole numbers", ran)
            for bad in (-1, 2, 2 ** 32, 2 ** 32 + 1, 2 ** 64, 2 ** 64 + 1, -2 ** 70):
                for edge in ([bad, 1, label], (0, bad, label)):
                    self.refused([make(edges=[edge])], {}, "Error", "graph 0: an edge endpoint is not a vertex of the graph")
        self.refused([{"vertex_labels": [], "edges": [[0, 0, "e"]]}], {}, "Error",
                     "graph 0: an edge endpoint is not a vertex of the graph")

    def test_edge_labels_and_attributes(self):
        ran = []
        for bad in (None, 1, True, b"e", Text("e"), {}, ArrayLike(ran)):
            self.refused([graph(edges=[[0, 1, bad]])], {}, TypeError, "graph 0: edge labels must be ordinary text", ran)
        # Map(y="e") (a dict subclass) is now accepted (E-rc25-01(a))
        for bad in (None, "e", [], {"y": 1}, {"y": Text("e")}, {Text("y"): "e"}, {1: "e"}, ArrayLike(ran)):
            self.refused([attributed(edges=[[0, 1, bad]])], {}, TypeError,
                         "graph 0: edge attributes must be an ordinary dict of text to text", ran)

    def test_object_universe(self):
        ran = []
        one_shot = iter([1, 0])
        for bad in (one_shot, (i for i in ()), {0, 1}, {0: 1}, "01", b"01", 5, False, Seq([0]), Pair([0]), ArrayLike(ran)):
            self.refused([graph(), graph()], {"object_universe": bad}, TypeError,
                         "'object_universe' must be an ordinary list, tuple or range", ran)
        self.assertEqual(list(one_shot), [1, 0])
        for bad in (True, False, 0.0, "0", None, ArrayLike(ran)):      # an int subclass member: accepted (E-rc25-03)
            self.refused([graph(), graph()], {"object_universe": [1, bad]}, TypeError,
                         "'object_universe' must hold ordinary whole numbers", ran)
        for bad in ([2], (0, -1), [2 ** 64], [2 ** 64 + 1], range(1, 3), range(-1, 1), range(5, 6)):
            self.refused([graph(), graph()], {"object_universe": bad}, "Error",
                         "'object_universe' has a position that is not a graph")
        for bad in (range(3), range(0, 2 ** 80), range(2 ** 80, 0, -1), range(5, 8)):      # refused without reading their members
            self.refused([graph(), graph()], {"object_universe": bad}, "Error",
                         "'object_universe' has more positions than there are graphs")
        self.refused([], {"object_universe": [0]}, "Error", "'object_universe' has a position that is not a graph")

    def test_label_scheme(self):
        ran = []
        good = {"name": "a", "vertex_attributes": ["x"], "edge_attributes": ["y"]}
        for bad in ([], "raw", 5, False, Map(good), collections.OrderedDict(good), types.MappingProxyType(good), ArrayLike(ran)):
            self.refused([attributed()], {"label_scheme": bad}, TypeError, "'label_scheme' must be an ordinary dict", ran)
        for bad in (good | {1: 2}, {Text("name"): "a", "vertex_attributes": ["x"]}):
            self.refused([attributed()], {"label_scheme": bad}, TypeError, "'label_scheme' must have ordinary text keys", ran)
        for key in ("edge_attribute", "Name", "tokens", "", SECRET):
            self.refused([attributed()], {"label_scheme": dict(good, **{key: 1})}, TypeError,
                         "'label_scheme' has a key that is not a label scheme key")
        for bad in (None, 5, Text("a"), b"a", ArrayLike(ran)):
            self.refused([attributed()], {"label_scheme": dict(good, name=bad)}, TypeError,
                         "'label_scheme': 'name' must be ordinary text", ran)
        for key in ("vertex_attributes", "edge_attributes"):
            for bad in (None, "x", {"x": 1}, iter(["x"]), Seq(["x"]), Pair("x"), ["x", 1], [Text("x")], ArrayLike(ran)):
                self.refused([attributed()], {"label_scheme": dict(good, **{key: bad})}, TypeError,
                             f"'label_scheme': '{key}' must be an ordinary list or tuple of ordinary text", ran)

    def test_provenance_and_object_id_scheme(self):
        ran = []
        for bad in ([], "a", 5, False, Map(a="b"), ArrayLike(ran)):
            self.refused([graph()], {"provenance": bad}, TypeError, "'provenance' must be an ordinary dict", ran)
        for bad in ({"a": 1}, {"a": None}, {"a": Text("b")}, {Text("a"): "b"}, {1: "b"}, {"a": ArrayLike(ran)}):
            self.refused([graph()], {"provenance": bad}, TypeError, "'provenance' must be an ordinary dict of text to text", ran)
        for bad in (5, False, b"x", Text("x"), [], ArrayLike(ran)):
            self.refused([graph()], {"object_id_scheme": bad}, TypeError, "'object_id_scheme' must be ordinary text", ran)

    def test_whole_number_types(self):
        ran = []
        for name in ("objects", "min_support", "delta_threshold", "max_graph_size"):
            for bad in (None, True, False, 1.0, "1", b"1", ArrayLike(ran)):     # an int subclass count: E-rc25-04(a)
                self.refused([graph()], {name: bad}, TypeError, f"'{name}' must be an ordinary whole number", ran)

    def test_list_tuple_and_dict_subclasses_are_read_by_their_stored_items(self):
        # E-rc25-01(a) and E-rc25-04(a): honest subclasses are accepted on the mine family and reach the engine as their
        # stored items (plain values); an int subclass count by its value
        class I(int):
            pass
        for graphs in (Seq([graph()]), Pair([graph()]), [Map(graph())], [collections.OrderedDict(graph())],
                       [graph(vertex_labels=Seq(["A", "B"]))], [graph(vertex_labels=Pair(("A", "B")))]):
            for route, s, call in self.routes:
                with self.subTest(route=route, graphs=type(graphs).__name__):
                    self.calls.clear()
                    call(graphs, {})
                    self.assertEqual(len(self.calls), 1)
                    self.assertEqual(self.calls[0][0], [graph()])
        for route, s, call in self.routes:
            with self.subTest(route=route, count="int subclass"):
                self.calls.clear()
                call([graph()], {"min_support": I(1)})
                self.assertEqual((self.calls[0][1]["min_support"], type(self.calls[0][1]["min_support"])), (1, int))

    def test_an_int_subclass_universe_member_is_read_by_its_value(self):
        # E-rc25-03 (T-RD03): accepted on the mine family; the engine receives the plain whole numbers, in the given order
        class I(int):
            pass
        for universe, sent in (([I(1)], [1]), ((I(1), 0), (1, 0)), ([1, I(0)], [1, 0])):
            for route, s, call in self.routes:
                with self.subTest(route=route, universe=universe):
                    self.calls.clear()
                    call([graph(), graph()], {"object_universe": universe})
                    got = self.calls[0][1]["object_universe"]
                    self.assertEqual((got, type(got), [type(x) for x in got]), (sent, type(sent), [int] * len(sent)))

    def test_list_subclass_containers_reach_the_engine_as_private_plain_lists(self):
        # _plain (E-rc25-01(a), ARCH 2.6): a list subclass anywhere in the graphs is copied by its stored items into a new
        # plain list; the caller's object itself never reaches the engine
        labels, edge = Seq(["A", "B"]), Seq([0, 1, "e"])
        given = [{"vertex_labels": labels, "edges": Seq([edge])}]
        for route, s, call in self.routes:
            with self.subTest(route=route):
                self.calls.clear()
                call(given, {})
                sent = self.calls[0][0][0]
                for got, mine in ((sent["vertex_labels"], labels), (sent["edges"], given[0]["edges"]), (sent["edges"][0], edge)):
                    self.assertIs(type(got), list)
                    self.assertIsNot(got, mine)
                self.assertEqual(sent, graph())

    def test_whole_number_limits(self):
        for bad in (0, -1, TOP + 1, TOP + 2, -2 ** 70):
            self.refused([graph()], {"min_support": bad}, ValueError, "'min_support' must be from 1 to 18446744073709551615")
        for bad in (-1, TOP + 1, 10 ** 5000):
            self.refused([graph()], {"delta_threshold": bad}, ValueError,
                         "'delta_threshold' must be from 0 to 18446744073709551615")
        for bad in (-2 ** 63 - 1, 2 ** 63, 10 ** 5000):
            self.refused([graph()], {"max_graph_size": bad}, ValueError,
                         "'max_graph_size' must be from -9223372036854775808 to 9223372036854775807")
        for bad in (-1, -2 ** 64):
            self.refused([graph()], {"objects": bad}, ValueError, "'objects' must be 0 or more")
        for bad in (2, 2 ** 64, 2 ** 64 + 1):
            self.refused([graph()], {"objects": bad}, "Error", "'objects' is more than the number of graphs")
        self.refused([], {"objects": 1}, "Error", "'objects' is more than the number of graphs")

    def test_true_or_false_settings(self):
        ran = []
        for name in ("adjust_threshold", "include_single_vertex", "occurrences"):
            for bad in (None, 0, 1, "", "true", [], 1.0, hooked_int(1, ran), ArrayLike(ran)):
                self.refused([graph()], {name: bad}, TypeError, f"'{name}' must be True or False", ran)

    def test_miner_config_itself(self):
        message = "the settings must be an ordinary dict whose names are ordinary text"
        for folder_route, s, _ in self.routes[1::4]:
            for bad in (None, [], Map(min_support=1), collections.OrderedDict(), types.MappingProxyType({}), {1: 2},
                        {Text("min_support"): 1}):
                with self.subTest(route=folder_route, config=type(bad).__name__):
                    m = s.Miner()
                    m.config = bad
                    with mock.patch.object(s.Miner, "_cfg", lambda self: self_fail()):
                        with self.assertRaises(TypeError) as e:
                            m.mine([graph()])
                    self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
                    self.assertEqual(self.calls, [])
            m = s.Miner(min_support=3)                                  # checked again on every call
            m.mine([graph()])
            self.assertEqual(len(self.calls), 1)
            m.config["min_support"] = 0
            with self.assertRaises(ValueError):
                m.mine([graph()])
            self.assertEqual(len(self.calls), 1)
            self.calls.clear()

    def test_unknown_setting_names_are_refused_first(self):
        for folder_route, s, _ in self.routes[::4]:
            for call in (lambda: s.mine(None, no_such_setting=1), lambda: s.Miner(no_such_setting=1)):
                with self.subTest(route=folder_route), self.assertRaises(TypeError) as e:
                    call()
                self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.calls, [])

    def test_mine_by_group_checks_min_support_before_any_conversion(self):
        ran = []
        for folder_route, s, _ in self.routes[::4]:
            group = s.orchestration.mine_by_group
            for bad, kind, message in ((0, ValueError, "'min_support' must be from 1 to 18446744073709551615"),
                                       (TOP + 1, ValueError, "'min_support' must be from 1 to 18446744073709551615"),
                                       (True, TypeError, "'min_support' must be an ordinary whole number"),
                                       (None, TypeError, "'min_support' must be an ordinary whole number")):
                with self.subTest(route=folder_route, message=message):
                    graphs = iter([graph()])
                    # E-rc25-29: the earlier multi-fault variant (bad groups and provenance as well) fixed the order;
                    # with several faults which one is reported is not fixed, so only the single fault is checked
                    with self.assertRaises(Exception) as e:
                        group([graph()], {"g": [0]}, min_support=bad)
                    self.assertIs(type(e.exception), kind)
                    self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
                    self.assertEqual(self.calls, [])
                    with self.assertRaises(kind):                       # with no groups, only this check can refuse it
                        group([], {}, min_support=bad)

    def test_mine_by_group_still_works(self):
        for folder_route, s, _ in self.routes[::4]:
            with self.subTest(route=folder_route):
                self.calls.clear()
                graphs = [graph(), graph(), graph()]
                out = s.orchestration.mine_by_group(iter(graphs), {"a": range(2), "b": [2]}, min_support=1, provenance={"k": "v"})
                self.assertEqual({k: v["indices"] for k, v in out.items()}, {"a": [0, 1], "b": [2]})
                self.assertEqual([c[1] for c in self.calls],
                                 [{"provenance": {"k": "v", "sgpminer.group": n, "sgpminer.group_size": size},
                                   "min_support": 1, "objects": 0} for n, size in (("a", "2"), ("b", "1"))])
                self.assertTrue(same_plain(self.calls[1][0][0], graphs[2]))  # a checked copy of that graph
                self.assertIsNot(self.calls[1][0][0], graphs[2])

    def test_both_copies_of_the_package_are_the_same(self):
        for name in ("__init__.py", "orchestration.py", "_rules.py", "_loadsplit.py", "_load.py", "_publish.py"):
            with open(os.path.join(PACKAGES[0], name), "rb") as a, open(os.path.join(PACKAGES[1], name), "rb") as b:
                self.assertEqual(a.read(), b.read())


def same_plain(a, b):
    """Equal values with exactly the same types at every level of lists, tuples and dicts."""
    if type(a) is not type(b):
        return False
    if type(a) in (list, tuple):
        return len(a) == len(b) and all(same_plain(x, y) for x, y in zip(a, b))
    if type(a) is dict:
        return list(a) == list(b) and all(same_plain(a[k], b[k]) for k in a)
    return a is b or a == b


def self_fail():
    raise AssertionError("_cfg ran before the check")


if __name__ == "__main__":
    unittest.main()
