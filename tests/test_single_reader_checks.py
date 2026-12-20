# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The save routes read their caller's input ONCE (docs/MANUAL.md, "Supported input types"): the value that is checked is
the value that is compared, passed to the writer and saved. Targeted cases for the reader of the result, the settings
snapshot, the graph snapshot of attributed graphs, the identity rechecks, provenance and measurements, and RUN_ME.sh's log
folder.

NO COMPILED ENGINE IS LOADED HERE: the engine package runs from a private copy with the stand-in `_sgpminer` of
test_save_contract_matrix (every compiled call is recorded; a writer call stops the save where the compiled writer would
write). The RUN_ME.sh case runs one line of the script's own text with shell builtins only, never the script."""
import copy, os, re, shutil, subprocess, sys, tempfile, types, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import save_contract_matrix_support as M  # noqa: E402
import test_save_contract_matrix as X  # noqa: E402
from test_python_boundary import gp_id as PB_ID  # noqa: E402  (a valid pattern id for a graph)


def setUpModule():
    X.setUpModule()


def tearDownModule():
    X.tearDownModule()


class Lying(int):
    """A whole number whose own conversion gives another value (its stored value is what is read)."""
    def __int__(self):
        return int.__int__(self) + 6

    __index__ = __int__

    def __str__(self):
        return str(int.__int__(self) + 6)

    __repr__ = __str__


class TextSub(str):
    """An honest text subclass (E-rc25-28: the earlier lying __str__/encode version is out of scope)."""


