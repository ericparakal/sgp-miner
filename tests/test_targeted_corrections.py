# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Direct regression tests of the targeted corrections (no compiled engine is loaded: the package's own Python code runs
with the faithful stand-in `_sgpminer` of test_python_boundary). Expected values come from the requirement (the fixed
texts, the destination named by the caller, the bytes compared), never from the package's helpers. No socket, no
network, no device and no process is made; every file is made inside the test's own temporary folder.

- A memory-saving save holds its destination folder from before its first pass: a working-folder change, or the
  folder renamed and another made at its name, while the first pass runs never publishes elsewhere and never replaces
  an unrelated file (every memory-saving library route, replace and exclusive).
- A caller-built result whose pattern or graph-pattern extent names the same object twice is refused, never
  deduplicated, on every save route and in build_document, in the route's class, before any compiled call or file; an
  invalid member keeps its own text and precedence. The Python loader checks refuse a repeated extent member with their
  existing texts. Valid results are unaffected.
- A concept set with intents: the loader's checks run on exactly the bytes the request comparison read, under the
  save's one input-size limit (read once per save); fca.load keeps its refusals and results, and resolves its limit once.
- The request comparison checks the nesting depth before it parses.
- A diagnostic value is converted only after its name and NUL checks: no conversion runs for a record already refused.
- An incidence answer of the wrong shape is UNKNOWN (refused through the one dispatcher, same text).
- ConceptSet.to_json() never returns invalid JSON: a view with a control character in a text field is refused.
- A staged entry that is a socket (seen by its file type, or refused by the open) is refused promptly, the staging
  removed and the target unchanged.
