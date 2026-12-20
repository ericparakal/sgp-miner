# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks (stand-ins replace the engine; no compiled engine is loaded).

- Miner.intents reads each pair of a non-dict settings object once; the checked copy is what reaches the engine.
- Measurements: a metaclass can neither hide nor invent a number conversion; every failed conversion gets the fixed text.
- The engine's save route names a True/False pattern-extent member at that member's range check.
- enumerate_frequent reads each filter dict once.
- load_result refuses a NUL in a provenance or diagnostics name before the engine.
- The command's run record keeps its bytes after a move and is opened for writing once, by exclusive create.
- In the command's held output folder, a failed export of the memory-saving writer leaves its staging entry; nothing is
  removed by name. The engine's writer removes its staged file and private folder through the folder's descriptor.
- The memory-saving writer gets a snapshot of a label-scheme dict, never the raw scheme in its place.
- The documents agree on the run record and on the loader checks left to the engine."""
import collections.abc, hashlib, os, sys, tempfile, types, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
from test_python_boundary import Base, VALID_RESULT  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
import test_golden_list_checks as GL  # noqa: E402
import test_command_checks as HARNESS  # noqa: E402
import test_new_output_folder as _out  # noqa: E402
import test_settings_snapshot as SS  # noqa: E402
cli, si = HARNESS.cli, HARNESS.si
import result_writer  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

KEPT = ("the output folder was moved or replaced during the run; a run record may remain in the moved folder; "
        "do not use it")
SAME_TEXT = "a dict has two keys with the same text"
NOT_TEXT = "a setting or argument name is not an ordinary text string"
RESULT_MSG = "the result file is not a valid SGP-Miner mining result; nothing was loaded"


class K(str):
    pass


class H(str):
    def __hash__(self):
        return id(self)

    def __eq__(self, other):
        return self is other


class Flip:
    """A settings pair that gives `first` as its name on its first read and `second` on every later read."""
    def __init__(self, first, second, value):
        self.names, self.value, self.reads = (first, second), value, 0

    def __iter__(self):
        name = self.names[min(self.reads, 1)]
        self.reads += 1
        return iter((name, self.value))


class PairSettings(collections.abc.Mapping):
    def __init__(self, pairs):
        self.pairs = list(pairs)

    def __getitem__(self, key):
        raise AssertionError("read by items() only")

    def __iter__(self):
        raise AssertionError("read by items() only")

    def __len__(self):
        return len(self.pairs)

    def items(self):
        return list(self.pairs)


class MinerPairs(Base):
    def settings(self, flip):
        m = self.s.Miner(min_support=1)
        m.config = PairSettings([flip if k == "min_support" else (k, v) for k, v in m.config.items()])
        return m

class Hide(type):
    def __getattribute__(cls, name):
        if name in ("__float__", "__index__"):
            raise AttributeError(name)
        return type.__getattribute__(cls, name)


class Invent(type):
    def __getattr__(cls, name):
        if name == "__float__":
            return lambda self: 0.0
        raise AttributeError(name)


class MetaclassMeasurements(Base):
    def record(self, value):
        r = GL.tiny()
        r["record"]["wall_seconds"] = value
        return r

    def target(self):
        return os.path.join(tempfile.mkdtemp(), "r.json")

class TrueFalseOrder(Base):
    def target(self):
        return os.path.join(tempfile.mkdtemp(), "r.json")

    def test_an_earlier_member_out_of_range_is_reported_first(self):
        r = GL.tiny()
        r["patterns"][0]["extent"] = [99, True]
        self.assertTrue(self.refused(self.s.save_result, r, GL.TWO, self.target()))  # wording not compared (RD v1.0 §0.2)

    def test_an_arc_error_is_reported_before_a_true_or_false_extent_member(self):
        # The save routes' shared check runs first: an extent that is not a list or tuple is refused before it is read,
        # and a True or False member is named before the arc text; the arc defect alone keeps its own text.
        r = GL.tiny()
        r["patterns"][0]["extent"] = iter([True])
        r["arcs"] = [[0, 5]]
        self.assertTrue(self.refused(self.s.save_result, r, GL.TWO, self.target()))  # wording not compared (RD v1.0 §0.2)
        r = GL.tiny()
        r["patterns"][0]["extent"] = [True]
        r["arcs"] = [[0, 5]]
        self.assertTrue(self.refused(self.s.save_result, r, GL.TWO, self.target()))  # wording not compared (RD v1.0 §0.2)
        r = GL.tiny()
        r["arcs"] = [[0, 5]]
        self.assertTrue(self.refused(self.s.save_result, r, GL.TWO, self.target()))  # wording not compared (RD v1.0 §0.2)

    def test_a_single_true_or_false_member_is_named_as_before(self):
        r = GL.tiny()
        r["patterns"][0]["extent"] = [0, True]
        self.assertTrue(self.refused(self.s.save_result, r, GL.TWO, self.target()))  # wording not compared (RD v1.0 §0.2)


class FilterOneRead(Base):
    def test_keys_added_after_the_read_never_reach_the_engine(self):
        for name in ("expand", "output"):
            with self.subTest(name=name):
                given = {"max_vertices": 3}
                real, reads = self.s._dict_items, []

                def once(d):
                    out = real(d)
                    if d is given:
                        reads.append(1)                     # another thread edits the dict right after this read
                        dict.__setitem__(given, H("zzz"), 1)
                        dict.__setitem__(given, H("zzz"), 2)
                    return out
                self.e.CALLS.clear()
                with mock.patch.object(self.s, "_dict_items", once):
                    self.s.enumerate_frequent(GL.TWO, given if name == "expand" else None,
                                              given if name == "output" else None)
                self.assertEqual(len(reads), 1, "the filter dict was read more than once")
                self.assertEqual(len(self.e.CALLS), 1)
                self.assertNotIn("zzz", repr(self.e.CALLS))
                self.assertIn("'max_vertices': 3", repr(self.e.CALLS))


class NulKeys(Base):
    def file(self, change):
        return GL.rewrite(self.s.fca, os.path.join(tempfile.mkdtemp(), "r.json"), open(VALID_RESULT, "rb").read(), change,
                           False)

    def test_a_nul_in_a_provenance_or_diagnostics_name_is_refused_before_the_engine(self):
        changes = {"provenance": lambda j: j["provenance"].update({"a\x00b": "x", "a": "y"}),
                   "diagnostics": lambda j: j["non_scientific"]["diagnostics"].update({"d\x00": "1.000000"})}
        for where, change in changes.items():
            with self.subTest(where=where):
                path = self.file(change)
                self.e.CALLS.clear()
                with self.assertRaises(self.s.Error) as cm:
                    self.s.load_result(path)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual([c for c in self.e.CALLS if c[0] != "canonical_serialization"], [])   # rc25 L-A

    def test_other_names_load_as_before(self):
        path = self.file(lambda j: j["provenance"].update({"a": "x", "a b": "y"}))
        self.e.CALLS.clear()
        out = self.s.load_result(path)                                  # rc25 L-A: built from the file, no compiled loader
        self.assertEqual(out["record"]["provenance"]["a b"], "y")
        self.assertEqual([c[0] for c in self.e.CALLS if c[0] != "canonical_serialization"], [])


_WATCH = []          # while a list is in here, every open of run_record.json for writing is recorded in it


def _audit(event, args):
    if _WATCH and event == "open":
        path, mode, flags = args
        if isinstance(path, (str, bytes)) and os.path.basename(os.fsdecode(path)) == "run_record.json" \
                and isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR):
            _WATCH[-1].append((mode, flags))


_HOOKED = []


class RecordBytes(_out.Base):
    """Every open of run_record.json for writing is seen through the interpreter's audit hook ("open": built-in open,
    io.FileIO with or without an opener, and os.open). E-rc25-44 (was: exactly one exclusive create by that name): the
    name is never opened for writing; the record is written into its staged file and published from it, and the bytes
    at the name are the bytes written. Exclusive publication: test_rc25_passt and test_staging_checks.RecordIdentity."""
    def run_watched(self, move):
        """Runs the command; returns (code, err, opens of run_record.json for writing, its bytes as written, its entry)."""
        if not _HOOKED:
            sys.addaudithook(_audit)
            _HOOKED.append(True)
        opens, written = [], {}
        real_dump = cli._dump

        def dump(path, obj, folder=None, identity=None, **options):
            entry = real_dump(path, obj, folder=folder, identity=identity, **options)
            if os.path.basename(path) == "run_record.json":
                with open(os.path.join(self.out, "run_record.json"), "rb") as fh:
                    written["bytes"] = fh.read()
                written["entry"] = entry
                if move:
                    os.rename(self.out, move)
            return entry
        _WATCH.append(opens)
        try:
            with mock.patch.object(cli, "_dump", dump):
                code, _, err = self.run_command()
        finally:
            _WATCH.remove(opens)
        return code, err, opens, written.get("bytes"), written.get("entry")

    def check_once(self, opens, data, entry, folder):
        with open(os.path.join(folder, "run_record.json"), "rb") as fh:
            self.assertEqual(fh.read(), data, "the record's bytes changed after it was written")
        self.assertEqual(entry["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(opens, [], "run_record.json was opened for writing by its name")

    def test_a_completed_run(self):
        code, err, opens, data, entry = self.run_watched(None)
        self.assertEqual((code, err), (0, ""))
        self.check_once(opens, data, entry, self.out)

    def test_after_a_move_the_record_keeps_its_bytes(self):
        moved = os.path.join(self.root, "moved")
        code, err, opens, data, entry = self.run_watched(moved)
        self.assertEqual((code, err), (1, _out.STOPPED % KEPT))
        self.check_once(opens, data, entry, moved)


class HeldFailure(HARNESS.Folder):
    def held(self):
        out = os.path.join(self.root, "out")
        os.mkdir(out)
        fd = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        return out, fd

    def spies(self, removed):
        real = {name: getattr(os, name) for name in ("unlink", "rmdir", "rename", "replace")}

        def spy(name):                                # a removal through a folder descriptor is marked "@fd"
            return lambda *a, **k: removed.append(name + ("@fd" if k.get("dir_fd") is not None else "")) or \
                real[name](*a, **k)
        return [mock.patch.object(os, name, spy(name)) for name in real]

    def streaming(self, out, fd, fail):
        removed = []
        with mock.patch.dict(sys.modules, {"sgpminer": HARNESS.stand_in_engine()}):
            patches = self.spies(removed) + ([mock.patch("os.fsync", side_effect=OSError(5, "stand-in failure"))] if fail else [])
            for p in patches:
                p.start()
            try:
                si._save_streaming(si._streaming_request(HARNESS.tiny_result(), HARNESS.GRAPHS, dict(HARNESS.CFG), HARNESS.RAW, True, path=os.path.join(out, "mining_result.json.gz")), True, None, fd)
            finally:
                for p in reversed(patches):
                    p.stop()
                self.removed = removed

    # Pass N (E-rc25-41): a test of the NAMED staging entry, now the fallback where an unnamed file cannot be made
    # (os.O_TMPFILE 0); the unnamed route: test_rc25_passn
    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_a_failed_streaming_write_removes_its_staging_file(self):
        # rc25, E-rc25-23: the staged file is removed after a failure, through the folder descriptor (v1.5 left it in
        # place); it is inside the save's private folder, which is then removed through the held folder
        out, fd = self.held()
        with self.assertRaises(OSError):
            self.streaming(out, fd, True)
        self.assertEqual(self.removed, ["unlink@fd", "rmdir@fd"], "not exactly the staged file and its private folder "
                                                                   "were removed after the failure")
        self.assertEqual(os.listdir(out), [])

    def test_a_streaming_write_that_succeeds_leaves_only_its_file(self):
        out, fd = self.held()
        self.streaming(out, fd, False)
        self.assertEqual(os.listdir(out), ["mining_result.json.gz"])

    def engine(self, out, fd, fail):
        def native(result, graphs, path, **config):
            with open(path, "wb") as fh:
                fh.write(b"part" if fail else b"native")
            if fail:
                raise RuntimeError("stand-in failure")
        engine = HARNESS.engine_route_stand_in(native, RAW_LABEL_SCHEME=HARNESS.RAW)
        removed = []
        patches = self.spies(removed) + [mock.patch.object(result_writer, "SELECTED", "engine")]
        for p in patches:
            p.start()
        try:
            result_writer._write_result(engine, {}, [], os.path.join(out, "mining_result.json.gz"), {}, exclusive=True,
                                        dir_fd=fd)
        finally:
            for p in reversed(patches):
                p.stop()
            self.removed = removed

    def test_a_failed_engine_write_removes_its_private_folder_by_descriptor(self):
        out, fd = self.held()
        with self.assertRaises(RuntimeError):
            self.engine(out, fd, True)
        self.assertEqual(self.removed, ["unlink@fd", "rmdir@fd"], "not removed by descriptor after the failure")
        self.assertEqual(os.listdir(out), [])

    def test_an_engine_write_that_succeeds_leaves_only_its_file(self):
        out, fd = self.held()
        self.engine(out, fd, False)
        self.assertEqual(os.listdir(out), ["mining_result.json.gz"])


class Falsy(dict):
    """A label-scheme dict whose truth and length hooks say empty; they must never run."""
    hooks = []

    def __bool__(self):
        Falsy.hooks.append("bool")
        return False

    def __len__(self):
        Falsy.hooks.append("len")
        return 0


class FacadeScheme(unittest.TestCase):
    """The label scheme on the memory-saving writer's routes follows mine()'s contract, read once at the save boundary:
    a dict subclass (whatever its truth) and an empty dict are refused, without any of its own methods running; no scheme
    (or None) gives the raw scheme."""
    RAW_REQUEST = {"name": "raw", "vertex_attributes": ("label",), "edge_attributes": ("label",)}

    def setUp(self):
        HARNESS.no_engine()
        Falsy.hooks.clear()

    def capture(self, config, facade=False):
        seen = []

        def streaming(req, exclusive, report_bytes, dir_fd):
            seen.append(req.scheme)
            return "digest"
        engine = HARNESS.stand_in_engine()
        path = os.path.join(tempfile.mkdtemp(), "r.json.gz")
        with mock.patch.object(result_writer, "SELECTED", "streaming"), \
                mock.patch.object(si, "_save_streaming", streaming), \
                mock.patch.dict(sys.modules, {"sgpminer": engine}):
            if facade:
                import sgp_miner_api
                sgp_miner_api.save_result(HARNESS.tiny_result(), HARNESS.GRAPHS, path, **dict(HARNESS.CFG, **config))
            else:
                result_writer._write_result(engine, HARNESS.tiny_result(), HARNESS.GRAPHS, path, dict(HARNESS.CFG, **config))
        return seen[0]

    def scheme(self, *extra, leave_out=()):
        s = Falsy()
        for key, value in HARNESS.RAW.items():
            if key not in leave_out:
                dict.__setitem__(s, key, value)
        for key, value in extra:
            dict.__setitem__(s, key, value)
        return s

    def test_no_scheme_gives_the_raw_scheme_and_empty_dicts_are_refused(self):
        for config in ({}, {"label_scheme": None}):                       # no scheme gives the raw scheme
            with self.subTest(config=repr(config)):
                self.assertEqual(dict(self.capture(config)), self.RAW_REQUEST)
        for facade in (False, True):
            with self.subTest(config="{}", facade=facade):
                with self.assertRaises(KeyError) as cm:
                    self.capture({"label_scheme": {}}, facade)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(Falsy.hooks, [])


class Docs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(PKG, *parts), encoding="utf-8") as fh:
            return " ".join(fh.read().split())

    def test_the_run_record_text_agrees(self):
        manual, changelog, outputs = self.read("docs", "MANUAL.md"), self.read("CHANGELOG.md"), self.read("docs", "OUTPUTS.md")
        self.assertNotIn("removes the run record from it only if", manual)
        self.assertIn("After the output folder is found moved, the command renames, replaces and removes nothing", manual)
        self.assertNotIn("takes back a run record", changelog)
        self.assertIn("before the run record is written, the run stops with exit code 1", outputs)
        # E-rc25-44: the command's JSON files are staged and published; only its own staged entries are ever removed
        self.assertIn("After any failure the command replaces nothing in the output folder and removes nothing it has published", outputs)
        self.assertNotIn("`mining_result.json.gz.partial-`", outputs)          # never beside the output name
        self.assertIn("inside a private folder (`.sgp-stage-` followed by 12 characters, mode 0700; never beside "
                      "the output name)", outputs)
        self.assertIn("`.sgp-export-`", outputs)

    def test_the_loader_checks_and_messages(self):
        manual = self.read("docs", "MANUAL.md")
        # Pass L (continued), F15: the label-scheme token and definition are checked in Python on both loaders now.
        self.assertIn("`fca.load` can't fully check: it is read once and checked in Python before the engine loads the "
                      "same bytes from a private copy, except two that are left to the engine's loader", manual)
        self.assertIn("relies on; that the label-scheme token and definition follow from the stored attributes is "
                      "derived in Python", manual)
        self.assertIn("is refused with `sgpminer.Error` and that check's own message", manual)
        self.assertIn("A provenance or diagnostics name that contains a NUL character is refused", manual)


if __name__ == "__main__":
    unittest.main()
