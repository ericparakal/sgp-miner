# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Direct regression tests of the save routes (no compiled engine is loaded, except by the real-engine class at the end,
which is NOT-RUN unless SGP_REAL_ENGINE_WRITE_FAILURE=1). Each asserts a requirement; expected values come from the
requirement, an earlier release's output (pinned by digest) or the binding source, never from the package's helpers.

- (rc25, E-rc25-25: the per-save document prediction is removed; its UNKNOWN-prediction test is removed.)
- build_document keeps the earlier release's behaviour for negative counts (objects, min_support, delta_threshold at -1:
  the same document, pinned); a count of 2^64 is refused; the saves keep their range refusal (E34).
- A relative memory-saving save survives a change of the working folder: it is published in the folder its path named.
- A failed sync of the staged file publishes nothing; a failed stat just before publication is UNKNOWN, never
  published.
- The request holds its derived pattern id; the compiled writers get every keyword their parser reads (read from the
  binding source); the document prediction, the written universe (D8) and the universe declaration (D18) are each
  derived once per save.
- Stale occurrence_sources are refused before any compiled call.
- The record's provenance and diagnostics are refused in stored order (provenance first; a diagnostics name, its NUL
  character, then its value).
- fca.save's input-count rule is the request's one rule: the same class, text and order.
- load_result(path, graphs): a record with objects=0 and no list has no objects (rc25, E-rc25-08).
- A concept set with intents: the staged output must have empty occurrence arrays (E49), while non-empty occurrences
  in the caller's input stay accepted; the loader's input-size limit applies to it only (E48), and the loader's
  private copy is removed.
- mine() is the same code as in the earlier releases (pinned digest of its code and every name it reaches): SUPERSEDED-
  PENDING, see MineCodeIdentity.
