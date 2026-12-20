# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks (no compiled engine is loaded: the package's own Python code runs with a stand-in `_sgpminer`, so the
memory-saving writer's run check is the package's real `_check_rebind_writer`).

- At the start of a save the memory-saving writer converts the whole result into ONE plain copy (dicts and lists; only
  exact text, numbers, True/False/None and exact tuples of them are shared), every level read once, including the run
  settings `effective_config` and their label scheme; the settings and label scheme given are copied too. Another
  thread that changes every nested container of the caller's result, settings and scheme after that copy changes
  neither the run check nor the file.
- A result or record that is a mapping but not a dict (types.MappingProxyType) goes through the same conversion, so the
  NUL-name check and the run check apply to it.
- No method of a key runs while the copy is made (a str subclass key is read as its text; other keys that are not text
  are left out, except in provenance and diagnostics).
- A library save's staging name keeps its earlier length; staging works where os.O_NOFOLLOW does not exist.
- MANUAL §8 states what is copied, which routes accept subclasses, and the sticky-bit exception."""
import contextlib, os, sys, threading, types, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
from test_python_boundary import Base  # noqa: E402
from object_id_oracle import object_stable_id_fallback  # noqa: E402  (test oracle, Pass B step 5)
from test_python_boundary import gp_id as PB_ID  # noqa: E402  (a valid pattern id for a graph)
import test_python_boundary as _iso  # noqa: E402
import test_command_checks as HARNESS  # noqa: E402
si = HARNESS.si
setUpModule, tearDownModule = _iso.module_isolation()

RAW = {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}
GRAPHS = [{"vertex_labels": ["A"], "edges": []}]
NOT_RUN = "a setting differs from the run's setting: 'min_support'"
NUL = "a provenance or diagnostics name contains a NUL character; such a file could not be loaded"


def result(support):
    """A small result whose record carries its run settings (effective_config, with a label scheme)."""
    # Pass N (E-rc25-37): an arc joins two different patterns; the fixture had a self-arc (0, 0)
    # E-rc25-42: the arc is a strict cover: [] is strictly inside [0] (the engine's pattern below a one-object one),
    # and delta 1 <= |[0]| - |[]|
    # a retained delta is at or above the final threshold (the empty extent's delta 0: final_threshold 0)
    return {"patterns": [{"extent": [0], "support": 1, "delta": 1}, {"extent": [], "support": 0, "delta": 0}],
            "arcs": [(0, 1)],
            "graph_patterns": [{"id": PB_ID({"vertex_labels": ["A"], "edges": []}), "vertex_labels": ["A"], "edges": [], "extent": [0],
                                "occurrences": [(0, [0])]}],
            "record": {"input_graphs": 1, "objects": 1, "object_universe": [0], "final_threshold": 0,
                       "engine_version": "x", "provenance": {"tool": "t", "note": "n"}, "wall_seconds": 0.0,
                       "diagnostics": {"d": 1.25},
                       "effective_config": {"min_support": support, "delta_threshold": 1, "max_pattern_number": 10,
                                            "adjust_threshold": True, "max_graph_size": "-1",
                                            "include_single_vertex": True, "support_universe": "scientific",
                                            "tie_rule": "fail-closed", "object_id_scheme": "",
                                            "label_scheme": {"name": "raw", "vertex_attributes": ["label"],
                                                             "edge_attributes": ["label"]}}}}


def scheme_copy():
    return {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}


def settings():
    return {"min_support": 1, "delta_threshold": 1, "max_pattern_number": 10, "object_universe": [0]}


def containers(*roots):
    """Every container reachable from the roots (each once): dicts, lists, and any other mapping, such as
    types.MappingProxyType, so a mapping that survived the copy is seen."""
    import collections.abc
    found, todo = {}, list(roots)
    while todo:
        x = todo.pop()
        if isinstance(x, (dict, list, tuple, collections.abc.Mapping)) and id(x) not in found:
            found[id(x)] = x
            todo.extend(x.values() if isinstance(x, collections.abc.Mapping) else x)
    return [x for x in found.values() if not isinstance(x, tuple) or type(x) is not tuple]


def in_thread(run):
    t = threading.Thread(target=run)
    t.start()
    t.join()


def wreck_settings(mined, scheme, config):
    """From another thread: every nested settings container is changed. The run settings now say min_support 1 (what
    a live read would accept), their label scheme and its lists change, the label scheme given and its lists change, and
    the object selection given is emptied."""
    def run():
        effective = mined["record"]["effective_config"]
        effective["min_support"] = 1
        effective["label_scheme"]["vertex_attributes"].append("other")
        effective["label_scheme"]["edge_attributes"].append("other")
        effective["label_scheme"]["token"] = "changed"
        scheme["vertex_attributes"].append("other")
        scheme["edge_attributes"].append("other")
        scheme["name"] = "changed"
        config["object_universe"].clear()
    in_thread(run)


def wreck_all(*roots):
    """From another thread: every dict reachable from the roots gets a new key, and every list a new item."""
    every = containers(*roots)

    def run():
        for x in every:
            if isinstance(x, dict):
                x["zzz_added"] = "added"
            else:
                x.append(x[0] if x else 0)
    in_thread(run)


class Saving(Base):
    """The real package boundary (`sgpminer._read_save`, the RULES reader) with a stand-in native module."""

    def save(self, mined, scheme=None, config=None, after=None):
        """Saves with the memory-saving writer; `after(result)` runs right after every input is read into the save request
        (before its rechecks). Returns the file's bytes, or raises."""
        path = os.path.join(self.tmp, "r.json")
        def hooked(real):                             # the RULES reader's rechecks (rc25): v1.5's same point
            def snap(r, *a, **k):
                if after is not None:
                    after(r)
                return real(r, *a, **k)
            return snap
        with mock.patch.dict(sys.modules, {"sgpminer": self.s}), \
                mock.patch.object(self.s, "_rs_rechecks", hooked(self.s._rs_rechecks)):
            si.save_result_streaming(mined, GRAPHS, path, label_scheme=RAW if scheme is None else scheme,
                                     **(settings() if config is None else config))
        with open(path, "rb") as fh:
            return fh.read()

    def setUp(self):
        super().setUp()
        import tempfile
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = d.name


