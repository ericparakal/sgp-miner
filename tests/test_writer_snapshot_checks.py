# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks (stand-ins replace the engine; no compiled engine is loaded).

- The memory-saving writer takes one plain snapshot of the result's record (with its provenance and diagnostics), checks
  it and writes only from it: a name added to the caller's record after the check never reaches the file.
- An empty label-scheme dict reaches the memory-saving writer as its snapshot and is refused there, as by mine() and the
  engine's writer; a scheme's type is compared by identity (no metaclass comparison runs).
- The command's stop message names a possible staging entry after every failed interchange export.
- Where the output folder is used by name, the named staging file is `staged-` and 12 hex characters, inside the
  private `.sgp-stage-` folder (before: `<name>.partial-` and 12 hex characters beside the name).
- The engine's writer checks /proc/self/fd on the held folder before it makes anything, and keeps what it made.
- The run record's identity is the one of its exclusive create, and nothing else is written through its descriptor.
- enumerate_frequent and Miner.intents read each caller dict once, by one base-dict method call.
- The documents state the engine writer's condition, the operating scope, and the stated limits."""
import contextlib, io, json, os, re, stat, sys, tempfile, types, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
from test_python_boundary import Base  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
import test_golden_list_checks as GL  # noqa: E402
import test_command_checks as HARNESS  # noqa: E402
import test_new_output_folder as _out  # noqa: E402
import test_settings_snapshot as SS  # noqa: E402
cli, si = HARNESS.cli, HARNESS.si
import result_writer  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

HELD = "the engine's writer cannot write inside the held output folder on this system; nothing was written"
STAGING = "; a staging entry of mining_result.json.gz may remain in the output folder; do not use it"
KEPT = ("the output folder was moved or replaced during the run; a run record may remain in the moved folder; "
        "do not use it")
NOT_TEXT = "a setting or argument name is not an ordinary text string"
NEEDS = "label_scheme needs 'name' and 'vertex_attributes'"
NAME = "mining_result.json.gz"


class K(str):
    pass


def reads(targets, call):
    """Runs call() and returns, for each target object, the names of the built-in methods called on it (seen by the
    interpreter's profile hook: base-dict calls such as dict.items(d) or dict.keys(d) count; subscripting does not)."""
    seen = {id(t): [] for t in targets}

    def hook(frame, event, arg):
        if event == "c_call":
            owner = getattr(arg, "__self__", None)
            if id(owner) in seen and any(owner is t for t in targets):
                seen[id(owner)].append(arg.__name__)
    previous = sys.getprofile()
    sys.setprofile(hook)
    try:
        call()
    finally:
        sys.setprofile(previous)
    return [seen[id(t)] for t in targets]


class RecordSnapshot(HARNESS.Folder):
    def result(self):
        r = HARNESS.tiny_result()
        r["record"]["provenance"] = {"a": "b"}
        r["record"]["diagnostics"] = {"d": 1.25}
        return r

    def save(self, mined, check=None):
        path = os.path.join(self.root, "r.json")
        engine = HARNESS.stand_in_engine()
        with contextlib.ExitStack() as stack:
            if check is not None:                     # `check()` runs once the record is read and checked (v1.5: its
                g = package_globals()                 # step-8 record check; rc25: the RULES reader's rechecks)
                real_rs = g["_rs_rechecks"]

                def rs(*a, **k):
                    check()
                    return real_rs(*a, **k)
                stack.enter_context(mock.patch.dict(g, {"_rs_rechecks": rs}))
            stack.enter_context(mock.patch.dict(sys.modules, {"sgpminer": engine}))
            si.save_result_streaming(mined, HARNESS.GRAPHS, path, label_scheme=HARNESS.RAW, **HARNESS.CFG)
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def test_a_name_added_after_the_check_never_reaches_the_file(self):
        for key, value in (("provenance", "x"), ("diagnostics", 2.5)):
            for name in ("late", "late\x00name"):
                with self.subTest(key=key, name=repr(name)):
                    r = self.result()
                    fired = []

                    def check(r=r, key=key, name=name, value=value):
                        fired.append(1)
                        r["record"][key][name] = value        # another thread changes the caller's record here
                    doc = self.save(r, check)
                    self.assertEqual(fired, [1], "the change was not made after the check: the test proves nothing")
                    self.assertEqual(doc["provenance"], {"a": "b"}, "a name added after the check was written")
                    self.assertEqual(doc["non_scientific"]["diagnostics"], {"d": "1.250000"},
                                     "a name added after the check was written")

    def test_the_callers_record_is_read_once(self):
        r = self.result()
        rec = r["record"]
        got = reads([r, rec, rec["provenance"], rec["diagnostics"]], lambda: self.save(r))
        self.assertEqual(got, [["items"], ["items"], ["items"], ["items"]], "the caller's record was read more than once")

    def test_a_valid_record_is_written_as_before(self):
        doc = self.save(self.result())
        self.assertEqual((doc["provenance"], doc["non_scientific"]["diagnostics"]), ({"a": "b"}, {"d": "1.250000"}))


