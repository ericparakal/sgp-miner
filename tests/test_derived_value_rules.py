# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks of the save routes' derived values (no compiled engine is loaded: the package's own Python code runs with the
faithful stand-in `_sgpminer` of test_python_boundary, whose writers write real documents).

- Identity validity: a stored identity that is present but malformed is refused as not valid, before any comparison.
- One token: every stored token (the record's, the run settings', each pattern id's) must be the save's token.
- Stored identities follow from the request: object ids by the writers' own derivation; a pattern id and its canonical
  text from the pattern's graph (one canonical call per graph pattern).
- One fixed raw scheme: the exported RAW_LABEL_SCHEME is never read by a save; edge_attributes left out means none.
- The engine's writers write into a private staging folder; the file is read back and replaces the target only if it
  equals the request (every refusal class below leaves an existing target byte-identical, with the same inode and mode).
- fca.save reads `intents` once, before any compiled call; the selection written is the record's.
- The path is converted once, before any compiled call.
- The loaders refuse an adapter method whose name is not the stored object_id_scheme."""
import gzip, hashlib, json, os, sys, tempfile, unittest, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
import test_python_boundary as PB  # noqa: E402
import standin_engine_writer as W  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()

RAW = {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}
SETTINGS = {"min_support": 1, "delta_threshold": 1, "max_pattern_number": 10}
BAD_ID = "the result's graph identity is not valid"
RUN_SCHEME = "a setting differs from the run's setting: 'label_scheme'"
GP_ID = "a saved pattern's identity does not follow from its graph"
PROV = "a provenance name or value is not text; such a file could not be loaded"
READBACK = "the engine's writer wrote a different '{}' from the checked request; nothing was written"


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def graphs():
    return [{"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}, {"vertex_labels": ["A"], "edges": []}]


def pattern(token="raw", labels=("A",), edges=()):
    g = {"vertex_labels": list(labels), "edges": [list(e) for e in edges]}
    canonical = W.canonical_serialization(g)
    return dict(g, id="SGP1.%s.%s" % (token, sha(canonical)), canonical=canonical, extent=[0, 1],
                occurrences=[(0, [0]), (1, [0])])


def mined(token="raw", scheme=None, **record):
    scheme = scheme or RAW
    rec = {"input_graphs": 2, "objects": 2, "object_universe": [0, 1], "final_threshold": 1, "engine_version": "x",
           "provenance": {"tool": "t"}, "wall_seconds": 0.5, "diagnostics": {"d": 1.25}, "label_scheme_token": token,
           "effective_config": {"min_support": 1, "delta_threshold": 1, "max_pattern_number": 10,
                                "adjust_threshold": True, "max_graph_size": "-1", "include_single_vertex": True,
                                "support_universe": "scientific", "tie_rule": "fail-closed", "object_id_scheme": "",
                                "label_scheme": dict(scheme, token=token)}}
    rec.update(record)
    return {"patterns": [{"extent": [0, 1], "delta": 1}], "arcs": [], "graph_patterns": [pattern(token)], "record": rec}


def contains(pattern_graph, host):
    """Brute-force subgraph containment for the small graphs here (labels and labelled edges preserved)."""
    import itertools
    pl, hl = list(pattern_graph["vertex_labels"]), list(host["vertex_labels"])
    pe = [(min(a, b), max(a, b), lab) for a, b, lab in pattern_graph["edges"]]
    he = {(min(a, b), max(a, b)): lab for a, b, lab in host["edges"]}
    for m in itertools.permutations(range(len(hl)), len(pl)):
        if all(hl[m[i]] == pl[i] for i in range(len(pl))) and \
                all(he.get((min(m[a], m[b]), max(m[a], m[b]))) == lab for a, b, lab in pe):
            return True
    return False


class Rules(PB.Base):
    def setUp(self):
        super().setUp()
        self.e.FAITHFUL["fca_concept_incidence"] = lambda descs, hosts: [
            [int(all(contains(p, h) for p in d)) for d in descs] for h in hosts]
        self.writer_save = self.e.FAITHFUL["save_result"]
        self.concept_save = self.e.FAITHFUL["fca_save_concept_set"]

    def save(self, result, path="out.json", **cfg):
        return self.s.save_result(result, graphs(), path, **dict(SETTINGS, **cfg))

    def refused_with(self, text, fn, *a, **k):
        with self.assertRaises(self.s.Error) as cm:
            fn(*a, **k)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def doc(self, path="out.json"):
        with open(path, "rb") as fh:
            raw = fh.read()
        return json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)

    # ---- rule V ----
    def test_malformed_identities_are_not_valid(self):
        cases = []
        r = mined(); r["object_id_method"] = "adapter:"; r["object_stable_ids"] = ["SGPO1A." + "0" * 64] * 2
        cases.append(("bare adapter method", r))
        r = mined(); r["object_id_method"] = "adapter:a\x00b"; r["object_stable_ids"] = ["SGPO1A." + "0" * 64] * 2
        cases.append(("NUL in the method", r))
        r = mined(); r["object_id_method"] = "adapter:\ud800"; r["object_stable_ids"] = ["SGPO1A." + "0" * 64] * 2
        cases.append(("surrogate in the method", r))
        r = mined(); r["record"]["label_scheme_token"] = "\ud800"
        cases.append(("surrogate token", r))
        r = mined(); r["graph_patterns"][0]["id"] = "p"
        cases.append(("malformed pattern id", r))
        r = mined(); r["object_stable_ids"] = ["SGPO1F." + "0" * 64] * 2
        cases.append(("ids without a method", r))
        r = mined(); r["object_id_method"] = "fallback:as-supplied-serialization"
        r["object_stable_ids"] = ["SGPO1A." + "0" * 64] * 2
        cases.append(("ids of the other method", r))
        r = mined(); r["object_id_method"] = "fallback:as-supplied-serialization"
        r["object_stable_ids"] = ["SGPO1F." + "0" * 64] * 2; del r["record"]["label_scheme_token"]
        cases.append(("fallback without the record token", r))
        r = mined(); r["record"]["effective_config"]["label_scheme"]["token"] = "raw~0123456789ab"
        cases.append(("run token not from its parts", r))
        r = mined(); r["object_id_method"] = "adapter:K"; r["object_stable_ids"] = ["SGPO1A." + "0" * 64] * 2
        r["record"]["effective_config"]["object_id_scheme"] = "L"
        cases.append(("adapter suffix not the run's object_id_scheme", r))
        for what, r in cases:
            with self.subTest(what):
                self.e.CALLS.clear()
                self.refused_with(BAD_ID, self.save, r)
                self.assertEqual(self.e.CALLS, [], "a compiled call came before the refusal")
                self.assertFalse(os.path.exists("out.json"))

    # ---- rule T ----
    def test_a_resave_under_another_scheme_is_refused_when_identities_are_stored(self):
        other = {"name": "el", "vertex_attributes": ["label"], "edge_attributes": ["label"]}
        el = W.token("el", ["label"], ["label"], ValueError)
        r = mined()                                   # the record token is raw; the run's scheme (no token) is el
        r["graph_patterns"] = []
        r["record"]["effective_config"]["label_scheme"] = dict(other)
        self.refused_with(RUN_SCHEME, self.save, r, label_scheme=other)
        r = mined(token=el, scheme=other)             # the run token is el; saved under raw
        del r["record"]["label_scheme_token"]
        r["graph_patterns"] = []
        self.refused_with(RUN_SCHEME, self.save, r)
        r = mined()                                   # a pattern id with the raw token, saved under el
        del r["record"]["label_scheme_token"]
        r["record"]["effective_config"]["label_scheme"] = dict(other)
        self.refused_with(RUN_SCHEME, self.save, r, label_scheme=other)
        self.assertFalse(os.path.exists("out.json"))
        r = mined(token=el, scheme=other)             # control: every token is el
        r["graph_patterns"] = [pattern(el)]
        self.save(r, label_scheme=other)

    # ---- rule R ----
    def test_pattern_identities_follow_from_their_graphs(self):
        r = mined(); r["graph_patterns"][0]["canonical"] = "other"
        self.refused_with(GP_ID, self.save, r)
        r = mined(); del r["graph_patterns"][0]["id"]
        self.refused_with(GP_ID, self.save, r)
        r = mined(); r["graph_patterns"][0]["id"] = "SGP1.raw." + "0" * 64
        self.refused_with(GP_ID, self.save, r)
        self.assertFalse(os.path.exists("out.json"))
        r = mined(); del r["graph_patterns"][0]["canonical"]  # absent: derived, written
        self.save(r)
        self.assertEqual(self.doc()["scientific"]["graph_patterns"][0]["canonical"], pattern()["canonical"])

    def test_stored_object_ids_follow_from_the_request(self):
        g = graphs()
        ids = [W._ids(g, {"object_id_scheme": "", "scheme": ("raw", [], [], "raw", "")}, ValueError)[0][i] for i in (0, 1)]
        r = mined(); r["object_id_method"] = "fallback:as-supplied-serialization"; r["object_stable_ids"] = list(ids)
        self.save(r)
        self.assertEqual(self.doc()["universe"]["object_stable_ids"], ids)
        r = mined(); r["object_id_method"] = "fallback:as-supplied-serialization"
        r["object_stable_ids"] = [ids[1], ids[0]]
        self.refused_with("the graphs given are not the run's graphs: they do not match the result's graph identity",
                          self.save, r)

    # ---- C4 ----
    def test_the_exported_raw_scheme_is_never_read_by_a_save(self):
        import sgp_miner_api
        import result_writer
        before = {}
        for mutate in (False, True):
            with self.subTest(mutated=mutate):
                if mutate:
                    self.s.RAW_LABEL_SCHEME["name"] = "changed"
                    self.s.RAW_LABEL_SCHEME["vertex_attributes"].append("other")
                    self.s.RAW_LABEL_SCHEME.pop("edge_attributes")
                outs = {}
                self.save(mined(), "r7.json")
                outs["r7"] = open("r7.json", "rb").read()
                self.save(mined(), "r7n.json", label_scheme=None)
                outs["r7n"] = open("r7n.json", "rb").read()
                import streaming_interchange as si
                with unittest.mock.patch.dict(sys.modules, {"sgpminer": self.s}):
                    si.save_result_streaming(mined(), graphs(), "srs.json", None, **SETTINGS)
                    outs["srs"] = open("srs.json", "rb").read()
                    sgp_miner_api.save_result(mined(), graphs(), "api.json", **SETTINGS)
                    outs["api"] = open("api.json", "rb").read()
                if not mutate:
                    before = outs
                else:
                    self.assertEqual(outs, before)
        self.assertEqual(len({before["r7"], before["r7n"], before["srs"], before["api"]}), 1,
                         "the routes wrote different bytes")

    def test_a_scheme_without_edge_attributes_is_accepted_everywhere(self):
        scheme = {"name": "v", "vertex_attributes": ["label"]}
        token = W.token("v", ["label"], [], ValueError)
        r = mined(token=token, scheme=dict(scheme, edge_attributes=[]))
        r["graph_patterns"] = [pattern(token)]
        self.save(r, label_scheme=scheme)
        mp = self.doc()["mining_parameters"]["label_scheme"]
        self.assertEqual((mp["edge_attributes"], mp["token"]), ([], token))
        import streaming_interchange as si
        with unittest.mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            si.save_result_streaming(r, graphs(), "s.json", scheme, **SETTINGS)
        self.assertEqual(open("s.json", "rb").read(), open("out.json", "rb").read())

    def test_a_scheme_name_that_is_not_utf8_is_refused(self):
        for field, scheme in (("vertex_attributes", {"name": "v", "vertex_attributes": ["\ud800"]}),
                              ("edge_attributes", {"name": "v", "vertex_attributes": ["a"], "edge_attributes": ["\udfff"]}),
                              ("name", {"name": "\ud800", "vertex_attributes": ["a"]})):
            with self.subTest(field):
                self.e.CALLS.clear()
                self.refused_with("'label_scheme': '%s' must be text that can be written as UTF-8" % field,
                                  self.save, mined(), label_scheme=scheme)
                self.assertEqual(self.e.CALLS, [])

    def test_nul_in_attribute_names_is_written_in_full(self):
        scheme = {"name": "n", "vertex_attributes": ["a\x00b"], "edge_attributes": []}
        token = W.token("n", ["a\x00b"], [], ValueError)
        r = mined(token=token, scheme=scheme)
        r["graph_patterns"] = [pattern(token)]
        self.save(r, label_scheme=scheme)
        self.assertEqual(self.doc()["mining_parameters"]["label_scheme"]["definition"], "v=[3:a\x00b];e=[]")

    def test_a_binding_token_that_differs_is_refused(self):
        self.e.FAITHFUL["label_scheme_token"] = lambda s: ("other", "v=[5:label];e=[5:label]")
        self.refused_with("the engine's label-scheme token differs from the checked request's; nothing was written",
                          self.save, mined())
        self.assertNotIn("save_result", [c[0] for c in self.e.CALLS])
        self.assertFalse(os.path.exists("out.json"))

    # ---- provenance, item by item ----
    def test_provenance_first_fault_in_stored_order(self):
        for prov in ({"a": 1}, {1: "a"}, {"a": "b", "c": None}):
            with self.subTest(prov=repr(prov)):
                self.e.CALLS.clear()
                self.refused_with(PROV, self.save, mined(provenance=prov))
                self.assertEqual(self.e.CALLS, [])
        self.refused_with("a provenance or diagnostics name contains a NUL character; such a file could not be loaded",
                          self.save, mined(provenance={"a\x00": "x", "b": 2}))
        self.refused_with(PROV, self.save, mined(provenance={"b": 2, "a\x00": "x"}))

    # ---- staged write, read-back, publication ----
    def target(self, kind):
        """An existing target: a file (content, inode, mode recorded), or a link to one."""
        os.makedirs("t", exist_ok=True)
        with open("t/keep.json", "wb") as fh:
            fh.write(b"EARLIER \x00\xff")
        os.chmod("t/keep.json", 0o640)
        path = "t/keep.json"
        if kind == "link":
            os.symlink("keep.json", "t/link.json")
            path = "t/link.json"
        return path, self.state(path)

    def state(self, path):
        st = os.lstat(path)
        out = [(st.st_dev, st.st_ino, st.st_mode)]
        if os.path.islink(path):
            st2 = os.stat(path)
            out.append((st2.st_dev, st2.st_ino, st2.st_mode, os.readlink(path)))
        with open(path, "rb") as fh:
            out.append(fh.read())
        return out

    def writer(self, change):
        """The stand-in writer, followed by `change(path)` on what it wrote."""
        faithful = self.e.FAITHFUL["save_result"]

        def write(r, g, p, **k):
            out = faithful(r, g, p, **k)
            change(p)
            return out
        self.e.FAITHFUL["save_result"] = write

    def test_every_readback_refusal_leaves_the_target_untouched(self):
        def edit(old, new):
            def change(p):
                with open(p, "rb") as fh:
                    data = fh.read()
                with open(p, "wb") as fh:
                    fh.write(data.replace(old, new, 1))
            return change

        def rewrite(fn):
            def change(p):
                with open(p, "rb") as fh:
                    data = fh.read()
                with open(p, "wb") as fh:
                    fh.write(fn(data))
            return change

        def rehash(doc_change):
            def fn(data):
                doc = json.loads(data)
                doc_change(doc)
                doc.pop("content_sha256")
                return W._finish(doc)
            return fn

        def link(p):
            os.unlink(p)
            os.symlink("/dev/null", p)

        def gone(p):
            os.unlink(p)

        def boom(*a):
            raise RuntimeError("an error inside the read-back")
        # E-rc25-25: a rehashed document that differs from the request (field, universe, scheme) is no longer refused per
        # save on the compiled routes (no per-save prediction); it is detected by qualification (ARCH §3 F7b). The stored-
        # file pass (E-rc25-24, mode SELF) still refuses every case below: the stored text does not match its own hash,
        # or the stored entry cannot be verified.
        classes = [
            ("content hash", "content", edit(b'"content_sha256":"', b'"content_sha256":"0')),
            ("truncation", "content", rewrite(lambda d: d[:-20])),
            ("bytes after the document", "content", rewrite(lambda d: d + b"{}\n")),
            ("not canonical", "content", rewrite(lambda d: d.replace(b'":', b'": ', 1))),
            ("not a regular file", "content", link),
            ("no file", "content", gone),
        ]
        for kind in ("file", "link"):
            for what, field, change in classes:
                # Pass N (E-rc25-41): "not a regular file" and "no file" change the staged ENTRY: refused on the named
                # staging (the fallback, os.O_TMPFILE 0); on the unnamed route the written, verified file is published
                named = unittest.mock.patch.object(os, "O_TMPFILE", 0 if what in ("not a regular file", "no file")
                                                   else os.O_TMPFILE)
                with self.subTest(kind=kind, what=what), named:
                    self.e.FAITHFUL["save_result"] = self.writer_save
                    path, before = self.target(kind)
                    self.writer(change)
                    # rc23 (E37): the hash read-back names 'content' for every refusal (`field` was rc22's member)
                    self.refused_with(READBACK.format("content"), self.save, mined(), path)
                    self.assertEqual(self.state(path), before, "the target changed")
                    self.assertEqual([n for n in os.listdir("t") if n.startswith(".sgp-stage-")], [])
                    for name in os.listdir("t"):
                        os.unlink(os.path.join("t", name))
        self.e.FAITHFUL["save_result"] = self.writer_save
        path, before = self.target("file")
        # rc25: the predictable routes' read-back (_hash_read_back) is replaced by the stored-file pass and its SELF
        # check (_self_check, E-rc25-24); the property (an error inside the check refuses, target kept) stays
        original = self.s._self_check
        self.s._self_check = boom
        try:
            self.refused_with(READBACK.format("content"), self.save, mined(), path)
        finally:
            self.s._self_check = original
        self.assertEqual(self.state(path), before)

    def test_gzip_readback_refusals(self):
        def gz(fn):
            def change(p):
                with open(p, "rb") as fh:
                    data = fh.read()
                with open(p, "wb") as fh:
                    fh.write(fn(data))
            return change
        for what, fn in (("incomplete stream", lambda d: d[:-8]), ("trailing data", lambda d: d + b"\x00"),
                         ("second member", lambda d: d + d), ("not gzip", lambda d: b"x" + d[1:])):
            with self.subTest(what):
                self.e.FAITHFUL["save_result"] = self.writer_save
                path, before = self.target("file")
                os.replace(path, "t/keep.json.gz")
                path, before = "t/keep.json.gz", self.state("t/keep.json.gz")
                self.writer(gz(fn))
                self.refused_with(READBACK.format("content"), self.save, mined(), path)
                self.assertEqual(self.state(path), before)
                for name in os.listdir("t"):
                    os.unlink(os.path.join("t", name))

    def test_a_valid_save_replaces_a_link_and_keeps_its_target(self):
        path, before = self.target("link")
        self.save(mined(), path)
        self.assertFalse(os.path.islink(path))
        with open("t/keep.json", "rb") as fh:
            self.assertEqual(fh.read(), b"EARLIER \x00\xff")
        self.assertEqual(self.doc(path)["kind"], "mining-result")
        self.save(mined(), "t/plain.json.gz")
        self.assertEqual(self.doc("t/plain.json.gz")["kind"], "mining-result")
        self.assertEqual([n for n in os.listdir("t") if n.startswith(".sgp-stage-")], [])

    def test_corner_values_are_predicted_as_the_writer_writes_them(self):
        for wall in (-0.0, 1e55, 0.0000005, 2.5e-7, -1e54):        # finite, and their "%.6f" text fits 63 bytes
            with self.subTest(wall=repr(wall)):
                r = mined(wall_seconds=wall, diagnostics={"é": wall, "z": 1.0})
                del r["record"]["effective_config"]
                self.save(r, max_graph_size=9223372036854775807)
                text = self.doc()["non_scientific"]["wall_seconds"]
                self.assertEqual(text, "%.6f" % wall)      # E-rc25-12: one "%.6f" formatter (the predictor's copy is removed)
        r = mined()
        g = graphs()
        g[0]["edges"] = [[0, 1, "漢字"]]
        g[1] = {"vertex_labels": ["A"] * 12, "edges": [[10, 2, "\U0001f600"], [1, 11, "a"]]}
        del r["record"]["effective_config"]
        self.s.save_result(r, g, "k1.json", **SETTINGS)
        self.assertEqual(self.doc("k1.json")["kind"], "mining-result")

    # ---- E19: measurements the writers cannot write exactly are refused on every route ----
    def engine_routes(self, result_fn=None, **cfg):
        """(name, save(path)) for every route that reaches the engine's writer (R4/W0e through the package writer, R7, R8)
        and the memory-saving routes (R1, SRS)."""
        import result_writer
        import sgp_miner_api
        import streaming_interchange as si
        make = result_fn or mined
        settings = dict(SETTINGS, **cfg)

        def engine(fn):
            def run(path):
                with unittest.mock.patch.object(result_writer, "SELECTED", "engine"):
                    return fn(path)
            return run
        return [("R7", lambda p: self.s.save_result(make(), graphs(), p, **settings)),
                ("R8", lambda p: self.s.fca.save(graphs(), make(), p, intents=False, **settings)),
                ("W0e", engine(lambda p: result_writer._save_result(self.s, make(), graphs(), p, **settings))),
                ("R4", engine(lambda p: sgp_miner_api.save_result(make(), graphs(), p, **settings))),
                ("R1", lambda p: sgp_miner_api.save_result(make(), graphs(), p, **settings)),
                ("SRS", lambda p: si.save_result_streaming(make(), graphs(), p, None, **settings))]

    def test_measurements_that_cannot_be_written_are_refused_on_every_route(self):
        import streaming_interchange as si
        nan = float("nan")
        for field, value in (("wall_seconds", nan), ("wall_seconds", -nan), ("wall_seconds", float("inf")),
                             ("wall_seconds", float("-inf")), ("wall_seconds", 1e56), ("diagnostics", float("inf")),
                             ("diagnostics", -nan), ("diagnostics", -1e56)):
            text = "'%s' must be a finite number that can be written in the file" % field
            make = (lambda f=field, v=value: mined(**({"wall_seconds": v} if f == "wall_seconds" else
                                                       {"diagnostics": {"d": 1.0, "e": v}})))
            for name, save in self.engine_routes(make):
                with self.subTest(field=field, value=repr(value), route=name):
                    self.e.CALLS.clear()
                    with self.assertRaises(Exception) as cm:
                        save("m.json")
                    want = si.InterchangeError if name in ("R1", "SRS") else self.s.Error
                    self.assertIs(type(cm.exception), want)
                    self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                    self.assertEqual(self.e.CALLS, [])
                    self.assertFalse(os.path.exists("m.json"))
        outs = {}
        for name, save in self.engine_routes(lambda: mined(wall_seconds=1e55)):   # 63 bytes: accepted, same bytes
            save(name + ".json")
            outs[name] = open(name + ".json", "rb").read() if name != "R8" else None
        self.assertEqual(len({v for v in outs.values() if v is not None}), 1)

    # ---- E20, E21, E22 ----
    def test_checks_without_a_compiled_call_refuse_first(self):
        def two_faults():
            r = mined()
            r["graph_patterns"][0]["canonical"] = "other"             # a fault found only by a compiled call
            r["record"]["effective_config"]["min_support"] = 7         # a fault found without one
            return r
        for name, save in self.engine_routes(two_faults):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                with self.assertRaises(Exception) as cm:
                    save("m.json")
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                # E-rc25-29: E20 (checks without a compiled call first) is discontinued; a refused save still makes no
                # compiled writer call
                self.assertEqual([c for c in self.e.CALLS if c[0] in ("save_result", "fca_save_concept_set")], [])

    def test_the_reserved_raw_name_is_refused_before_the_run_settings_on_every_route(self):
        bad = {"name": "raw", "vertex_attributes": ["label", "charge"], "edge_attributes": ["label"]}
        import sgp_miner_api
        import streaming_interchange as si

        def faults():
            r = mined()
            r["record"]["effective_config"]["min_support"] = 7          # a run-setting fault as well
            return r
        routes = [(n, f) for n, f in self.engine_routes(faults, label_scheme=bad) if n != "SRS"]
        routes.append(("SRS", lambda p: si.save_result_streaming(faults(), graphs(), p, bad, **SETTINGS)))
        import streaming_interchange as si
        for name, save in routes:
            with self.subTest(route=name):
                self.e.CALLS.clear()
                with self.assertRaises(Exception) as cm:
                    save("m.json")
                # the route's class: InterchangeError on the memory-saving routes, sgpminer.Error on the engine routes
                self.assertIs(type(cm.exception), si.InterchangeError if name in ("R1", "SRS") else self.s.Error)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(self.e.CALLS, [])

    def test_a_missing_canonical_is_derived_as_the_engine_route_writes_it(self):
        def no_canonical():
            r = mined()
            del r["graph_patterns"][0]["canonical"]
            return r
        outs = {}
        for name, save in self.engine_routes(no_canonical):
            if name != "R8":
                save(name + ".json")
                outs[name] = open(name + ".json", "rb").read()
        self.assertEqual(len(set(outs.values())), 1, "the routes wrote different bytes")
        self.assertEqual(self.doc("SRS.json")["scientific"]["graph_patterns"][0]["canonical"], pattern()["canonical"])

    # ---- read-back defects: a folder, any exception, the hash field ----
    def concept_writer(self, change):
        faithful = self.e.FAITHFUL["fca_save_concept_set"]

        def write(g, r, i, p, **k):
            out = faithful(g, r, i, p, **k)
            change(p)
            return out
        self.e.FAITHFUL["fca_save_concept_set"] = write

    def staged_cases(self, change, field="content", kinds=("R7", "R8", "W0e", "R4")):
        for name, save in self.engine_routes():
            if name not in kinds:
                continue
            with self.subTest(route=name):
                self.e.FAITHFUL["save_result"] = self.writer_save
                path, before = self.target("file")
                self.writer(change)
                self.concept_writer(change)
                self.refused_with(READBACK.format(field), save, path)
                self.assertEqual(self.state(path), before, "the target changed")
                self.assertEqual([n for n in os.listdir("t") if n.startswith(".sgp-")], [], "staging was left")
                for name_ in os.listdir("t"):
                    os.unlink(os.path.join("t", name_))
                self.setUp_writers()

    def setUp_writers(self):
        self.e.FAITHFUL["save_result"] = self.writer_save
        self.e.FAITHFUL["fca_save_concept_set"] = self.concept_save

    def test_any_exception_during_the_read_back_is_a_readback_refusal(self):
        real = self.s._self_check

        def boom(*a, **k):
            raise RuntimeError("injected")
        # rc25: every compiled route's check is the stored-file pass (E-rc25-24), R8 included
        with self.subTest(where="_self_check"):
            self.s._self_check = boom
            try:
                self.staged_cases(lambda p: None, kinds=("R7", "R8", "W0e", "R4"))
            finally:
                self.s._self_check = real

    def test_the_template_read_back_names_fields_as_the_prediction_reader_does(self):
        """A concept set with intents (read back against its template): integrity, hash and form failures name
        'content'; a missing or extra top-level member names that member."""
        def rehashed(edit):
            def change(p):
                with open(p, "rb") as fh:
                    doc = json.loads(fh.read())
                edit(doc)
                doc.pop("content_sha256")
                with open(p, "wb") as fh:
                    fh.write(W._finish(doc))
            return change

        def stale(p):
            with open(p, "rb") as fh:
                data = fh.read()
            with open(p, "wb") as fh:
                fh.write(data.replace(b'"engine_version":"x"', b'"engine_version":"y"', 1))

        def spaced(p):
            with open(p, "rb") as fh:
                data = fh.read()
            with open(p, "wb") as fh:
                fh.write(data.replace(b'"kind":', b'"kind": ', 1))
        cases = [(m, rehashed(lambda d, m=m: d.pop(m))) for m in ("provenance", "universe", "non_scientific")]
        cases += [("zzz", rehashed(lambda d: d.update(zzz=1))), ("content", stale), ("content", spaced),
                  ("engine_version", rehashed(lambda d: d.update(engine_version="y")))]
        for field, change in cases:
            with self.subTest(field=field):
                self.setUp_writers()
                path, before = self.target("file")
                self.concept_writer(change)
                self.refused_with(READBACK.format(field), self.s.fca.save, graphs(), mined(), path, **SETTINGS)
                self.assertEqual(self.state(path), before, "the target changed")
                self.assertEqual([n for n in os.listdir("t") if n.startswith(".sgp-")], [], "staging was left")
                for name_ in os.listdir("t"):
                    os.unlink(os.path.join("t", name_))
        self.setUp_writers()

    def test_a_stale_content_hash_is_a_content_refusal(self):
        def stale(p):                                 # one value changed, the content hash not recomputed
            with open(p, "rb") as fh:
                data = fh.read()
            with open(p, "wb") as fh:
                fh.write(data.replace(b'"engine_version":"x"', b'"engine_version":"y"', 1))
        self.staged_cases(stale, "content", ("R7", "R8", "W0e", "R4"))

    # ---- occurrence rows: one host vertex per pattern vertex, all different (save routes with the row rule) ----
    def test_an_occurrence_row_of_the_wrong_length_or_repeating_a_vertex_is_refused(self):
        import streaming_interchange as si
        text = "an occurrence does not map each pattern vertex to its own vertex of the graph"

        def with_row(row):
            def make():
                r = mined()
                d = pattern(labels=("A", "B"))             # graph 0 is A-B: the proper row is (0, [0, 1])
                d["occurrences"] = [row]
                r["graph_patterns"] = [d]
                del r["record"]["effective_config"]
                return r
            return make
        for what, row in (("short", (0, [0])), ("repeated", (0, [0, 0])), ("long", (0, [0, 1, 1]))):
            for name, save in self.engine_routes(with_row(row)):
                if name == "R8":                          # fca.save checks a row's shape only (documented)
                    continue
                with self.subTest(row=what, route=name):
                    self.e.CALLS.clear()
                    with self.assertRaises(Exception) as cm:
                        save("m.json")
                    want = si.InterchangeError if name in ("R1", "SRS") else self.s.Error
                    self.assertIs(type(cm.exception), want)
                    self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                    self.assertEqual(self.e.CALLS, [])
        # control: a proper row is accepted on every route
        for name, save in self.engine_routes(with_row((0, [0, 1]))):
            if name != "R8":
                save(name + ".json")

    # ---- loaders: occurrence rows in a saved file ----
    def rewrite_file(self, path, change):
        with open(path, "rb") as fh:
            doc = json.loads(fh.read())
        change(doc)
        doc.pop("content_sha256")
        with open(path, "wb") as fh:
            fh.write(W._finish(doc))

    def test_load_result_refuses_occurrence_rows_that_cannot_be_loaded(self):
        msg = "the result file is not a valid SGP-Miner mining result; nothing was loaded"
        r = mined()
        del r["record"]["effective_config"]
        self.save(r, "good.json")
        self.e.CALLS.clear()
        self.s.load_result("good.json")                   # control: accepted (rc25 L-A: no compiled loader call)
        self.assertEqual([c[0] for c in self.e.CALLS if c[0] != "canonical_serialization"], [])
        cases = {"host_vertex too long": lambda o: o.update(host_vertex=[0, 1]),
                 "host_vertex too short": lambda o: o.update(host_vertex=[]),
                 "host_source of another length": lambda o: o.update(host_source=["s", "t"])}
        for what, edit in cases.items():
            with self.subTest(what):
                import shutil
                shutil.copy("good.json", "bad.json")
                self.rewrite_file("bad.json", lambda d: edit(d["scientific"]["graph_patterns"][0]["occurrences"][0]))
                self.e.CALLS.clear()
                self.refused_with(msg, self.s.load_result, "bad.json")
                self.assertEqual([c[0] for c in self.e.CALLS if c[0] != "canonical_serialization"], [])

    def test_fca_load_refuses_occurrence_rows_that_cannot_be_loaded(self):
        import hashlib as _h
        msg = "the concept-set file is not a valid SGP-Miner concept set; nothing was loaded"
        self.s.fca.save(graphs(), mined(), "c.json", **SETTINGS)
        g = {"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}
        canonical = W.canonical_serialization(g)

        def add_pattern(occurrence):
            def change(doc):
                doc["scientific"]["patterns"] = [dict(g, id="SGP1.raw." + _h.sha256(canonical.encode()).hexdigest(),
                                                      canonical=canonical, extent=[0], occurrences=[occurrence])]
            return change
        import shutil
        shutil.copy("c.json", "good.json")
        self.rewrite_file("good.json", add_pattern({"graph": 0, "host_vertex": [0, 1], "host_source": []}))
        self.e.CALLS.clear()
        self.s.fca.load("good.json")                       # control: the precheck passes, the compiled loader is reached
        self.assertEqual([c[0] for c in self.e.CALLS], ["fca_load_concept_set"])
        for what, occ in (("host_vertex too short", {"graph": 0, "host_vertex": [0], "host_source": []}),
                          ("host_vertex repeated", {"graph": 0, "host_vertex": [0, 0], "host_source": []}),
                          ("host_source of another length", {"graph": 0, "host_vertex": [0, 1], "host_source": ["s"]})):
            with self.subTest(what):
                shutil.copy("c.json", "bad.json")
                self.rewrite_file("bad.json", add_pattern(occ))
                self.e.CALLS.clear()
                self.refused_with(msg, self.s.fca.load, "bad.json")
                self.assertEqual([c[0] for c in self.e.CALLS], [])

    # ---- a stored adapter method against another object_id_scheme ----
    def test_a_stored_adapter_method_of_another_scheme_is_a_setting_difference(self):
        import streaming_interchange as si
        g = [dict(x, object_id="o%d" % i) for i, x in enumerate(graphs())]
        ids, _m = W._ids(g, {"object_id_scheme": "K", "scheme": ("raw", [], [], "raw", "")}, ValueError)
        r = mined()
        del r["record"]["effective_config"]
        r["object_id_method"], r["object_stable_ids"] = "adapter:K", list(ids)
        text = "a setting differs from the run's setting: 'object_id_scheme'"
        self.refused_with(text, self.s.save_result, r, g, "m.json", object_id_scheme="L", **SETTINGS)
        with unittest.mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            with self.assertRaises(si.InterchangeError) as cm:
                si.save_result_streaming(r, g, "m.json", None, object_id_scheme="L", **SETTINGS)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertFalse(os.path.exists("m.json"))

    # ---- D2: UTF-8 byte lengths in the definition ----
    def test_a_non_ascii_attribute_name_is_written_with_byte_lengths(self):
        import streaming_interchange as si
        scheme = {"name": "v", "vertex_attributes": ["\u00e9"]}
        token = W.token("v", ["\u00e9"], [], ValueError)
        self.assertEqual(token, "v~" + hashlib.sha256("v=[2:\u00e9];e=[]".encode("utf-8")).hexdigest()[:12])
        r = mined(token=token, scheme=dict(scheme, edge_attributes=[]))
        r["graph_patterns"] = [pattern(token)]
        self.save(r, label_scheme=scheme)
        ls = self.doc()["mining_parameters"]["label_scheme"]
        self.assertEqual((ls["definition"], ls["token"]), ("v=[2:\u00e9];e=[]", token))
        with unittest.mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            si.save_result_streaming(r, graphs(), "s.json", scheme, **SETTINGS)
        self.assertEqual(open("s.json", "rb").read(), open("out.json", "rb").read())

    # ---- C3: canonical key order ----
    def test_members_out_of_key_order_are_not_checked_per_save(self):
        # Pass J (ARCH 2.8, E-rc25-24/-25): the engine writer's stored-file check is the content hash
        # against the file's own content_sha256 (LOADER L1-L2); the canonical grammar (here: member order) is verified
        # by qualification, not per save. A self-consistent text out of key order is therefore published (the loaders
        # still refuse it: test_rc25_loadsplit); before Pass J it was a content refusal.
        def reorder(p):
            with open(p, "rb") as fh:
                data = fh.read()
            a, b = b'"backend":"track_a",', b'"concept_ids":"SGPD1/SGPI1/SGPE1/SGPU1",'
            if a + b not in data:
                return                                    # the measuring copy (not this document's form)
            data = data.replace(a + b, b + a, 1)          # the same members, out of byte order
            head = len(b'{"content_sha256":"')
            body = b"{" + data[head + 66:]
            data = data[:head] + hashlib.sha256(body).hexdigest().encode() + data[head + 64:]
            with open(p, "wb") as fh:
                fh.write(data)
        for name, save in self.engine_routes():
            if name not in ("R7", "R8", "W0e", "R4"):
                continue
            with self.subTest(route=name):
                self.e.FAITHFUL["save_result"] = self.writer_save
                path, before = self.target("file")
                self.writer(reorder)
                self.concept_writer(reorder)
                save(path)
                with open(path, "rb") as fh:
                    self.assertIn(b'"concept_ids":"SGPD1/SGPI1/SGPE1/SGPU1","backend":"track_a",', fh.read())
                self.assertEqual([n for n in os.listdir("t") if n.startswith(".sgp-")], [], "staging was left")
                for name_ in os.listdir("t"):
                    os.unlink(os.path.join("t", name_))
                self.setUp_writers()

    # ---- step 0 and the FCA request ----
    def test_the_path_is_converted_once_before_any_compiled_call(self):
        # rc23 (E32, P0): os.fspath once, at step 0; an object that is only printable as text is not a path
        seen = []
        e = self.e

        class P:
            def __fspath__(self):
                seen.append(list(e.CALLS))
                return "p.json"
        self.save(mined(), P())
        self.assertEqual(seen, [[]])
        seen.clear()
        self.e.CALLS.clear()
        self.s.fca.save(graphs(), mined(), P(), intents=False, **SETTINGS)
        self.assertEqual(seen, [[]])

        class Printable:
            def __str__(self):
                seen.append("str")
                return "q.json"
        seen.clear()
        self.e.CALLS.clear()
        self.refused_with("the path must be text or a path-like object naming a file", self.save, mined(), Printable())
        self.assertEqual((seen, self.e.CALLS), ([], []))
        self.assertFalse(os.path.exists("q.json"))

    def test_fca_intents_are_read_once_before_any_compiled_call(self):
        seen = []
        e = self.e

        class Truth:
            def __init__(self, value):
                self.value = value

            def __bool__(self):
                seen.append(list(e.CALLS))
                return self.value
        for value in (False, True):
            with self.subTest(intents=value):
                seen.clear()
                self.e.CALLS.clear()
                self.s.fca.save(graphs(), mined(), "c.json", intents=Truth(value), **SETTINGS)
                self.assertEqual(seen, [[]])
                self.assertIs(self.doc("c.json")["scientific"]["has_intents"], value)
                self.assertEqual([c[1][2] for c in self.e.CALLS if c[0] == "fca_save_concept_set"], [value])

    def test_fca_selection_is_the_records(self):
        self.s.fca.save(graphs(), mined(), "c.json", intents=False, **SETTINGS)
        doc = self.doc("c.json")
        self.assertEqual((doc["mining_parameters"]["objects"], doc["mining_parameters"]["object_universe"]), (2, []))
        self.assertEqual(doc["universe"]["input_graph_count"], 0)
        sel = "a setting differs from the run's setting: 'objects' or 'object_universe'"
        for given in ({"objects": 3}, {"objects": 1}, {"object_universe": [1]}):
            with self.subTest(given=given):
                self.e.CALLS.clear()
                self.refused_with(sel, self.s.fca.save, graphs(), mined(), "c2.json", **dict(SETTINGS, **given))
                self.assertEqual(self.e.CALLS, [])
        self.s.fca.save(graphs(), mined(), "c3.json", intents=False, objects=2, **SETTINGS)
        self.s.fca.save(graphs(), mined(), "c4.json", intents=False, object_universe=[1, 0], **SETTINGS)
        self.assertEqual(open("c3.json", "rb").read(), open("c4.json", "rb").read())
        self.assertEqual(open("c3.json", "rb").read(), open("c.json", "rb").read())

    def test_fca_readback_with_intents_uses_the_template(self):
        self.s.fca.save(graphs(), mined(), "c.json", **SETTINGS)
        self.assertIs(self.doc("c.json")["scientific"]["has_intents"], True)
        faithful = self.e.FAITHFUL["fca_save_concept_set"]
        for what, change in (("extent id", lambda d: d["scientific"]["concepts"][0].update(extent_id="SGPE1." + "0" * 64)),
                             ("instance id", lambda d: d["scientific"]["concepts"][0].update(instance_id="x")),
                             ("an extra key", lambda d: d["scientific"]["concepts"][0].update(other=1)),
                             ("an index out of range", lambda d: d["scientific"]["concepts"][0].update(intent=[0])),
                             ("declaration", lambda d: d["scientific"].update(universe_declaration="x"))):
            with self.subTest(what):
                def write(g, r, i, p, **k):
                    out = faithful(g, r, i, p, **k)
                    doc = json.loads(open(p, "rb").read())
                    change(doc)
                    doc.pop("content_sha256")
                    with open(p, "wb") as fh:
                        fh.write(W._finish(doc))
                    return out
                self.e.FAITHFUL["fca_save_concept_set"] = write
                self.refused_with(READBACK.format("scientific"), self.s.fca.save, graphs(), mined(), "c.json",
                                  **SETTINGS)
                self.assertIs(self.doc("c.json")["scientific"]["has_intents"], True)     # the earlier file stays
        self.e.FAITHFUL["fca_save_concept_set"] = faithful

    def test_build_document_keeps_the_count_refusal(self):
        import streaming_interchange as si
        r = mined()
        r["record"]["input_graphs"] = 3
        with unittest.mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            with self.assertRaises(si.InterchangeError) as cm:
                si._document(si._streaming_request(r, graphs(), dict(SETTINGS), RAW, True, "GC1", save=False), None)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    # ---- run settings: read setting by setting ----
    def test_a_container_in_a_run_setting_is_unreadable_and_never_iterated(self):
        read = []

        class Watched(list):
            def __iter__(self):
                read.append("iter")
                return list.__iter__(self)
        r = mined()
        r["record"]["effective_config"]["min_support"] = Watched([1])
        self.refused_with("the run's setting 'min_support' cannot be read from the result's record", self.save, r)
        r = mined()
        r["record"]["effective_config"]["label_scheme"]["definition"] = Watched(["x"])
        r["record"]["effective_config"]["label_scheme"]["unknown"] = Watched(["x"])
        r["record"]["effective_config"]["other"] = Watched(["x"])
        self.save(r)                                  # accepted (whether these keys are read is not compared, E-rc25-28)

    # ---- non-save routes: UNKNOWN refuses ----
    def test_rebind_routes_refuse_what_cannot_be_read(self):
        r = mined()
        r["record"]["effective_config"]["min_support"] = "one"
        for call in (lambda: self.s.compute_intents(graphs(), r, **SETTINGS),
                     lambda: self.s.fca.build(graphs(), r, **SETTINGS)):
            self.e.CALLS.clear()
            self.refused_with("the run's setting 'min_support' cannot be read from the result's record", call)
            self.assertEqual(self.e.CALLS, [])

    def test_rebind_routes_refuse_run_settings_that_lack_a_compared_setting(self):
        routes = [("compute_intents", lambda r: self.s.compute_intents(graphs(), r, **SETTINGS),
                   self.s._INTENT_SETTINGS),
                  ("Miner.intents", lambda r: self.s.Miner(**SETTINGS).intents(graphs(), r), self.s._INTENT_SETTINGS),
                  ("fca.build", lambda r: self.s.fca.build(graphs(), r, **SETTINGS), self.s._BUILD_SETTINGS),
                  ("fca.build intents=False", lambda r: self.s.fca.build(graphs(), r, False, **SETTINGS),
                   self.s._BUILD_SETTINGS)]
        for route, call, names in routes:
            for name in [n for n in names if n != "selection"]:
                with self.subTest(route=route, missing=name):
                    r = mined()
                    del r["record"]["effective_config"][name]
                    self.e.CALLS.clear()
                    self.refused_with("the run's setting '%s' cannot be read from the result's record" % name, call, r)
                    self.assertEqual(self.e.CALLS, [], "the compiled computation was reached")
            with self.subTest(route=route, control="complete"):
                self.e.CALLS.clear()
                call(mined())
                self.assertTrue(self.e.CALLS, "the complete run settings did not reach the engine")

    # ---- loaders: an adapter method names the stored object_id_scheme ----
    def test_loaders_refuse_an_adapter_method_of_another_scheme(self):
        g = [dict(x, object_id="o%d" % i) for i, x in enumerate(graphs())]
        r = mined()
        del r["record"]["effective_config"]
        self.s.save_result(r, g, "a.json", object_id_scheme="K", **SETTINGS)
        self.s.fca.save(g, r, "c.json", object_id_scheme="K", intents=False, **SETTINGS)
        for path, load, text in (("a.json", self.s.load_result,
                                  "the result file is not a valid SGP-Miner mining result; nothing was loaded"),
                                 ("c.json", self.s.fca.load,
                                  "the concept-set file is not a valid SGP-Miner concept set; nothing was loaded")):
            with self.subTest(path):
                doc = self.doc(path)
                self.assertEqual(doc["universe"]["object_id_method"], "adapter:K")
                doc["mining_parameters"]["object_id_scheme"] = "L"
                doc.pop("content_sha256")
                with open("bad.json", "wb") as fh:
                    fh.write(W._finish(doc))
                self.e.CALLS.clear()
                self.refused_with(text, load, "bad.json")
                self.assertEqual([c[0] for c in self.e.CALLS if c[0] in ("load_result", "fca_load_concept_set")], [])


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()
