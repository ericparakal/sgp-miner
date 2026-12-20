# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""More Python-boundary checks (stand-in engine; no compiled engine is loaded): label schemes, attributes and vertex
sources before mining; settings that are not text; checked copies in grouped mining; the facade's occurrence limit;
declared universes in either order; first-graphs selections on the intent route; the private folder handed to the
engine; and the memory-saving writer's consistency checks, object selection, staging and cleanup. Each refusal happens
before any stand-in call, with fixed text; valid calls reach the stand-in as before."""
import importlib
import gzip, json, os, re, shutil, sys, tempfile, unittest, warnings
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
from test_python_boundary import Base  # noqa: E402
from test_python_boundary import gp_id as PB_ID  # noqa: E402  (a valid pattern id for a graph)
import test_python_boundary as _iso  # noqa: E402
import test_command_checks as HARNESS  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

NAME = "'label_scheme': 'name' must be letters, digits, '_' or '-'"
EMPTY = "'label_scheme': 'vertex_attributes' must not be empty"
VERTEX = "graph 1: a vertex has no value for an attribute of the label scheme"
EDGE = "graph 0: an edge has no value for an attribute of the label scheme"
SOURCES = "graph 0: 'vertex_sources' must be empty or have one entry per vertex"
REACHED = "reached the engine"
NOTE = "a temporary private copy could not be removed"


def edge_graph():
    return {"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}


def attributed(*labels, edge=True):
    g = {"vertex_attributes": [{"element": x} for x in labels], "edges": []}
    if edge and len(labels) > 1:
        g["edges"].append([0, 1, {"order": "1"}])
    return g


def result(universe, extents, objects=None):
    return {"record": {"objects": len(universe) if objects is None else objects, "object_universe": list(universe),
                       "final_threshold": 1, "engine_version": "x"},
            "patterns": [{"extent": list(e), "delta": 1} for e in extents], "arcs": [], "graph_patterns": []}


class Schemes(Base):
    SCHEME = {"name": "element", "vertex_attributes": ["element"], "edge_attributes": ["order"]}

    def refused_by(self, error, message, graphs, **config):
        self.e.CALLS.clear()
        for call in (lambda: self.s.mine(graphs, **config), lambda: self.s.Miner(**config).mine(graphs)):
            with self.assertRaises(error) as cm:
                call()
            self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [], REACHED)

    def test_scheme_name_refused_before_the_engine(self):
        for bad in ("", "has space", "dot.name", "a/b", "café"):
            with self.subTest(name=bad):
                self.refused_by(self.s.Error, NAME, [attributed("C", "N")], label_scheme=dict(self.SCHEME, name=bad))

    def test_empty_vertex_attributes_refused_before_the_engine(self):
        self.refused_by(self.s.Error, EMPTY, [attributed("C", "N")], label_scheme=dict(self.SCHEME, vertex_attributes=[]))

    def test_missing_attributes_refused_before_the_engine(self):
        graphs = [attributed("C", "N"), {"vertex_attributes": [{"element": "C"}, {"other": "N"}], "edges": []}]
        self.refused_by(self.s.Error, VERTEX, graphs, label_scheme=self.SCHEME)
        graphs = [{"vertex_attributes": [{"element": "C"}, {"element": "N"}], "edges": [[0, 1, {"kind": "1"}]]}]
        self.refused_by(self.s.Error, EDGE, graphs, label_scheme=self.SCHEME)
        raw_missing = [{"vertex_attributes": [{"element": "C"}], "edges": []}]          # no scheme: the raw scheme's 'label'
        self.refused_by(self.s.Error, "graph 0: a vertex has no value for an attribute of the label scheme", raw_missing)

    def test_vertex_sources_of_the_wrong_length_refused_before_the_engine(self):
        self.refused_by(self.s.Error, SOURCES, [dict(edge_graph(), vertex_sources=["s0"])])
        self.refused_by(self.s.Error, SOURCES, [dict(attributed("C", "N"), vertex_sources=["a", "b", "c"])],
                        label_scheme=self.SCHEME)

    def test_valid_schemes_and_sources_reach_the_engine_unchanged(self):
        cases = [([attributed("C", "N")], {"label_scheme": self.SCHEME}),
                 ([attributed("C", "N", edge=False)], {"label_scheme": {"name": "el_1-x", "vertex_attributes": ["element"]}}),
                 ([{"vertex_attributes": [{"label": "C"}, {"label": "N"}], "edges": [[0, 1, {"label": "1"}]]}], {}),
                 ([dict(edge_graph(), vertex_sources=["s0", "s1"])], {}),
                 ([dict(edge_graph(), vertex_sources=[])], {})]
        for graphs, config in cases:
            with self.subTest(config=config):
                self.e.CALLS.clear()
                self.s.mine(graphs, **config)
                self.assertEqual(self.engine_calls()[0], ["mine"])
                self.assertEqual(self.engine_calls()[1][0][1][0], graphs)


class Spellings(Base):
    class Shown:
        def __repr__(self):
            raise AssertionError("the value's own display code ran")
        __str__ = __repr__

    def routes(self, **config):
        g = [edge_graph(), edge_graph()]
        r = result([0, 1], [[0, 1]])
        return {"mine": lambda: self.s.mine(g, **config),
                "Miner.mine": lambda: self.s.Miner(**config).mine(g),
                "save_result": lambda: self.s.save_result(r, g, os.path.join(tempfile.gettempdir(), "never.json"), **config),
                "compute_intents": lambda: self.s.compute_intents(g, r, **config),
                "Miner.intents": lambda: self.s.Miner(**config).intents(g, r),
                "enumerate_frequent": lambda: self.s.enumerate_frequent(g, None, None, **config),
                "fca.build": lambda: self.s.fca.build(g, r, True, **config)}

    def test_settings_that_are_not_text_are_refused_without_showing_them(self):
        for name in ("support_universe", "tie_rule"):
            for bad in (self.Shown(), None, 1, b"scientific"):
                for route, call in self.routes(**{name: bad}).items():
                    with self.subTest(name=name, bad=type(bad).__name__, route=route):
                        self.e.CALLS.clear()
                        with self.assertRaises(TypeError) as cm:
                            call()
                        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                        self.assertEqual(self.e.CALLS, [], REACHED)

    def test_text_and_text_subclasses_pass_as_before(self):
        class Text(str):
            pass
        for value in ("all", Text("scientific")):
            for route, call in self.routes(support_universe=value, tie_rule=Text("evict-all")).items():
                with self.subTest(route=route):
                    self.e.CALLS.clear()
                    call()
                    self.assertEqual(len(self.engine_calls()[0]), 1)


class Groups(Base):
    def test_a_change_after_the_check_does_not_reach_the_engine(self):
        graphs = [edge_graph(), edge_graph(), edge_graph()]
        seen = []

        def mine(gs, **config):
            seen.append(json.loads(json.dumps(gs)))
            graphs[2]["edges"].append([0, 1, "changed"])            # the caller changes its input during mining
            graphs[2]["vertex_labels"].append("Z")
            return ("called", "mine")
        with mock.patch.object(self.s, "_mine", mine):
            self.s.orchestration.mine_by_group(graphs, {"a": [0], "b": [2]})
        self.assertEqual(seen[1], [edge_graph()], "changed input reached the engine")

    def test_settings_are_checked_when_there_are_no_groups(self):
        for config, error in (({"delta_threshold": "5"}, TypeError), ({"support_universe": 1}, TypeError),
                              ({"label_scheme": {"name": "bad name", "vertex_attributes": ["x"]}}, self.s.Error),
                              ({"min_support": 0}, ValueError)):
            with self.subTest(config=config):
                with self.assertRaises(error):
                    self.s.orchestration.mine_by_group([edge_graph()], {}, **config)
        self.assertEqual(self.s.orchestration.mine_by_group([edge_graph()], {}, objects=5), {})
        self.assertEqual(self.e.CALLS, [])

    def test_valid_groups_reach_the_engine_with_equal_values(self):
        graphs = [edge_graph(), {"vertex_labels": ["C"], "edges": []}, edge_graph()]
        out = self.s.orchestration.mine_by_group(graphs, {"a": [1, 0], "b": (2,)}, provenance={"k": "v"}, min_support=1)
        self.assertEqual({k: v["indices"] for k, v in out.items()}, {"a": [1, 0], "b": [2]})
        calls = [(c[1][0], c[2]["provenance"], c[2]["min_support"]) for c in self.e.CALLS]
        self.assertEqual(calls, [([graphs[1], graphs[0]], {"k": "v", "sgpminer.group": "a", "sgpminer.group_size": "2"}, 1),
                                 ([graphs[2]], {"k": "v", "sgpminer.group": "b", "sgpminer.group_size": "1"}, 1)])


class Snapshots(Base):
    def test_provenance_is_passed_as_a_copy_on_the_save_intent_and_fca_routes(self):
        g, r, prov = [edge_graph(), edge_graph()], result([0, 1], [[0, 1]]), {"k": "v"}
        for name, call in (("save_result", lambda: self.s.save_result(r, g, "x.json", provenance=prov)),
                           ("compute_intents", lambda: self.s.compute_intents(g, r, provenance=prov)),
                           ("fca_build", lambda: self.s.fca.build(g, r, True, provenance=prov))):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                call()
                passed = self.e.CALLS[-1][2]["provenance"]
                self.assertEqual(passed, prov)
                self.assertIsNot(passed, prov)


class DeclaredUniverse(Base):
    def test_a_descending_range_of_the_first_graphs_is_accepted(self):
        pop = [{"vertex_labels": ["A"], "edges": [], "extent": [1]}]
        for declared in (range(1, -1, -1), range(2), [1, 0], (0, 1)):
            with self.subTest(declared=declared):
                self.e.CALLS.clear()
                try:
                    self.s.fca.full_lattice(pop, 2, 0, object_universe=declared)
                except self.s.Error:
                    self.fail("descending range refused")
                self.assertEqual(self.engine_calls()[0], ["fca_full_lattice"])
        for declared in (range(2, 0, -1), range(0, 4, 2), range(1, 3)):
            with self.subTest(declared=declared):
                with self.assertRaises(self.s.Error):
                    self.s.fca.full_lattice(pop, 2, 0, object_universe=declared)


class IntentSelection(Base):
    def test_a_first_graphs_universe_is_passed_as_objects(self):
        g = [edge_graph(), edge_graph(), edge_graph()]
        r = result([0, 1], [[0, 1]])
        for universe in ([0, 1], (1, 0), range(2), range(1, -1, -1)):
            for route in ("compute_intents", "Miner.intents"):
                with self.subTest(universe=universe, route=route):
                    self.e.CALLS.clear()
                    if route == "compute_intents":
                        self.s.compute_intents(g, r, object_universe=universe)
                    else:
                        self.s.Miner(object_universe=universe).intents(g, r)
                    config = self.engine_calls()[1][0][2]
                    self.assertNotIn("object_universe", config, "object_universe reached the intent route")
                    self.assertEqual(config["objects"], 2)

    def test_other_selections_are_passed_or_refused_as_before(self):
        g = [edge_graph(), edge_graph(), edge_graph()]
        r = result([0, 1], [[0, 1]])
        self.s.compute_intents(g, r, objects=2, object_universe=[0, 1])           # both given: left to the engine
        self.assertEqual(self.engine_calls()[1][0][2]["object_universe"], [0, 1])
        self.e.CALLS.clear()
        self.s.compute_intents(g, r, objects=2)
        self.assertEqual(self.engine_calls()[1][0][2], {"objects": 2})
        with self.assertRaises(self.s.Error):
            self.s.compute_intents(g, r, object_universe=[1, 2])


class PrivateFolder(unittest.TestCase):
    def setUp(self):
        _iso.engine_not_loaded()
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.tmp = os.path.join(self.top, "tmp")
        os.mkdir(self.tmp)
        before, tempfile.tempdir = tempfile.tempdir, self.tmp
        self.addCleanup(setattr, tempfile, "tempdir", before)
        self.s, self.e = _iso.load_package()

    def test_the_engine_gets_the_held_folders_path(self):
        seen = {}

        def call(path):
            folder = os.path.realpath(os.path.dirname(path))
            os.rename(folder, folder + ".moved")                  # the private folder's name now leads elsewhere
            os.mkdir(folder)
            try:
                with open(path, "rb") as fh:
                    seen["data"] = fh.read()
            except OSError:
                seen["data"] = None
            os.rmdir(folder)
            return "ok"
        with warnings.catch_warnings(record=True):
            warnings.simplefilter("always")
            self.assertEqual(importlib.import_module(self.s.__name__ + "._load")._private_copy("x.json", lambda out: out.write(b"abc"), call, "p-"), "ok")
        self.assertEqual(seen["data"], b"abc", "not the held folder")

        for name in os.listdir(self.tmp):
            if name.startswith("p-"):
                os.rmdir(os.path.join(self.tmp, name))


class Writer(unittest.TestCase):
    GRAPHS = [{"vertex_labels": ["A"], "edges": []}, {"vertex_labels": ["A"], "edges": []}, {"vertex_labels": ["A"], "edges": []}]

    def setUp(self):
        HARNESS.no_engine()
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)

    def mined(self, universe, extents, objects=None, gp=()):
        r = HARNESS.tiny_result()
        r["record"].update(input_graphs=3, objects=len(universe) if objects is None else objects, object_universe=list(universe))
        r["patterns"] = [{"extent": list(e), "delta": 1} for e in extents]
        r["graph_patterns"] = [{"id": PB_ID({"vertex_labels": ["A"], "edges": []}), "vertex_labels": ["A"], "edges": [], "extent": list(e),
                                "occurrences": []} for e in gp]
        return r

    def save(self, mined, name, exclusive=False, dir_fd=None, **config):
        import streaming_interchange as si
        path = os.path.join(self.d, name)
        with mock.patch.dict(sys.modules, {"sgpminer": HARNESS.stand_in_engine()}):
            if dir_fd is None:
                si.save_result_streaming(mined, self.GRAPHS, path, label_scheme=HARNESS.RAW, exclusive=exclusive,
                                         **dict(HARNESS.CFG, **config))
            else:
                si._save_streaming(si._streaming_request(mined, self.GRAPHS, dict(HARNESS.CFG, **config), HARNESS.RAW, True, path=path), exclusive, None, dir_fd)
        return path

    def test_an_inconsistent_result_is_refused_before_publication(self):
        import streaming_interchange as si
        cases = ((self.mined([0, 1], [[2]]), "a pattern's extent has a member that is not in the object universe"),
                 (self.mined([0, 1], [[0]], gp=[[0, 2]]), "a graph pattern's extent has a member that is not in the object universe"),
                 (self.mined([0, 1], [[0]], objects=3), "the record's object count does not match its object universe"),
                 (self.mined([0, 3], [[0]]), "the object universe has a position that is not a graph"))
        for i, (mined, message) in enumerate(cases):
            for name in ("r%d.json" % i, "r%d.json.gz" % i):
                with self.subTest(case=i, name=name):
                    with self.assertRaises(si.InterchangeError) as cm:
                        self.save(mined, name)
                    self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                    self.assertFalse(os.path.exists(os.path.join(self.d, name)), "an inconsistent result was published")
        self.assertEqual(os.listdir(self.d), [], "a staged file was left")

    def doc(self, path):
        with open(path, "rb") as fh:
            raw = fh.read()
        return json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)

    def test_the_object_selection_follows_the_engine_writer(self):
        import streaming_interchange as si
        for universe, objects, expected in (([0, 1], None, (2, [])), ([1, 2], None, (0, [1, 2])),
                                            ([0, 1, 2], None, (3, [])), ([2, 0], None, (0, [2, 0]))):
            with self.subTest(universe=universe):
                extents = [[universe[0]]]
                for config in ({}, {"object_universe": list(universe)}, {"objects": len(universe)}):
                    if "objects" in config and universe != list(range(len(universe))):
                        # rc23 (E35): a given selection that is not the record's is refused, never used or ignored
                        with self.assertRaises(si.InterchangeError) as cm:
                            self.save(self.mined(universe, extents, objects), "s.json", **config)
                        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                        self.assertFalse(os.path.exists(os.path.join(self.d, "s.json")))
                        continue
                    p = self.save(self.mined(universe, extents, objects), "s.json", **config)
                    mp = self.doc(p)["mining_parameters"]
                    self.assertEqual((mp["objects"], mp["object_universe"]), expected,
                                     "object selection differs from the engine writer")
                    os.unlink(p)

    def test_publication_follows_the_held_folder(self):
        out = os.path.join(self.d, "out")
        os.mkdir(out)
        fd = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.rename(out, out + ".held")                          # the name now leads to another folder
            os.mkdir(out)
            self.save(self.mined([0, 1], [[0]]), os.path.join("out", "r.json.gz"), exclusive=True, dir_fd=fd)
        finally:
            os.close(fd)
        self.assertEqual(os.listdir(out + ".held"), ["r.json.gz"], "not written into the held folder")
        self.assertEqual(os.listdir(out), [])

    def test_a_failed_save_leaves_no_staged_file(self):
        for name, fail, exclusive in (("a.json.gz", "os.fsync", True), ("b.json", "os.fsync", False),
                                      ("c.json.gz", "os.link", False)):    # Pass N (E-rc25-41): the bound link
            with self.subTest(name=name, fail=fail):
                before = set(os.listdir(self.d))
                with mock.patch(fail, side_effect=OSError(5, "stand-in failure")):
                    with self.assertRaises(OSError):
                        self.save(self.mined([0, 1], [[0]]), name, exclusive=exclusive)
                after = set(os.listdir(self.d))      # the whole directory delta of this save
                self.assertEqual(sorted(before - after), [], "an entry was removed")
                left = sorted(after - before)        # rc25, E-rc25-23: the exclusive staging file is removed too
                self.assertEqual(left, [], "a staged file or another entry was left")

    def test_valid_results_are_written_and_published_as_before(self):
        for name in ("v.json", "v.json.gz"):
            p = self.save(self.mined([0, 1], [[0, 1]]), name, exclusive=True)
            self.assertEqual(self.doc(p)["universe"]["object_universe"], [0, 1])
        self.assertEqual(sorted(os.listdir(self.d)), ["v.json", "v.json.gz"])


if __name__ == "__main__":
    unittest.main()