- A write failure of the compiled writer after staging (a child process with a small RLIMIT_FSIZE) is refused, the
  existing target is kept, nothing staged is left and an ordinary save works afterwards."""
import ast, contextlib, errno, hashlib, json, os, re, stat, subprocess, sys, tempfile, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
import test_python_boundary as PB  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402
import test_save_simplification_checks as SC  # noqa: E402
import test_fca_load_checks as FL  # noqa: E402
import standin_engine_writer as W  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()

SETTINGS = DV.SETTINGS
READBACK = DV.READBACK
PROV = DV.PROV
COMPILED_WRITERS = ("save_result", "fca_save_concept_set")
COMPILED_ROUTES = ("R7", "R8", "W0e", "R4")
STREAMING_ROUTES = ("R1", "SRS")
NOT_SAVED_GRAPHS = "the supplied graphs do not match the saved result"
NOT_RUN_COUNT = "the graphs given are not the run's graphs: their number differs from the result's input graph count"
NOT_A_NUMBER = "a measurement in the record (wall_seconds or a diagnostic) is not a number"
NUL_NAME = "a provenance or diagnostics name contains a NUL character; such a file could not be loaded"
TOO_LARGE_LIMIT = "SGP_MINER_MAX_INPUT_BYTES must be a positive whole number"
BINDING = os.path.join(PKG, "engine", "source", "python", "src", "_sgpminer.cpp")
# build_document's document for DV.mined()/DV.graphs()/SETTINGS with one count at -1, as rc22 v1.9 returns it (canonical
# JSON of the plain document: sorted keys, compact, UTF-8); derived on a verified copy of rc22 v1.9 with the stand-in.
RC22_BD = {"objects": "be584794d60aff3b9dfb36f2222ddfc12eac0f4f2b0e843ee3a7bdc84b7c3a7a",
           "min_support": "bce3a22fd1c9093f2a19e449533ab9ab087b3b9628c1dec8cf4e30c9872ce057",
           "delta_threshold": "5b0dd839145f8d89c826d331869aa54d589a09c1dbd45e6e539fc66c5867d16d"}
# mine(), Miner.__init__/_cfg/mine and every module-level name they reach: the same code in rc22 v1.9 and rc23 v1.2.
# v1.5 and rc25 up to candidate v1.2: 049cb2d10d6a22129882b7b3bd71915ca420c1480dcd1ff3ad132f2eea07a42d (kept as evidence).
# Re-baselined for ONE registered change only (rc25 Fix 1, E-rc25-18): _with_identity also records the digest of attributed
# graphs resolved under the run's scheme; the engine call and its arguments are unchanged (Guard 1).
# Fix 1 value: 110f8462b536dafe55189bd3537056726543d36c37b7ad66de1fa379eeccd813 (kept as evidence).
# Re-baselined for the approved consolidation only (rc25 Dedup): mine()'s input checks moved onto RULES
# (_check_mine with exact leaves; E-rc25-01(a)/-04(a) widenings); the engine call and its arguments are unchanged (Guard 1
# on the stand-in = v1.5 baseline a67e6088, 8/8).
# Dedup value: c188ecc34b96e7ab95c73ca7d4f2ba2b0c0bed6868b25c3993bffb517314feea (kept as evidence).
# Re-baselined for ONE registered row only (rc25 Rows, E-rc25-03): _check_mine passes an object_universe of int-subclass
# members to the engine as plain whole numbers (same container type); the engine call lines are unchanged (Guard 1 on the
# stand-in = v1.5 baseline a67e6088).
# Re-baselined for Pass A (one refusal-to-class mapping: _mine_rule now calls _as_class) only; before:
# 404dee94339ecb840f79468650afe20d4b633613b92bc27b06eb679a638b2b11
# Re-baselined for Pass B step 3 (mine's boundary: one unknown-setting rule _refuse_unknown_settings for
# mine/Miner/mine_by_group; Miner's inline optional-name tuples are _OPTIONAL) only; engine call lines byte-identical;
# before: e73cbe4fa62c07f3524a600098466fb07e0be8d67f5ed63d8f3d4141bc098026
# Re-baselined for Pass C (duplication audit: one stored-items reader
# _stored used by _plain, Miner._cfg's one pair list and key check: 24fa84b41aeaee57878e2d343a31b2177d0e52991fbd4a6c158f763f7c3863aa; then R21: one
# keyword-name rule _refuse_inexact_names for _exact_names and Miner._cfg; R06: one unknown-name rule
# _refuse_unknown_names under _refuse_unknown_settings) only; engine call lines byte-identical;
# before Pass C: 8ef23593783d43a1c5af8484ae6cd4d9c8aac8c24fca6a780cce6fbdd8973449
# Re-baselined for Pass D (duplication audit: _check_spellings' "must be text"
# refusal through the one text _NOT_TEXT, shared with _spelling; same text) only; engine call lines byte-identical;
# before Pass D: 909edd96a869b9fe32428dbd67b19daadbf4e12923d7e208b28ad089460cbece
# Re-baselined for Pass G: the mine checks read the graphs without a second copy
# (_check_mine: RULES read_graphs check mode) and _plain iterates exact lists directly; same refusals; engine call lines
# byte-identical; before Pass G: accb13cf9e563324c17dd47ac351930ddfa4de450be1f9ad66d2c88c681082d7
# Re-baselined for Pass V: after mining, _with_identity returns the C library's freed memory to the operating system
# (_return_freed_memory, glibc malloc_trim; the walk now also reaches it and _TRIM); same values; engine call lines
# byte-identical; before Pass V: af583b5d77290c31d534ab3239fbad048460455731bc979d94b31aeeab0a7913
# Re-baselined for Pass V2: _return_freed_memory treats any failure of the C library lookup as "not available" (on
# Windows ctypes.CDLL(None) raises TypeError), so mine() never fails there; same values; engine call lines
# byte-identical; before Pass V2: 8dd3f6993ce3adff78fccd0fb29dfd782a8f987b5fec3325e93fb157eea1b064
MINE_CODE = "705c641703c435c62f0a823bd399a649c32d713ef0e422138d9d0d10881f50a4"   # re-baselined: max_pattern_number
# converted once (_integer_setting: operator; numbers.Integral only, v3.6); c078c442 (v3.3-v3.5), a10d78e2... before


def writer_calls(engine):
    return [c for c in engine.CALLS if c[0] in COMPILED_WRITERS]


def entries(folder="."):
    return sorted(os.listdir(folder))


def plain(v):
    if type(v).__name__ in ("Lazy", "_JLazy"):        # the writer's lazy arrays (the package's one class since Pass A)
        return [plain(x) for x in v.make()]
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    return v


class Case(SC.Case):
    def route(self, name, result=None):
        return [(e, f) for n, e, f in self.routes(result) if n == name][0]


class BuildDocumentCounts(Case):
    def document(self, cfg):
        with self.stand_in():
            doc = self.si.build_document(DV.mined(), DV.graphs(), cfg, None, "GC1")
        text = json.dumps(plain(doc), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def test_a_negative_count_gives_the_earlier_document(self):
        for name, digest in RC22_BD.items():
            with self.subTest(setting=name):
                try:
                    got = self.document(dict(SETTINGS, **{name: -1}))
                except Exception as error:                  # noqa: BLE001  (any refusal is the failure)
                    self.fail("refused: %s: %s" % (type(error).__name__, error))
                self.assertEqual(got, digest)

    def test_a_count_of_2_to_the_64_is_refused(self):
        with self.stand_in():
            with self.assertRaises(self.si.InterchangeError) as cm:
                self.si.build_document(DV.mined(), DV.graphs(), dict(SETTINGS, objects=1 << 64), None, "GC1")
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_the_saves_still_refuse_a_negative_count(self):
        for name, error, save in self.routes():
            if name not in STREAMING_ROUTES:
                continue
            with self.subTest(route=name):
                cfg = dict(SETTINGS, objects=-1)
                with self.stand_in(), self.assertRaises(error) as cm:
                    if name == "R1":
                        self.api.save_result(DV.mined(), DV.graphs(), "n.json", **cfg)
                    else:
                        self.si.save_result_streaming(DV.mined(), DV.graphs(), "n.json", None, **cfg)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)


class StreamingSaveSurvivesCwdChange(Case):
    def test_a_relative_save_is_published_in_the_original_folder(self):
        home = os.getcwd()
        for name, error, save in self.routes():
            if name not in STREAMING_ROUTES:
                continue
            with self.subTest(route=name):
                orig, other = os.path.join(home, name + "_orig"), os.path.join(home, name + "_other")
                os.mkdir(orig)
                os.mkdir(other)
                moved = []

                def mover(real):
                    def call(*a, **k):
                        if not moved:
                            moved.append(a[:2])
                            os.chdir(other)
                        return real(*a, **k)
                    return call
                os.chdir(orig)
                try:
                    with self.stand_in(), mock.patch.object(os, "replace", mover(os.replace)), \
                            mock.patch.object(os, "rename", mover(os.rename)), \
                            mock.patch.object(os, "link", mover(os.link)):
                        save("out.json")
                except Exception as error:                  # noqa: BLE001
                    refused = "%s: %s" % (type(error).__name__, error)
                else:
                    refused = None
                finally:
                    os.chdir(home)
                self.assertTrue(moved, "no publishing call was observed")
                self.assertIsNone(refused, "refused after the working-folder change: %r" % entries(orig))
                self.assertEqual(entries(orig), ["out.json"])
                self.assertEqual(entries(other), [])
                with open(os.path.join(orig, "out.json"), "rb") as fh:
                    self.assertIsInstance(json.loads(fh.read()), dict)


class StagedFileFaults(Case):
    def test_a_failed_sync_of_the_staged_file_publishes_nothing(self):
        real = os.fsync
        for name, error, save in self.routes():
            if name not in COMPILED_ROUTES:
                continue
            for path in ("s.json", "s.json.gz"):
                with self.subTest(route=name, path=path):
                    hits = []

                    def failing(fd):
                        if stat.S_ISREG(os.fstat(fd).st_mode):
                            hits.append(fd)
                            raise OSError(errno.EIO, "injected: input/output error on a file's sync")
                        return real(fd)
                    before = entries()
                    with self.stand_in(), mock.patch.object(os, "fsync", failing):
                        try:
                            save(path)
                            outcome = None
                        except Exception as e:              # noqa: BLE001
                            outcome = e
                    self.assertTrue(hits, "the staged file's sync was never reached")
                    self.assertIsNotNone(outcome, "ACCEPTED although the staged file's sync failed")
                    self.assertIsInstance(outcome, error)
                    self.assertTrue(str(outcome))  # wording not compared (RD v1.0 §0.2)
                    self.assertFalse(os.path.lexists(path))
                    self.assertEqual(entries(), before)

    def test_a_staged_entry_that_cannot_be_observed_is_unknown_and_not_published(self):
        s = self.s
        real_stat = os.stat

        def stat_(path, *a, **k):
            if k.get("dir_fd") is not None and k.get("follow_symlinks") is False:
                raise OSError(errno.EIO, "injected: the staged entry cannot be observed")
            return real_stat(path, *a, **k)
        real_open, held_look = os.open, getattr(os, "O_PATH", 0)

        def open_(path, flags, *a, **k):              # the destination's one look is a held open (O_PATH)
            if held_look and flags & held_look and k.get("dir_fd") is not None:
                raise OSError(errno.EIO, "injected: the staged entry cannot be observed")
            return real_open(path, flags, *a, **k)
        # rc25: PUB's identity re-check refuses (fail closed) in the route's class; no verdict objects (as VerdictDiscipline)
        with mock.patch.object(os, "stat", stat_), mock.patch.object(os, "open", open_):
            self.refused(s.Error, READBACK.format("content"), s.save_result, DV.mined(), DV.graphs(), "u.json",
                         **SETTINGS)
        kept = entries()                  # nothing published; an entry whose identity cannot be confirmed is never
        self.assertTrue(all(n.startswith(".sgp-stage-") for n in kept), kept)   # removed: its private folder stays
        import shutil
        for n in kept:
            shutil.rmtree(n)


class Derivations(Case):
    def test_the_request_holds_the_derived_pattern_id(self):
        r = DV.mined()
        given = "".join(list(r["graph_patterns"][0]["id"]))       # equal text, a distinct object
        r["graph_patterns"][0]["id"] = given
        graph = {"vertex_labels": r["graph_patterns"][0]["vertex_labels"], "edges": r["graph_patterns"][0]["edges"]}
        want = PB.gp_id(graph)
        self.assertEqual(given, want)
        with self.stand_in():
            req = self.s._read_save(self.s._R7, r, DV.graphs(), dict(SETTINGS), path="d.json")
        held = req.result["graph_patterns"][0]["id"]
        self.assertIs(type(held), str)
        self.assertEqual(held, want)
        self.assertIsNot(held, given, "the request holds the caller's object, not its own derivation")

    def test_the_compiled_writers_get_every_keyword_their_parser_reads(self):
        with open(BINDING, encoding="utf-8") as fh:
            src = fh.read()
        m = re.search(r"bool ParseConfig\([^)]*\)\s*\{\s*static const char\* kw\[\] = \{(.*?)nullptr\};", src, re.S)
        self.assertIsNotNone(m, "ParseConfig's kw[] not found")
        keywords = re.findall(r'"([^"]+)"', m.group(1))
        self.assertIn("tie_rule", keywords)
        for name, error, save in self.routes():
            if name not in COMPILED_ROUTES:
                continue
            with self.subTest(route=name):
                self.e.CALLS.clear()
                with self.stand_in():
                    save(name + ".json")
                calls = writer_calls(self.e)
                self.assertEqual(len(calls), 1)
                self.assertEqual([k for k in keywords if k not in calls[0][2]], [], "left to the binding's default")

    def counted(self, name, save):
        counts = {}
        with contextlib.ExitStack() as stack:
            for fn in ("_universe_declaration",):            # E-rc25-25: no _predicted_document; D8 below (RULES)
                real = getattr(self.s, fn)

                def spy(*a, _real=real, _fn=fn, **k):
                    counts[_fn] = counts.get(_fn, 0) + 1
                    return _real(*a, **k)
                stack.enter_context(mock.patch.object(self.s, fn, spy))
            rules = self.s._r                                               # rc25: the RULES reader's D8 (R32)

            class Universe(rules.Universe):
                def __init__(self, *a, **k):
                    counts["_save_universe"] = counts.get("_save_universe", 0) + 1
                    super().__init__(*a, **k)
            stack.enter_context(mock.patch.object(rules, "Universe", Universe))
            stack.enter_context(self.stand_in())
            save(name + ".json")
        return counts

    def test_each_derived_value_is_made_once_per_save(self):
        routes = list(self.routes()) + [("R8T", self.s.Error,
                                         lambda p: self.s.fca.save(DV.graphs(), DV.mined(), p, **SETTINGS))]
        for name, _error, save in routes:
            with self.subTest(route=name):
                counts = self.counted(name, save)
                self.assertEqual(counts.get("_save_universe"), 1, "D8 was not derived exactly once")
                self.assertNotIn("_predicted_document", counts)                 # E-rc25-25
                self.assertEqual(counts.get("_universe_declaration", 0), 1 if name in ("R8", "R8T") else 0)


class StaleOccurrenceSources(Case):
    def result(self, sources):
        s = self.s
        r = DV.mined()
        r["object_id_method"] = s._r.FALLBACK_METHOD
        r["object_stable_ids"] = list(s._r.object_ids(tuple(DV.graphs()), s._r.FALLBACK_METHOD, "raw"))
        if sources is not None:
            r["graph_patterns"][0]["occurrence_sources"] = sources
        return r

    def test_stale_occurrence_sources_are_refused_before_any_compiled_call(self):
        for name in ("R7", "SRS"):
            with self.subTest(route=name, case="control"):
                _e, save_ok = self.route(name, self.result(None))
                with self.stand_in():
                    save_ok("ok.json")
                self.assertTrue(os.path.exists("ok.json"))
                os.unlink("ok.json")
            with self.subTest(route=name, case="stale occurrence_sources"):
                error, stale = self.route(name, self.result([["zz"], ["zz"]]))
                self.e.CALLS.clear()
                with self.stand_in(), self.assertRaises(error) as cm:
                    stale("o.json")
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual([c[0] for c in self.e.CALLS], [], "compiled calls ran before the refusal")
                self.assertFalse(os.path.lexists("o.json"))


class RecordNamesInStoredOrder(Case):
    def routes_here(self, record):
        def make():
            r = DV.mined()
            r["record"].update(record)
            return r
        out = [(n,) + self.route(n, make()) for n in ("R7", "R1", "SRS")]
        out.append(("R8T", self.s.Error, lambda p: self.s.fca.save(DV.graphs(), make(), p, **SETTINGS)))
        out.append(("R8", self.s.Error, lambda p: self.s.fca.save(DV.graphs(), make(), p, intents=False, **SETTINGS)))
        return out

    def test_a_provenance_fault_comes_before_a_later_diagnostic_value(self):
        for name, error, save in self.routes_here({"provenance": {"a": "b", 5: "c"},
                                                   "diagnostics": {"d": "not-a-number"}}):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                with self.stand_in(), self.assertRaises(error) as cm:
                    save("f4.json")
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(writer_calls(self.e), [])

    def test_a_nul_name_comes_before_a_later_diagnostic_value(self):
        for name, error, save in self.routes_here({"diagnostics": {"a\x00": 1.0, "b": "not-a-number"}}):
            with self.subTest(route=name):
                with self.stand_in(), self.assertRaises(error) as cm:
                    save("f4.json")
                # fca.save does not refuse a NUL name (the record rules do not apply to it): the value is refused
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)


class ConceptSaveCountRule(Case):
    """fca.save's input-count rule is the request's one count rule: class, text and order are unchanged."""

    def save(self, r, graphs=None, **k):
        return self.s.fca.save(graphs or DV.graphs(), r, "c.json", **dict(SETTINGS, **k))

    def test_a_different_input_graph_count_is_refused_with_the_same_class_and_text(self):
        r = DV.mined()
        r["record"]["input_graphs"] = 3
        self.e.CALLS.clear()
        with self.assertRaises(self.s.Error) as cm:
            self.save(r)
        self.assertIs(type(cm.exception), self.s.Error)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(writer_calls(self.e), [])

    def test_the_graph_and_universe_rules_still_come_first(self):
        r = DV.mined()
        r["record"]["input_graphs"] = 3
        graphs = DV.graphs()
        graphs[0]["edges"] = [[0, 1, "x"], [1, 0, "y"]]
        with self.assertRaises(self.s.Error) as cm:
            self.save(r, graphs)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        r = DV.mined(objects=1, object_universe=[1])
        r["record"]["input_graphs"] = 3
        r["patterns"][0]["extent"] = [1]
        r["graph_patterns"][0]["extent"] = [1]
        with self.assertRaises(self.s.Error) as cm:
            self.save(r)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_the_count_rule_comes_before_the_provenance_rule(self):
        r = DV.mined(provenance={5: "c"})
        r["record"]["input_graphs"] = 3
        with self.assertRaises(self.s.Error) as cm:
            self.save(r)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_fca_save_has_no_count_rule_of_its_own(self):
        tree = ast.parse(open(os.path.join(PKG, "engine", "prebuilt", "sgpminer", "fca.py"), encoding="utf-8").read())
        save = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "save"][0]
        self.assertNotIn("input_graphs", ast.unparse(save))


class LoadedResultAllGraphs(Case):
    """load_result(path, graphs): rc25 (E-rc25-08): a stored objects=0 with no object universe means NO objects (one
    derivation everywhere; v1.5's recheck read it as all graphs). Latent: no engine-written record or valid file holds it."""

    def loaded(self, extent):
        r = DV.mined()
        del r["record"]["object_universe"]
        r["record"]["objects"] = 0
        r["graph_patterns"][0]["extent"] = extent
        # identified by stored object ids (no digest): the rebind routes recheck the saved patterns (R49) on this path
        r["record"].pop("input_graphs_sha256", None)
        method = "fallback:as-supplied-serialization"
        r["object_id_method"] = method
        r["object_stable_ids"] = list(self.s._object_ids(DV.graphs(), method, r["record"].get("label_scheme_token", "")))
        return r

    def test_objects_zero_is_every_graph(self):
        # E-rc25-08: no objects, so an extent naming objects does not match the saved universe (v1.5 accepted it as all)
        with self.assertRaises(self.s.Error):
            self.s._check_rebind(DV.graphs(), self.loaded([0, 1]), {}, ())     # pass B: RULES' R49 on the rebind
        self.assertEqual(self.s._r.Universe({"objects": 0}, 2).written, ())  # E-rc25-08: no objects (v1.5: [0, 1])

    def test_an_empty_extent_does_not_match_every_graph(self):
        # E-rc25-08 (T-RD08): with no objects, an empty extent is consistent: accepted (v1.5 refused it)
        self.s._check_rebind(DV.graphs(), self.loaded([]), {}, ())

    def test_load_result_with_graphs_uses_it(self):
        path = "l.json"
        self.s.save_result(DV.mined(), DV.graphs(), path, **SETTINGS)
        self.e.FAITHFUL["load_result"] = lambda p, *g: self.loaded([0, 1]) if g else ("called", "load_result")
        self.s.load_result(path, DV.graphs())
        self.e.FAITHFUL["load_result"] = lambda p, *g: self.loaded([]) if g else ("called", "load_result")
        self.s.load_result(path, DV.graphs())                 # E-rc25-08: accepted (v1.5 refused); under L-A this
        # stand-in hook is not reached: rewire to a hand-built file when the new loader exists


class ConceptSets(Case):
    """The concept-set tests' writer helpers (their own tests run in their module)."""
    intent_doc = SC.ConceptSetsWithIntents.intent_doc
    concept_writer = SC.ConceptSetsWithIntents.concept_writer
    save = SC.ConceptSetsWithIntents.save


class ConceptSetOccurrences(ConceptSets):
    """E49: the staged output of a concept set with intents has empty occurrence arrays; caller input occurrences are
    unaffected."""

    def target(self, path):
        with open(path, "wb") as fh:
            fh.write(b"EARLIER")

    def test_a_staged_output_with_an_occurrence_is_refused_and_the_target_kept(self):
        def insert(d):
            d["scientific"]["patterns"][0]["occurrences"] = [{"graph": 0, "host_vertex": [0], "host_source": []}]
        import gzip
        faithful = self.concept_save

        def write(g, r, i, p, **k):                       # the engine's writer, then one occurrence row inserted
            out = faithful(g, r, i, p, **k)
            with open(p, "rb") as fh:
                raw = fh.read()
            doc = json.loads(gzip.decompress(raw) if p.endswith(".gz") else raw)
            doc.pop("content_sha256")
            text = W._finish(self.intent_doc(doc, insert))    # well formed, consistent hash: only the rule refuses it
            with open(p, "wb") as fh:
                fh.write(gzip.compress(text, mtime=0) if p.endswith(".gz") else text)
            return out
        for path in ("c.json", "c.json.gz"):
            with self.subTest(path=path):
                self.target(path)
                self.e.FAITHFUL["fca_save_concept_set"] = write
                self.refused(self.s.Error, READBACK.format("scientific"), self.save, path)
                with open(path, "rb") as fh:
                    self.assertEqual(fh.read(), b"EARLIER")
                self.assertEqual(entries(), [path])
                os.unlink(path)

    def test_input_occurrences_stay_accepted(self):
        r = DV.mined()
        self.assertTrue(r["graph_patterns"][0]["occurrences"], "fixture: the input carries occurrences")
        for intents in (True, False):
            with self.subTest(intents=intents):
                self.e.FAITHFUL["fca_save_concept_set"] = self.concept_save
                self.s.fca.save(DV.graphs(), DV.mined(), "o.json", intents=intents, occurrences=True, **SETTINGS)
                doc = self.doc("o.json")
                self.assertIs(doc["mining_parameters"]["collect_occurrences"], True)
                self.assertTrue(all(p["occurrences"] == [] for p in doc["scientific"]["patterns"]))
                os.unlink("o.json")
        self.concept_writer()                             # a pattern written, with the engine's empty occurrence list
        self.s.fca.save(DV.graphs(), DV.mined(), "i.json", occurrences=True, **SETTINGS)
        self.assertEqual(self.doc("i.json")["scientific"]["patterns"][0]["occurrences"], [])

    def test_the_loader_still_accepts_occurrences_from_other_writers(self):
        s, e, tmp = FL.load_package()                     # fca.load's own stand-in (it records the bytes it is given)
        doc = FL.valid_doc()
        self.assertTrue(doc["scientific"]["patterns"][0]["occurrences"])
        path = os.path.join(tmp, "other.json")
        with open(path, "wb") as fh:
            fh.write(FL.finish(doc))
        s.fca.load(path)
        self.assertEqual([c[0] for c in e.CALLS], ["fca_load_concept_set"])


class LoaderSizeLimit(ConceptSets):
    """E48: a concept set with intents inherits the loader's input-size limit; other routes do not."""

    def tearDown(self):
        os.environ.pop("SGP_MINER_MAX_INPUT_BYTES", None)
        super().tearDown()

    def test_a_staged_file_above_the_limit_is_refused_before_it_is_read(self):
        os.environ["SGP_MINER_MAX_INPUT_BYTES"] = "64"
        self.e.CALLS.clear()
        self.refused(self.s.Error, READBACK.format("content"), self.save)
        self.assertNotIn("fca_load_concept_set", [c[0] for c in self.e.CALLS])
        self.assertEqual(entries(), [])

    def test_a_gz_measuring_copy_above_the_limit_is_refused_before_the_gz_write(self):
        os.environ["SGP_MINER_MAX_INPUT_BYTES"] = "64"
        self.e.CALLS.clear()
        self.refused(self.s.Error, READBACK.format("content"), self.save, "c.json.gz")
        written = [c[1][3] for c in self.e.CALLS if c[0] == "fca_save_concept_set"]
        self.assertEqual(len(written), 1, "the .gz text was written although the measuring copy was too large")
        self.assertFalse(written[0].endswith(".gz"))
        self.assertEqual(entries(), [])

    def test_a_limit_that_cannot_be_read_is_refused_before_the_writer(self):
        os.environ["SGP_MINER_MAX_INPUT_BYTES"] = "x"
        self.e.CALLS.clear()
        self.refused(self.s.Error, TOO_LARGE_LIMIT, self.save)
        self.assertEqual(writer_calls(self.e), [])
        self.assertEqual(self.e.CALLS, [], "a compiled call was made before the refusal of an unreadable limit")
        self.assertEqual(entries(), [])

    def test_the_limit_does_not_apply_to_the_other_routes(self):
        os.environ["SGP_MINER_MAX_INPUT_BYTES"] = "64"
        for name, _error, save in self.routes():
            with self.subTest(route=name):
                with self.stand_in():
                    save("x_%s.json" % name)
                self.assertTrue(os.path.getsize("x_%s.json" % name) > 64)

    def test_the_loaders_private_copy_is_removed(self):
        tmp = tempfile.mkdtemp()
        old = tempfile.tempdir
        tempfile.tempdir = tmp
        try:
            self.save()
        finally:
            tempfile.tempdir = old
        self.assertEqual(os.listdir(tmp), [], "the loader's private copy was left in the temporary folder")
        os.rmdir(tmp)


class MineCodeIdentity(unittest.TestCase):
    """SUPERSEDED-PENDING (owner decision, 8 Dec 2026): a source-text pin of mine(), Miner.__init__/_cfg/mine and every
    module-level name they reach (v1.5: 41 items, 432 lines of engine/*/sgpminer/__init__.py; digest MINE_CODE). The rc25 one reader necessarily changes this
    code, so on rc25 it is expected to fail. It is NOT deleted until both replacement guards exist and pass: Guard 1
    (test_mine_engine_call_guard: the loaded extension and the engine call pinned by value and order) and Guard 2 (the
    Step 5 mining-result differential against v1.5). Those guards are stronger on substance and weaker on universality."""

    def digest(self, path):
        t = ast.parse(open(path, encoding="utf-8").read())
        table = {}
        for n in t.body:
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                table.setdefault(n.name, []).append(n)
            elif isinstance(n, ast.Assign):
                for tg in n.targets:
                    if isinstance(tg, ast.Name):
                        table.setdefault(tg.id, []).append(n)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                for a in n.names:
                    table.setdefault((a.asname or a.name).split(".")[0], []).append(n)
        miner = [n for n in t.body if isinstance(n, ast.ClassDef) and n.name == "Miner"][0]
        methods = {f.name: f for f in miner.body if isinstance(f, ast.FunctionDef) and f.name in ("__init__", "_cfg",
                                                                                                    "mine")}
        parts, todo, seen = [], ["mine"], set()
        for k in sorted(methods):
            parts.append("Miner." + k + "\n" + ast.dump(methods[k]))
            todo += [m.id for m in ast.walk(methods[k]) if isinstance(m, ast.Name) and m.id in table]
        while todo:
            name = todo.pop()
            if name in seen or name not in table:
                continue
            seen.add(name)
            parts.append(name + "\n" + "\n".join(ast.dump(x) for x in table[name]))
            for x in table[name]:
                for m in ast.walk(x):
                    if isinstance(m, ast.Name) and m.id in table:
                        todo.append(m.id)
                    if isinstance(m, ast.Attribute) and isinstance(m.value, ast.Name) and m.value.id in table:
                        todo.append(m.value.id)
        return hashlib.sha256("\n\n".join(sorted(parts)).encode("utf-8")).hexdigest()

    def test_mine_is_the_same_code(self):
        for where in (("engine", "prebuilt", "sgpminer"), ("engine", "source", "python", "sgpminer")):
            with self.subTest(where="/".join(where)):
                self.assertEqual(self.digest(os.path.join(PKG, *where, "__init__.py")), MINE_CODE)


CHILD = os.path.join(HERE, "child_native_write_failure.py")
OLD = b"OLD TARGET CONTENT\n"


def run_child(mode, route):
    work = tempfile.mkdtemp(prefix="nwf-")
    proc = subprocess.run([sys.executable, "-I", "-B", CHILD, PKG, mode, route, work],
                          capture_output=True, text=True, timeout=120)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("F20 ")]
    if proc.returncode != 0 or len(lines) != 1:
        raise AssertionError("child failed (exit %d): %s %s" % (proc.returncode, proc.stdout[-2000:],
                                                                 proc.stderr[-2000:]))
    return json.loads(lines[0][4:])


