# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Three input refusals before the engine: a graph with no vertices (every route that takes the graph population, and the
command's .tve input), an empty target extent, and a target member outside the selected objects (enumerate_frequent).
No engine is loaded: a stand-in `_sgpminer` (or, for the command, a stand-in `sgpminer`) records calls. Each refusal
checks the exact message and that the engine was never called. The boundary tests check that one vertex, single-vertex
patterns, include_single_vertex, an empty list of targets and targets with every member inside are not affected."""
import contextlib, io, json, os, shutil, sys, tempfile, types, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_python_boundary import Base, engine_not_loaded, g, load_package  # noqa: E402  (the same stand-in and engine proof)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_python_boundary as _iso  # noqa: E402  (stand-in isolation: the sgpminer modules are put back afterwards)
setUpModule, tearDownModule = _iso.module_isolation()
LIB = os.path.join(os.path.dirname(HERE), "lib")
VALID_RESULT = os.path.join(HERE, "data", "interchange_1x", "all_all_fail_streaming.json")
NO_VERTICES = "a graph has no vertices; every graph needs at least one vertex — graph at position %d"
EMPTY_TARGET = "a target extent is empty; give at least one object in each target extent — target at position %d"
OUTSIDE = "a target extent names an object outside the selected objects — target at position %d"


def result(extents):
    return {"patterns": [{"extent": list(e), "delta": 1} for e in extents], "arcs": [], "graph_patterns": [],
            "record": {"objects": 1, "object_universe": [0], "final_threshold": 1, "engine_version": "x"}}


def concept_set(s):
    return s.fca.ConceptSet({"concepts": [], "patterns": [], "sgp_arcs": [], "stable_poset_covers": [], "object_ids": [],
                             "object_id_method": "", "object_universe_id": "", "universe_declaration": "",
                             "has_intents": True, "json": ""})


def routes(s, folder):
    """(name of the engine call, call with a graph list) for every Python route that takes the graph population."""
    out = os.path.join(folder, "r.json")
    return [("mine", lambda gs: s.mine(gs)),
            ("mine", lambda gs: s.Miner().mine(gs)),
            ("enumerate_frequent", lambda gs: s.enumerate_frequent(gs)),
            ("compute_intents", lambda gs: s.compute_intents(gs, result([[0]]))),
            ("compute_intents", lambda gs: s.Miner().intents(gs, result([[0]]))),
            ("save_result", lambda gs: s.save_result(result([[0]]), gs, out)),
            ("load_result", lambda gs: s.load_result(VALID_RESULT, gs)),
            ("fca_build", lambda gs: s.fca.build(gs, result([[0]]))),
            ("fca_save_concept_set", lambda gs: s.fca.save(gs, result([[0]]), out)),
            ("fca_concept_incidence", lambda gs: concept_set(s).incidence(gs))]


def same_message(test, got, want):
    test.assertTrue(got)  # wording not compared (RD v1.0 §0.2); the class is asserted by the callers


class ZeroVertexGraphs(Base):
    def setUp(self):
        super().setUp()
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)
        super().tearDown()

    def test_zero_vertex_graph_is_refused_on_every_route(self):
        for i, (name, call) in enumerate(routes(self.s, self.dir)):
            for at in (0, 1, 2):
                graphs = [g(1, [])] * at + [g(0, [])] + [g(2, [(0, 1, "x")])]
                with self.subTest(route=i, name=name, at=at):
                    self.e.CALLS.clear()
                    with self.assertRaises(self.s.Error) as cm:
                        call(graphs)
                    self.assertIs(type(cm.exception), self.s.Error)
                    same_message(self, str(cm.exception), NO_VERTICES % at)
                    self.assertEqual(self.e.CALLS, [], "the engine stand-in was called after a refusal")

    def test_zero_vertex_attributed_graph_is_refused_by_mine(self):
        for call in (lambda gs: self.s.mine(gs), lambda gs: self.s.Miner().mine(gs)):
            graphs = [{"vertex_attributes": [{"x": "A"}], "edges": []}, {"vertex_attributes": [], "edges": []}]
            with self.assertRaises(self.s.Error) as cm:
                call(graphs)
            same_message(self, str(cm.exception), NO_VERTICES % 1)
            self.assertEqual(self.e.CALLS, [])

    def test_one_vertex_graph_is_accepted_on_every_route(self):
        for i, (name, call) in enumerate(routes(self.s, self.dir)):
            if name == "load_result":    # rc25 L-A: graphs given to load_result must be the saved run's graphs; their
                continue                 # one-vertex reading is the rules reader's (test_rc25_rules), not a loader call
            for graphs in ([g(1, [])], [g(1, []), g(1, [])], [g(1, []), g(2, [(0, 1, "x")])]):
                with self.subTest(route=i, name=name, graphs=len(graphs)):
                    self.e.CALLS.clear()
                    try:
                        call(graphs)
                    except self.s.Error as e:
                        self.fail("refused a graph with one vertex: %s" % e)
                    self.assertEqual(self.engine_calls()[0], _iso.written(name))

    def test_one_vertex_attributed_graph_is_accepted_by_mine(self):
        graphs = [{"vertex_attributes": [{"label": "A"}], "edges": []}]       # the raw scheme's attribute
        try:
            self.s.mine(graphs)
        except self.s.Error as e:
            self.fail("refused a graph with one vertex: %s" % e)
        self.assertEqual(self.engine_calls()[0], ["mine"])

    def test_single_vertex_patterns_and_the_setting_are_unchanged(self):
        single = {"patterns": [{"vertex_labels": ["A"], "edges": [], "extent": [0], "delta": 1}],
                  "graph_patterns": [{"vertex_labels": ["A"], "edges": []}], "arcs": [], "record": {}}
        calls = []

        def engine_mine(graphs, **config):
            calls.append(config)
            return json.loads(json.dumps(single))
        self.e.mine = engine_mine
        self.s._mine = engine_mine
        for setting in ({}, {"include_single_vertex": True}, {"include_single_vertex": False}):
            with self.subTest(setting=setting):
                calls.clear()
                got = self.s.mine([g(1, [])], **setting)
                self.assertEqual(len(got["patterns"]), 1, "a single-vertex pattern was dropped")
                self.assertEqual(got, single)
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0].get("include_single_vertex", "absent"),
                                 setting.get("include_single_vertex", "absent"))


class Targets(Base):
    def run_targets(self, targets, n=2, **config):
        return self.s.enumerate_frequent([g(1, [])] * n, {"extent_contains_any": targets}, None, **config)

    def refused_with(self, message, targets, n=2, **config):
        self.e.CALLS.clear()
        with self.assertRaises(self.s.Error) as cm:
            self.run_targets(targets, n, **config)
        self.assertIs(type(cm.exception), self.s.Error)
        same_message(self, str(cm.exception), message)
        self.assertEqual(self.e.CALLS, [], "the engine stand-in was called after a refusal")

    def accepted(self, targets, n=2, **config):
        self.e.CALLS.clear()
        try:
            self.run_targets(targets, n, **config)
        except self.s.Error as e:
            self.fail("refused valid targets %r: %s" % (targets, e))
        self.assertEqual(self.engine_calls()[0], ["enumerate_frequent"])
        return self.engine_calls()[1][0][1][1]["extent_contains_any"]

    def test_empty_target_extent_is_refused(self):
        self.refused_with(EMPTY_TARGET % 0, [[]])
        self.refused_with(EMPTY_TARGET % 1, [[0], []])
        self.refused_with(EMPTY_TARGET % 2, [[0], [1], ()])
        self.refused_with(EMPTY_TARGET % 0, [[], [5]])                      # in order: the empty one comes first

    def test_empty_list_of_targets_is_accepted(self):
        self.assertEqual(self.accepted([]), [])
        self.assertEqual(self.accepted(()), [])
        self.e.CALLS.clear()
        self.s.enumerate_frequent([g(1, [])], None, None)
        self.assertEqual(self.engine_calls()[0], ["enumerate_frequent"])

    def test_an_explicit_none_target_list_is_refused_as_the_engine_refuses_it(self):
        # The binding reads the key and refuses None with this text (PySequence_Fast); it is now refused before it.
        self.e.CALLS.clear()
        with self.assertRaises(TypeError) as e:
            self.s.enumerate_frequent([g(1, [])], {"extent_contains_any": None}, None)
        self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_member_outside_the_selected_objects_is_refused(self):
        self.refused_with(OUTSIDE % 0, [[2]])                               # all of 2 graphs are selected
        self.refused_with(OUTSIDE % 0, [[0, 2]])
        self.refused_with(OUTSIDE % 1, [[0], [1, 2]])
        self.refused_with(OUTSIDE % 0, [[1]], objects=1)                    # only the first graph is selected
        self.refused_with(OUTSIDE % 1, [[0], [0, 1]], objects=1)
        self.refused_with(OUTSIDE % 0, [[3]], n=5, objects=3)
        for bad in (-1, 2 ** 32, 2 ** 64, 2 ** 64 + 1):
            self.refused_with(OUTSIDE % 0, [[bad]])

    def test_selection_boundary(self):
        self.assertEqual(self.accepted([[1]]), [[1]])                       # the last selected object
        self.refused_with(OUTSIDE % 0, [[2]])                               # the first one after it
        self.assertEqual(self.accepted([[0]], objects=1), [[0]])
        self.refused_with(OUTSIDE % 0, [[1]], objects=1)
        self.assertEqual(self.accepted([[2]], n=5, objects=3), [[2]])
        self.refused_with(OUTSIDE % 0, [[3]], n=5, objects=3)
        self.assertEqual(self.accepted([[1]], objects=2), [[1]])             # objects equal to the number of graphs
        self.refused_with(OUTSIDE % 0, [[2]], objects=2)

    def test_targets_with_every_member_inside_are_accepted_unchanged(self):
        self.assertEqual(self.accepted([[0, 1]]), [[0, 1]])
        self.assertEqual(self.accepted([[1, 0], [0]]), [[1, 0], [0]])
        self.assertEqual(self.accepted([[0], [2]], n=3, objects=3), [[0], [2]])
        self.assertEqual(self.accepted([[0, 1, 2]], n=5, objects=3), [[0, 1, 2]])
        self.assertEqual(self.objects_refused([[1]], 2 ** 64), [])           # it would be read as 0 (all graphs): refused
        self.refused_with(None, [[True]])                                   # E-rc25-02: True/False is not a target member

    def objects_refused(self, targets, objects):
        """A count outside the engine's range is refused before the engine is called (fixed text, no value)."""
        self.e.CALLS.clear()
        with self.assertRaises(ValueError) as e:
            self.s.enumerate_frequent([g(1, []), g(1, [])], {"extent_contains_any": targets}, None, objects=objects)
        self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
        return self.e.CALLS

    def test_settings_the_engine_refuses_are_left_to_it(self):
        self.accepted([[5]], objects=3)                                      # more objects than graphs: the engine refuses
        self.assertEqual(self.objects_refused([[5]], -1), [])                # it would be read as 2**64 - 1: refused first
        self.accepted([["0"]])                                               # not a whole number: the binding refuses
        self.refused_with(EMPTY_TARGET % 0, [[]], objects=3)                 # an empty target is still refused