def package_globals():
    """The module globals of the stand-in-loaded engine package whose boundary the memory-saving writer calls."""
    return HARNESS.engine_package_functions()["_read_save"].__globals__


class EmptyScheme(HARNESS.Folder):
    """An empty label-scheme dict is refused at the save boundary with mine()'s text, on both of the memory-saving writer's
    entries, before any file is made; no scheme gives the raw scheme."""

    def save(self, config, facade):
        engine = HARNESS.stand_in_engine()
        seen = []

        def streaming(req, exclusive, report_bytes, dir_fd):
            seen.append(req.scheme)
            return "digest"
        path = os.path.join(self.root, NAME)
        with mock.patch.object(result_writer, "SELECTED", "streaming"), mock.patch.dict(sys.modules, {"sgpminer": engine}), \
                mock.patch.object(si, "_save_streaming", streaming):
            if facade:
                import sgp_miner_api
                sgp_miner_api.save_result(HARNESS.tiny_result(), HARNESS.GRAPHS, path, **dict(HARNESS.CFG, **config))
            else:
                result_writer._write_result(engine, HARNESS.tiny_result(), HARNESS.GRAPHS, path, dict(HARNESS.CFG, **config))
        return seen[0]

    def test_an_empty_dict_is_refused_before_any_file_is_made(self):
        for facade in (False, True):
            with self.subTest(facade=facade):
                with self.assertRaises(KeyError) as cm:
                    self.save({"label_scheme": {}}, facade)
                self.assertTrue(cm.exception.args)  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(os.listdir(self.root), [])

    def test_no_scheme_still_gives_the_raw_scheme(self):
        self.assertEqual(dict(self.save({}, False)),
                         {"name": "raw", "vertex_attributes": ("label",), "edge_attributes": ("label",)})


class Meta(type):
    def __eq__(cls, other):
        return other is str or type.__eq__(cls, other)

    def __hash__(cls):
        return type.__hash__(cls)


class Odd(metaclass=Meta):
    hooks = []

    def __bool__(self):
        Odd.hooks.append("bool")
        return False


class StagingWarning(_out.Base):
    def test_a_late_collision_names_the_staging_entry(self):
        with mock.patch.object(cli.result_writer, "_write_result", side_effect=FileExistsError("stand-in")):
            code, _, err = self.run_command(*_out.EXPORTS)
        self.assertEqual((code, err), (1, _out.STOPPED % (_out.APPEARED + STAGING)))
        self.assertFalse(os.path.lexists(os.path.join(self.out, "run_record.json")))

    def failing_record(self):
        # E-rc25-44: the record's write fails inside the publication (was: an error raised in place of the whole _dump,
        # i.e. of the direct create); nothing is published under run_record.json
        return self.failing_write("run_record.json", OSError("stand-in"))

    def test_a_later_record_failure_keeps_the_warning(self):
        with mock.patch.object(cli.result_writer, "_write_result", side_effect=OSError("stand-in")), self.failing_record():
            code, _, err = self.run_command(*_out.EXPORTS)
        self.assertEqual((code, err), (1, _out.STOPPED % (_out.NO_RECORD + STAGING)))

    def exporter(self):
        return mock.patch.object(cli.result_writer, "_write_result", wraps=cli.result_writer._write_result)

    def test_a_record_failure_without_an_export_has_no_warning(self):
        with self.exporter() as writer, self.failing_record():
            code, _, err = self.run_command()                 # no export option: no export is started
        self.assertEqual(writer.call_count, 0, "an export ran although none was asked for")
        self.assertEqual((code, err), (1, _out.STOPPED % _out.NO_RECORD))

    def test_a_record_failure_after_a_completed_export_has_no_warning(self):
        with self.exporter() as writer, self.failing_record():
            code, _, err = self.run_command(*_out.EXPORTS)
        self.assertEqual(writer.call_count, 1, "the export did not run")
        self.assertEqual((code, err), (1, _out.STOPPED % _out.NO_RECORD))


