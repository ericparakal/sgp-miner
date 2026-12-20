# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Direct regression tests of the corrections of this version (no compiled engine is loaded: the package's own Python
code runs with the faithful stand-in `_sgpminer` of test_python_boundary). Expected values come from the requirement
(the fixed texts, the destination named by the caller, the binding's conversion rules), never from the package's
helpers. No socket, no network, no device and no process is made; every file and named pipe is made inside the test's
own temporary folder, and a load that could wait on a pipe runs in a thread that the test always releases.

- A library save holds its destination folder from the moment its path is converted: a working-folder change, or the
  folder renamed and another made at its name, while the request is being validated (before any writer runs) never
  publishes elsewhere, never replaces an unrelated file and never creates a file or staging entry in another folder, on
  every replace and exclusive route (the memory-saving exclusive route's staging location included). A folder that
  cannot be opened is reported with the same class and text at the same step as before (after every input refusal and
  after the .gz size refusal); the held folder is closed on every path.
- ConceptSet.to_json() takes its line-break count once, from the data that came with the engine's text: editing the
  public `concepts` list in place afterwards neither refuses a valid view nor returns an invalid one.
- The repeated-member check stops at the first extent member the engine would refuse (not a whole number, or on
  fca.equivalence_classes not from 0 below 2**64): such a call reaches the engine as before, so the engine's own refusal
  of that member stays first; a repeat earlier in stored order is still refused.
- The public loaders open a named pipe without waiting: a pipe with no writer is refused promptly with the existing
  text; a pipe that holds the file's bytes is read as before.
- Observations left unpinned by the earlier tests: a diagnostic value of an item whose own name is refused is never
  converted, and valid values are converted once each in stored order; the JSON view's object-ID method; every keyword
  the compiled writers receive; the concept-set loader handoff on the .gz route with one open of the staged entry; the
  concept-set files of a valid result whose extent order varies; every required member on every save route, refused
  before any folder or staging file is made."""
import errno, gzip, json, os, shutil, stat, sys, threading, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
import test_python_boundary as PB  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402
import test_fca_load_checks as FL  # noqa: E402
import test_load_result_checks as LR  # noqa: E402
import test_targeted_corrections as TT  # noqa: E402
from test_python_boundary import g  # noqa: E402
from test_input_contract import result  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()

SETTINGS = DV.SETTINGS
UNRELATED = b"UNRELATED FILE"
PATTERN_REPEATED = "a pattern's extent names the same object more than once"
GP_REPEATED = "a graph pattern's extent names the same object more than once"
NUL_NAME = "a provenance or diagnostics name contains a NUL character; such a file could not be loaded"
GZ_TOO_LARGE = "the result is too large to save as a compressed (.gz) file; save it without .gz"
JSON_VIEW = TT.JSON_VIEW
T_NEED = TT.T_NEED
OWN = ("R7", "R8", "R8T", "W0e", "W0s", "R4", "R1", "SRS", "XE", "XS")   # the library routes that open their own folder
HELD = ("HE", "HS")                                                       # the command's held output folder
WAIT = 10                                                                 # seconds a load may take before it counts as waiting


def entries(folder="."):
    return sorted(os.listdir(folder))


class _Both:
    """Two patches started and stopped together (attempt() starts each patch it is given)."""

    def __init__(self, *patches):
        self.patches = patches

    def start(self):
        for p in self.patches:
            p.start()

    def stop(self):
        for p in reversed(self.patches):
            p.stop()


class Case(TT.Case):
    def saved(self, name, path):
        doc = self.doc(path)
        if name not in ("R8", "R8T"):
            self.assertEqual(doc["kind"], "mining-result")
        return doc

    def during_validation(self, event):
        """`event` runs once, inside the request's contract walk (step 7), after the path is converted and before any
        writer runs."""
        fired = []

        def hooked(real):
            def run(*a, **k):
                if not fired:
                    fired.append(1)
                    event()
                return real(*a, **k)
            return run
        # rc25: every save route reads its inputs in the RULES reader's step _rs_inputs (v1.5: step 7)
        return mock.patch.object(self.s, "_rs_inputs", hooked(self.s._rs_inputs)), fired

    def attempt(self, save, path, *patches):
        try:
            with self.stand_in():
                for p in patches:
                    p.start()
                try:
                    save(path)
                finally:
                    for p in reversed(patches):
                        p.stop()
            return None
        except Exception as e:                          # noqa: BLE001
            return e


# ---- #1: the destination folder is held from the path's conversion ----
class DestinationChangeDuringValidation(Case):
    def cwd_change(self, other_has_file):
        home = os.getcwd()
        seen = []
        for name, _error, save in self.save_routes(DV.mined):
            with self.subTest(route=name, other_has_file=other_has_file):
                orig, other = os.path.join(home, name + "_o%d" % other_has_file), \
                    os.path.join(home, name + "_x%d" % other_has_file)
                os.mkdir(orig)
                os.mkdir(other)
                if other_has_file:
                    with open(os.path.join(other, "out.json"), "wb") as fh:
                        fh.write(UNRELATED)
                patch, fired = self.during_validation(lambda: os.chdir(other))
                os.chdir(orig)
                try:
                    outcome = self.attempt(save, "out.json", patch)
                finally:
                    os.chdir(home)
                self.assertEqual(fired, [1], "the change was not made during validation")
                self.assertIsNone(outcome, "the save was refused: %r" % (outcome,))
                self.assertEqual(entries(other), ["out.json"] if other_has_file else [],
                                 "another folder received a file or staging entry")
                if other_has_file:
                    with open(os.path.join(other, "out.json"), "rb") as fh:
                        self.assertEqual(fh.read(), UNRELATED, "an unrelated file in another folder was replaced")
                self.assertEqual(entries(orig), ["out.json"])
                self.saved(name, os.path.join(orig, "out.json"))
                seen.append(name)
        self.assertEqual(seen, list(OWN + HELD))

    def test_a_working_folder_change_during_validation_publishes_in_the_named_folder(self):
        self.cwd_change(other_has_file=True)

    def test_a_working_folder_change_during_validation_creates_nothing_in_another_folder(self):
        self.cwd_change(other_has_file=False)

    def folder_replaced(self, new_has_file):
        home = os.getcwd()
        seen = []
        for name, _error, save in self.save_routes(DV.mined):
            with self.subTest(route=name, new_has_file=new_has_file):
                dest, moved = os.path.join(home, name + "_d%d" % new_has_file), \
                    os.path.join(home, name + "_m%d" % new_has_file)
                os.mkdir(dest)

                def replace(dest=dest, moved=moved):    # the named folder renamed, another made at its name
                    os.rename(dest, moved)
                    os.mkdir(dest)
                    if new_has_file:
                        with open(os.path.join(dest, "out.json"), "wb") as fh:
                            fh.write(UNRELATED)
                patch, fired = self.during_validation(replace)
                outcome = self.attempt(save, os.path.join(dest, "out.json"), patch)
                self.assertEqual(fired, [1], "the change was not made during validation")
                self.assertIsNone(outcome, "the save was refused: %r" % (outcome,))
                self.assertEqual(entries(dest), ["out.json"] if new_has_file else [],
                                 "the folder made at the old name received a file or staging entry")
                if new_has_file:
                    with open(os.path.join(dest, "out.json"), "rb") as fh:
                        self.assertEqual(fh.read(), UNRELATED, "the unrelated file at the old name was replaced")
                if name in HELD:                        # control: the command's folder was held before the call
                    self.assertEqual(entries(moved), ["out.json"])
                else:
                    self.assertEqual(entries(moved), ["out.json"], "the save did not land in the folder it named")
                self.saved(name, os.path.join(moved, "out.json"))
                seen.append(name)
        self.assertEqual(seen, list(OWN + HELD))

    def test_a_folder_replaced_during_validation_receives_nothing(self):
        self.folder_replaced(new_has_file=True)

    def test_an_empty_folder_made_at_the_name_during_validation_stays_empty(self):
        self.folder_replaced(new_has_file=False)


class HeldFolderLifetime(Case):
    def spy(self):
        """Records the step-0 open (its descriptor or failure) and the order of step 0, step 1 and step 7."""
        events, held = [], []
        real_hold = self.s._publish.hold_parent
        reals = {n: getattr(self.s, n) for n in ("_rs_settings", "_rs_inputs")}

        def hold(parent, box):
            real_hold(parent, box)
            events.append("hold")
            held.append(box[-1])

        def step(event, name):                         # rc25: the RULES reader's steps (v1.5's steps 1 and 7)
            def run(*a, **k):
                events.append(event)
                return reals[name](*a, **k)
            return mock.patch.object(self.s, name, run)
        return events, held, (mock.patch.object(self.s._publish, "hold_parent", hold),
                              step("settings", "_rs_settings"), step("check", "_rs_inputs"))

    def closed(self, held):
        for fd in held:
            if isinstance(fd, int):
                with self.assertRaises(OSError) as cm:
                    os.fstat(fd)
                self.assertEqual(cm.exception.errno, errno.EBADF, "the held folder was left open")

    def test_the_folder_is_opened_once_before_any_input_is_read_and_closed_after_a_save(self):
        for name, _error, save in self.save_routes(DV.mined):
            with self.subTest(route=name):
                events, held, patches = self.spy()
                self.assertIsNone(self.attempt(save, "ok_%s.json" % name, *patches))
                if name in HELD:                        # the command's folder: held by the command, not here
                    self.assertEqual(held, [])
                    continue
                self.assertEqual(events[:3], ["hold", "settings", "check"])
                self.assertEqual(events.count("hold"), 1, "the folder was not opened exactly once")
                self.assertIsInstance(held[0], int)
                self.closed(held)

    def test_the_folder_is_closed_after_a_refusal(self):
        make = TT.with_extent("pattern", [0, 0, 1])
        for name, error, save in self.save_routes(make):
            if name in HELD:
                continue
            with self.subTest(route=name):
                events, held, patches = self.spy()
                outcome = self.attempt(save, "no_%s.json" % name, *patches)
                self.assertIs(type(outcome), error)
                self.assertTrue(str(outcome))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(events.count("hold"), 1)
                self.closed(held)
                self.assertEqual(entries(), [])


class FolderRefusalsUnchanged(Case):
    def test_a_missing_folder_is_reported_at_its_step(self):
        path = os.path.join(os.getcwd(), "absent", "out.json")
        for name, _error, save in self.save_routes(DV.mined):
            if name in HELD:
                continue
            with self.subTest(route=name):
                outcome = self.attempt(save, path)
                self.assertIs(type(outcome), FileNotFoundError)
                self.assertEqual(outcome.errno, errno.ENOENT)
                self.assertEqual(entries(), [])

    def test_an_input_refusal_comes_before_a_missing_folder(self):
        path = os.path.join(os.getcwd(), "absent", "out.json")
        for name, error, save in self.save_routes(TT.with_extent("pattern", [0, 0, 1])):
            if name in HELD:
                continue
            with self.subTest(route=name):
                outcome = self.attempt(save, path)
                self.assertIs(type(outcome), error)
                self.assertTrue(str(outcome))  # wording not compared (RD v1.0 §0.2)

    def test_the_gz_size_refusal_comes_before_a_missing_folder(self):
        path = os.path.join(os.getcwd(), "absent", "out.json.gz")
        for name, error, save in self.save_routes(DV.mined):
            if name not in ("R7", "R8", "W0e", "R4", "XE"):      # the compiled routes with a predicted length
                continue
            with self.subTest(route=name):
                outcome = self.attempt(save, path, mock.patch.object(self.s, "_GZ_SAVE_LIMIT", 1))
                self.assertIs(type(outcome), error)
                self.assertTrue(str(outcome))  # wording not compared (RD v1.0 §0.2)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "the superuser reads any folder")
    def test_a_folder_without_read_permission_is_reported_at_its_step(self):
        for name, _error, save in self.save_routes(DV.mined):
            if name in HELD:
                continue
            with self.subTest(route=name):
                folder = os.path.join(os.getcwd(), "locked_" + name)
                os.mkdir(folder)
                os.chmod(folder, 0o300)
                try:
                    outcome = self.attempt(save, os.path.join(folder, "out.json"))
                    self.assertIs(type(outcome), PermissionError)
                    self.assertEqual(outcome.errno, errno.EACCES)
                finally:
                    os.chmod(folder, 0o700)
                self.assertEqual(entries(folder), [])

    def test_a_folder_made_during_validation_is_not_used(self):
        # race-only difference: the folder named was missing when the path was converted; one made at that name later
        # is not used (the missing folder is reported at its step) and receives nothing
        for name, _error, save in self.save_routes(DV.mined):
            if name in HELD:
                continue
            with self.subTest(route=name):
                folder = os.path.join(os.getcwd(), "late_" + name)
                patch, fired = self.during_validation(lambda f=folder: os.mkdir(f))
                outcome = self.attempt(save, os.path.join(folder, "out.json"), patch)
                self.assertEqual(fired, [1])
                self.assertIs(type(outcome), FileNotFoundError)
                self.assertEqual(entries(folder), [])

    def test_a_folder_removed_during_validation_publishes_nothing(self):
        # race-only difference: the held folder is removed while the request is validated; the save then fails with
        # an OSError and nothing is published anywhere
        for name, _error, save in self.save_routes(DV.mined):
            if name in HELD:
                continue
            with self.subTest(route=name):
                folder = os.path.join(os.getcwd(), "gone_" + name)
                os.mkdir(folder)
                patch, fired = self.during_validation(lambda f=folder: os.rmdir(f))
                outcome = self.attempt(save, os.path.join(folder, "out.json"), patch)
                self.assertEqual(fired, [1])
                self.assertIsInstance(outcome, OSError)
                self.assertFalse(os.path.lexists(folder))
                self.assertEqual(entries(), [])


# ---- #2: the JSON view's count is taken once ----
class JsonViewAfterThePublicListIsEdited(Case):
    def concept_set(self, text, concepts):
        return TT.JsonView.concept_set(self, text, concepts)

    def test_a_valid_view_stays_valid_after_the_list_is_edited(self):
        for edit in ("pop", "append", "clear", "extend"):
            with self.subTest(edit=edit):
                text = TT.native_view({"note": "plain"}, concepts=2)
                cs = self.concept_set(text, 2)
                {"pop": lambda c: c.pop(), "append": lambda c: c.append({}), "clear": lambda c: c.clear(),
                 "extend": lambda c: c.extend([{}, {}])}[edit](cs.concepts)
                self.assertIs(cs.to_json(), text)

    def test_an_invalid_view_stays_refused_after_the_list_is_edited(self):
        for edit in ("pop", "append", "extend"):
            with self.subTest(edit=edit):
                text = TT.native_view({"note": "a\nb"}, concepts=2)
                cs = self.concept_set(text, 2)
                {"pop": lambda c: c.pop(), "append": lambda c: c.append({}),
                 "extend": lambda c: c.extend([{}, {}])}[edit](cs.concepts)
                with self.assertRaises(self.s.Error) as cm:
                    cs.to_json()
                self.assertIs(type(cm.exception), self.s.Error)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_the_object_id_method_is_checked_like_the_other_text_fields(self):
        for ch in ("\n", "\t", "\x00", "\x1f"):
            with self.subTest(char=repr(ch)):
                text = TT.native_view({}, method="m%s1" % ch)
                with self.assertRaises(ValueError):
                    json.loads(text)
                with self.assertRaises(self.s.Error) as cm:
                    self.concept_set(text, 2).to_json()
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        text = TT.native_view({}, method='fallback:"x"\\y\x7f')
        json.loads(text)
        self.assertIs(self.concept_set(text, 2).to_json(), text)


# ---- #3: the repeat check stops at the first member the engine would refuse ----
class Int(int):
    """An int subclass: the engine reads its stored value."""


def population(*extents):
    return [{"id": "p%d" % i, "vertex_labels": ["A"], "edges": [], "extent": e} for i, e in enumerate(extents)]


class EngineRefusalFirst(PB.Base):
    G = [g(1, []), g(1, []), g(1, [])]
    COMPILED = ("fca_build", "compute_intents", "fca_equivalence_classes", "fca_full_lattice")

    def res(self, *extents):
        r = result([[0]] * len(extents), objects=3)
        for p, e in zip(r["patterns"], extents):
            p["extent"] = e
        return r

    def result_routes(self):
        s, G = self.s, self.G
        return [("fca.build", lambda r: s.fca.build(G, r), "fca_build"),
                ("compute_intents", lambda r: s.compute_intents(G, r), "compute_intents"),
                ("Miner.intents", lambda r: s.Miner().intents(G, r), "compute_intents")]

    def reached(self, call, *a):
        self.e.CALLS.clear()
        try:
            call(*a)
        except self.s.Error as e:
            if str(e) in (PATTERN_REPEATED, GP_REPEATED):
                self.fail("the repeat check refused before the engine: %s" % e)
            raise
        return [c[0] for c in self.e.CALLS if c[0] in self.COMPILED]

    def test_a_repeat_before_the_member_the_engine_refuses_is_still_refused(self):
        for extents in (([1, 1, 0.0],), ([0, 1, 1, "a"],), ([1, 1], [0.0])):
            for name, call, _compiled in self.result_routes():
                with self.subTest(route=name, extents=extents):
                    self.assertTrue(self.refused(call, self.res(*[list(e) for e in extents])))  # wording not compared (RD v1.0 §0.2)
            with self.subTest(route="fca.full_lattice", extents=extents):
                self.assertTrue(self.refused(self.s.fca.full_lattice, population(*[list(e) for e in extents]), 3))  # wording not compared (RD v1.0 §0.2)
            with self.subTest(route="fca.equivalence_classes", extents=extents):
                self.assertTrue(self.refused(self.s.fca.equivalence_classes, population(*[list(e) for e in extents])))  # wording not compared (RD v1.0 §0.2)

    def test_whole_number_members_are_still_checked(self):
        for extents in (([Int(1), 1],), ([0], [2, 2]), ([True, 1],)):
            for name, call, _compiled in self.result_routes():
                with self.subTest(route=name, extents=extents):
                    self.assertTrue(self.refused(call, self.res(*[list(e) for e in extents])))  # wording not compared (RD v1.0 §0.2)
            with self.subTest(route="fca.full_lattice", extents=extents):
                self.assertTrue(self.refused(self.s.fca.full_lattice, population(*[list(e) for e in extents]), 3))  # wording not compared (RD v1.0 §0.2)
            with self.subTest(route="fca.equivalence_classes", extents=extents):
                self.assertTrue(self.refused(self.s.fca.equivalence_classes, population(*[list(e) for e in extents])))  # wording not compared (RD v1.0 §0.2)


# ---- #15: the public loaders do not wait on a named pipe ----
class PipeLoads(unittest.TestCase):
    def run_bounded(self, fn, fifo):
        """fn(fifo) in a daemon thread; if it is still running after WAIT seconds it is released (the pipe opened for
        writing without waiting, then closed) and the test fails. Returns ('ok', value) or ('error', exception)."""
        box = {}

        def run():
            try:
                box["out"] = ("ok", fn(fifo))
            except BaseException as e:                  # noqa: BLE001
                box["out"] = ("error", e)
        t = threading.Thread(target=run, daemon=True)
        t.start()
        t.join(WAIT)
        waited = t.is_alive()
        if waited:
            try:
                os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
            except OSError:
                pass
            t.join(WAIT)
        self.assertFalse(waited, "the load waited on a named pipe")
        return box["out"]

    def loader(self, label):
        """(load, error class, refusal text, a valid file's bytes, stand-in) of one public loader, in its own package."""
        if label == "fca.load":
            s, e, d = FL.load_package()
            out = (s.fca.load, s.Error, FL.MSG, FL.finish(FL.valid_doc()), e)
        else:
            s, e, d = LR.load_package()
            out = (s.load_result, e.Error, LR.MSG, LR.finish(LR.valid_doc()), e)
        self.addCleanup(shutil.rmtree, d, True)
        self.addCleanup(sys.path.remove, d)
        return out

    def setUp(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("no named pipes on this system")
        FL.engine_not_loaded()
        import tempfile
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def tearDown(self):
        FL.engine_not_loaded()

    def no_writer(self, label):
        load, error, text, _data, _e = self.loader(label)
        fifo = os.path.join(self.d, "empty.json")
        os.mkfifo(fifo)
        kind, out = self.run_bounded(load, fifo)
        self.assertEqual(kind, "error")
        self.assertIs(type(out), error)
        self.assertTrue(str(out))  # wording not compared (RD v1.0 §0.2)

    def holding_bytes(self, label):
        load, _error, _text, data, e = self.loader(label)
        self.assertLess(len(data), 4096)                  # fits in the pipe's buffer
        fifo = os.path.join(self.d, "full.json")
        os.mkfifo(fifo)
        keep = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)    # a reader, so that the bytes can be written first
        try:
            w = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
            try:
                os.write(w, data)
            finally:
                os.close(w)
            del e.CALLS[:]
            kind, out = self.run_bounded(load, fifo)
        finally:
            os.close(keep)
        self.assertEqual(kind, "ok", "refused: %r" % (out,))
        return out, e, data

    def test_fca_load_refuses_a_pipe_with_no_writer_promptly(self):
        self.no_writer("fca.load")

    def test_load_result_refuses_a_pipe_with_no_writer_promptly(self):
        self.no_writer("load_result")

    def test_fca_load_reads_a_pipe_holding_the_files_bytes(self):
        out, e, data = self.holding_bytes("fca.load")
        (call,) = e.CALLS
        self.assertEqual(call[2], data)

    def test_load_result_reads_a_pipe_holding_the_files_bytes(self):
        out, _e, _data = self.holding_bytes("load_result")
        self.assertEqual(out["patterns"][0]["extent"], [0, 2])          # rc25 L-A: built from the pipe's bytes


# ---- #9: observations left unpinned ----
class Hooked:
    """A number the binding would convert (it has __float__); each conversion is recorded with its label."""
    calls = []

    def __init__(self, label):
        self.label = label

    def __float__(self):
        Hooked.calls.append(self.label)
        return 2.5


class DiagnosticConversions(Case):
    def test_valid_values_are_converted_once_each_in_stored_order(self):
        for name, _error, save in self.save_routes(
                lambda: DV.mined(diagnostics={"b": Hooked("b"), "a": Hooked("a"), "c": Hooked("c")})):
            with self.subTest(route=name):
                del Hooked.calls[:]
                with self.stand_in():
                    save("v_%s.json" % name)
                self.assertEqual(Hooked.calls, ["b", "a", "c"])
                if name not in ("R8", "R8T"):
                    self.assertEqual(self.doc("v_%s.json" % name)["non_scientific"]["diagnostics"],
                                     {"a": "2.500000", "b": "2.500000", "c": "2.500000"})


class EveryCompiledWriterKeyword(Case):
    def test_every_keyword_the_binding_reads_is_given_on_every_compiled_route(self):
        # Every keyword of the binding's ParseConfig is given explicitly (D14): the run's settings, and for a setting
        # the run did not give, ParseConfig's own default (objects 0, occurrences off, no provenance, no object
        # universe, the tie rule 'fail', its spelling of the run's 'fail-closed'). A concept set gives the record's
        # object count (2) and no object universe.
        base = {"min_support": 1, "delta_threshold": 1, "max_pattern_number": 10, "adjust_threshold": True,
                "max_graph_size": -1, "include_single_vertex": True, "support_universe": "scientific",
                "tie_rule": "fail", "object_id_scheme": "", "occurrences": False, "provenance": None,
                "object_universe": None,
                "label_scheme": {"name": "raw", "vertex_attributes": ("label",), "edge_attributes": ("label",)}}
        seen = []
        for name, _error, save in self.save_routes(DV.mined):
            if name in ("W0s", "R1", "SRS", "XS", "HS"):
                continue
            with self.subTest(route=name):
                self.e.CALLS.clear()
                with self.stand_in():
                    save("kw_%s.json" % name)
                (call,) = self.compiled_writer_calls()
                want = dict(base, objects=2 if name in ("R8", "R8T") else 0)
                self.assertEqual(call[2], want)
                seen.append(name)
        self.assertEqual(seen, ["R7", "R8", "R8T", "W0e", "R4", "XE", "HE"])


class ConceptSetHandoffBothForms(TT.ConceptSets):
    def concept_writer_both_forms(self):
        """As ConceptSetsWithIntents.concept_writer (one intent added to the stand-in's file), for .json and .gz."""
        import standin_engine_writer as W
        faithful = self.concept_save

        def write(gs, r, i, p, **k):
            out = faithful(gs, r, i, p, **k)
            with open(p, "rb") as fh:
                raw = fh.read()
            packed = raw[:2] == b"\x1f\x8b"
            doc = json.loads(gzip.decompress(raw) if packed else raw)
            doc.pop("content_sha256")
            text = W._finish(self.intent_doc(doc))
            with open(p, "wb") as fh:
                fh.write(gzip.compress(text, mtime=0) if packed else text)
            return out
        self.e.FAITHFUL["fca_save_concept_set"] = write

    def staged_opens(self):
        real_open, opened = os.open, []

        def open_(path, flags, *a, **k):
            fd = real_open(path, flags, *a, **k)
            if k.get("dir_fd") is not None and flags & os.O_NONBLOCK and flags & os.O_NOFOLLOW and \
                    str(path).startswith("concept_set.json"):
                opened.append(path)
            return fd
        return mock.patch.object(os, "open", open_), opened

    # Pass N (E-rc25-41): a test of the NAMED staging entry, now the fallback where an unnamed file cannot be made
    # (os.O_TMPFILE 0); the unnamed route: test_rc25_passn
    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_the_loader_accepts_the_staged_bytes_before_publication_on_both_forms(self):
        """rc25 (ARCH 2.5; E-rc25-25: no per-save check-load): the ONE stored-file pass of R8T (the loader's scanner and
        the in-pass request comparison, sgpminer._concept_check) accepts the staged bytes before publication, on .json
        and .gz; the staged entry is opened once; the published file is the one the pass read."""
        for target in ("c.json", "c.json.gz"):
            with self.subTest(target=target):
                self.concept_writer_both_forms()
                seen = []
                real = self.s._concept_check

                def spy(req, real=real, target=target, seen=seen):
                    check = real(req)

                    def run(pieces):
                        text = b"".join(bytes(p) for p in pieces)
                        ok = check(iter([text]))
                        seen.append((text, os.path.lexists(target), ok))
                        return ok
                    return run
                patch, opened = self.staged_opens()
                with patch, mock.patch.object(self.s, "_concept_check", spy):
                    self.save(target)
                self.assertEqual(len(seen), 1, "the stored-file pass did not run exactly once")
                self.assertIs(seen[0][2], True)
                self.assertFalse(seen[0][1], "the file was published before the pass accepted it")
                self.assertEqual(opened, ["concept_set" + target[1:]], "the staged entry was not opened exactly once")
                with open(target, "rb") as fh:
                    data = fh.read()
                self.assertEqual(gzip.decompress(data) if target.endswith(".gz") else data, seen[0][0],
                                 "the published file is not the one the pass accepted")
                self.assertEqual(entries(), [target])
                os.unlink(target)


class ConceptSetFilesOfValidExtents(Case):
    def test_the_published_file_is_the_writers_file_and_the_extent_is_given_unchanged(self):
        for extent in ([0, 1], [1, 0], [1]):
            for name, _error, save in self.save_routes(TT.with_extent("pattern", extent)):
                if name not in ("R8", "R8T"):
                    continue
                with self.subTest(route=name, extent=extent):
                    written = []
                    faithful = self.e.FAITHFUL["fca_save_concept_set"]

                    def write(gs, r, i, p, **k):
                        out = faithful(gs, r, i, p, **k)
                        with open(p, "rb") as fh:
                            written.append((list(r["patterns"][0]["extent"]), fh.read()))
                        return out
                    self.e.FAITHFUL["fca_save_concept_set"] = write
                    path = "cs_%s_%s.json" % (name, "".join(map(str, extent)))
                    try:
                        with self.stand_in():
                            save(path)
                    finally:
                        self.e.FAITHFUL["fca_save_concept_set"] = faithful
                    self.assertEqual(len(written), 1)
                    self.assertEqual(written[0][0], extent, "the extent was changed before the writer")
                    with open(path, "rb") as fh:
                        self.assertEqual(fh.read(), written[0][1], "the published file is not the writer's file")


class EveryRequiredMemberOnEveryRoute(Case):
    ROW = {"R7": "result", "W0e": "result", "R4": "result", "XE": "result", "HE": "result", "R8": "concept",
           "R8T": "concept", "W0s": "streaming", "R1": "streaming", "SRS": "streaming", "XS": "streaming",
           "HS": "streaming"}

    def test_every_missing_member_is_refused_before_any_folder_or_staging_file(self):
        seen = set()
        for route, row in sorted(self.ROW.items()):
            for part, members in sorted(self.s._r.REQUIRED[row].items()):     # rc25: RULES' R26 table
                for member in sorted(members):
                    field = member if part == "result" else part + "." + member

                    def make(part=part, member=member):
                        r = DV.mined()
                        holder = {"result": r, "record": r["record"], "pattern": r["patterns"][0],
                                  "graph_pattern": r["graph_patterns"][0]}[part]
                        del holder[member]
                        return r
                    (save, error), = [(f, e) for n, e, f in self.save_routes(make) if n == route]
                    with self.subTest(route=route, member=field):
                        self.e.CALLS.clear()
                        made, patches = TT.RefusedBeforeStaging.observed(self)
                        before = entries()
                        outcome = self.attempt(save, "need_%s.json" % route, *patches)
                        self.assertIs(type(outcome), error)
                        self.assertTrue(str(outcome))  # wording not compared (RD v1.0 §0.2)
                        self.assertEqual(self.e.CALLS, [], "a compiled call ran before the refusal")
                        self.assertEqual(made, [], "a folder or staging file was made during the call")
                        self.assertEqual(entries(), before, "a file or folder was left")
                        seen.add(route)
        self.assertEqual(seen, set(self.ROW))


if __name__ == "__main__":
    unittest.main()