class Snapshot(Saving):
    def test_the_real_check_refuses_another_support(self):
        with self.assertRaises(si.InterchangeError) as cm:
            self.save(result(2))
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(os.listdir(self.tmp), [])

    def test_settings_changed_by_another_thread_after_the_snapshot_are_not_read(self):
        mined, scheme, config = result(2), scheme_copy(), settings()
        with self.assertRaises(si.InterchangeError, msg="the save used the caller's run settings after the snapshot") as cm:
            self.save(mined, scheme, config, after=lambda copy: wreck_settings(mined, scheme, config))
        self.assertEqual(str(cm.exception), NOT_RUN, "the save used the caller's run settings after the snapshot")
        self.assertEqual(os.listdir(self.tmp), [])
        self.assertEqual((mined["record"]["effective_config"]["min_support"], config["object_universe"]), (1, []),
                         "the caller's settings were not changed: the test proves nothing")

    def test_a_result_changed_by_another_thread_after_the_snapshot_is_written_as_it_was(self):
        reference = self.save(result(1))
        os.unlink(os.path.join(self.tmp, "r.json"))
        mined, scheme, config = result(1), scheme_copy(), settings()
        changed = self.save(mined, scheme, config, after=lambda copy: wreck_all(mined, scheme, config))
        self.assertEqual(changed, reference, "a change after the snapshot reached the file")
        self.assertEqual(mined["record"]["zzz_added"], "added", "the caller's result was not changed: the test proves nothing")

    def test_the_snapshot_is_plain_and_detached(self):
        mined = result(1)
        mined["record"]["provenance"] = types.MappingProxyType({"tool": "t"})
        seen = []
        self.save(mined, after=seen.append)
        callers = {id(x) for x in containers(mined)} | {id(mined["record"]["provenance"])}
        survived = types.MappingProxyType({"inner": {"tool": "t"}})
        mined["patterns"][0]["meta"] = types.MappingProxyType({"nested": survived})   # provenance values are text
        seen[:] = []
        self.save(mined, after=seen.append)
        callers = {id(x) for x in containers(mined)}
        self.assertIn(id(survived), callers, "the walk does not visit a nested read-only mapping: the test proves nothing")
        for x in containers(seen[0]):                 # the save request: its own exact dicts and tuples only
            self.assertIn(type(x), (dict, tuple), "the request holds a container that is not its own")
            self.assertNotIn(id(x), callers, "the request shares a container with the caller")
        arcs = seen[0]["arcs"]
        self.assertEqual((type(arcs[0]), arcs[0]), (tuple, tuple(mined["arcs"][0])))   # an exact tuple of whole numbers
        self.assertEqual(type(seen[0]["graph_patterns"][0]["occurrences"][0]), tuple)