class ByNameStagingName(HARNESS.Folder):
    # Pass N (E-rc25-41): a test of the NAMED staging entry, now the fallback where an unnamed file cannot be made
    # (os.O_TMPFILE 0); the unnamed route: test_rc25_passn
    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_the_staging_file_has_12_hex_characters(self):
        # rc25, E-rc25-23: the staged file is removed after the failure, so its name is observed where it is created
        opened, names = [], []
        real_open = os.open

        def spy(path, flags, *a, **k):
            if os.fsdecode(path).startswith("staged-"):                        # inside the private folder
                opened.append(flags)
                names.append((os.fsdecode(path), os.path.basename(os.readlink("/proc/self/fd/%d" % k["dir_fd"]))))
            return real_open(path, flags, *a, **k)
        with mock.patch.dict(sys.modules, {"sgpminer": HARNESS.stand_in_engine()}), \
                mock.patch("os.fsync", side_effect=OSError(5, "stand-in failure")), mock.patch.object(os, "open", spy):
            with self.assertRaises(OSError):
                si._save_streaming(si._streaming_request(HARNESS.tiny_result(), HARNESS.GRAPHS, dict(HARNESS.CFG), HARNESS.RAW, True, path=os.path.join(self.root, NAME)), True, None, None)
        self.assertEqual(os.listdir(self.root), [], "the staged file was left after the failure")
        self.assertEqual(len(names), 1, names)
        self.assertRegex(names[0][0], r"^staged-[0-9a-f]{12}$")
        self.assertRegex(names[0][1], r"^\.sgp-stage-[0-9a-f]{12}$")
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0] & os.O_CREAT and opened[0] & os.O_EXCL and opened[0] & os.O_NOFOLLOW,
                        "the staging file was not created exclusively without following a link")


class HeldPreflight(HARNESS.Folder):
    def held(self, fail_from):
        out = os.path.join(self.root, "out")
        os.mkdir(out)
        fd = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        calls, made, removed, seen = [], [], [], []
        engine = HARNESS.engine_route_stand_in(lambda *a, **k: calls.append(a), RAW_LABEL_SCHEME=HARNESS.RAW)
        real = {name: getattr(os, name) for name in ("stat", "mkdir", "rmdir", "unlink", "rename", "replace")}

        def stat(p, *a, **k):
            if isinstance(p, str) and p.startswith("/proc/self/fd/"):
                seen.append(p)
                if len(seen) >= fail_from:
                    raise OSError(2, "stand-in: not available")
            return real["stat"](p, *a, **k)

        def spy(name, into):                          # a removal through a folder descriptor is marked "@fd"
            return lambda *a, **k: into.append(name + ("@fd" if k.get("dir_fd") is not None else "")) or \
                real[name](*a, **k)
        with mock.patch.object(result_writer, "SELECTED", "engine"), mock.patch.object(os, "stat", stat), \
                mock.patch.object(os, "mkdir", spy("mkdir", made)), \
                contextlib.ExitStack() as stack:
            for name in ("rmdir", "unlink", "rename", "replace"):
                stack.enter_context(mock.patch.object(os, name, spy(name, removed)))
            with self.assertRaises(OSError) as cm:
                result_writer._write_result(engine, {}, [], os.path.join(out, NAME), {}, exclusive=True, dir_fd=fd)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(calls, [], "the engine's writer was called")
        self.assertEqual([r for r in removed if not r.endswith("@fd")], [], "an entry was removed by name")
        self.removed = removed
        return out, made

    def test_nothing_is_made_where_the_held_folder_cannot_be_reached(self):
        out, made = self.held(1)
        self.assertEqual(made, [], "a staging entry was made before the check")
        self.assertEqual(os.listdir(out), [])

    def test_a_private_folder_already_made_is_removed_by_descriptor(self):
        out, made = self.held(2)
        # the private folder made here, through the held folder (rc25: PUB's release also tries the never-made staged
        # name by the private folder's descriptor first; every removal is by descriptor, checked in held())
        self.assertEqual([r for r in self.removed if r.startswith("rmdir")], ["rmdir@fd"])
        self.assertEqual(os.listdir(out), [])