class Case(unittest.TestCase):
    def setUp(self):
        X.engine_not_loaded()
        self.env = X._SAVED["env"]
        self.sg, self.S, self.e = self.env.sg, self.env.S, self.env.e
        self.e.CALLS.clear()
        self.fx = M.fixture()
        self.dir = tempfile.mkdtemp(prefix="sgp_single_reader_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def tearDown(self):
        X.engine_not_loaded()

    def inputs(self, loaded=False):
        base = self.fx["sources"]
        return (copy.deepcopy(base["loaded" if loaded else "mined"]), copy.deepcopy(base["graphs"]),
                copy.deepcopy(self.fx["settings"]))

    def folder(self):
        d = tempfile.mkdtemp(dir=self.dir)
        with open(os.path.join(d, "saved.json"), "w", encoding="utf-8") as fh:
            fh.write(self.fx["sources"]["saved_text"])
        return d

    def run_route(self, route, result, graphs, settings):
        """('reached', what the writer received) or ('refused', class name, text)."""
        spy = []
        self.e.CALLS.clear()
        try:
            X.run_route(self.env, route, result, graphs, settings, self.folder(), False, spy=spy)
        except self.e.Reached:
            if route in ("R1", "R2", "R3"):
                _w, req = spy[-1]                         # the save request the document is built from
                return ("reached", req.result, req.graphs, req.settings, req.scheme, req)
            name, args, kw = self.e.CALLS[-1]
            r, G = (args[0], args[1]) if name == "save_result" else (args[1], args[0])
            return ("reached", r, G, kw, None, None)
        except Exception as ex:                       # noqa: BLE001 (class and text compared by the tests)
            return ("refused", type(ex).__name__, str(ex))
        if route == "L2":
            return ("returned", [c[0] for c in self.e.CALLS])
        return ("not reached",)

    def refused(self, out, text):
        self.assertEqual(out[0], "refused", out[:3])
        # wording not compared (RD v1.0 §0.2): the refusal must be one of the routes' documented classes
        self.assertIn(out[1], ("Error", "InterchangeError", "ValueError", "TypeError", "KeyError"), out[:3])


class ResultReader(Case):
    def test_a_mapping_in_a_sequence_field_is_never_read(self):
        """MA1: a registered mapping where a list is expected is refused by its type; its items() is never called."""
        for route in ("R1", "R4", "R7", "R8"):
            with self.subTest(route=route):
                result, graphs, settings = self.inputs()
                counter = M.Counter()
                result["patterns"] = M.counting_mapping(counter, {0: result["patterns"][0]})
                self.refused(self.run_route(route, result, graphs, settings),
                             "a result or graph part is not a supported type: '{}' must be a list or tuple".format("patterns"))
                self.assertEqual(counter.calls, 0)
                self.assertEqual(self.e.CALLS, [])

    def test_a_list_in_a_dict_field_is_never_traversed(self):
        for route in ("R1", "R4", "R7"):
            with self.subTest(route=route):
                result, graphs, settings = self.inputs()
                counter = M.Counter()
                result["patterns"][0] = [M.counting_mapping(counter, {"extent": [0], "delta": 1})]
                out = self.run_route(route, result, graphs, settings)
                self.assertEqual(out[0], "refused")
                self.assertEqual(counter.calls, 0)

    def test_a_dict_row_with_any_other_key_is_refused_on_both_writers(self):
        """MA2: the exact key set of a dict occurrence row is kept by the reader: a non-text extra key is refused too.
        rc25 Pass M (E-rc25-10): fca.save (R8) reads the rows of a loaded result only (its recheck): it refuses them there
        and accepts them, unread and not passed on, in a mined result."""
        for extra in (7, "extra", ("t",)):
            for route in ("R1", "R4", "R7", "R8", "R8 loaded"):
                with self.subTest(extra=extra, route=route):
                    result, graphs, settings = self.inputs(loaded=route == "R8 loaded")
                    route = route.split()[0] if route == "R8 loaded" else route
                    gp, row = self.fx["sources"]["gp"], self.fx["sources"]["row"]
                    g, hv = result["graph_patterns"][gp]["occurrences"][row]
                    srcs = graphs[g]["vertex_sources"]
                    d = {"graph": g, "host_vertex": list(hv), "host_source": [srcs[v] for v in hv]}
                    d[extra] = 1
                    result["graph_patterns"][gp]["occurrences"][row] = d
                    out = self.run_route(route, result, graphs, settings)
                    if route == "R8" and "object_stable_ids" not in result:
                        self.assertEqual(out[0], "reached", out[:3])
                        self.assertFalse([x for x in out[1]["graph_patterns"] if "occurrences" in x])
                        continue
                    self.refused(out, "an occurrence row must be a pair or a dict with exactly the keys 'graph', 'host_vertex' and 'host_source'")

    def test_e_rc25_10_fca_save_reads_the_rows_of_a_loaded_result_only(self):
        """rc25 Pass M (E-rc25-10, option (a)): fca.save never passes the occurrence rows to its writer.
        A loaded result's recheck still reads them as before (shape, whole positions, ranges, a dict row's sources and
        the saved sources; not one-to-one or embedding); a mined result's rows are not read."""
        gp, row = self.fx["sources"]["gp"], self.fx["sources"]["row"]

        def edits(r, graphs):
            d = r["graph_patterns"][gp]
            g, hv = d["occurrences"][row]
            n = len(graphs[g]["vertex_labels"])
            return {"outside the graphs": lambda: d["occurrences"].__setitem__(row, [len(graphs), list(hv)]),
                    "outside its graph": lambda: d["occurrences"].__setitem__(row, [g, [n] + list(hv)[1:]]),
                    "True position": lambda: d["occurrences"].__setitem__(row, [True, list(hv)]),
                    "not a pair": lambda: d["occurrences"].__setitem__(row, [g]),
                    "not a list": lambda: d.__setitem__("occurrences", 5),
                    "saved sources differ": lambda: d.__setitem__("occurrence_sources",
                                                                  [["zz"] * len(x[1]) for x in d["occurrences"]])}
        for loaded in (False, True):
            result, graphs, _s = self.inputs(loaded)
            for name in edits(result, graphs):
                with self.subTest(loaded=loaded, row=name):
                    result, graphs, settings = self.inputs(loaded)
                    edits(result, graphs)[name]()
                    out = self.run_route("R8", result, graphs, settings)
                    if loaded:
                        self.refused(out, "")
                    else:
                        self.assertEqual(out[0], "reached", out[:3])
                        self.assertFalse([x for x in out[1]["graph_patterns"] if "occurrences" in x])
        for loaded in (False, True):                  # the unedited result: accepted, and no row reaches the writer
            with self.subTest(loaded=loaded, row="valid"):
                out = self.run_route("R8", *self.inputs(loaded))
                self.assertEqual(out[0], "reached", out[:3])
                self.assertFalse([x for x in out[1]["graph_patterns"] if "occurrences" in x or "occurrence_sources" in x])

    def test_graph_pattern_vertex_sources_are_read_as_text(self):
        """MA3: a graph pattern's vertex_sources (read by the compiled writer) are checked and passed as exact text."""
        gp = self.fx["sources"]["gp"]
        for route in ("R1", "R4", "R7"):
            with self.subTest(route=route):
                result, graphs, settings = self.inputs()
                n = len(result["graph_patterns"][gp]["vertex_labels"])
                result["graph_patterns"][gp]["vertex_sources"] = [7] + ["s"] * (n - 1)
                self.refused(self.run_route(route, result, graphs, settings), "'graph pattern vertex source' must be text")
                result["graph_patterns"][gp]["vertex_sources"] = [TextSub("s")] * n
                out = self.run_route(route, result, graphs, settings)
                self.assertEqual(out[0], "reached", out)
                self.assertEqual([type(x) for x in out[1]["graph_patterns"][gp]["vertex_sources"]], [str] * n)

    def test_a_valid_result_given_with_tuples_is_accepted_and_rechecked(self):
        """MA4: tuples become private lists, so a loaded result given with tuple extents is rechecked, not refused."""
        for route in ("R1", "R4", "R7"):
            with self.subTest(route=route):
                result, graphs, settings = self.inputs(loaded=True)
                for d in result["graph_patterns"]:
                    d["extent"] = tuple(d["extent"])
                    d["occurrences"] = tuple((g, tuple(hv)) for g, hv in d["occurrences"])
                result["patterns"] = tuple({"extent": tuple(p["extent"]), "delta": p["delta"]} for p in result["patterns"])
                out = self.run_route(route, result, graphs, settings)
                self.assertEqual(out[0], "reached", out)
                self.assertIs(type(out[1]["graph_patterns"][0]["extent"]), tuple)      # the request's own tuple
                self.assertIn("fca_concept_incidence", [c[0] for c in self.e.CALLS])     # the recheck ran

    def test_provenance_values_are_exact_text_or_refused_before_anything(self):
        """M11: a text subclass reaches no writer; a value that is not text is refused before staging, on every route."""
        for route in ("R1", "R2", "R4", "R5", "R7", "R8"):
            with self.subTest(route=route):
                result, graphs, settings = self.inputs()
                result["record"]["provenance"] = {"tool": TextSub("abc")}
                out = self.run_route(route, result, graphs, settings)
                self.assertEqual(out[0], "reached", out)
                value = out[1]["record"]["provenance"]["tool"]
                self.assertEqual((type(value), value), (str, "abc"))
                result["record"]["provenance"] = {"tool": 5}
                before = os.listdir(self.dir)
                self.refused(self.run_route(route, result, graphs, settings), "a provenance name or value is not text; such a file could not be loaded")
                self.assertEqual(self.e.CALLS, [])

    def test_measurements_are_numbers_or_refused_before_anything(self):
        for route in ("R1", "R4", "R7"):
            with self.subTest(route=route):
                result, graphs, settings = self.inputs()
                result["record"]["wall_seconds"] = "1.5"
                self.refused(self.run_route(route, result, graphs, settings), "a measurement in the record (wall_seconds or a diagnostic) is not a number")
                result["record"]["wall_seconds"] = 2
                out = self.run_route(route, result, graphs, settings)
                self.assertEqual((out[0], type(out[1]["record"]["wall_seconds"])), ("reached", float))


class SettingsSnapshot(Case):
    def test_the_occurrence_setting_alias_on_every_route(self):
        """MB3: collect_occurrences is accepted on every route and passed on as occurrences; both names must agree."""
        for route in ("R1", "R4", "R7", "R8"):
            with self.subTest(route=route):
                result, graphs, settings = self.inputs()
                settings.pop("occurrences")
                settings["collect_occurrences"] = 1
                if route in ("R1", "R4", "R7", "R8"):   # rc25, E-rc25-04(b): exactly True or False on the RULES routes
                    self.assertEqual(self.run_route(route, result, graphs, settings)[:2],
                                     ("refused", "InterchangeError" if route == "R1" else "Error"))
                    settings["collect_occurrences"] = True
                out = self.run_route(route, result, graphs, settings)
                self.assertEqual(out[0], "reached", out)
                self.assertNotIn("collect_occurrences", out[3])
                self.assertIs(out[3]["occurrences"], True)
                settings["occurrences"] = False
                self.refused(self.run_route(route, result, graphs, settings), self.sg._ALIAS_DIFFER)
                self.assertEqual(self.e.CALLS, [])

    def test_whole_number_settings_that_are_not_whole_numbers_are_refused(self):
        for route in ("R1", "R4", "R7"):
            for name in ("min_support", "max_graph_size"):
                with self.subTest(route=route, name=name):
                    result, graphs, settings = self.inputs()
                    settings[name] = 1.0
                    self.refused(self.run_route(route, result, graphs, settings), self.sg._T_WHOLE.format(name))

    def test_setting_universe_members_are_checked_on_every_route(self):
        for route in ("R1", "R4", "R7"):
            for universe, text in (([0, 0], "the object selection names the same object more than once"), ([5], "the object universe has a position that is not a graph"),
                                   ([0.0], self.sg._T_WHOLE.format("object_universe")), ([], self.sg._r.EMPTY_SELECTION)):
                with self.subTest(route=route, universe=universe):
                    result, graphs, settings = self.inputs()
                    settings["object_universe"] = universe
                    self.refused(self.run_route(route, result, graphs, settings), text)

    def test_an_unknown_setting_name_is_refused_before_anything(self):
        for route in ("R4", "R7", "R8"):
            with self.subTest(route=route):
                result, graphs, settings = self.inputs()
                settings["no_such_name"] = 1
                out = self.run_route(route, result, graphs, settings)
                self.assertEqual(out, ("refused", "TypeError", "'no_such_name' is an invalid keyword argument for this function"))
                self.assertEqual(self.e.CALLS, [])


class AttributedGraphs(Case):
    def attributed(self):
        result, graphs, settings = self.inputs()
        del result["record"]["input_graphs_sha256"]
        result["record"]["effective_config"]["object_id_scheme"] = "s"   # attributed graphs: adapter object IDs
        return result, M.attributed_graphs(graphs), dict(settings, object_id_scheme="s")

    def test_attribute_rows_are_text(self):
        """MC1."""
        result, graphs, settings = self.attributed()
        r = self.sg._r                                # rc25, E-rc25-21: an attributed save carries the digest
        result["record"]["input_graphs_sha256"] = r.graphs_digest(r.read_graphs(graphs), r.scheme(settings.get("label_scheme")))
        self.assertEqual(self.run_route("R1", result, graphs, settings)[0], "reached")
        graphs[0]["vertex_attributes"][0]["label"] = 5
        self.refused(self.run_route("R1", result, graphs, settings), "'vertex attribute' must be text")

    def test_an_attributed_edge_label_must_be_a_dict(self):
        """MC2."""
        result, graphs, settings = self.attributed()
        graphs[0]["edges"][0][2] = "e"
        self.refused(self.run_route("R1", result, graphs, settings), "a result or graph part is not a supported type: '{}' must be a dict or a mapping".format("edge attributes"))

    def test_load_result_refuses_attributed_only_graphs_before_the_loader(self):
        """MC3."""
        _result, graphs, _settings = self.attributed()
        out = self.run_route("L2", None, graphs, {})
        self.refused(out, None)                              # rc25: the loader's own text (wording not compared)
        self.assertEqual(self.e.CALLS, [])

    def test_metadata_is_not_copied(self):
        result, graphs, settings = self.inputs()
        graphs[0]["metadata"] = {"note": ["x"]}
        out = self.run_route("R7", result, graphs, settings)
        self.assertEqual(out[0], "reached", out)
        self.assertNotIn("metadata", out[2][0])


class IdentityRechecks(Case):
    def test_a_digest_that_cannot_be_reproduced_is_refused(self):
        """MD1: the result carries the run's graph digest; graphs that cannot give one are refused, not skipped."""
        result, graphs, settings = self.inputs()
        result["record"]["effective_config"]["object_id_scheme"] = "s"       # attributed graphs: adapter object IDs
        self.refused(self.run_route("R1", result, M.attributed_graphs(graphs), dict(settings, object_id_scheme="s")),
                     self.sg._r.NOT_RUN)

    def adapter_population(self):
        """Four labelled graphs with object IDs, a loaded-form result whose record universe is range(2, 4), one saved
        pattern (extent [2, 3]) without occurrence rows."""
        sg = self.sg
        graphs = []
        for i, g in enumerate(self.fx["sources"]["graphs"] * 2):
            g = copy.deepcopy(g)
            g["object_id"] = "o%d" % i
            graphs.append(g)
        method = "adapter:s"
        result = {"patterns": [{"extent": [2, 3], "delta": 0}], "arcs": [],
                  "graph_patterns": [{"id": PB_ID({"vertex_labels": ["N"], "edges": []}), "vertex_labels": ["N"], "edges": [], "extent": [2, 3],
                                      "occurrences": []}],
                  # the delta 0 pattern is retained only under final threshold 0
                  "record": {"objects": 2, "input_graphs": 4, "object_universe": range(2, 4), "final_threshold": 0,
                             "engine_version": "x", "provenance": {}, "diagnostics": {}, "wall_seconds": 0.0,
                             "label_scheme_token": "raw"},
                  "object_id_method": method}
        result["object_stable_ids"] = sg._object_ids(graphs, method, "raw")
        settings = {"min_support": 1, "delta_threshold": 1, "max_pattern_number": 1000, "object_id_scheme": "s"}
        return result, graphs, settings

    def test_a_range_universe_is_rechecked_as_its_own_members(self):
        """MD2: a valid result over range(2, 4) is accepted (its own members are rechecked); a changed graph is refused."""
        for route in ("R1", "R4", "R7"):
            with self.subTest(route=route):
                result, graphs, settings = self.adapter_population()
                out = self.run_route(route, result, graphs, settings)
                self.assertEqual(out[0], "reached", out)
                result, graphs, settings = self.adapter_population()
                graphs[3]["vertex_labels"] = ["X", "O"]
                self.refused(self.run_route(route, result, graphs, settings), self.sg._NOT_SAVED_GRAPHS)


class RunMeLogFolder(unittest.TestCase):
    def test_the_log_base_is_resolved_physically(self):
        """M12: RUN_ME.sh resolves TMPDIR with `cd -P` and makes its folder under the resolved path. Only the script's own
        resolution line is run (bash builtins cd and pwd), on a link/.. fixture; the script itself is never run."""
        with open(os.path.join(PKG, "RUN_ME.sh"), encoding="utf-8") as fh:
            text = fh.read()
        line = [l for l in text.splitlines() if l.startswith('BASEREAL="$(cd ')]
        self.assertEqual(len(line), 1, line)
        self.assertIn('mktemp -d -- "$BASEREAL/', text)
        self.assertNotIn('mktemp -d -- "$BASE/', text)
        with tempfile.TemporaryDirectory() as d:
            inside = os.path.join(d, "pkg", "sub")
            os.makedirs(inside)
            outside = os.path.join(d, "outside")
            os.mkdir(outside)
            os.symlink(inside, os.path.join(outside, "link"))
            base = os.path.join(outside, "link", "..")
            script = line[0].split("\\")[0].rstrip() + '\nprintf "%s" "$BASEREAL"\n'
            r = subprocess.run(["bash", "--noprofile", "--norc", "-c", script], env={"BASE": base, "PATH": "/usr/bin:/bin"},
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(r.stdout.rstrip(".\n"), os.path.realpath(os.path.join(d, "pkg")))


if __name__ == "__main__":
    unittest.main()