class ReadOnlyRecord(Saving):
    def test_a_nul_name_in_a_read_only_record_is_refused(self):
        for where in ("record", "result"):
            with self.subTest(where=where):
                mined = result(1)
                mined["record"]["provenance"] = {"a\x00b": "x"}
                mined["record"] = types.MappingProxyType(mined["record"])
                if where == "result":
                    mined = types.MappingProxyType(mined)
                with self.assertRaises(si.InterchangeError) as cm:
                    self.save(mined)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(os.listdir(self.tmp), [])

    def test_a_read_only_record_gets_the_run_check(self):
        mined = result(2)
        mined["record"] = types.MappingProxyType(mined["record"])
        with self.assertRaises(si.InterchangeError) as cm:
            self.save(mined)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_a_valid_read_only_record_is_written_as_a_dict_record(self):
        reference = self.save(result(1))
        os.unlink(os.path.join(self.tmp, "r.json"))
        mined = result(1)
        mined["record"] = types.MappingProxyType(mined["record"])
        self.assertEqual(self.save(types.MappingProxyType(mined)), reference)


class KeyHooks(Saving):
    def test_a_text_subclass_key_is_read_as_its_text(self):
        class K(str):
            pass
        reference = self.save(result(1))
        os.unlink(os.path.join(self.tmp, "r.json"))
        mined = result(1)
        prov = mined["record"].pop("provenance")
        dict.__setitem__(mined["record"], K("provenance"), {K("tool"): "t", "note": "n"})
        self.assertEqual(self.save(mined), reference)
        self.assertEqual(prov["tool"], "t")