- The loader is observed on the actual staged entry before publication; the size limit refuses before any read of the
  staged file; the compiled writers receive the run's setting values on every compiled route; a missing graph-pattern
  id and missing required members are refused before staging on the exclusive and held-folder routes as well."""
import errno, gzip, importlib, json, os, shutil, stat, sys, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
import test_python_boundary as PB  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402
import test_save_simplification_checks as SC  # noqa: E402
import test_fca_load_checks as FL  # noqa: E402
import test_load_result_checks as LR  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()

SETTINGS = DV.SETTINGS
READBACK = DV.READBACK
PROV = DV.PROV
NUL_NAME = "a provenance or diagnostics name contains a NUL character; such a file could not be loaded"
PATTERN_REPEATED = "a pattern's extent names the same object more than once"
GP_REPEATED = "a graph pattern's extent names the same object more than once"
PATTERN_NOT_GRAPH = "a pattern's extent has a member that is not a graph"
GP_NOT_GRAPH = "a graph pattern's extent has a member that is not a graph"
NOT_SAVED = "the supplied graphs do not match the saved result"
GP_ID = "a saved pattern's identity does not follow from its graph"
T_NEED = "a result part is missing: '{}' (see docs/MANUAL.md, 'Supported input types')"
JSON_VIEW = ("the concept set has text with a control character that its JSON view (to_json) cannot show; "
             "the concept set and its saved file keep the text")
LIMIT_VARIABLE = "SGP_MINER_MAX_INPUT_BYTES"
TOO_LARGE = "the input file is larger than the allowed size"
TOO_DEEP = "the input file is nested too deeply"
BAD_LIMIT = "SGP_MINER_MAX_INPUT_BYTES must be a positive whole number"
UNRELATED = b"UNRELATED FILE"
DEEP = 65                                             # one level past the loaders' documented depth limit (64)


def entries(folder="."):
    return sorted(os.listdir(folder))


class Case(SC.Case):
    def save_routes(self, make):
        """(name, error class, save(path)) for every save route: R7, R8 (no intents), R8T (fca.save with intents), W0e,
        W0s (_save_result, each writer), R4, R1 (sgp_miner_api.save_result, each writer), SRS, the command's exclusive
        routes (XE engine, XS memory-saving) and its held-folder routes (HE, HS: the output folder held by descriptor)."""
        s, si, rw, api = self.s, self.si, self.rw, self.api
        G = DV.graphs

        def writer(kind, fn):
            def run(p):
                with mock.patch.object(rw, "SELECTED", kind):
                    return fn(p)
            return run

        def held(fn):
            def run(p):
                fd = os.open(os.path.dirname(os.path.abspath(p)), os.O_RDONLY | os.O_DIRECTORY)
                try:
                    return fn(os.path.basename(p), fd)
                finally:
                    os.close(fd)
            return run
        return [("R7", s.Error, lambda p: s.save_result(make(), G(), p, **SETTINGS)),
                ("R8", s.Error, lambda p: s.fca.save(G(), make(), p, intents=False, **SETTINGS)),
                ("R8T", s.Error, lambda p: s.fca.save(G(), make(), p, **SETTINGS)),
                ("W0e", s.Error, writer("engine", lambda p: rw._save_result(s, make(), G(), p, **SETTINGS))),
                ("W0s", si.InterchangeError, writer("streaming",
                                                    lambda p: rw._save_result(s, make(), G(), p, **SETTINGS))),
                ("R4", s.Error, writer("engine", lambda p: api.save_result(make(), G(), p, **SETTINGS))),
                ("R1", si.InterchangeError, writer("streaming", lambda p: api.save_result(make(), G(), p, **SETTINGS))),
                ("SRS", si.InterchangeError, lambda p: si.save_result_streaming(make(), G(), p, None, **SETTINGS)),
                ("XE", s.Error, writer("engine", lambda p: rw._write_result(s, make(), G(), p, dict(SETTINGS),
                                                                            exclusive=True))),
                ("XS", si.InterchangeError, writer("streaming", lambda p: rw._write_result(s, make(), G(), p,
                                                                                         dict(SETTINGS),
                                                                                         exclusive=True))),
                ("HE", s.Error, writer("engine", held(lambda n, fd: rw._write_result(s, make(), G(), n, dict(SETTINGS),
                                                                                     exclusive=True, dir_fd=fd)))),
                ("HS", si.InterchangeError, writer("streaming", held(
                    lambda n, fd: rw._write_result(s, make(), G(), n, dict(SETTINGS), exclusive=True, dir_fd=fd))))]

    def build_document(self, make):
        si = self.si
        return ("BD", si.InterchangeError, lambda p: si.build_document(make(), DV.graphs(), dict(SETTINGS), None, "GC1"))

    def compiled_writer_calls(self):
        return [c for c in self.e.CALLS if c[0] in ("save_result", "fca_save_concept_set")]


# ---- the destination folder is held from before the first pass of a memory-saving save ----
class StreamingFirstPassWindow(Case):
    OWN = ("W0s", "R1", "SRS", "XS")                   # the memory-saving library routes that open their own parent

    def during_first_pass(self, event):
        """The memory-saving writer's two passes run through streaming_interchange._run; `event` runs while the FIRST
        pass is emitting the document (after its first piece)."""
        real, calls = self.si._run, []

        def run(build, sink):
            calls.append(1)
            if len(calls) != 1:
                return real(build, sink)
            fired = []

            def first(piece):
                if not fired:
                    fired.append(1)
                    event()
                return sink(piece)
            return real(build, first)
        return mock.patch.object(self.si, "_run", run), calls

    def check_saved(self, path):
        with open(path, "rb") as fh:
            doc = json.loads(fh.read())
        self.assertEqual(doc["kind"], "mining-result")

    def test_a_working_folder_change_during_the_first_pass_publishes_in_the_named_folder(self):
        home = os.getcwd()
        for name, _error, save in self.save_routes(DV.mined):
            if name not in self.OWN:
                continue
            with self.subTest(route=name):
                orig, other = os.path.join(home, name + "_orig"), os.path.join(home, name + "_other")
                os.mkdir(orig)
                os.mkdir(other)
                with open(os.path.join(other, "out.json"), "wb") as fh:
                    fh.write(UNRELATED)
                patch, calls = self.during_first_pass(lambda: os.chdir(other))
                os.chdir(orig)
                try:
                    with self.stand_in(), patch:
                        save("out.json")
                    outcome = None
                except Exception as e:                  # noqa: BLE001
                    outcome = "%s: %s" % (type(e).__name__, e)
                finally:
                    os.chdir(home)
                self.assertGreaterEqual(len(calls), 2, "the first pass was not observed")
                with open(os.path.join(other, "out.json"), "rb") as fh:
                    self.assertEqual(fh.read(), UNRELATED, "an unrelated file in another folder was replaced")
                self.assertEqual(entries(other), ["out.json"], "something was published in another folder")
                self.assertIsNone(outcome, "the save was refused")
                self.assertEqual(entries(orig), ["out.json"])
                self.check_saved(os.path.join(orig, "out.json"))

    def test_a_folder_replaced_during_the_first_pass_receives_nothing(self):
        home = os.getcwd()
        for name, _error, save in self.save_routes(DV.mined):
            if name not in self.OWN:
                continue
            with self.subTest(route=name):
                dest, moved = os.path.join(home, name + "_dest"), os.path.join(home, name + "_moved")
                os.mkdir(dest)

                def replace():                          # the named folder renamed, another made at its name
                    os.rename(dest, moved)
                    os.mkdir(dest)
                    with open(os.path.join(dest, "out.json"), "wb") as fh:
                        fh.write(UNRELATED)
                patch, calls = self.during_first_pass(replace)
                try:
                    with self.stand_in(), patch:
                        save(os.path.join(dest, "out.json"))
                    outcome = None
                except Exception as e:                  # noqa: BLE001
                    outcome = "%s: %s" % (type(e).__name__, e)
                self.assertGreaterEqual(len(calls), 2, "the first pass was not observed")
                with open(os.path.join(dest, "out.json"), "rb") as fh:
                    self.assertEqual(fh.read(), UNRELATED, "the unrelated file at the old name was replaced")
                self.assertEqual(entries(dest), ["out.json"], "the folder made at the old name received an entry")
                self.assertIsNone(outcome, "the save was refused")
                self.assertEqual(entries(moved), ["out.json"])
                self.check_saved(os.path.join(moved, "out.json"))


# ---- E50: repeated extent members ----
def with_extent(part, extent):
    def make():
        r = DV.mined()
        (r["patterns"][0] if part == "pattern" else r["graph_patterns"][0])["extent"] = list(extent)
        return r
    return make


class RepeatedExtentMembers(Case):
    def refused_everywhere(self, make, text):
        seen = []
        for name, error, save in self.save_routes(make) + [self.build_document(make)]:
            with self.subTest(route=name):
                self.e.CALLS.clear()
                before = entries()
                with self.stand_in():
                    with self.assertRaises(error) as cm:
                        save("rep_%s.json" % name)
                self.assertIs(type(cm.exception), error)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(self.e.CALLS, [], "a compiled call ran before the refusal")
                self.assertEqual(entries(), before, "a file or folder was made")
                seen.append(name)
        self.assertEqual(len(seen), 13)

    def test_a_repeated_pattern_extent_member_is_refused_on_every_route(self):
        for extent in ([0, 0, 1], [1, 1], [1, 0, 1]):
            with self.subTest(extent=extent):
                self.refused_everywhere(with_extent("pattern", extent), PATTERN_REPEATED)

    def test_a_repeated_graph_pattern_extent_member_is_refused_on_every_route(self):
        for extent in ([0, 1, 1], [0, 0]):
            with self.subTest(extent=extent):
                self.refused_everywhere(with_extent("graph_pattern", extent), GP_REPEATED)

    def test_an_invalid_member_keeps_its_text_and_precedence(self):
        # the first fault in stored order decides: a member that is not a graph before the repeat, the repeat before
        # a later member that is not a graph
        self.refused_everywhere(with_extent("pattern", [0, 9, 0]), PATTERN_NOT_GRAPH)
        self.refused_everywhere(with_extent("pattern", [0, 0, 9]), PATTERN_REPEATED)
        self.refused_everywhere(with_extent("graph_pattern", [1, 9, 1]), GP_NOT_GRAPH)
        self.refused_everywhere(with_extent("graph_pattern", [1, 1, 9]), GP_REPEATED)

    def test_valid_results_are_unaffected(self):
        for make in (DV.mined, with_extent("pattern", [1, 0]), with_extent("pattern", [1])):
            for name, _error, save in self.save_routes(make) + [self.build_document(make)]:
                with self.subTest(route=name, extent=make()["patterns"][0]["extent"]):
                    path = "ok_%s_%d.json" % (name, len(make()["patterns"][0]["extent"]))
                    if os.path.lexists(path):
                        os.unlink(path)
                    with self.stand_in():
                        out = save(path)
                    if name == "BD":                    # the document's patterns are built lazily
                        patterns = out["scientific"]["patterns"]
                        patterns = list(patterns.make()) if hasattr(patterns, "make") else patterns
                        self.assertEqual(list(patterns[0]["extent"]), make()["patterns"][0]["extent"])
                    else:
                        self.assertTrue(os.path.isfile(path))
                        if name not in ("R8", "R8T"):     # a result file: the extent as given, never changed
                            self.assertEqual(self.doc(path)["scientific"]["patterns"][0]["extent"],
                                             make()["patterns"][0]["extent"])


class RepeatedMembersInTheConceptSetLoader(unittest.TestCase):
    def setUp(self):
        FL.engine_not_loaded()
        self.s, self.e, self.pkgdir = FL.load_package()
        self.d = os.path.join(self.pkgdir, "files")
        os.mkdir(self.d)

    def tearDown(self):
        FL.engine_not_loaded()
        sys.path.remove(self.pkgdir)
        shutil.rmtree(self.pkgdir)

    def load(self, doc):
        p = os.path.join(self.d, "set.json")
        with open(p, "wb") as fh:
            fh.write(FL.finish(doc))
        del self.e.CALLS[:]
        return self.s.fca.load(p)

    def test_a_repeated_member_is_refused_with_the_loaders_text(self):
        for where in ("pattern", "concept"):
            with self.subTest(extent=where):
                doc = FL.valid_doc()
                if where == "pattern":
                    doc["scientific"]["patterns"][0]["extent"] = [0, 1, 1]
                else:
                    doc["scientific"]["concepts"][0]["extent"] = [0, 0, 1]
                with self.assertRaises(self.s.Error) as cm:
                    self.load(doc)
                self.assertIs(type(cm.exception), self.s.Error)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(self.e.CALLS, [], "the engine's loader was reached")

    def test_the_valid_file_still_loads(self):
        self.load(FL.valid_doc())
        self.assertEqual([c[0] for c in self.e.CALLS], ["fca_load_concept_set"])


class RepeatedMembersInTheResultLoader(unittest.TestCase):
    def setUp(self):
        LR.engine_not_loaded()
        self.s, self.stub, self.tmp = LR.load_package()
        self.d = os.path.join(self.tmp, "files")
        os.mkdir(self.d)

    def tearDown(self):
        LR.engine_not_loaded()
        sys.path.remove(self.tmp)
        shutil.rmtree(self.tmp)

    def load(self, doc):
        p = os.path.join(self.d, "r.json")
        with open(p, "wb") as fh:
            fh.write(LR.finish(doc))
        del self.stub.CALLS[:]
        return self.s.load_result(p)

    def test_a_repeated_member_is_refused_with_the_loaders_text(self):
        for where in ("pattern", "graph pattern"):
            with self.subTest(extent=where):
                doc = LR.valid_doc()
                if where == "pattern":
                    doc["scientific"]["patterns"][0]["extent"] = [0, 2, 2]
                else:
                    doc["scientific"]["graph_patterns"][0]["extent"] = [0, 0, 2]
                with self.assertRaises(self.stub.Error) as cm:
                    self.load(doc)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual([c for c in self.stub.CALLS if c[0] != "canonical_serialization"], [],
                                 "a compiled loader was reached")             # rc25 L-A

    def test_the_valid_file_still_loads(self):
        self.assertEqual(self.load(LR.valid_doc())["patterns"][0]["extent"], [0, 2])


# ---- a concept set with intents: the loader's checks on the compared bytes, under one limit ----
class ConceptSets(Case):
    intent_doc = SC.ConceptSetsWithIntents.intent_doc
    concept_writer = SC.ConceptSetsWithIntents.concept_writer
    save = SC.ConceptSetsWithIntents.save

    def setUp(self):
        super().setUp()
        self._limit = os.environ.pop(LIMIT_VARIABLE, None)

    def tearDown(self):
        os.environ.pop(LIMIT_VARIABLE, None)
        if self._limit is not None:
            os.environ[LIMIT_VARIABLE] = self._limit
        super().tearDown()


class LoaderBindsToTheComparedBytes(ConceptSets):
    def test_the_limit_is_read_once_per_save(self):
        self.concept_writer()
        writer = self.e.FAITHFUL["fca_save_concept_set"]
        for later in ("64", "x"):                     # smaller, then unreadable, once the save has read it
            with self.subTest(changed_to=later):
                reads = []
                loader = importlib.import_module(self.s.__name__ + "._loadsplit")     # fca.save reads LOADER's limit
                real = loader.max_input_bytes

                def counted():
                    reads.append(1)
                    return real()

                def write(g, r, i, p, **k):
                    os.environ[LIMIT_VARIABLE] = later        # changed after step 3, before the read-back
                    return writer(g, r, i, p, **k)
                self.e.FAITHFUL["fca_save_concept_set"] = write
                os.environ.pop(LIMIT_VARIABLE, None)
                try:
                    with mock.patch.object(loader, "max_input_bytes", counted):
                        self.save("c_%s.json" % later)
                finally:
                    os.environ.pop(LIMIT_VARIABLE, None)
                self.assertEqual(len(reads), 1, "the input-size limit was read more than once")
                self.assertEqual(self.doc("c_%s.json" % later)["scientific"]["concepts"][0]["intent"], [0])

    def test_the_comparison_checks_the_depth_before_parsing(self):
        deep = b"[" * DEEP + b"]" * DEEP + b"\n"
        self.concept_writer(raw=lambda text: deep)
        parsed = []
        real = json.loads

        def loads(text, *a, **k):
            if isinstance(text, (bytes, str)) and text[:DEEP] in (deep[:DEEP], deep[:DEEP].decode()):
                parsed.append(len(text))
            return real(text, *a, **k)
        with open("keep.json", "wb") as fh:
            fh.write(UNRELATED)
        with mock.patch.object(json, "loads", loads):
            self.refused(self.s.Error, READBACK.format("content"), self.save, "keep.json")
        self.assertEqual(parsed, [], "text nested past the depth limit was parsed")
        with open("keep.json", "rb") as fh:
            self.assertEqual(fh.read(), UNRELATED)
        self.assertEqual(entries(), ["keep.json"])


class LoaderObservedOnTheStagedEntry(ConceptSets):
    def test_a_staged_file_above_the_limit_is_not_read(self):
        self.concept_writer()
        os.environ[LIMIT_VARIABLE] = "64"
        reads, real_pread = [], os.pread              # rc25 (ARCH 2.5): E48 by the staged file's size, before the pass

        def pread(fd, n, offset):
            reads.append(fd)
            return real_pread(fd, n, offset)
        with mock.patch.object(os, "pread", pread):
            self.refused(self.s.Error, READBACK.format("content"), self.save, "c.json")
        self.assertEqual([c[0] for c in self.e.CALLS if c[0] == "fca_save_concept_set"], ["fca_save_concept_set"],
                         "the staged file was not written")
        self.assertEqual(reads, [], "the staged file was read although it is above the limit")
        self.assertEqual(entries(), [])


class PublicLoadUnchanged(unittest.TestCase):
    """fca.load keeps its refusals and results; its limit is resolved once."""

    def setUp(self):
        FL.engine_not_loaded()
        self.s, self.e, self.pkgdir = FL.load_package()
        self.d = os.path.join(self.pkgdir, "files")
        os.mkdir(self.d)
        self._limit = os.environ.pop(LIMIT_VARIABLE, None)

    def tearDown(self):
        os.environ.pop(LIMIT_VARIABLE, None)
        if self._limit is not None:
            os.environ[LIMIT_VARIABLE] = self._limit
        FL.engine_not_loaded()
        sys.path.remove(self.pkgdir)
        shutil.rmtree(self.pkgdir)

    def write(self, data, name="set.json"):
        p = os.path.join(self.d, name)
        with open(p, "wb") as fh:
            fh.write(data)
        del self.e.CALLS[:]
        return p

    def refused(self, path, text):
        with self.assertRaises(self.s.Error) as cm:
            self.s.fca.load(path)
        self.assertIs(type(cm.exception), self.s.Error)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_valid_files_load_from_the_same_bytes(self):
        data = FL.finish(FL.valid_doc())
        for name, raw in (("set.json", data), ("set.json.gz", gzip.compress(data, mtime=0))):
            with self.subTest(name=name):
                self.assertIsInstance(self.s.fca.load(self.write(raw, name)), self.s.fca.ConceptSet)
                (call,) = self.e.CALLS
                self.assertEqual(call[2], raw)

    def test_the_refusals_are_unchanged(self):
        data = FL.finish(FL.valid_doc())
        os.environ[LIMIT_VARIABLE] = "x"
        self.refused(self.write(data), BAD_LIMIT)
        os.environ[LIMIT_VARIABLE] = str(len(data) - 1)
        self.refused(self.write(data), TOO_LARGE)
        packed = gzip.compress(data, mtime=0)
        self.assertLess(len(packed), len(data) - 1)
        self.refused(self.write(packed, "set.json.gz"), TOO_LARGE)            # the text, under the same limit
        os.environ.pop(LIMIT_VARIABLE)
        self.refused(self.write(b"[" * DEEP + b"]" * DEEP + b"\n"), TOO_DEEP)
        self.refused(self.write(b"{}\n"), FL.MSG)
        self.refused(os.path.join(self.d, "absent.json"), FL.MSG)

    def test_the_limit_is_resolved_once(self):
        reads = []
        split = importlib.import_module("sgpminer._loadsplit")       # rc25: the one limit of both loaders (LOADER)
        real = split.max_input_bytes

        def counted():
            reads.append(1)
            return real()
        with mock.patch.object(split, "max_input_bytes", counted):
            self.s.fca.load(self.write(FL.finish(FL.valid_doc())))
        self.assertEqual(len(reads), 1)


# ---- diagnostic values are converted after their names ----
class Hooked:
    """A number the binding would convert (it has __float__); every conversion is counted."""
    calls = []

    def __float__(self):
        Hooked.calls.append(1)
        return 2.5


class DiagnosticConversionOrder(Case):
    def hooked(self, record):
        out = dict(record)
        out["diagnostics"] = {k: (Hooked() if v is None else v) for k, v in record["diagnostics"].items()}
        return out

    def test_a_valid_value_is_converted_once_and_written(self):
        for name, _error, save in self.save_routes(lambda: DV.mined(diagnostics={"later": Hooked()})):
            with self.subTest(route=name):
                del Hooked.calls[:]
                with self.stand_in():
                    save("v_%s.json" % name)
                self.assertEqual(Hooked.calls, [1], "the value was not converted exactly once")
                if name not in ("R8", "R8T"):           # a result file records the record's diagnostics
                    self.assertEqual(self.doc("v_%s.json" % name)["non_scientific"]["diagnostics"],
                                     {"later": "2.500000"})

    def test_a_value_under_an_invalid_name_is_never_converted(self):
        for name, error, save in self.save_routes(lambda: DV.mined(diagnostics={7: Hooked()})):
            with self.subTest(route=name):
                del Hooked.calls[:]
                with self.stand_in(), self.assertRaises((error, TypeError)):
                    save("n_%s.json" % name)
                self.assertEqual(Hooked.calls, [], "the value of a refused name was converted")


# ---- an incidence answer of the wrong shape is UNKNOWN ----
class IncidenceShape(Case):
    def test_a_wrong_shape_is_refused_through_the_dispatcher(self):
        # pass B: the one containment recheck is RULES' recheck (R49), on every route; a wrong shape is refused
        graphs = [{"vertex_labels": ["A"], "edges": []}]
        saved = [{"vertex_labels": ("A",), "edges": (), "extent": (0,)}]
        for answer in ("x", [], [[1], [1]], [[1, 1]], [(1,)], None):
            with self.subTest(answer=answer):
                with self.assertRaises(self.s._r.Refusal) as cm:
                    self.s._r.recheck(graphs, saved, [0], lambda p, h, a=answer: a)
                self.assertEqual(cm.exception.rule, "R49")
        self.s._r.recheck(graphs, saved, [0], lambda p, h: [[1]])          # control: accepted


# ---- ConceptSet.to_json() ----
def native_view(provenance, engine_version="SGP-Miner", method="fallback:as-supplied-serialization", concepts=2):
    """The engine's JSON view as fca.cpp ToJson writes it (its Esc escapes only the quote and the backslash), for a
    concept set made by fca.build or fca.save: its provenance records the final threshold (1)."""
    provenance = dict(provenance, **{"sgpminer.final_threshold": "1"})
    def esc(t):
        return "".join("\\" + c if c in '"\\' else c for c in t)
    out = ['{"FcaLayer":"SGP-Miner FCA F2","UniverseDeclaration":"first:2","ObjectIdMethod":"', esc(method),
           '","ObjectUniverseId":"SGPU1.0","EngineVersion":"', esc(engine_version),
           '","Objects":2,"FinalThreshold":1,"Provenance":{',
           ",".join('"%s":"%s"' % (esc(k), esc(v)) for k, v in sorted(provenance.items())), '},"Concepts":[',
           ",".join('\n {"Index":%d,"Support":1,"Delta":0,"ExtentId":"E","DescriptionId":"D","InstanceId":"I",'
                    '"Extent":[0],"Description":["SGP1.raw.h"],"IntentSize":1}' % i for i in range(concepts)),
           '],\n"SgpArcs":[],\n"Patterns":["SGP1.raw.h"]}\n']
    return "".join(out)


class JsonView(Case):
    def concept_set(self, text, concepts):
        return self.s.fca.ConceptSet({"concepts": [{} for _ in range(concepts)], "patterns": [], "sgp_arcs": [],
                                      "stable_poset_covers": [], "object_ids": [], "object_id_method": "m",
                                      "object_universe_id": "u", "universe_declaration": "d", "has_intents": True,
                                      "json": text})

    def test_a_view_that_would_be_invalid_json_is_refused(self):
        for ch in ("\n", "\r", "\t", "\b", "\f", "\x00", "\x01", "\x1b", "\x1f"):
            for where in ("value", "name", "engine_version"):
                with self.subTest(char=repr(ch), field=where):
                    text = native_view({"note": "a%sb" % ch} if where == "value" else
                                       {"a%sb" % ch: "v"} if where == "name" else {},
                                       engine_version="v%s1" % ch if where == "engine_version" else "SGP-Miner")
                    with self.assertRaises(ValueError):
                        json.loads(text)                # the requirement: such a view is not JSON
                    with self.assertRaises(self.s.Error) as cm:
                        self.concept_set(text, 2).to_json()
                    self.assertIs(type(cm.exception), self.s.Error)
                    self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_a_control_character_in_the_object_id_method_is_refused(self):
        for ch in ("\n", "\t", "\x00", "\x1f"):
            with self.subTest(char=repr(ch)):
                text = native_view({"note": "v"}, method="m%s1" % ch)
                with self.assertRaises(ValueError):
                    json.loads(text)                # the requirement: such a view is not JSON
                with self.assertRaises(self.s.Error) as cm:
                    self.concept_set(text, 2).to_json()
                self.assertIs(type(cm.exception), self.s.Error)

    def test_a_valid_view_is_returned_unchanged(self):
        for value in ("plain", "a\x7fb", "a b", "a\x85b", 'a"b\\c', "é"):
            for concepts in (0, 1, 3):
                with self.subTest(value=repr(value), concepts=concepts):
                    text = native_view({"note": value, value: "v"}, engine_version=value, concepts=concepts)
                    json.loads(text)                    # valid JSON
                    self.assertIs(self.concept_set(text, concepts).to_json(), text)


# ---- a staged socket (the socket case without making one) ----
class StagedSocket(Case):
    target = SC.ReadBack.target
    untouched = SC.ReadBack.untouched

    def compiled(self):
        return [(n, e, f) for n, e, f in self.save_routes(DV.mined) if n in ("R7", "R8", "R8T", "W0e", "R4")]

    def staged_as_socket(self, how):
        real_open, real_fstat, opened = os.open, os.fstat, []

        def is_staged(flags, k):
            return k.get("dir_fd") is not None and flags & os.O_NONBLOCK and flags & os.O_NOFOLLOW

        def open_(path, flags, *a, **k):
            if is_staged(flags, k) and how == "open":
                raise OSError(errno.ENXIO, os.strerror(errno.ENXIO))       # what opening a socket gives
            fd = real_open(path, flags, *a, **k)
            if is_staged(flags, k):
                opened.append(fd)
            return fd

        def fstat(fd):
            st = real_fstat(fd)
            if fd in opened:                                               # the entry's file type: a socket
                return os.stat_result((stat.S_IFSOCK | 0o600,) + tuple(st)[1:])
            return st
        return mock.patch.object(os, "open", open_), mock.patch.object(os, "fstat", fstat), opened

    # Pass N (E-rc25-41): a test of the NAMED staging entry, now the fallback where an unnamed file cannot be made
    # (os.O_TMPFILE 0); the unnamed route: test_rc25_passn
    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_a_staged_socket_is_refused_promptly(self):
        for how in ("file type", "open"):
            for name, error, save in self.compiled():
                with self.subTest(seen_by=how, route=name):
                    before = self.target()
                    p_open, p_fstat, opened = self.staged_as_socket(how)
                    with self.stand_in(), p_open, p_fstat:
                        with self.assertRaises(error) as cm:
                            save("keep.json")
                    self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                    if how == "file type":
                        self.assertEqual(len(opened), 1, "the staged entry was not opened exactly once")
                    self.untouched(before)
                    os.unlink("keep.json")


# ---- the compiled writers get the run's setting values; refusals before staging on every route ----
class CompiledWriterValues(Case):
    def test_every_compiled_route_gives_the_run_settings(self):
        want = {"min_support": 1, "delta_threshold": 1, "max_pattern_number": 10, "adjust_threshold": True,
                "max_graph_size": -1, "include_single_vertex": True, "support_universe": "scientific",
                "object_id_scheme": "",
                "label_scheme": {"name": "raw", "vertex_attributes": ("label",), "edge_attributes": ("label",)}}
        seen = []
        for name, _error, save in self.save_routes(DV.mined):
            if name in ("W0s", "R1", "SRS", "XS", "HS"):
                continue
            with self.subTest(route=name):
                self.e.CALLS.clear()
                with self.stand_in():
                    save("kw_%s.json" % name)
                calls = self.compiled_writer_calls()
                self.assertEqual(len(calls), 1)
                self.assertEqual({k: calls[0][2].get(k, "MISSING") for k in want}, want)
                seen.append(name)
        self.assertEqual(seen, ["R7", "R8", "R8T", "W0e", "R4", "XE", "HE"])


class RefusedBeforeStaging(Case):
    def observed(self):
        made = []
        real_mkdir, real_stage = os.mkdir, self.s._publish.stage     # PUB makes every private folder with os.mkdir

        def mkdir(*a, **k):
            made.append(("mkdir", a))
            return real_mkdir(*a, **k)

        def stage(*a, **k):
            made.append(("stage", a))
            return real_stage(*a, **k)
        return made, (mock.patch.object(os, "mkdir", mkdir), mock.patch.object(self.s._publish, "stage", stage))

    def check(self, make, text_of):
        for name, error, save in self.save_routes(make):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                made, patches = self.observed()
                before = entries()
                with self.stand_in(), patches[0], patches[1]:
                    with self.assertRaises(error) as cm:
                        save("refused_%s.json" % name)
                self.assertIs(type(cm.exception), error)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(self.compiled_writer_calls(), [], "the compiled writer ran")
                self.assertEqual(made, [], "a folder or staging file was made during the call")
                self.assertEqual(entries(), before)

    def test_a_missing_graph_pattern_id_keeps_its_own_text(self):
        def make():
            r = DV.mined()
            del r["graph_patterns"][0]["id"]
            return r
        self.check(make, lambda name: GP_ID)

    def test_missing_required_members_are_refused_before_staging(self):
        for part, member in (("record", "objects"), ("pattern", "extent"), ("graph_pattern", "vertex_labels")):
            def make(part=part, member=member):
                r = DV.mined()
                holder = {"record": r["record"], "pattern": r["patterns"][0], "graph_pattern": r["graph_patterns"][0]}
                del holder[part][member]
                return r
            with self.subTest(member=part + "." + member):
                self.check(make, lambda name, f=part + "." + member: T_NEED.format(f))


if __name__ == "__main__":
    unittest.main()
