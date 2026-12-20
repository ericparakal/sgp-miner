# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""rc25 native family (R4-R7, W0e, the command's engine export): serialization verified by QUALIFICATION (STEP3
architecture §3; E-rc25-24, E-rc25-25), as light tests. No compiled engine is loaded: the package's own Python code runs
with the faithful stand-in `_sgpminer` of test_python_boundary, whose writer (tests/standin_engine_writer.py) writes real
documents. The per-save prediction is gone from the native routes; at runtime they keep the RULES reader, the private
request, the write checks, the ONE bounded stored-file pass (SELF: the stored text must carry its own content hash,
gzip one member ending at the end of the file), the inode binding, safe publication and the folder sync.

    Qualification-based verification is not a guarantee of correct serialization on every future individual save.
    (Owner decision, recorded verbatim.)

Must pass: QS-1 writer byte identity (compiled vs streaming, .json and .json.gz); QS-2 differential against v1.5 (its
verbatim package, tests/data/v15_reference, with the same stand-in: same bytes for valid inputs, same decision and class
for invalid ones); QS-3 round trip (every native output loads with the rc25 loader and gives back the request's patterns,
arcs and graph patterns); QS-5 (the A+ rule on these routes: a result of attributed graphs is refused, as v1.5). QS-4
(the intent oracle) concerns R8T, compute_intents, Miner.intents and fca.build: the R8T family, not this one.
Fault injection (each seeded in this test only, never in a product tree; each test FAILS if the named mechanism does not
detect its fault): F1, F2, F3, F10, F11 streaming emitter faults (QS-1 and QS-2 byte comparison; F2/F3 also the loader's
canonical check on reload); F4 content hash over the wrong domain (SELF pass; the loader on reload); F5 gzip truncated,
a second member, trailing bytes (SELF pass); F6 pass 2 differs from pass 1 (_SecondPass); F7b a doctored document with a
correct self-hash on the native route (accepted per save, E-rc25-25; caught by QS-1/QS-2); F9 a byte flipped in the
staged file, and in the published copy on the copy fallback (the stored-file pass; the copy removed); F13 a failed folder
sync after publication (sgpminer.DurabilityUnconfirmed, the file kept). F7, F8 and F12 are R8T's (the next family)."""
import gzip
import json
import os
import sys
import unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import result_writer  # noqa: E402
import sgp_miner_api  # noqa: E402
import standin_engine_writer as W  # noqa: E402
import streaming_interchange as si  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402
import test_python_boundary as PB  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()

V15 = os.path.join(HERE, "data", "v15_reference")
ORCH = os.path.join(V15, "orchestration.py")   # v1.5's verbatim (rc25 moved its checks onto RULES)
NATIVE = ("R7", "R4", "W0e", "R5", "R6")
SUFFIXES = (".json", ".json.gz")


def corpus():
    """Small valid results: the derived-value fixture; without a record universe; a two-vertex graph pattern with a
    two-vertex occurrence; text that needs escaping ('/', control, non-ASCII) and measurements (-0.0, 1e-7)."""
    nolist = DV.mined()
    del nolist["record"]["object_universe"]
    two = DV.mined()
    two["graph_patterns"] = [dict(DV.pattern(labels=("A", "B"), edges=((0, 1, "x"),)), extent=[0],
                                  occurrences=[(0, [0, 1])])]
    text = DV.mined(provenance={"tool": "a/b é\n\t\x01"}, diagnostics={"d": -0.0, "e": 1e-7})
    return {"basic": DV.mined, "nolist": lambda: json.loads(json.dumps(nolist)), "two": lambda: json.loads(json.dumps(two)),
            "text": lambda: json.loads(json.dumps(text))}


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


def text_of(path):
    raw = read(path)
    return gzip.decompress(raw) if path.endswith(".gz") else raw