class RequestSettingsK13(Base):
    """K13 (C7o): every optional setting is normalized ONCE at the boundary, and the request stores exactly the value that
    is compared and derived: object_id_scheme None or left out is '' (contract C7o), and the label scheme None or left out
    is the request's raw snapshot (contract C5), on the request, the streaming document settings and the compiled writers'
    keywords (R7 sgpminer.save_result, R8 fca.save)."""
    RAW_PLAIN = {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}
    CASES = (({}, ""), ({"object_id_scheme": None}, ""), ({"object_id_scheme": ""}, ""),
             ({"object_id_scheme": "ids"}, "ids"), ({"label_scheme": None}, ""), ({"label_scheme": dict(RAW)}, ""),
             ({"label_scheme": None, "object_id_scheme": None}, ""))

    def graphs(self):
        return [_iso.g(3, [(0, 1, "x")]), _iso.g(3, [(0, 1, "x")]), _iso.g(3, [])]

    def test_the_request_stores_the_compared_values(self):
        s = self.s
        streaming = s._Route(fail=s.Error, engine=False, streaming=True, compared=s._SAVE_SETTINGS)
        for route in (s._R7, streaming):
            for given, oid in self.CASES:
                with self.subTest(streaming=route is streaming, given=given):
                    r = _iso.result([0, 1, 2], [[0, 1]])
                    if route is streaming:                # the members the memory-saving writer reads too (E47)
                        r["record"].update(input_graphs=3, provenance={}, wall_seconds=0.0, diagnostics={})
                    req = s._read_save(route, r, self.graphs(), dict(given))
                    self.assertIs(req.settings["object_id_scheme"], req.object_id_scheme)
                    self.assertEqual((type(req.object_id_scheme), req.object_id_scheme), (str, oid))
                    self.assertIs(req.settings["label_scheme"], req.scheme)
                    self.assertIs(req.engine_settings["label_scheme"], req.scheme)
                    self.assertEqual(_iso.plain(req.scheme), self.RAW_PLAIN)
                    if route is streaming:
                        self.assertEqual(req.document_settings["object_id_scheme"], oid)
                        self.assertNotIn("label_scheme", req.document_settings)

    def test_the_compiled_writers_receive_the_compared_values(self):
        s = self.s
        for name, call in (("save_result", lambda cfg: s.save_result(_iso.result([0, 1, 2], [[0, 1]]), self.graphs(),
                                                                       "x.json", **cfg)),
                           ("fca_save_concept_set", lambda cfg: s.fca.save(self.graphs(), _iso.result([0, 1, 2], [[0, 1]]),
                                                                          "x.json", **cfg))):
            for given, oid in self.CASES:
                with self.subTest(route=name, given=given):
                    self.e.CALLS.clear()
                    call(dict(given))
                    self.assertEqual(self.engine_calls()[0], _iso.written(name))
                    kwargs = self.engine_calls()[1][0][2]
                    self.assertEqual((type(kwargs["object_id_scheme"]), kwargs["object_id_scheme"]), (str, oid))
                    self.assertEqual(_iso.plain(kwargs["label_scheme"]), self.RAW_PLAIN)