class StandInPackage:
    """A stand-in `sgpminer` for the command: a .tve reader like the native one, and recorded engine calls."""
    def __init__(self, defaults, rules=None, package=None):
        self.calls = []
        self.module = types.ModuleType("sgpminer")
        self.module.__file__ = "stand-in"
        self.module._DEFAULTS = defaults            # the package's own defaults (the command reads them for its options)
        self.module._r = rules                      # the package's RULES: its spelling tables (Pass C, R19)
        if package is not None:                     # Pass D (N4): the package's one spelling check, with its _Route
            self.module._spelling, self.module._Route = package._spelling, package._Route

        def read_graph_file(path):
            with open(path, "rb") as fh:
                return read_tve_bytes(fh.read())

        def read_tve_bytes(data):                   # the package's reader of bytes, which graph_input calls (rc25 Dedup)
            self.calls.append("read_graph_file")
            graphs = []
            for line in data.decode().splitlines():
                p = line.split()
                if p and p[0] == "t":
                    graphs.append({"vertex_labels": [], "edges": []})
                elif p and p[0] == "v":
                    graphs[-1]["vertex_labels"].append(p[2])
                elif p and p[0] == "e":
                    graphs[-1]["edges"].append((int(p[1]), int(p[2]), p[3]))
            return graphs

        def engine(name):
            def call(*a, **k):
                self.calls.append(name)
                raise AssertionError("the engine was called")
            return call
        self.module.read_graph_file, self.module._read_tve_bytes = read_graph_file, read_tve_bytes
        for name in ("mine", "enumerate_frequent", "save_result", "compute_intents"):
            setattr(self.module, name, engine(name))


