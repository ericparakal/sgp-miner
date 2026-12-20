# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The routes that reuse a run (stand-in engine; no compiled engine is loaded).

Saving, intents and concept sets compare the graphs and the settings they are given with the run's: the number of graphs,
the run's graph identity (record["input_graphs_sha256"], or the stored object identities of a loaded result), and the
settings that the route's output depends on (record["effective_config"]). Output-only settings, and the settings whose
class is held, are not compared. Counts outside the engine's range are refused outside mining. Concept-set files must
carry their timing and diagnostic numbers in the writer's number form. Refusals use fixed text with no values and happen
before any stand-in call. A result without an identity is not verified and is handled as before."""
import os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
from test_python_boundary import Base  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
from object_id_oracle import run_graphs_sha256  # noqa: E402  (Pass C: the removed _graphs_sha256)
import test_fca_load_checks as _fca  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

NOT_COUNT = "the graphs given are not the run's graphs: their number differs from the result's input graph count"
NOT_GRAPHS = "the graphs given are not the run's graphs: they do not match the result's graph identity"
BAD_IDENTITY = "the result's graph identity is not valid"
SETTING = "a setting differs from the run's setting: '%s'"
SELECTION = "objects' or 'object_universe"
RANGE = {"objects": "'objects' must be from 0 to 18446744073709551615",
         "min_support": "'min_support' must be from 1 to 18446744073709551615",
         "delta_threshold": "'delta_threshold' must be from 0 to 18446744073709551615",
         "max_pattern_number": "'max_pattern_number' must be from 0 to 18446744073709551615"}
SAVE_ROUTES = ("save_result", "fca_save_concept_set")
TRUE_OR_FALSE_SETTING = "'%s' is True or False, not a whole number"
RUN = dict(min_support=2, delta_threshold=1, max_pattern_number=1000)
EFFECTIVE = {"objects": 3, "object_universe": [], "min_support": 2, "delta_threshold": 1, "max_pattern_number": 1000,
             "adjust_threshold": True, "max_graph_size": "-1", "include_single_vertex": True,
             "support_universe": "scientific", "tie_rule": "fail-closed", "backend": "track_a",
             "measure": "delta_stability", "collect_occurrences": False, "object_id_scheme": "",
             "label_scheme": {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"], "token": "raw",
                              "definition": "v=[5:label];e=[5:label]"}}
# A different value for each setting a route may compare (and one for each setting no route compares).
OTHER = {"min_support": 3, "delta_threshold": 2, "max_pattern_number": 999, "adjust_threshold": False,
         "max_graph_size": 4, "include_single_vertex": False, "support_universe": "all", "tie_rule": "evict",
         "label_scheme": {"name": "other", "vertex_attributes": ["label"], "edge_attributes": ["label"]}}
SAVED = ("min_support", "delta_threshold", "max_pattern_number", "adjust_threshold", "max_graph_size",
         "include_single_vertex", "support_universe", "tie_rule", "label_scheme")
INTENT = ("min_support", "max_graph_size", "include_single_vertex", "support_universe", "label_scheme")
NOT_COMPARED = {"occurrences": True, "provenance": {"k": "v"}, "object_id_scheme": "s"}
SAVE_NAMES = ("save_result", "fca_save_concept_set")          # the save routes compare object_id_scheme with the run
OID_ALL = "SaveResult: either every graph supplies an object_id or none does"


def graphs():
    return [{"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}, {"vertex_labels": ["A"], "edges": []},
            {"vertex_labels": ["B", "C", "A"], "edges": [[0, 1, "y"], [2, 1, "z"]]}]


def others():
    gs = graphs()
    gs[2] = {"vertex_labels": ["B", "C", "A"], "edges": [[0, 1, "y"], [2, 1, "w"]]}   # same number, one label differs
    return gs


class Routes(Base):
    def setUp(self):
        super().setUp()
        self.dir = tempfile.mkdtemp()
        import streaming_interchange
        self.si = streaming_interchange

    def run_result(self, identity=True, **record):
        rec = {"objects": 3, "object_universe": [0, 1, 2], "input_graphs": 3, "final_threshold": 1,
               "engine_version": "e", "wall_seconds": 0.0, "diagnostics": {}, "provenance": {},
               "label_scheme_token": "raw", "effective_config": dict(EFFECTIVE)}
        if identity:
            rec["input_graphs_sha256"] = run_graphs_sha256(self.s, graphs())
        rec.update(record)
        return {"patterns": [{"extent": [0, 2], "delta": 1}], "arcs": [], "graph_patterns": [], "record": rec}

    def routes(self, result):
        s, d = self.s, self.dir
        return [("save_result", lambda gs, **c: s.save_result(result, gs, os.path.join(d, "r.json"), **c),
                 SAVED + ("selection",)),                    # rc23: result saves compare the selection too (E35)
                ("compute_intents", lambda gs, **c: s.compute_intents(gs, result, **c), INTENT + ("selection",)),
                ("compute_intents", lambda gs, **c: s.Miner(**c).intents(gs, result), INTENT + ("selection",)),
                ("fca_build", lambda gs, **c: s.fca.build(gs, result, **c), INTENT + ("selection",)),
                ("fca_build", lambda gs, **c: s.fca.build(gs, result, False, **c), INTENT),
                ("fca_save_concept_set", lambda gs, **c: s.fca.save(gs, result, os.path.join(d, "c.json"), **c),
                 SAVED + ("selection",))]

    def refused_as(self, exc, text, fn, *a, **k):
        self.e.CALLS.clear()
        with self.assertRaises(exc) as cm:
            fn(*a, **k)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual([c for c in self.e.CALLS if c[0] != "label_scheme_token"], [],   # a scheme's token may be read
                         "the engine stand-in was called after a refusal")

    def reached(self, name, fn, *a, **k):
        self.e.CALLS.clear()
        fn(*a, **k)
        self.assertEqual([c[0] for c in self.e.CALLS if c[0] != "label_scheme_token"], _iso.written(name))

    def streamed(self, result, gs, **config):
        return self.si.save_result_streaming(result, gs, os.path.join(self.dir, "s.json"),
                                             label_scheme=config.pop("label_scheme", self.s.RAW_LABEL_SCHEME), **config)


class RunSettings(Routes):
    def test_the_run_settings_reach_the_engine(self):
        for name, call, _ in self.routes(self.run_result()):
            with self.subTest(route=name):
                self.reached(name, call, graphs(), **RUN)

    def test_each_compared_setting_that_differs_is_refused(self):
        for name, call, compared in self.routes(self.run_result()):
            for key in compared:
                if key == "selection":
                    continue
                with self.subTest(route=name, setting=key):
                    self.refused_as(self.s.Error, SETTING % key, call, graphs(), **dict(RUN, **{key: OTHER[key]}))

    def test_settings_left_out_count_as_their_defaults(self):
        for name, call, _ in self.routes(self.run_result()):
            with self.subTest(route=name):
                self.refused_as(self.s.Error, SETTING % "min_support", call, graphs())

    def test_settings_not_compared_on_a_route_reach_the_engine(self):
        for name, call, compared in self.routes(self.run_result()):
            for key in set(SAVED) - set(compared):
                with self.subTest(route=name, setting=key):
                    self.reached(name, call, graphs(), **dict(RUN, **{key: OTHER[key]}))
            for key, value in NOT_COMPARED.items():
                with self.subTest(route=name, setting=key):
                    if key == "object_id_scheme" and name in SAVE_NAMES:    # compared with the run on the save routes
                        self.refused_as(self.s.Error, SETTING % key, call, graphs(), **dict(RUN, **{key: value}))
                    else:
                        self.reached(name, call, graphs(), **dict(RUN, **{key: value}))

    def test_other_spellings_of_the_run_settings_are_the_same_settings(self):
        # E-rc25-04(b): 1 is no longer another spelling of True for adjust_threshold / include_single_vertex
        same = dict(RUN, support_universe="scientific", tie_rule="fail", adjust_threshold=True, include_single_vertex=True,
                    max_graph_size=-1, label_scheme=dict(self.s.RAW_LABEL_SCHEME))
        for name, call, _ in self.routes(self.run_result()):
            with self.subTest(route=name):
                self.reached(name, call, graphs(), **same)
            for key in ("adjust_threshold", "include_single_vertex"):
                with self.subTest(route=name, setting=key):
                    self.e.CALLS.clear()
                    with self.assertRaises(self.s.Error):
                        call(graphs(), **dict(same, **{key: 1}))
                    self.assertEqual([c for c in self.e.CALLS if c[0] != "label_scheme_token"], [])
        alias = self.run_result()
        alias["record"]["effective_config"] = dict(EFFECTIVE, support_universe="all-transactions", tie_rule="evict-all-tied")
        for name, call, _ in self.routes(alias):
            for su, tie in (("all", "evict"), ("all_transactions", "evict-all"), ("all-transactions", "evict-all-tied")):
                with self.subTest(route=name, spelling=su):
                    self.reached(name, call, graphs(), **dict(RUN, support_universe=su, tie_rule=tie))

    def test_the_object_selection_is_compared_where_the_output_depends_on_it(self):
        result = self.run_result()
        for name, call, compared in self.routes(result):
            with self.subTest(route=name):
                if "selection" in compared:
                    self.refused_as(self.s.Error, SETTING % SELECTION, call, graphs(), objects=2, **RUN)
                else:
                    self.reached(name, call, graphs(), objects=2, **RUN)
                self.reached(name, call, graphs(), objects=3, **RUN)                     # the same three objects
                self.reached(name, call, graphs(), object_universe=[2, 0, 1], **RUN)     # the same, in another order

    def test_a_record_without_effective_config_is_not_compared(self):
        result = self.run_result()
        del result["record"]["effective_config"]
        for name, call, _ in self.routes(result):
            with self.subTest(route=name):
                self.reached(name, call, graphs(), **dict(RUN, min_support=5))

    def test_the_memory_saving_writer_compares_the_saved_settings(self):
        result = self.run_result()
        self.streamed(result, graphs(), **RUN)
        for key in SAVED:
            with self.subTest(setting=key):
                with self.assertRaises(self.si.InterchangeError) as cm:
                    self.streamed(result, graphs(), **dict(RUN, **{key: OTHER[key]}))
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        with self.subTest(setting="objects"):          # rc23 (E35): a given selection is compared with the record's
            with self.assertRaises(self.si.InterchangeError) as cm:
                self.streamed(result, graphs(), **dict(RUN, objects=2))
            self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
            self.streamed(result, graphs(), **dict(RUN, objects=3))              # the record's own selection
        for key, value in NOT_COMPARED.items():
            with self.subTest(setting=key):
                if key == "object_id_scheme":                           # compared with the run (and its stored method)
                    with self.assertRaises(self.si.InterchangeError) as cm:
                        self.streamed(result, graphs(), **dict(RUN, **{key: value}))
                    self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                else:
                    self.streamed(result, graphs(), **dict(RUN, **{key: value}))


class GraphCount(Routes):
    def test_intents_and_concept_sets_refuse_another_number_of_graphs(self):
        result = self.run_result(identity=False, input_graphs=4)
        for name, call, _ in self.routes(result):
            with self.subTest(route=name):
                self.refused_as(self.s.Error, NOT_COUNT, call, graphs(), **RUN)

    def test_a_record_without_a_count_is_not_compared(self):
        result = self.run_result(identity=False)
        del result["record"]["input_graphs"]
        for name, call, _ in self.routes(result):
            with self.subTest(route=name):
                self.reached(name, call, graphs(), **RUN)


class GraphIdentity(Routes):
    def test_other_graphs_of_the_same_number_are_refused(self):
        for name, call, _ in self.routes(self.run_result()):
            with self.subTest(route=name):
                self.refused_as(self.s.Error, NOT_GRAPHS, call, others(), **RUN)
        for change in ("label", "edge", "source", "object_id", "order"):
            gs = graphs()
            if change == "label":
                gs[1]["vertex_labels"] = ["B"]
            elif change == "edge":
                gs[0]["edges"] = [[1, 0, "y"]]
            elif change == "source":
                gs[1]["vertex_sources"] = ["s"]
            elif change == "object_id":
                gs[1]["object_id"] = "o"
            else:
                gs[0], gs[1] = gs[1], gs[0]
            with self.subTest(change=change):                     # object ids on some graphs only: refused at the boundary
                self.refused_as(self.s.Error, OID_ALL if change == "object_id" else NOT_GRAPHS,
                                self.routes(self.run_result())[0][1], gs, **RUN)

    def test_the_run_graphs_in_another_form_are_accepted(self):
        gs = graphs()
        gs[2]["edges"] = [(1, 2, "z"), (1, 0, "y")]                      # the same edges, reversed and as tuples
        gs[0]["id"], gs[0]["metadata"] = "g0", {"k": 1}                   # keys the engine does not read
        gs[1]["vertex_sources"] = []                                      # empty sources are no sources
        for name, call, _ in self.routes(self.run_result()):
            with self.subTest(route=name):
                self.reached(name, call, tuple(gs), **RUN)

    def test_an_identity_that_is_not_a_digest_is_refused(self):
        for bad in ("", "0" * 63, "A" * 64, 5, None):
            for name, call, _ in self.routes(self.run_result(input_graphs_sha256=bad)):
                with self.subTest(route=name, value=type(bad).__name__):
                    self.refused_as(self.s.Error, BAD_IDENTITY, call, graphs(), **RUN)

    def test_a_result_without_an_identity_is_handled_as_before(self):
        for name, call, _ in self.routes(self.run_result(identity=False)):
            with self.subTest(route=name):
                self.reached(name, call, others(), **RUN)

    def test_a_loaded_result_is_compared_through_its_stored_object_identities(self):
        result = self.run_result(identity=False)
        result["object_id_method"] = "fallback:as-supplied-serialization"
        result["object_stable_ids"] = self.s._object_ids(graphs(), "fallback:as-supplied-serialization", "raw")
        for name, call, _ in self.routes(result):
            with self.subTest(route=name):
                self.reached(name, call, graphs(), **RUN)
                self.refused_as(self.s.Error, NOT_GRAPHS, call, others(), **RUN)

    def test_a_loaded_result_with_object_ids_is_compared_by_them(self):
        import hashlib
        result = self.run_result(identity=False)
        result["object_id_method"] = "adapter:s"
        result["record"]["effective_config"]["object_id_scheme"] = "s"          # the run's scheme
        result["object_stable_ids"] = ["SGPO1A." + hashlib.sha256(("1:s2:o%d" % i).encode()).hexdigest() for i in range(3)]
        named = [dict(g, object_id="o%d" % i) for i, g in enumerate(graphs())]
        self.reached("save_result", self.routes(result)[0][1], named, object_id_scheme="s", **RUN)
        renamed = [dict(g, object_id="p%d" % i) for i, g in enumerate(graphs())]
        self.refused_as(self.s.Error, NOT_GRAPHS, self.routes(result)[0][1], renamed, object_id_scheme="s", **RUN)
        self.refused_as(self.s.Error, NOT_GRAPHS, self.routes(result)[0][1], graphs(), object_id_scheme="s", **RUN)

    def test_the_memory_saving_writer_checks_the_identity(self):
        self.streamed(self.run_result(), graphs(), **RUN)
        with self.assertRaises(self.si.InterchangeError) as cm:
            self.streamed(self.run_result(), others(), **RUN)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.streamed(self.run_result(identity=False), others(), **RUN)          # no identity: not verified, as before
        with self.assertRaises(self.si.InterchangeError) as cm:                  # another number: the writer's own check
            self.streamed(self.run_result(), graphs()[:2], **RUN)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_the_digest_reads_what_the_engine_reads(self):
        a = run_graphs_sha256(self.s, graphs())
        self.assertRegex(a, "^[0-9a-f]{64}$")
        self.assertEqual(run_graphs_sha256(self.s, [dict(g) for g in graphs()]), a)
        self.assertIsNone(run_graphs_sha256(self.s, [{"vertex_attributes": [{"a": "b"}]}]))   # attributed: no identity
        self.assertIsNone(run_graphs_sha256(self.s, [{"vertex_labels": [1]}]))               # the engine refuses it
        self.assertNotEqual(run_graphs_sha256(self.s, others()), a)

    def test_mine_records_the_resolved_digest_of_attributed_graphs(self):
        # E-rc25-18 (E25), stand-in engine: every mine-family route returns the engine's result with exactly one key
        # added, input_graphs_sha256 = the run digest of the graphs resolved under the run's scheme (raw if none), written
        # here from its definition (LabelFrom; the 'sgpminer-run-graphs-1' lines), not from the package.
        import hashlib, json, unittest.mock
        from sgpminer.orchestration import mine_by_group

        def label(item, names):
            return item[names[0]] if len(names) == 1 else "".join(
                "%d:%s" % (len(item[x].encode("utf-8")), item[x]) for x in names)

        def expected(gs, vnames, enames):
            h = hashlib.sha256(b"sgpminer-run-graphs-1\n")
            for g in gs:
                labels = [label(x, vnames) for x in g["vertex_attributes"]] if "vertex_attributes" in g else g["vertex_labels"]
                edges = sorted(([min(a, b), max(a, b), (label(x, enames) if enames else "") if isinstance(x, dict) else x]
                                for a, b, x in g.get("edges", ())), key=lambda e: (e[0], e[1], e[2].encode("utf-8")))
                h.update(json.dumps([labels, edges, g.get("vertex_sources", []), g.get("object_id", "")],
                                    ensure_ascii=True, separators=(",", ":")).encode("ascii") + b"\n")
            return h.hexdigest()

        def stand_in_mine(gs, **cfg):
            return {"patterns": [{"extent": [0], "delta": 1}], "arcs": [], "graph_patterns": [],
                    "record": {"input_graphs": len(gs), "objects": len(gs), "wall_seconds": 0.0}}
        att = [{"vertex_attributes": [{"e": "C", "f": "é"}, {"e": "O", "f": "x"}, {"e": "N", "f": "y"}],
                "edges": [[2, 0, {"o": "s", "p": "1"}], [0, 1, {"o": "d", "p": "2"}]], "object_id": "a"},
               {"vertex_attributes": [{"e": "C", "f": "z", "label": "L"}], "edges": [], "vertex_sources": ["v"]}]
        raw = [{"vertex_attributes": [{"label": "A"}, {"label": "B"}], "edges": [[1, 0, {"label": "x"}]]}]
        cases = [(att, {"name": "el", "vertex_attributes": ["e"], "edge_attributes": ["o"]}, ["e"], ["o"]),
                 (att, {"name": "two", "vertex_attributes": ["e", "f"], "edge_attributes": ["p", "o"]}, ["e", "f"], ["p", "o"]),
                 (att, {"name": "noedge", "vertex_attributes": ["f"]}, ["f"], []),
                 (att, {"name": "empty", "vertex_attributes": ["e"], "edge_attributes": []}, ["e"], []),
                 (raw, None, ["label"], ["label"])]
        with unittest.mock.patch.object(self.s, "_mine", stand_in_mine):
            for gs, scheme, vnames, enames in cases:
                cfg = dict(min_support=1, **({"label_scheme": scheme} if scheme else {}))
                want = expected(gs, vnames, enames)
                for route, run in (("mine", lambda: self.s.mine(gs, **cfg)),
                                   ("Miner.mine", lambda: self.s.Miner(**cfg).mine(gs)),
                                   ("mine_by_group", lambda: mine_by_group(gs, {"g": list(range(len(gs)))}, **cfg)["g"]["result"])):
                    with self.subTest(scheme=scheme and scheme["name"], route=route):
                        r = run()
                        self.assertEqual(r["record"].pop("input_graphs_sha256"), want)
                        self.assertEqual(r, stand_in_mine(gs))        # nothing else added or changed
            lab = graphs()                                            # labelled: unchanged (v1.5's digest)
            r = self.s.mine(lab, min_support=1)
            self.assertEqual(r["record"]["input_graphs_sha256"], run_graphs_sha256(self.s, lab))
            self.assertEqual(r["record"]["input_graphs_sha256"], expected(lab, None, None))
        self.assertNotEqual(expected(att, ["e"], ["o"]), expected(att, ["e", "f"], ["p", "o"]))


class Ranges(Routes):
    def calls(self):
        s, d = self.s, self.dir
        r = self.run_result(identity=False)
        del r["record"]["effective_config"]
        return [("save_result", lambda **c: s.save_result(r, graphs(), os.path.join(d, "r.json"), **c)),
                ("compute_intents", lambda **c: s.compute_intents(graphs(), r, **c)),
                ("compute_intents", lambda **c: s.Miner(**c).intents(graphs(), r)),
                ("enumerate_frequent", lambda **c: s.enumerate_frequent(graphs(), **c)),
                ("fca_build", lambda **c: s.fca.build(graphs(), r, **c)),
                ("fca_save_concept_set", lambda **c: s.fca.save(graphs(), r, os.path.join(d, "c.json"), **c))]

    def test_counts_outside_the_engine_range_are_refused(self):
        for name, call in self.calls():
            for key, text in RANGE.items():
                for bad in (-1, 2 ** 64, -2 ** 64) + ((0, False) if key == "min_support" else ()):
                    with self.subTest(route=name, setting=key, value=bad):
                        if bad is False and name in SAVE_ROUTES:      # the save routes' contract: True/False refused
                            self.refused_as(self.s.Error, TRUE_OR_FALSE_SETTING % key, call, **{key: bad})
                        else:
                            self.refused_as(ValueError, text, call, **{key: bad})

    def test_counts_inside_the_range_reach_the_engine(self):
        for name, call in self.calls():
            for key in RANGE:
                for good in (1, 2 ** 64 - 1) + ((True,) if key != "max_pattern_number" else ()) + \
                        ((0,) if key != "min_support" else ()):
                    if key == "objects" and good != 1 and name != "enumerate_frequent":
                        continue                                          # more objects than graphs: refused as before
                    with self.subTest(route=name, setting=key, value=good):
                        if good is True and name in SAVE_ROUTES:      # the save routes' contract: True/False refused
                            self.refused_as(self.s.Error, TRUE_OR_FALSE_SETTING % key, call, **{key: good})
                        elif name == "fca_save_concept_set" and key == "objects":
                            # fca.save writes the record's selection; a given selection that differs is refused
                            self.refused_as(self.s.Error, "a setting differs from the run's setting: 'objects' or "
                                            "'object_universe'", call, **{key: good})
                        else:
                            self.reached(name, call, **{key: good})

    def test_the_memory_saving_writer_refuses_counts_it_would_write_wrongly(self):
        r = self.run_result(identity=False)
        del r["record"]["effective_config"]
        for key, bad in (("min_support", 0), ("min_support", 2 ** 64), ("delta_threshold", 2 ** 64),
                         ("max_pattern_number", 2 ** 64)):
            with self.subTest(setting=key, value=bad):
                with self.assertRaises(self.si.InterchangeError) as cm:
                    self.streamed(r, graphs(), **dict(RUN, **{key: bad}))
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)


class ConceptSetNumbers(unittest.TestCase):
    def setUp(self):
        _fca.engine_not_loaded()
        self.s, self.e, self.pkgdir = _fca.load_package()
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        _fca.engine_not_loaded()

    def load(self, wall, diagnostic):
        doc = _fca.valid_doc()
        doc["non_scientific"] = {"wall_seconds": wall, "diagnostics": {"d": diagnostic}}
        p = os.path.join(self.d, "set.json")
        with open(p, "wb") as f:
            f.write(_fca.finish(doc))
        self.e.CALLS.clear()
        return lambda: self.s.fca.load(p)

    def test_numbers_not_in_the_writer_form_are_refused(self):
        for wall, diagnostic in (("2.5x", "1.000000"), ("0.100000", "1abc"), ("3.5y", "7xyz"), ("1", "1.000000"),
                                 ("0.100000", "1e3"), (" 0.100000", "1.000000"), ("0.100000", "+1.000000"),
                                 ("0.1000000", "1.000000"), ("0.100000", "infinity"), ("", "1.000000")):
            with self.subTest(wall=wall, diagnostic=diagnostic):
                with self.assertRaises(self.s.Error) as cm:
                    self.load(wall, diagnostic)()
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(self.e.CALLS, [])

    def test_numbers_in_the_writer_form_are_accepted(self):
        for wall, diagnostic in (("0.100000", "1.000000"), ("-0.000000", "123456.000001"), ("inf", "nan"),
                                 ("-inf", "0.000000")):
            with self.subTest(wall=wall, diagnostic=diagnostic):
                self.load(wall, diagnostic)()
                self.assertEqual([c[0] for c in self.e.CALLS], ["fca_load_concept_set"])


if __name__ == "__main__":
    unittest.main()