class RecordCreate(_out.Base):
    """E-rc25-44 (was: the record's identity comes from its exclusive create by name). The record is written through
    the publication's staged file, which has no entry at run_record.json while it is written; its bytes are exactly the
    ones written through the raw file object on that staged descriptor, no other write reaches that descriptor, and the
    file published at run_record.json is that staged file (same device and inode). Every write on the raw stream itself
    is recorded, so a write made directly on the raw file object (and covered by a later write after a seek) is seen.
    Exclusive publication (an existing name never replaced) is tested in test_rc25_passt."""
    def run_watched(self, move):
        created, writes, other = {}, [], []
        base, real_fileio = cli._HashedFile, io.FileIO

        class Watched(base):
            def __init__(self, name, fd):
                super().__init__(name, fd)
                if name == "run_record.json":
                    info = os.fstat(fd)
                    created.update(identity=self.identity, fd=fd, fstat=(info.st_dev, info.st_ino),
                                   size=info.st_size, at_name=os.path.lexists(os.path.join(test.out, name)))
                    self.raw.watched = True
        test = self

        class RawWatch(real_fileio):
            """The raw file object: every write on the record's staged descriptor is recorded."""
            def __init__(self, name, mode="r", closefd=True, opener=None):
                super().__init__(name, mode, closefd, opener)
                self.watched = False

            def write(self, data):
                n = real_fileio.write(self, data)
                if getattr(self, "watched", False):
                    writes.append(bytes(memoryview(data)[:n]))
                return n

            def close(self):
                try:
                    real_fileio.close(self)
                finally:
                    if getattr(self, "watched", False):
                        created["closed"] = True
        real_dump = cli._dump

        def dump(path, obj, folder=None, identity=None, **options):
            entry = real_dump(path, obj, folder=folder, identity=identity, **options)
            if os.path.basename(path) == "run_record.json":
                created["entry"] = entry
                if move:
                    os.rename(self.out, move)
            return entry

        def guard(name, real):
            def call(*a, **k):
                if "fd" in created and not created.get("closed") and created["fd"] in a[:2]:
                    other.append(name)
                return real(*a, **k)
            return call
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(cli, "_HashedFile", Watched))
            stack.enter_context(mock.patch.object(cli.io, "FileIO", RawWatch))
            stack.enter_context(mock.patch.object(cli, "_dump", dump))
            for name in ("write", "pwrite", "writev", "pwritev", "ftruncate", "sendfile", "copy_file_range"):
                if hasattr(os, name):
                    stack.enter_context(mock.patch.object(os, name, guard(name, getattr(os, name))))
            code, _, err = self.run_command()
        return code, err, created, writes, other

    def check(self, folder, created, writes, other):
        self.assertEqual(other, [], "the record was written again through the created descriptor")
        self.assertEqual((created["size"], created["at_name"]), (0, False),
                         "the record was not written into a new staged file without an entry at its name")
        self.assertEqual(created["identity"], created["fstat"])
        final = os.lstat(os.path.join(folder, "run_record.json"))
        self.assertEqual((final.st_dev, final.st_ino), created["identity"], "run_record.json is not the file created")
        with open(os.path.join(folder, "run_record.json"), "rb") as fh:
            data = fh.read()
        self.assertEqual(b"".join(writes), data, "the record's bytes are not the ones written through its create")
        self.assertEqual((created["entry"]["bytes"], len(data)), (len(data), final.st_size))

    def test_a_completed_run(self):
        code, err, created, writes, other = self.run_watched(None)
        self.assertEqual((code, err), (0, ""))
        self.check(self.out, created, writes, other)

    def test_after_a_move(self):
        moved = os.path.join(self.root, "moved")
        code, err, created, writes, other = self.run_watched(moved)
        self.assertEqual((code, err), (1, _out.STOPPED % KEPT))
        self.check(moved, created, writes, other)