class ContractGapsA1(Base):
    """rc21 (5 Dec 2026): the frozen contract's rules that mutation testing found untested. D3(c): an
    identity that is present but malformed, incomplete or of an unknown method is refused, never read as absent. Fail
    closed: a run value that cannot be read, or a recheck whose outcome is UNKNOWN, refuses. The rechecks that need no
    compiled call come before any compiled call. K11: the request holds new exact dicts and tuples only, a dict occurrence
    row is replaced by its pair, and the compiled writer receives exactly these. The object universe identity follows the
    support universe (fca.cpp). Every refusal here comes before any stand-in call; every control is accepted."""
    RAW = {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}
    RUN = {"min_support": 1, "delta_threshold": 1, "max_pattern_number": 10, "adjust_threshold": True,
           "max_graph_size": "-1", "include_single_vertex": True, "support_universe": "scientific",
           "tie_rule": "fail-closed", "object_id_scheme": ""}

    def setUp(self):
        super().setUp()
        import tempfile
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = os.path.join(d.name, "r.json")

    def graphs(self, object_id=None):
        g = {"vertex_labels": ["A", "A"], "edges": [[0, 1, "e"]]}
        if object_id is not None:
            g["object_id"] = object_id
        return [g]

    def result(self, graph_patterns=(), **top):
        # Pass N (E-rc25-37): an arc joins two different patterns; the fixture had a self-arc (0, 0)
        # E-rc25-42: a strict cover ([] strictly inside [0]; delta 1 <= 1 - 0)
        r = {"patterns": [{"extent": [0], "support": 1, "delta": 1}, {"extent": [], "support": 0, "delta": 0}],
             "arcs": [(0, 1)],
             "graph_patterns": [dict(gp) for gp in graph_patterns],
             "record": {"input_graphs": 1, "objects": 1, "object_universe": [0], "final_threshold": 0,
                        "engine_version": "x", "provenance": {}, "wall_seconds": 0.0, "diagnostics": {}}}
  # a retained delta is at or above the final threshold; the empty extent's delta 0 needs final_threshold 0
        r.update(top)
        return r

    def fallback_ids(self, graphs):
        return list(self.s._r.object_ids(graphs, self.s._r.FALLBACK_METHOD, "raw"))

    def with_ids(self, ids, method, **top):
        r = self.result(object_stable_ids=ids, object_id_method=method, **top)
        r["record"]["label_scheme_token"] = "raw"
        return r

    def engine_save(self, r, graphs=None, **config):
        return self.s.save_result(r, self.graphs() if graphs is None else graphs, self.path, **config)

    def streaming_save(self, r, graphs=None, **config):
        with mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            return si.save_result_streaming(r, self.graphs() if graphs is None else graphs, self.path,
                                            label_scheme=dict(self.RAW), **config)

    def refused(self, kind, text, fn):
        self.e.CALLS.clear()
        if os.path.exists(self.path):                 # an accepted save before wrote it: the refusal must write nothing
            os.unlink(self.path)
        with self.assertRaises(kind) as cm:
            fn()
        self.assertIs(type(cm.exception), kind)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [], "a stand-in was called before the refusal")
        self.assertFalse(os.path.exists(self.path))

    def accepted(self, fn, name="save_result"):
        self.e.CALLS.clear()
        fn()
        self.assertEqual(self.engine_calls()[0], [name])

    def test_malformed_ids_without_a_method_are_refused(self):
        """R07: object_stable_ids that are not a list or tuple of text, given without object_id_method, are an incomplete
        and malformed identity: refused, never read as absent."""
        self.accepted(lambda: self.engine_save(self.result()))
        self.accepted(lambda: self.engine_save(self.with_ids(self.fallback_ids(self.graphs()), self.s._r.FALLBACK_METHOD)))
        for ids in ([1], ["x", 2], [None], "SGPO1F.x", 5, {"a": "b"}):
            with self.subTest(ids=ids):
                self.refused(self.s.Error, self.s._r.BAD_ID, lambda: self.engine_save(self.result(object_stable_ids=ids)))

    def test_an_unknown_method_without_ids_is_refused(self):
        """R08: an object_id_method that is not the fallback method or an adapter method, given without ids, is refused,
        never read as absent."""
        for method in ("bogus", "fallback", "adapter", 5, ["adapter:x"]):
            with self.subTest(method=method):
                self.refused(self.s.Error, self.s._r.BAD_ID, lambda: self.engine_save(self.result(object_id_method=method)))

    def test_another_run_scheme_without_a_readable_token_is_refused(self):
        """R12: the run's label scheme differs from the one given: its names are compared, so a scheme without a token is
        refused as differing, and a token that is present but not text is not a valid identity (refused first); the
        same scheme needs no token."""
        settings = dict(min_support=1, delta_threshold=1, max_pattern_number=10)
        texts = {None: self.s._r.NOT_RUN_SETTING.format("label_scheme"), 5: self.s._r.BAD_ID}
        for name, token, refused in (("other", None, True), ("other", 5, True), ("raw", None, False)):
            with self.subTest(name=name, token=token):
                r = self.result()
                scheme = {"name": name, "vertex_attributes": ["label"], "edge_attributes": ["label"]}
                if token is not None:
                    scheme["token"] = token
                r["record"]["effective_config"] = dict(self.RUN, label_scheme=scheme)
                if refused:
                    self.refused(self.s.Error, texts[token], lambda: self.engine_save(r, **settings))
                else:
                    self.accepted(lambda: self.engine_save(r, **settings))

    def test_stored_fallback_ids_with_adapter_graphs_are_refused(self):
        """R15: a result whose stored ids are the fallback ids is saved with graphs that now give adapter ids (every graph
        has an object_id and a scheme is given): the stored method differs from the save's method, so the graphs are not
        the run's graphs, although the stored fallback ids still match these graphs."""
        stored = self.fallback_ids(self.graphs())
        self.assertEqual(stored, self.fallback_ids(self.graphs(object_id="o1")))   # the ids alone would match
        self.accepted(lambda: self.engine_save(self.with_ids(stored, self.s._r.FALLBACK_METHOD)))
        self.refused(self.s.Error, self.s._r.NOT_RUN,
                     lambda: self.engine_save(self.with_ids(stored, self.s._r.FALLBACK_METHOD), self.graphs(object_id="o1"),
                                              object_id_scheme="s"))

    def test_ids_that_cannot_be_derived_are_refused(self):
        """R16: when the stored ids cannot be derived from the graphs (a graph without labels under the fallback method),
        the recheck's outcome is UNKNOWN and refuses. The public routes refuse such graphs earlier (shown here), so the
        recheck is called directly, as a fail-closed guard."""
        s, R = self.s, self.s._r                      # rc25: the one recheck is RULES' R46 (check_run)
        self.refused(s.Error, "", lambda: self.engine_save(self.result(), [{"edges": []}]))
        ids = ("SGPO1F." + "0" * 64,)
        r = {"record": {"label_scheme_token": "raw"}, "object_stable_ids": ids, "object_id_method": s._r.FALLBACK_METHOD}
        unlabelled = ({"vertex_attributes": (), "edges": ()},)         # a read graph without labels (RULES' form)
        self.assertIsNone(R.object_ids(unlabelled, s._r.FALLBACK_METHOD, "raw"))          # D7: None
        with self.assertRaises(R.Refusal) as cm:      # UNKNOWN refuses (fail closed)
            R.check_run(unlabelled, r, method=s._r.FALLBACK_METHOD)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        G = ({"vertex_labels": ("A",), "edges": ()},)          # control: derivable ids that match
        r["object_stable_ids"] = R.object_ids(G, s._r.FALLBACK_METHOD, "raw")
        self.assertIsInstance(R.check_run(G, r, method=s._r.FALLBACK_METHOD), R.Identity)
        self.assertEqual(self.e.CALLS, [])

    def test_saved_patterns_that_cannot_be_rechecked_are_refused_before_any_compiled_call(self):
        """R17: a result with stored ids whose saved graph patterns are not in the form the recheck reads (a self-loop, a
        repeated edge, occurrence sources that do not match the occurrences) cannot be rechecked: refused at once, before
        the compiled label scheme token and containment calls."""
        good = {"id": PB_ID({"vertex_labels": ["A", "A"], "edges": [[0, 1, "e"]]}), "vertex_labels": ["A", "A"], "edges": [[0, 1, "e"]], "extent": [0],
                "occurrences": []}
        ids = self.fallback_ids(self.graphs())
        # the binding gives exact 0/1 whole numbers (UIntList); rc23 (#17): any other cell (True here) is refused
        with mock.patch.object(self.e, "fca_concept_incidence", lambda patterns, hosts: [[True] * len(patterns)
                                                                                      for _ in hosts]):
            with self.assertRaises(si.InterchangeError) as cm:          # refused at the containment (compiled)
                self.streaming_save(self.with_ids(ids, self.s._r.FALLBACK_METHOD, graph_patterns=[good]))
            self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
            self.assertFalse(os.path.exists(self.path))
        contained = lambda patterns, hosts: [[1] * len(patterns) for _ in hosts]
        with mock.patch.object(self.e, "fca_concept_incidence", contained):
            self.e.CALLS.clear()
            self.streaming_save(self.with_ids(ids, self.s._r.FALLBACK_METHOD, graph_patterns=[good]))
            self.assertTrue(os.path.exists(self.path))               # control: accepted and written
            os.unlink(self.path)
            for name, gp in (("self-loop", dict(good, edges=[[0, 0, "e"]])),
                             ("repeated edge", dict(good, edges=[[0, 1, "e"], [1, 0, "e"]])),
                             ("sources", dict(good, occurrences=[(0, [0, 1])], occurrence_sources=[[], []]))):
                with self.subTest(pattern=name):
                    r = self.with_ids(ids, self.s._r.FALLBACK_METHOD, graph_patterns=[gp])
                    self.refused(si.InterchangeError, self.s._NOT_SAVED_GRAPHS, lambda: self.streaming_save(r))
                    self.refused(self.s.Error, self.s._NOT_SAVED_GRAPHS, lambda: self.engine_save(r))

    def test_the_request_holds_plain_containers_and_dict_rows_as_pairs(self):
        """R30 and N17 (K11): the request's settings and engine settings are exact dicts, everything it holds is an exact
        dict or tuple, a dict occurrence row is held as its pair (graph, host vertices), and the compiled writer receives
        exactly these: keywords of exact types and the result with the pair."""
        import collections.abc
        s = self.s
        r = self.result(graph_patterns=[{"id": PB_ID({"vertex_labels": ["A"], "edges": []}), "vertex_labels": ["A"], "edges": [], "extent": [0],
                                         "occurrences": [{"graph": 0, "host_vertex": [1], "host_source": []}]}])
        seen, real = [], s._read_save                   # rc25: the engine route reads through the one RULES reader

        def keep(*a, **k):
            seen.append(real(*a, **k))
            return seen[-1]
        streaming = s._Route(fail=s.Error, engine=False, streaming=True, compared=s._SAVE_SETTINGS)
        with mock.patch.object(s, "_read_save", keep):
            self.accepted(lambda: self.engine_save(r, min_support=1, object_universe=[0]))
        seen.append(s._read_save(streaming, r, self.graphs(), {"min_support": 1, "object_universe": [0]}))   # rc25
        for req in seen:
            with self.subTest(streaming=req.document_settings is not None):
                self.assertIs(type(req.settings), dict)
                self.assertIs(type(req.engine_settings), dict)
                self.assertEqual(req.result["graph_patterns"][0]["occurrences"], ((0, (1,)),))
                todo = [getattr(req, name) for name in type(req).__slots__]
                while todo:
                    x = todo.pop()
                    if isinstance(x, (dict, list, tuple, set, frozenset, collections.abc.Mapping, collections.abc.Iterable)) \
                            and not isinstance(x, (str, bytes)):
                        self.assertIn(type(x), (dict, tuple), "the request holds a %s" % type(x).__name__)
                        todo.extend(x.values() if type(x) is dict else x)
        args, kwargs = self.engine_calls()[1][0][1], self.engine_calls()[1][0][2]
        self.assertIs(type(kwargs), dict)
        self.assertEqual({k: type(v) for k, v in kwargs.items()},
                         {k: type(v) for k, v in seen[0].engine_settings.items()})
        self.assertIs(args[0], seen[0].result)
        self.assertEqual(type(args[0]["graph_patterns"][0]["occurrences"][0]), tuple)

    def test_the_universe_identity_follows_the_support_universe(self):
        """R38: the object universe identity is derived (fca.cpp) from the object ids with the support universe of the
        settings: for 'all' (all-transactions) the ids outside the universe are part of it, for 'scientific' they are
        not. Computed here independently with the test oracle object_stable_id_fallback."""
        import hashlib
        graphs = [{"vertex_labels": ["A"], "edges": []}, {"vertex_labels": ["B"], "edges": []}]
        r = self.result()
        r["record"].update(input_graphs=2, objects=1, object_universe=[0])
        found = {}
        for support in ("scientific", "all"):
            with self.subTest(support=support), mock.patch.dict(sys.modules, {"sgpminer": self.s}):
                doc = si.build_document(r, graphs, {"support_universe": support, "object_universe": [0]}, None, "GC1")
                token = doc["mining_parameters"]["label_scheme"]["token"]
                ids = [object_stable_id_fallback(g, token, "GC1") for g in graphs]
                self.assertEqual(list(doc["universe"]["object_stable_ids"]), ids)
                text = "U:\n" + ids[0] + "\n" + ("S:\n" + ids[1] + "\n" if support == "all" else "")
                found[support] = doc["universe"]["object_universe_id"]
                self.assertEqual(found[support], "SGPU1." + hashlib.sha256(text.encode("utf-8")).hexdigest())
        self.assertNotEqual(found["scientific"], found["all"])