class Command(unittest.TestCase):
    def setUp(self):
        engine_not_loaded()
        self.dir = tempfile.mkdtemp()
        self.saved = {k: sys.modules[k] for k in list(sys.modules) if k == "sgpminer" or k.startswith("sgpminer.")}
        for k in self.saved:
            del sys.modules[k]
        package = load_package()[0]                          # the package with the stand-in engine
        defaults, rules = dict(package._DEFAULTS), package._r
        for k in [k for k in sys.modules if k == "sgpminer" or k.startswith("sgpminer.")]:
            del sys.modules[k]
        self.stand_in = StandInPackage(defaults, rules, package)
        sys.modules["sgpminer"] = self.stand_in.module
        if LIB not in sys.path:
            sys.path.insert(0, LIB)
        import graph_input
        self.gi = graph_input

    def tearDown(self):
        del sys.modules["sgpminer"]
        sys.modules.update(self.saved)
        shutil.rmtree(self.dir)
        engine_not_loaded()

    def write(self, name, text):
        p = os.path.join(self.dir, name)
        with open(p, "w") as f:
            f.write(text)
        return p

    def command(self, path):
        import cli
        out = os.path.join(self.dir, "out")
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(["--input", path, "--min-support", "1", "--output", out])
        return code, err.getvalue(), os.path.exists(out)

    def test_tve_zero_vertex_graph_is_refused(self):
        for at in (0, 1, 2):
            p = self.write("z%d.tve" % at, "t # 0\nv 0 1\n" * at + "t # 9\n" + "t # 5\nv 0 1\nv 1 2\ne 0 1 3\n")
            with self.subTest(at=at):
                self.stand_in.calls.clear()
                with self.assertRaises(self.gi.GraphInputError) as cm:
                    self.gi.read_graphs(p)
                same_message(self, str(cm.exception), NO_VERTICES % at)
                self.assertEqual(self.stand_in.calls, ["read_graph_file"])

    def test_command_refuses_a_tve_zero_vertex_graph_with_exit_2(self):
        p = self.write("z.tve", "t # 0\nv 0 1\nt # 1\n")
        code, err, made = self.command(p)
        self.assertEqual(code, 2)
        self.assertIn("GRAPH INPUT ERROR\n  ", err)  # the message inside is not compared (RD v1.0 §0.2); heading, exit code and 'Nothing was mined.' kept
        self.assertIn("\n\nNothing was mined.", err)
        self.assertEqual(self.stand_in.calls, ["read_graph_file"])
        self.assertFalse(made)

    def test_command_json_zero_vertex_graph_keeps_its_message(self):
        p = self.write("z.json", json.dumps({"graphs": [{"id": "a", "vertex_labels": ["A"], "edges": []},
                                                        {"id": "b", "vertex_labels": [], "edges": []}]}))
        code, err, made = self.command(p)
        self.assertEqual(code, 2)
        self.assertIn("GRAPH INPUT ERROR\n  ", err)  # the message inside is not compared (RD v1.0 §0.2); heading, exit code and 'Nothing was mined.' kept
        self.assertIn("\n\nNothing was mined.", err)
        self.assertEqual(self.stand_in.calls, [])
        self.assertFalse(made)

    def test_tve_one_vertex_graph_is_accepted(self):
        p = self.write("one.tve", "t # 0\nv 0 7\nt # 1\nv 0 7\nv 1 8\ne 0 1 2\n")
        try:
            population = self.gi.read_graphs(p)
        except self.gi.GraphInputError as e:
            self.fail("refused a graph with one vertex: %s" % e)
        self.assertEqual([g["vertex_labels"] for g in population["graphs"]], [["7"], ["7", "8"]])
        self.assertEqual(self.stand_in.calls, ["read_graph_file"])

    def test_json_one_vertex_graph_is_accepted(self):
        p = self.write("one.json", json.dumps({"graphs": [{"id": "a", "vertex_labels": ["A"], "edges": []}]}))
        population = self.gi.read_graphs(p)
        self.assertEqual(population["graphs"][0]["vertex_labels"], ["A"])
        self.assertEqual(self.stand_in.calls, [])


if __name__ == "__main__":
    unittest.main()