class FilterReads(Base):
    def call(self, name, given):
        return lambda: self.s.enumerate_frequent(GL.TWO, given if name == "expand" else None,
                                                 given if name == "output" else None)

    def test_each_filter_dict_is_read_once(self):
        for name in ("expand", "output"):
            with self.subTest(name=name):
                given = {"max_vertices": 3}
                self.e.CALLS.clear()
                self.assertEqual(reads([given], self.call(name, given)), [["items"]], "the filter dict was read more than once")
                self.assertEqual(len(self.e.CALLS), 1)

    def test_a_key_added_just_before_the_read_is_refused(self):
        real = self.s._dict_items
        for name in ("expand", "output"):
            with self.subTest(name=name):
                given = {"max_vertices": 3}

                def before(d, given=given):
                    if d is given:
                        dict.__setitem__(given, "zzz", 1)      # another thread edits the dict right before the read
                    return real(d)
                self.e.CALLS.clear()
                with mock.patch.object(self.s, "_dict_items", before):
                    with self.assertRaises(TypeError) as cm:
                        self.call(name, given)()
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(self.e.CALLS, [])


class MinerConfigOneRead(Base):
    def test_the_settings_dict_is_read_once(self):
        m = self.s.Miner(min_support=1)
        self.e.CALLS.clear()
        self.assertEqual(reads([m.config], lambda: m.intents(SS.graphs(), SS.mined())), [["items"]],
                         "the settings dict was read more than once")
        self.assertEqual(self.engine_calls()[0], ["compute_intents"])

    def test_a_key_present_at_the_one_read_is_checked(self):
        m = self.s.Miner(min_support=1)
        config, real = m.config, self.s._dict_items

        def before(d):
            if d is config:
                dict.__setitem__(config, K("zzz"), 1)          # another thread edits the dict right before the read
            return real(d)
        self.e.CALLS.clear()
        with mock.patch.object(self.s, "_dict_items", before):
            with self.assertRaises(TypeError) as cm:
                m.intents(SS.graphs(), SS.mined())
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])


class Docs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(PKG, *parts), encoding="utf-8") as fh:
            return " ".join(fh.read().split())

    def test_the_engine_writer_condition_is_stated(self):
        manual, writer = self.read("docs", "MANUAL.md"), self.read("lib", "result_writer.py")
        self.assertNotIn("It is always available and always correct", manual, "old statement present")
        self.assertNotIn("`engine` is always available.", writer, "old statement present")
        self.assertIn("the engine's writer works only if that folder can be reached through `/proc/self/fd`", manual)
        self.assertIn("the engine's writer needs that folder to be reachable through `/proc/self/fd`", writer)

    def test_the_scope_section_and_its_pointer(self):
        manual, readme = self.read("docs", "MANUAL.md"), self.read("README.md")
        self.assertIn("## 8. Operating scope and limitations", manual, "scope section missing")
        for phrase in ("These are deliberate design boundaries.", "Do not share one output root between concurrent runs",
                       "An empty dict `{}` is refused by `mine()` and by both result writers.",
                       "Trust a run's folder only when the command ended with exit code 0"):
            self.assertIn(phrase, manual, "scope section missing")
        self.assertIn("| `docs/MANUAL.md` §8 | operating scope and limitations", readme, "scope section missing")

    def test_the_population_identity_line(self):
        self.assertIn("it depends on the order in which each edge's two endpoints are written", self.read("docs", "RUN_RECORD.md"),
                      "population identity line missing")

    def test_the_output_error_check_line(self):
        for doc in (("docs", "OUTPUTS.md"), ("docs", "MANUAL.md")):
            self.assertIn("It does not tell whether a failure was found while writing or when the file was closed",
                          self.read(*doc), "output-error line missing")


if __name__ == "__main__":
    unittest.main()