class StagingNames(HARNESS.Folder):
    def save(self, name, exclusive):
        path = os.path.join(self.root, name)
        with mock.patch.dict(sys.modules, {"sgpminer": HARNESS.stand_in_engine()}):
            si.save_result_streaming(HARNESS.tiny_result(), HARNESS.GRAPHS, path, label_scheme=HARNESS.RAW,
                                     exclusive=exclusive, **HARNESS.CFG)
        return path

    # Pass N (E-rc25-41): a test of the NAMED staging entry, now the fallback where an unnamed file cannot be made
    # (os.O_TMPFILE 0); the unnamed route: test_rc25_passn
    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_a_name_of_the_earlier_maximum_length_still_fits(self):
        limit = os.pathconf(self.root, "PC_NAME_MAX")
        real = os.open
        for name in ("r" * (limit - len(".partial-") - 8 - len(".json")) + ".json",   # the earlier maximum
                     "q" * (limit - len(".json")) + ".json"):                          # the full maximum fits too
            staged = []

            def spy(path, flags, *a, **k):
                if os.fsdecode(path).startswith("staged-"):                    # inside the private folder
                    staged.append((os.fsdecode(path), os.path.basename(os.readlink("/proc/self/fd/%d" % k["dir_fd"]))))
                return real(path, flags, *a, **k)
            with self.subTest(length=len(name)), mock.patch.object(os, "open", spy):
                path = self.save(name, False)
                self.assertEqual(os.listdir(self.root), [name], "the save did not complete")
                self.assertTrue(os.path.getsize(path) > 0)
                self.assertEqual(len(staged), 1)
                self.assertRegex(staged[0][0], r"^staged-[0-9a-f]{8}$")
                self.assertRegex(staged[0][1], r"^\.sgp-stage-[0-9a-f]{12}$")
                os.unlink(path)

    def test_staging_works_without_o_nofollow(self):
        for exclusive in (False, True):
            with self.subTest(exclusive=exclusive):
                name = "x%s.json" % exclusive
                with mock.patch.dict(os.__dict__):
                    del os.__dict__["O_NOFOLLOW"]
                    self.assertFalse(hasattr(os, "O_NOFOLLOW"))
                    self.save(name, exclusive)
                self.assertIn(name, os.listdir(self.root), "the save did not complete without os.O_NOFOLLOW")
        self.assertTrue(hasattr(os, "O_NOFOLLOW"))