class Native(PB.Base):
    def setUp(self):
        super().setUp()
        self.e.FAITHFUL["fca_concept_incidence"] = lambda descs, hosts: [
            [int(all(DV.contains(p, h) for p in d)) for d in descs] for h in hosts]
        self.faithful = self.e.FAITHFUL["save_result"]
        os.mkdir("out")

    # ---- the routes ----
    def save(self, route, make, path, **cfg):
        """One save of make() to `path` on a route; returns what the route returned."""
        settings = dict(DV.SETTINGS, **cfg)
        r, g = make(), DV.graphs()
        if route == "R7":
            return self.s.save_result(r, g, path, **settings)
        if route == "SRS":
            return si.save_result_streaming(r, g, path, None, **settings)
        with mock.patch.object(result_writer, "SELECTED", "streaming" if route == "R1" else "engine"):
            if route in ("R1", "R4"):
                return sgp_miner_api.save_result(r, g, path, **settings)
            if route == "W0e":
                return result_writer._save_result(self.s, r, g, path, **settings)
            if route == "R5":
                return result_writer._write_result(self.s, r, g, path, settings, exclusive=True)
            fd = os.open(os.path.dirname(path), os.O_RDONLY | os.O_DIRECTORY)       # R6: the command's engine export
            try:
                return result_writer._write_result(self.s, r, g, path, settings, exclusive=True, dir_fd=fd)
            finally:
                os.close(fd)

    def outputs(self, make, suffix, routes=NATIVE + ("SRS", "R1")):
        """{route: bytes} of one input saved on every route (each into its own new name)."""
        out = {}
        for route in routes:
            path = os.path.join("out", "%s_%d%s" % (route, len(os.listdir("out")), suffix))
            self.save(route, make, path)
            out[route] = read(path)
        return out

    def same_bytes(self, make, suffix):
        """QS-1's comparison: True only when every route wrote the same bytes."""
        return len(set(self.outputs(make, suffix).values())) == 1

    def v15_bytes(self, make, suffix):
        """QS-2's reference: v1.5's own sgpminer.save_result (its verbatim package) with the same faithful stand-in;
        bytes, or the exception class name. The rc25 package is put back afterwards."""
        import importlib
        import shutil
        import tempfile
        saved = {k: v for k, v in sys.modules.items() if k == "sgpminer" or k.startswith("sgpminer.")}
        top = tempfile.mkdtemp(dir=".")
        pkg = os.path.join(top, "sgpminer")
        os.mkdir(pkg)
        for src in (os.path.join(V15, "__init__.py"), os.path.join(V15, "fca.py"), ORCH):
            shutil.copy(src, pkg)
        with open(os.path.join(pkg, "_sgpminer.py"), "w") as f:
            f.write(PB.STANDIN)
        try:
            for k in saved:
                del sys.modules[k]
            sys.path.insert(0, os.path.abspath(top))
            v = importlib.import_module("sgpminer")
            sys.path.remove(os.path.abspath(top))
            v._sgpminer.FAITHFUL["fca_concept_incidence"] = self.e.FAITHFUL["fca_concept_incidence"]
            path = os.path.join("out", "v15_%d%s" % (len(os.listdir("out")), suffix))
            try:
                v.save_result(make(), DV.graphs(), path, **DV.SETTINGS)
            except Exception as e:                    # noqa: BLE001 (the class is compared)
                return type(e).__name__
            return read(path)
        finally:
            for k in [k for k in sys.modules if k == "sgpminer" or k.startswith("sgpminer.")]:
                del sys.modules[k]
            sys.modules.update(saved)
            shutil.rmtree(top, ignore_errors=True)

    def writer(self, change):
        """The faithful compiled writer, then change(path) on its staged file (a seeded fault)."""
        def write(r, g, p, **k):
            out = self.faithful(r, g, p, **k)
            change(p)
            return out
        self.e.FAITHFUL["save_result"] = write

    def refused_untouched(self, route, make=DV.mined, suffix=".json"):
        """The route refuses (sgpminer.Error) and nothing is published: an existing target keeps its bytes (an exclusive
        route: its new name is not made); no staging is left."""
        path = os.path.join("out", "keep" + suffix)
        exclusive, before = route in ("R5", "R6"), sorted(os.listdir("out"))
        if not exclusive:
            with open(path, "wb") as fh:
                fh.write(b"EARLIER")
        with self.assertRaises(self.s.Error):
            self.save(route, make, path)
        self.assertEqual(sorted(os.listdir("out")), sorted(before + ([] if exclusive else ["keep" + suffix])),
                         "staging was left")
        if not exclusive:
            self.assertEqual(read(path), b"EARLIER")
            os.unlink(path)

    # ---- QS: must pass ----
    def test_qs1_writer_byte_identity(self):
        for name, make in corpus().items():
            for suffix in SUFFIXES:
                with self.subTest(case=name, suffix=suffix):
                    out = self.outputs(make, suffix)
                    self.assertEqual({r: b == out["SRS"] for r, b in out.items()}, {r: True for r in out})

    def test_qs2_differential_against_v15(self):
        for name, make in corpus().items():
            for suffix in SUFFIXES:
                with self.subTest(case=name, suffix=suffix):
                    want = self.v15_bytes(make, suffix)
                    self.assertIsInstance(want, bytes, "v1.5 refused a valid input: %s" % want)
                    self.assertEqual(self.outputs(make, suffix, NATIVE)["R7"], want)
        wrong_token = lambda: DV.mined(token="other")                       # noqa: E731
        outside = lambda: dict(DV.mined(), patterns=[{"extent": [0, 5], "delta": 1}])     # noqa: E731
        for name, make in (("token", wrong_token), ("extent", outside)):
            with self.subTest(invalid=name):
                self.assertEqual(self.v15_bytes(make, ".json"), "Error")
                self.refused_untouched("R7", make)

    def test_qs3_round_trip(self):
        for name, make in corpus().items():
            for suffix in SUFFIXES:
                with self.subTest(case=name, suffix=suffix):
                    given = make()
                    for route in NATIVE:
                        path = os.path.join("out", "%s_%s_rt%s" % (route, name, suffix))
                        self.save(route, make, path)
                        got = self.s.load_result(path, DV.graphs())
                        self.assertEqual([(list(p["extent"]), p["delta"]) for p in got["patterns"]],
                                         [(list(p["extent"]), p["delta"]) for p in given["patterns"]])
                        self.assertEqual([list(a) for a in got["arcs"]], [list(a) for a in given["arcs"]])
                        self.assertEqual([(d["id"], d["canonical"], list(d["extent"])) for d in got["graph_patterns"]],
                                         [(d["id"], d["canonical"], list(d["extent"])) for d in given["graph_patterns"]])

    def test_qs5_attributed_results_are_refused_on_the_native_routes(self):
        graphs = [{"vertex_attributes": [{"label": "A"}], "edges": []}, {"vertex_attributes": [{"label": "B"}],
                                                                         "edges": []}]
        for route in NATIVE:
            with self.subTest(route=route):
                self.e.CALLS.clear()
                with mock.patch.object(DV, "graphs", lambda: graphs), self.assertRaises(self.s.Error):
                    self.save(route, DV.mined, os.path.join("out", "a.json"))
                self.assertEqual([c[0] for c in self.e.CALLS], [], "a compiled call was made")
                self.assertEqual(os.listdir("out"), [])

    # ---- F: fault injection (each must be detected) ----
    def seeded_streaming(self, patch, suffix=".json", make=DV.mined):
        """QS-1 under a seeded streaming-writer fault: True when the comparison detects it (the bytes differ)."""
        with patch:
            return not self.same_bytes(make, suffix)

    def test_f1_an_extent_integer_off_by_one_is_detected(self):
        real = si._document

        def doc(req, content):
            d = real(req, content)
            pats = d["scientific"]["patterns"]
            d["scientific"]["patterns"] = self.s._JLazy(lambda: ({"extent": [x + 1 for x in p["extent"]],
                                                                  "delta": p["delta"]} for p in pats.make()))
            return d
        self.assertTrue(self.seeded_streaming(mock.patch.object(si, "_document", doc)))

    def test_f2_keys_out_of_byte_order_are_detected(self):
        real = self.s._jemit                                           # the one canonical text writer (Pass A)

        def emit(v):
            if isinstance(v, dict) and "graph_contract" in v:          # semantic_versions, keys reversed
                yield b"{" + b",".join(self.s._jstr(k) + b":" + b"".join(real(v[k])) for k in
                                       sorted(v, key=lambda k: k.encode("utf-8"), reverse=True)) + b"}"
                return
            yield from real(v)
        with mock.patch.object(self.s, "_jemit", emit):
            self.assertFalse(self.same_bytes(DV.mined, ".json"))
            path = os.path.join("out", "f2.json")
            self.save("SRS", DV.mined, path)
        with self.assertRaises(self.s.Error):                          # P-2 on reload
            self.s.load_result(path)

    def test_f3_a_wrong_string_escape_is_detected(self):
        real = self.s._jstr
        make = corpus()["text"]
        with mock.patch.object(self.s, "_jstr", lambda s: real(s).replace(b"/", b"\\/")):
            self.assertFalse(self.same_bytes(make, ".json"))
            path = os.path.join("out", "f3.json")
            self.save("SRS", make, path)
        with self.assertRaises(self.s.Error):
            self.s.load_result(path)

    def test_f10_wrong_measurement_text_is_detected(self):
        self.assertTrue(self.seeded_streaming(mock.patch.object(self.s, "_fmt6", lambda x: "%.6f" % abs(x)),
                                              make=corpus()["text"]))
        self.assertTrue(self.seeded_streaming(mock.patch.object(self.s, "_fmt6", lambda x: "%.5f" % x)))

    def test_f11_swapped_occurrence_host_vertices_are_detected(self):
        real = self.s._graph_pattern                                    # the one document builder's (Pass A)

        def gp(g, graphs):
            d = real(g, graphs)
            d["occurrences"] = [dict(o, host_vertex=list(reversed(o["host_vertex"]))) for o in d["occurrences"]]
            return d
        self.assertTrue(self.seeded_streaming(mock.patch.object(self.s, "_graph_pattern", gp), make=corpus()["two"]))

    def test_f4_a_content_hash_over_the_wrong_domain_is_detected(self):
        def wrong_domain(p):
            doc = json.loads(read(p))
            short = {k: v for k, v in doc.items() if k not in ("content_sha256", "provenance")}
            doc["content_sha256"] = json.loads(W._finish(short))["content_sha256"]
            with open(p, "wb") as fh:
                fh.write(W._jtext(doc) + b"\n")
        self.writer(wrong_domain)
        for route in ("R7", "R4", "R5"):                               # compiled: the stored-file pass (SELF)
            with self.subTest(route=route):
                self.refused_untouched(route)
        self.e.FAITHFUL["save_result"] = self.faithful
        real = si._document
        with mock.patch.object(si, "_document",                        # streaming: pass 1 without provenance
                               lambda req, c: {k: v for k, v in real(req, c).items() if c or k != "provenance"}):
            path = os.path.join("out", "f4.json")
            try:
                self.save("SRS", DV.mined, path)
                written = True
            except si.InterchangeError:                                # caught earlier, by _SecondPass
                written = False
        if written:
            with self.assertRaises(self.s.Error):                      # the loader's content-hash check
                self.s.load_result(path)

    def test_f5_gzip_faults_are_detected(self):
        def member(p):
            return gzip.compress(gzip.decompress(read(p)))
        for name, change in (("truncated", lambda p: read(p)[:-9]), ("second member", lambda p: read(p) + member(p)),
                             ("trailing bytes", lambda p: read(p) + b"\x00")):
            with self.subTest(fault=name):
                def edit(p, change=change):
                    data = change(p)
                    with open(p, "wb") as fh:
                        fh.write(data)
                self.writer(edit)
                for route in ("R7", "R5", "R6"):
                    self.refused_untouched(route, suffix=".json.gz")
                self.e.FAITHFUL["save_result"] = self.faithful

    def test_f6_a_second_pass_that_differs_is_refused(self):
        real = si._document

        def doc(req, content):
            d = real(req, content)
            if content is not None:
                d["scientific"]["final_threshold"] += 1
            return d
        with open(os.path.join("out", "keep.json"), "wb") as fh:
            fh.write(b"EARLIER")
        with mock.patch.object(si, "_document", doc), self.assertRaises(si.InterchangeError):
            self.save("SRS", DV.mined, os.path.join("out", "keep.json"))
        self.assertEqual(read(os.path.join("out", "keep.json")), b"EARLIER")
        self.assertEqual(os.listdir("out"), ["keep.json"])

    def test_f7b_a_doctored_document_with_a_correct_self_hash_is_caught_by_qualification(self):
        def doctored(p):
            doc = json.loads(read(p))
            doc.pop("content_sha256")
            doc["scientific"]["patterns"][0]["delta"] += 1
            with open(p, "wb") as fh:
                fh.write(W._finish(doc))
        self.writer(doctored)
        path = os.path.join("out", "f7b.json")
        self.save("R7", DV.mined, path)                                # E-rc25-25: no per-save check on this route
        self.assertEqual(json.loads(read(path))["scientific"]["patterns"][0]["delta"], 2)
        self.assertFalse(self.same_bytes(DV.mined, ".json"), "QS-1 did not detect the doctored document")
        self.assertNotEqual(read(path), self.v15_bytes(DV.mined, ".json"), "QS-2 did not detect it")

    def test_f9_a_flipped_byte_is_never_published(self):
        def flip(p):
            data = bytearray(read(p))
            data[len(data) // 2] ^= 0x01
            with open(p, "wb") as fh:
                fh.write(bytes(data))
        self.writer(flip)
        for route in NATIVE:
            for suffix in SUFFIXES:
                with self.subTest(route=route, suffix=suffix):
                    self.refused_untouched(route, suffix=suffix)
        self.e.FAITHFUL["save_result"] = self.faithful
        pub = self.s._publish
        real_copy = pub._copy_exclusive

        def bad_copy(src_fd, dfd, name):                               # the published copy differs from the verified file
            out = real_copy(src_fd, dfd, name)
            os.pwrite(out, b"X", 0)
            return out
        with mock.patch.object(pub.os, "link", side_effect=OSError(1, "links not supported")), \
                mock.patch.object(pub, "_copy_exclusive", bad_copy), self.assertRaises(self.s.Error):
            self.save("R5", DV.mined, os.path.join("out", "copy.json"))
        self.assertEqual(os.listdir("out"), [], "the bad copy or a staging entry was left")

    def test_f13_a_failed_folder_sync_after_publication_is_reported_and_the_file_kept(self):
        real = os.fsync
        folder = os.stat("out")

        def fsync(fd):
            if os.path.samestat(os.fstat(fd), folder):
                raise OSError(5, "Input/output error")
            return real(fd)
        for route in NATIVE:
            with self.subTest(route=route):
                path = os.path.join("out", route + ".json")
                with mock.patch.object(self.s._publish.os, "fsync", fsync), \
                        self.assertRaises(self.s.DurabilityUnconfirmed) as cm:
                    self.save(route, DV.mined, path)
                self.assertIsInstance(cm.exception, self.s.Error)
                self.assertIs(cm.exception.published, True)
                self.assertEqual(json.loads(read(path))["kind"], "mining-result", "the published file was not kept")
        self.assertEqual(sorted(os.listdir("out")), sorted(r + ".json" for r in NATIVE))


if __name__ == "__main__":
    unittest.main()