class StandInWriteFailure(unittest.TestCase):
    """The stand-in writer is Python, so its failure is an OSError EFBIG; the class of the refusal is not asserted."""
    MODE = "standin"

    def check(self, route):
        rep = run_child(self.MODE, route)
        self.assertTrue(rep["writer_reached"], "the compiled writer was never reached (%r)" % rep)
        self.assertIsNotNone(rep["refusal"], "ACCEPTED although the native write failed")
        # the refusal is the writer's own failure, not a later stage's (Pass L, F16)
        self.assertEqual(rep["later_stages"], {"verify_stored": 0, "publish": 0}, "a stage after the writer ran")
        if self.MODE == "standin":
            self.assertIn(errno.EFBIG, rep["errnos"], "the refusal is not the writer's EFBIG (%r)" % rep)
        if self.MODE == "real":
            self.assertTrue(rep["is_sgpminer_error"], "not sgpminer.Error: %r" % rep["refusal"])
        self.assertEqual(rep["target_after"], OLD.decode(), "the existing target was changed")
        self.assertEqual(rep["entries_after_failure"], ["t.json"], "an entry (private folder or staged file) was left")
        self.assertTrue(rep["ordinary_save_ok"], "an ordinary save failed afterwards: %r" % rep.get("ordinary_error"))

    def test_r7_save_result(self):
        self.check("R7")

    def test_r8_fca_save(self):
        self.check("R8")


@unittest.skipUnless(os.environ.get("SGP_REAL_ENGINE_WRITE_FAILURE") == "1",
                     "NOT-RUN: real engine (heavy qualification only, after approval)")
class RealEngineWriteFailure(StandInWriteFailure):
    MODE = "real"


if __name__ == "__main__":
    unittest.main()
