# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""rc25 FCA family (fca.save: R8T with intents, R8F without): serialization verified by QUALIFICATION (STEP3
architecture §2.5, §3; E-rc25-24, E-rc25-25), as light tests. No compiled engine is loaded: the package's own Python code
runs with the faithful stand-in `_sgpminer` of test_python_boundary, whose concept-set writer
(tests/standin_engine_writer.py) writes real documents; with intents, one intent pattern is added to them as in
test_save_simplification_checks.ConceptSetsWithIntents. fca.save reads its request with the RULES reader and publishes
through PUB; at runtime it keeps the input rules, the private request, the write checks, the ONE bounded stored-file pass
(SELF: the stored text carries its own content hash; gzip one member ending at the end of the file) and, on R8T, the
request comparison inside that same pass (the predictable members, E49, each description within its intent and the
description and instance ids recomputed), E48 by the staged file's size, the inode binding, safe publication and the
folder sync. There is no per-save prediction (R8F) and no per-save check-load (R8T).

    Qualification-based verification is not a guarantee of correct serialization on every future individual save.
    (Owner decision, recorded verbatim.)

Must pass: QS-2 differential against v1.5 (its verbatim package, tests/data/v15_reference, with the same stand-in: same
bytes for valid inputs, same decision and class for invalid ones); QS-3 round trip (every R8T and R8F output loads in
fca.load and gives back the request's extents, deltas and arcs). QS-4 (the independent intent oracle, H-INTENT-ORACLE)
judges the engine's computed intents: it needs the real engine and is a Step 5 HEAVY row, NOT run here; what this
family's code can do to the intents is shown light (the save hands the writer the request and publishes the writer's
intents unchanged, compared with v1.5 by QS-2).
Fault injection (each seeded in this test only, never in a product tree; each test FAILS if the named mechanism does not
detect its fault): F7 the compiled writer's document differs from the request (one concept dropped, one delta changed,
an arc changed; correct self-hash): the in-pass request comparison refuses, nothing published, and QS-2 differs;
F8 writer/loader mismatch: an intent index beyond the pattern count (the in-pass comparison; fca.load, QS-3), an output
over the load limit (E48 by the staged file's size, before it is read), a canonical text that does not follow from its
graph (published per save, E-rc25-25; fca.load refuses it: QS-3); F5 gzip truncated, a second member, trailing bytes,
and F9 a flipped byte (the stored-file pass: never published); F13 a failed folder sync after publication
(sgpminer.DurabilityUnconfirmed, the file kept); F12 one intent index off by one: leaving the range,
refused per save and by fca.load (QS-3); inside the range, published per save (K11: the intents are the engine's and
are not compared; E-rc25-25) and left to QS-4 (Step 5) and QS-2."""
import gzip
import json
import os
import sys
import unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import standin_engine_writer as W  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402
import test_python_boundary as PB  # noqa: E402
import test_save_simplification_checks as SC  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()

V15 = os.path.join(HERE, "data", "v15_reference")
ORCH = os.path.join(V15, "orchestration.py")   # v1.5's verbatim (rc25 moved its checks onto RULES)
ROUTES = ("R8T", "R8F")
SUFFIXES = (".json", ".json.gz")
LIMIT_VARIABLE = "SGP_MINER_MAX_INPUT_BYTES"


def two():
    """Two patterns with nested extents and one arc."""
    r = DV.mined()
    r["patterns"] = [{"extent": [0, 1], "delta": 1}, {"extent": [0], "delta": 1}]   # Pass N: delta <= |extent|
    r["arcs"] = [[0, 1]]
    return r


def nolist():
    r = DV.mined()
    del r["record"]["object_universe"]
    return r


def text():
    return DV.mined(provenance={"tool": "a/b é\n\t\x01"}, diagnostics={"d": -0.0, "e": 1e-7})


CORPUS = {"basic": DV.mined, "two": two, "nolist": nolist, "text": text}


def recorded(make):
    """The approved difference from v1.5 (the recorded final threshold): `make`'s result with its record's provenance
    holding 'sgpminer.final_threshold' (the record's final threshold as decimal text), as fca.save now sends it to the
    engine's writer; v1.5 is given that result, so that everything else is compared as before. A record without a whole
    final threshold, or with a provenance that is not a dict, is left as it is."""
    def made():
        r = make()
        rec = r.get("record") if isinstance(r, dict) else None
        if isinstance(rec, dict) and type(rec.get("final_threshold")) is int and rec["final_threshold"] >= 0 and \
                isinstance(rec.get("provenance", {}), dict):
            rec["provenance"] = dict(rec.get("provenance", {}), **{"sgpminer.final_threshold": str(rec["final_threshold"])})
        return r
    return made


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


def doc_of(path):
    raw = read(path)
    return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)


class Fca(SC.Case):
    intent_doc = SC.ConceptSetsWithIntents.intent_doc

    def setUp(self):
        super().setUp()
        os.mkdir("out")
        self._limit = os.environ.pop(LIMIT_VARIABLE, None)
        self.writer()

    def tearDown(self):
        os.environ.pop(LIMIT_VARIABLE, None)
        if self._limit is not None:
            os.environ[LIMIT_VARIABLE] = self._limit
        super().tearDown()

    def writer(self, edit=None):
        """The faithful compiled concept-set writer (with intents: one intent pattern added, the engine's ids), then
        edit(doc) (a seeded fault) and a correct self-hash; .gz kept as written."""
        faithful = self.concept_save

        def write(g, r, i, p, **k):
            out = faithful(g, r, i, p, **k)
            data = read(p)
            packed = data[:2] == b"\x1f\x8b"
            doc = json.loads(gzip.decompress(data) if packed else data)
            doc.pop("content_sha256")
            if i:
                self.intent_doc(doc)
            if edit is not None:
                edit(doc)
            body = W._finish(doc)
            with open(p, "wb") as fh:
                fh.write(gzip.compress(body, mtime=0) if packed else body)
            return out
        self.e.FAITHFUL["fca_save_concept_set"] = write

    def save(self, route, make, path, package=None):
        s = package or self.s
        return s.fca.save(DV.graphs(), make(), path, intents=route == "R8T", **DV.SETTINGS)

    def new_path(self, route, suffix):
        return os.path.join("out", "%s_%d%s" % (route, len(os.listdir("out")), suffix))

    def v15(self, route, make, suffix):
        """QS-2's reference: v1.5's own fca.save (its verbatim package) with the same faithful stand-in writer (and,
        R8T, its check-load's stand-in loader); bytes, or the exception class name. The rc25 package is put back."""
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
            for name in ("fca_save_concept_set", "fca_load_concept_set", "fca_concept_incidence"):
                v._sgpminer.FAITHFUL[name] = self.e.FAITHFUL[name]
            path = self.new_path("v15" + route, suffix)
            try:
                self.save(route, make, path, package=v)
            except Exception as e:                    # noqa: BLE001 (the class is compared)
                return type(e).__name__
            return read(path)
        finally:
            for k in [k for k in sys.modules if k == "sgpminer" or k.startswith("sgpminer.")]:
                del sys.modules[k]
            sys.modules.update(saved)
            shutil.rmtree(top, ignore_errors=True)

    def rc25(self, route, make, suffix):
        path = self.new_path(route, suffix)
        try:
            self.save(route, make, path)
        except Exception as e:                        # noqa: BLE001 (the class is compared)
            return type(e).__name__
        return read(path)

    def refused_untouched(self, route, suffix=".json", make=DV.mined):
        """The route refuses (sgpminer.Error) and nothing is published: an existing target keeps its bytes; no staging
        is left."""
        path = os.path.join("out", "keep" + suffix)
        with open(path, "wb") as fh:
            fh.write(b"EARLIER")
        before = sorted(os.listdir("out"))
        with self.assertRaises(self.s.Error):
            self.save(route, make, path)
        self.assertEqual(sorted(os.listdir("out")), before, "staging was left")
        self.assertEqual(read(path), b"EARLIER")
        os.unlink(path)

    # ---- QS: must pass ----
    def test_qs2_differential_against_v15(self):
        for route in ROUTES:
            for name, make in CORPUS.items():
                for suffix in SUFFIXES:
                    with self.subTest(route=route, case=name, suffix=suffix):
                        ours = self.rc25(route, make, suffix)
                        self.assertIsInstance(ours, bytes, ours)
                        self.assertEqual(ours, self.v15(route, recorded(make), suffix))

    def test_qs2_invalid_and_edge_inputs_decide_as_v15(self):
        """Same decision and class as v1.5 for inputs at fca.save's own rules: a wrong input count; a missing record
        member; an occurrence row outside its graph (rc25 Pass M, E-rc25-10: accepted, the rows of a result that is not
        a loaded one are not read; v1.5 refused it); an occurrence row that is not an embedding (accepted, as v1.5); a record that is
        not the first graphs (version 1.0's prefix rule); a graph with a repeated edge (refused) or a self-loop (accepted),
        as v1.5; a NUL in a provenance or diagnostics name (accepted: fca.save's
        record rules do not refuse one, v1.5)."""
        def edited(change):
            def make():
                r = DV.mined()
                change(r)
                return r
            return make
        cases = {"count": edited(lambda r: r["record"].update(input_graphs=3)),
                 "missing": edited(lambda r: r["record"].pop("engine_version")),
                 "row_outside": edited(lambda r: r["graph_patterns"][0].update(occurrences=[(5, [0])])),
                 "row_not_embedding": edited(lambda r: r["graph_patterns"][0].update(occurrences=[(0, [1])])),
                 "not_prefix": edited(lambda r: r["record"].update(objects=1, object_universe=[1])),
                 "nul_provenance_name": edited(lambda r: r["record"].update(provenance={"a\x00": "b"})),
                 "nul_diagnostics_name": edited(lambda r: r["record"].update(diagnostics={"a\x00": 1.0}))}
        loop = [{"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"], [1, 1, "y"]]}, {"vertex_labels": ["A"], "edges": []}]
        twice = [{"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"], [1, 0, "y"]]}, {"vertex_labels": ["A"], "edges": []}]
        for gname, gs in (("self_loop", loop), ("repeated_edge", twice)):     # fca.save's own graph rule (route.checks)
            for route in ROUTES:
                with self.subTest(route=route, case=gname), mock.patch.object(DV, "graphs", lambda gs=gs: gs):
                    ours, theirs = self.rc25(route, DV.mined, ".json"), self.v15(route, recorded(DV.mined), ".json")
                    self.assertEqual(ours, theirs)
                    self.assertEqual(ours if isinstance(ours, str) else "accepted",
                                     "Error" if gname == "repeated_edge" else "accepted")
        for route in ROUTES:
            for name, make in cases.items():
                with self.subTest(route=route, case=name):
                    ours, theirs = self.rc25(route, make, ".json"), self.v15(route, recorded(make), ".json")
                    if name == "row_outside":             # E-rc25-10: the registered difference from v1.5
                        self.assertIsInstance(ours, bytes)
                        self.assertEqual(theirs, "Error")
                        continue
                    self.assertEqual(ours, theirs)
                    if name in ("row_not_embedding", "nul_provenance_name", "nul_diagnostics_name"):
                        self.assertIsInstance(ours, bytes)
                    else:
                        self.assertEqual(ours, "Error")

    def test_qs3_round_trip(self):
        for route in ROUTES:
            for name, make in CORPUS.items():
                for suffix in SUFFIXES:
                    with self.subTest(route=route, case=name, suffix=suffix):
                        path = self.new_path(route, suffix)
                        self.save(route, make, path)
                        self.s.fca.load(path)                 # the loader's checks and the engine loader's three
                        sc, r = doc_of(path)["scientific"], make()
                        self.assertEqual([(c["extent"], c["delta"]) for c in sc["concepts"]],
                                         [(list(p["extent"]), p["delta"]) for p in r["patterns"]])
                        self.assertEqual(sc["sgp_arcs"], [list(a) for a in r["arcs"]])
                        self.assertIs(sc["has_intents"], route == "R8T")

    def test_qs4_light_the_writers_intents_are_published_unchanged(self):
        """QS-4 itself (the intent oracle on the engine's computed intents) is Step 5 (real engine), not run here. Light
        part: the save passes the request to the compiled writer and publishes the writer's bytes as written (the
        intents included): the published file is byte for byte the staged file the writer made."""
        staged = []
        write = self.e.FAITHFUL["fca_save_concept_set"]

        def keep(g, r, i, p, **k):
            out = write(g, r, i, p, **k)
            staged.append(read(p))
            return out
        self.e.FAITHFUL["fca_save_concept_set"] = keep
        for suffix in SUFFIXES:
            with self.subTest(suffix=suffix):
                del staged[:]
                path = self.new_path("R8T", suffix)
                self.save("R8T", two, path)
                self.assertEqual(read(path), staged[-1])
                self.assertEqual([c["intent"] for c in doc_of(path)["scientific"]["concepts"]], [[0], [0]])

    # ---- F: must be detected ----
    def test_f7_a_writer_document_that_differs_from_the_request_is_refused(self):
        faults = {"concept dropped": lambda d: d["scientific"]["concepts"].pop(),
                  "delta changed": lambda d: d["scientific"]["concepts"][0].update(delta=7),
                  "arc changed": lambda d: d["scientific"].update(sgp_arcs=[[1, 0]]),
                  "envelope changed": lambda d: d["universe"].update(objects=1),
                  "arc dropped": lambda d: d["scientific"].update(sgp_arcs=[]),
                  "has_intents missing": lambda d: d["scientific"].pop("has_intents"),
                  "pattern id not from its canonical text":
                      lambda d: d["scientific"]["patterns"][0].update(id="SGP1.raw." + "0" * 64)}
        for what, edit in faults.items():
            for suffix in SUFFIXES:
                with self.subTest(fault=what, suffix=suffix):
                    self.writer(edit)
                    self.refused_untouched("R8T", suffix, make=two)          # the in-pass request comparison

    def test_f7_without_intents_a_doctored_document_is_caught_by_qualification(self):
        """R8F has no per-save comparison (E-rc25-25, like the native routes): the doctored document with a correct
        self-hash is published, and QS-2 (the faithful writer's bytes) differs."""
        self.writer()
        clean = self.rc25("R8F", two, ".json")
        self.writer(lambda d: d["scientific"]["concepts"][0].update(delta=7))
        doctored = self.rc25("R8F", two, ".json")
        self.assertIsInstance(doctored, bytes)
        self.assertNotEqual(doctored, clean)

    def test_f8_an_intent_index_beyond_the_pattern_count(self):
        def beyond(d):
            d["scientific"]["concepts"][0]["intent"] = [0, 1]
        for suffix in SUFFIXES:
            with self.subTest(suffix=suffix):
                self.writer(beyond)
                self.refused_untouched("R8T", suffix)            # per save: the in-pass comparison
        path = os.path.join("out", "doctored.json")              # QS-3: fca.load refuses the same document
        self.writer()
        self.save("R8T", DV.mined, path)
        d = doc_of(path)
        d.pop("content_sha256")
        beyond(d)
        with open(path, "wb") as fh:
            fh.write(W._finish(d))
        with self.assertRaises(self.s.Error):
            self.s.fca.load(path)

    def test_f8_an_output_over_the_load_limit_is_refused_by_its_size_before_it_is_read(self):
        reads, real = [], os.pread

        def pread(fd, n, offset):
            reads.append(fd)
            return real(fd, n, offset)
        os.environ[LIMIT_VARIABLE] = "64"
        for suffix in SUFFIXES:
            with self.subTest(suffix=suffix):
                del reads[:]
                with mock.patch.object(os, "pread", pread):
                    self.refused_untouched("R8T", suffix)
                self.assertEqual(reads, [], "the staged file was read although it is over the limit")

    def test_f8_a_canonical_text_that_does_not_follow_from_its_graph(self):
        """Published per save (E-rc25-25: the patterns' graphs are the engine's computed intents, K11); QS-3: fca.load
        refuses it (the engine loader's own check, here its stand-in)."""
        self.writer(lambda d: d["scientific"]["patterns"][0].update(vertex_labels=["B"]))
        path = os.path.join("out", "c.json")
        self.save("R8T", DV.mined, path)
        with self.assertRaises(self.s.Error):
            self.s.fca.load(path)

    def test_f12_an_intent_index_off_by_one(self):
        """Leaving the range: refused per save and by fca.load (F8 above). Inside the range (two intent patterns): the
        document is published per save (K11; E-rc25-25) and differs from the faithful writer's (QS-2); the oracle
        (QS-4) is its detector in Step 5."""
        def two_patterns(d):
            sc = d["scientific"]
            p = dict(sc["patterns"][0])
            canonical = W.canonical_serialization({"vertex_labels": ["B"], "edges": []})
            p.update(vertex_labels=["B"], canonical=canonical, id="SGP1.raw." + SC.sha(canonical))
            sc["patterns"].append(p)

        def off_by_one(d):
            two_patterns(d)
            d["scientific"]["concepts"][0].update(intent=[1], description=[1])
            # the description and instance ids recomputed for the changed description (a self-consistent document)
            token, c = "raw", d["scientific"]["concepts"][0]
            pid = d["scientific"]["patterns"][1]["id"]
            c["description_id"] = "SGPD1." + SC.sha("GC1\n" + token + "\n" + pid + "\n")
            c["instance_id"] = "SGPI1." + SC.sha(c["description_id"] + "\n" + d["scientific"]["universe_declaration"] +
                                                 "\n" + d["universe"]["object_universe_id"] + "\n" + c["extent_id"])
        self.writer(two_patterns)
        clean = self.rc25("R8T", DV.mined, ".json")
        self.assertIsInstance(clean, bytes)
        self.writer(off_by_one)
        doctored = self.rc25("R8T", DV.mined, ".json")
        self.assertIsInstance(doctored, bytes, "an in-range intent fault is not a per-save refusal (K11)")
        self.assertNotEqual(doctored, clean)

    # ---- the stored-file pass and the folder sync on both FCA routes (F5, F9, F13) ----
    def raw_writer(self, change):
        """The faithful writer (with its intents), then change(path) on the staged file's bytes, no rehash."""
        self.writer()
        write = self.e.FAITHFUL["fca_save_concept_set"]

        def changed(g, r, i, p, **k):
            out = write(g, r, i, p, **k)
            change(p)                                 # (R8T .gz: also the measuring copy, which is only measured)
            return out
        self.e.FAITHFUL["fca_save_concept_set"] = changed

    def test_f9_a_flipped_byte_is_never_published(self):
        def flip(p):
            data = bytearray(read(p))
            data[len(data) // 2] ^= 0x01
            with open(p, "wb") as fh:
                fh.write(bytes(data))
        self.raw_writer(flip)
        for route in ROUTES:
            for suffix in SUFFIXES:
                with self.subTest(route=route, suffix=suffix):
                    self.refused_untouched(route, suffix)

    def test_f5_gzip_faults_are_never_published(self):
        faults = {"truncated": lambda raw: raw[:-5], "second member": lambda raw: raw + gzip.compress(b"x"),
                  "trailing bytes": lambda raw: raw + b"\0"}
        for what, fault in faults.items():
            def change(p, fault=fault):
                if p.endswith(".gz"):
                    with open(p, "rb") as fh:
                        raw = fh.read()
                    with open(p, "wb") as fh:
                        fh.write(fault(raw))
            self.raw_writer(change)
            for route in ROUTES:
                with self.subTest(fault=what, route=route):
                    self.refused_untouched(route, ".json.gz")

    def test_f13_a_failed_folder_sync_after_publication_is_reported_and_the_file_kept(self):
        real = os.fsync
        folder = os.stat("out")

        def fsync(fd):
            if os.path.samestat(os.fstat(fd), folder):
                raise OSError(5, "Input/output error")
            return real(fd)
        for route in ROUTES:
            with self.subTest(route=route):
                path = os.path.join("out", route + ".json")
                with mock.patch.object(self.s._publish.os, "fsync", fsync), \
                        self.assertRaises(self.s.DurabilityUnconfirmed) as cm:
                    self.save(route, DV.mined, path)
                self.assertIsInstance(cm.exception, self.s.Error)
                self.assertIs(cm.exception.published, True)
                self.assertEqual(doc_of(path)["kind"], "concept-set", "the published file was not kept")
        self.assertEqual(sorted(os.listdir("out")), sorted(r + ".json" for r in ROUTES))


if __name__ == "__main__":
    unittest.main()