class Docs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(PKG, *parts), encoding="utf-8") as fh:
            return " ".join(fh.read().split())

    def test_what_is_copied_and_which_subclasses_are_accepted(self):
        manual = self.read("docs", "MANUAL.md")
        self.assertNotIn("Dict and list subclasses are accepted and read by their stored contents only", manual,
                         "old scope wording present")
        self.assertNotIn("SGP-Miner takes one plain copy of each dict, list or tuple you give it", manual,
                         "old scope wording present")
        self.assertNotIn("The graphs are not copied", manual, "old graphs wording present")
        for phrase in ("`mine()` and `Miner.mine()` require exact containers (§5)",                  # current wording
                       "the engine's writer (`sgpminer.save_result`) refuses a result, record or pattern that is not a dict",
                       "What is copied by a save (both writers, and `sgpminer.save_result` and `fca.save`): at the start "
                       "of a save the result is read once, field by field",                                  # current wording
                       "its run settings (`effective_config`), provenance, diagnostics",
                       "The graphs are copied once at the start of a save (a dict graph by its stored items, a mapping graph "
                       "by one call of its `items()`), and the checks, the run check and the writing read only "
                       "that copy"):   # the private graph snapshot
            self.assertIn(phrase, manual, "scope wording missing")

    def test_the_sticky_bit_exception(self):
        manual = self.read("docs", "MANUAL.md")
        self.assertIn("refuses a parent folder that other users can write to (writable by group or others), unless that "
                      "folder has the sticky bit set", manual, "sticky-bit exception missing")
        self.assertIn("save's staging name keeps its earlier length", " ".join(self.read("CHANGELOG.md").split()))


if __name__ == "__main__":
    unittest.main()
