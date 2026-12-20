# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks (stand-ins replace the engine; no compiled engine is loaded).

- The command never removes its staging entry by name after a failed export, also where the output folder is used by
  name; the engine writer's private folder is `.sgp-export-` and 12 hex characters; the stop message names the entry.
- Where the held output folder cannot be reached through /proc/self/fd, the engine writer refuses; nothing is written by
  name.
- Both result writers refuse a provenance or diagnostics name with a NUL before any file is made; mine(), Miner.mine()
  and mine_by_group() refuse such a provenance name.
- The run record keeps the file identity of its one exclusive create; it is never renamed, replaced or linked over.
- The documents state the command's publication and failure rules."""
import hashlib, os, re, stat, sys, tempfile, types, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
from test_python_boundary import Base  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
import test_golden_list_checks as GL  # noqa: E402
import test_command_checks as HARNESS  # noqa: E402
import test_new_output_folder as _out  # noqa: E402
cli, si = HARNESS.cli, HARNESS.si
import result_writer  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

NUL_SAVE = "a provenance or diagnostics name contains a NUL character; such a file could not be loaded"
NUL_MINE = "'provenance' has a name that contains a NUL character"
HELD = "the engine's writer cannot write inside the held output folder on this system; nothing was written"
STAGING = "; a staging entry of mining_result.json.gz may remain in the output folder; do not use it"
NAME = "mining_result.json.gz"


def spies(removed):
    real = {name: getattr(os, name) for name in ("unlink", "rmdir", "rename", "replace", "remove")}

    def spy(name):                                    # a removal through a folder descriptor is marked "@fd"
        return lambda *a, **k: removed.append(name + ("@fd" if k.get("dir_fd") is not None else "")) or \
            real[name](*a, **k)
    return [mock.patch.object(os, name, spy(name)) for name in real]


def started(patches):
    for p in patches:
        p.start()
    return patches


def stopped(patches):
    for p in reversed(patches):
        p.stop()


class ByNameFailure(HARNESS.Folder):
    """exclusive=True without a folder descriptor: the command's route where the folder is used by name."""
    def streaming(self, exclusive, fail):
        removed = []
        path = os.path.join(self.root, NAME)
        patches = spies(removed) + ([mock.patch("os.fsync", side_effect=OSError(5, "stand-in failure"))] if fail else [])
        with mock.patch.dict(sys.modules, {"sgpminer": HARNESS.stand_in_engine()}):
            started(patches)
            try:
                si._save_streaming(si._streaming_request(HARNESS.tiny_result(), HARNESS.GRAPHS, dict(HARNESS.CFG), HARNESS.RAW, True, path=path), exclusive, None, None)
            finally:
                stopped(patches)
                self.removed = removed

    # Pass N (E-rc25-41): a test of the NAMED staging entry, now the fallback where an unnamed file cannot be made
    # (os.O_TMPFILE 0); the unnamed route: test_rc25_passn
    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_a_failed_exclusive_streaming_write_removes_its_staging_file(self):
        # rc25, E-rc25-23: the staged file is removed after a failure, through the folder descriptor (v1.5 left it in
        # place); it is inside the save's private folder, which is then removed through the held folder
        with self.assertRaises(OSError):
            self.streaming(True, True)
        self.assertEqual(self.removed, ["unlink@fd", "rmdir@fd"], "not exactly the staged file and its private folder "
                                                                   "were removed after the failure")
        self.assertEqual(os.listdir(self.root), [])

    def test_a_failed_library_save_still_removes_its_staging_file(self):
        with self.assertRaises(OSError):
            self.streaming(False, True)
        self.assertEqual(os.listdir(self.root), [])

    def test_a_successful_exclusive_streaming_write_leaves_only_its_file(self):
        self.streaming(True, False)
        self.assertEqual(os.listdir(self.root), [NAME])

    def engine(self, fail):
        def native(result, graphs, path, **config):
            with open(path, "wb") as fh:
                fh.write(b"part" if fail else b"native")
            if fail:
                raise RuntimeError("stand-in failure")
        engine = HARNESS.engine_route_stand_in(native, RAW_LABEL_SCHEME=HARNESS.RAW)
        removed = []
        patches = started(spies(removed) + [mock.patch.object(result_writer, "SELECTED", "engine")])
        try:
            result_writer._write_result(engine, {}, [], os.path.join(self.root, NAME), {}, exclusive=True, dir_fd=None)
        finally:
            stopped(patches)
            self.removed = removed

    def test_a_failed_exclusive_engine_write_removes_its_private_folder_by_descriptor(self):
        with self.assertRaises(RuntimeError):
            self.engine(True)
        self.assertEqual(self.removed, ["unlink@fd", "rmdir@fd"], "not removed by descriptor after the failure")
        self.assertEqual(os.listdir(self.root), [])

    def test_a_successful_exclusive_engine_write_leaves_only_its_file(self):
        self.engine(False)
        self.assertEqual(os.listdir(self.root), [NAME])
        with open(os.path.join(self.root, NAME), "rb") as fh:
            self.assertEqual(fh.read(), b"native")


class HeldUnavailable(HARNESS.Folder):
    def test_the_engine_writer_refuses_instead_of_writing_by_name(self):
        out = os.path.join(self.root, "out")
        os.mkdir(out)
        fd = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        calls = []
        engine = HARNESS.engine_route_stand_in(lambda *a, **k: calls.append(a), RAW_LABEL_SCHEME=HARNESS.RAW)
        real_stat = os.stat

        def no_proc(p, *a, **k):
            if isinstance(p, str) and p.startswith("/proc/self/fd/"):
                raise OSError(2, "stand-in: not available")
            return real_stat(p, *a, **k)
        with mock.patch.object(result_writer, "SELECTED", "engine"), mock.patch.object(os, "stat", no_proc):
            with self.assertRaises(OSError) as cm:
                result_writer._write_result(engine, {}, [], os.path.join(out, NAME), {}, exclusive=True, dir_fd=fd)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(calls, [], "the engine's writer was called")
        self.assertEqual(os.listdir(out), [], "something was written")
        self.assertEqual(sorted(os.listdir(self.root)), ["out"], "something was written beside the folder")


class CommandReport(_out.Base):
    def test_a_failed_interchange_export_names_the_staging_entry(self):
        reason = "the output files could not be completed (OSError)" + STAGING
        with mock.patch.object(cli.result_writer, "_write_result", side_effect=OSError("stand-in")):
            code, out, err = self.run_command(*_out.EXPORTS)
        self.assertEqual((code, err), (1, _out.STOPPED % reason))
        self.assertEqual(self.record()["failure_reason"], reason)

    def test_an_earlier_failure_does_not_name_it(self):
        code, _, err = self.run_command(*_out.EXPORTS, enumerate_error=ValueError("stand-in"))
        self.assertEqual((code, err), (1, _out.STOPPED % "the output files could not be completed (ValueError)"))


class NulNamesOnSave(Base):
    def record(self, where, name):
        r = GL.tiny()
        if where == "provenance":
            r["record"]["provenance"] = {name: "x"}
        else:
            r["record"]["diagnostics"] = {name: 1.25}
        return r

    def test_the_engine_wrapper_refuses_before_the_native_save(self):
        for where in ("provenance", "diagnostics"):
            with self.subTest(where=where):
                target = os.path.join(tempfile.mkdtemp(), "r.json")
                self.e.CALLS.clear()
                self.assertTrue(self.refused(self.s.save_result, self.record(where, "a\x00b"), GL.TWO, target))  # wording not compared (RD v1.0 §0.2)
                self.assertFalse(os.path.lexists(target))

    def test_the_engine_wrapper_saves_other_names_as_before(self):
        for where in ("provenance", "diagnostics"):
            with self.subTest(where=where):
                self.e.CALLS.clear()
                self.s.save_result(self.record(where, "a b"), GL.TWO, os.path.join(tempfile.mkdtemp(), "r.json"))
                self.assertEqual(self.engine_calls()[0], ["save_result"])

    def streaming(self, where, name, folder):
        r = HARNESS.tiny_result()
        if where == "provenance":
            r["record"]["provenance"] = {name: "x"}
        else:
            r["record"]["diagnostics"] = {name: 1.25}
        with mock.patch.dict(sys.modules, {"sgpminer": HARNESS.stand_in_engine()}):
            return si.save_result_streaming(r, HARNESS.GRAPHS, os.path.join(folder, NAME), label_scheme=HARNESS.RAW,
                                            **HARNESS.CFG)

    def test_the_memory_saving_writer_refuses_before_any_file_is_made(self):
        for where in ("provenance", "diagnostics"):
            with self.subTest(where=where):
                folder = tempfile.mkdtemp()
                with self.assertRaises(si.InterchangeError) as cm:
                    self.streaming(where, "a\x00b", folder)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(os.listdir(folder), [])

    def test_the_memory_saving_writer_saves_other_names_as_before(self):
        for where in ("provenance", "diagnostics"):
            with self.subTest(where=where):
                folder = tempfile.mkdtemp()
                self.streaming(where, "a b", folder)
                self.assertEqual(os.listdir(folder), [NAME])


class NulNamesOnMine(Base):
    def test_a_nul_provenance_name_is_refused_on_every_mining_route(self):
        prov = {"a\x00b": "x"}
        for route, call in (("mine", lambda: self.s.mine(GL.TWO, provenance=prov)),
                            ("Miner.mine", lambda: self.s.Miner(provenance=prov).mine(GL.TWO)),
                            ("mine_by_group", lambda: self.s.orchestration.mine_by_group(GL.TWO, {"g": [0, 1]}, provenance=prov))):
            with self.subTest(route=route):
                self.e.CALLS.clear()
                self.assertTrue(self.refused(call))  # wording not compared (RD v1.0 §0.2)

    def test_other_provenance_names_reach_the_engine_unchanged(self):
        self.e.CALLS.clear()
        self.s.mine(GL.TWO, provenance={"a b": "x"})
        self.assertEqual(self.engine_calls()[0], ["mine"])
        self.assertEqual(self.engine_calls()[1][0][2]["provenance"], {"a b": "x"})


_WATCH = []


def _audit(event, args):
    if _WATCH and event == "open":
        path, mode, flags = args
        if isinstance(path, (str, bytes)) and os.path.basename(os.fsdecode(path)) == "run_record.json" \
                and isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR):
            _WATCH[-1].append((mode, flags))


_HOOKED = []


class RecordIdentity(_out.Base):
    """E-rc25-44 (was: created once by name, exclusively; nothing linked to the name). The record is published ONCE, by
    an exclusive link of its verified staged file (never by a rename, a replace or a symbolic link), the name itself is
    never opened for writing, and the file at run_record.json at the end is the staged file whose bytes were verified
    (device, inode and SHA-256)."""
    def test_a_completed_run_keeps_the_file_it_created(self):
        if not _HOOKED:
            sys.addaudithook(_audit)
            _HOOKED.append(True)
        opens, created, moved = [], {}, []
        real_dump = cli._dump

        def dump(path, obj, folder=None, identity=None, **options):
            staged = []
            entry = real_dump(path, obj, folder=folder, identity=staged, **options)
            if os.path.basename(path) == "run_record.json":
                created["identity"] = staged[0]          # the staged file's (device, inode), recorded when it was made
                created["entry"] = entry
            if identity is not None:
                identity.extend(staged)
            return entry
        real = {name: getattr(os, name) for name in ("rename", "replace", "link", "symlink")}

        def spy(name):
            def call(src, dst, *a, **k):
                if os.path.basename(os.fsdecode(dst)) == "run_record.json":
                    moved.append((name, k.get("follow_symlinks"), os.fsdecode(src).startswith("/proc/self/fd/")))
                return real[name](src, dst, *a, **k)
            return call
        _WATCH.append(opens)
        try:
            with mock.patch.object(cli, "_dump", dump), mock.patch.object(os, "rename", spy("rename")), \
                    mock.patch.object(os, "replace", spy("replace")), mock.patch.object(os, "link", spy("link")), \
                    mock.patch.object(os, "symlink", spy("symlink")):
                code, _, err = self.run_command()
        finally:
            _WATCH.remove(opens)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(moved, [("link", True, True)],
                         "run_record.json was not published once by a link of the staged descriptor (or was renamed, "
                         "replaced or symlinked)")
        final = os.lstat(os.path.join(self.out, "run_record.json"))
        self.assertEqual((final.st_dev, final.st_ino), created["identity"], "run_record.json is not the file staged")
        with open(os.path.join(self.out, "run_record.json"), "rb") as fh:
            self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), created["entry"]["sha256"])
        self.assertEqual(opens, [], "run_record.json was opened for writing by its name")


class Docs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(PKG, *parts), encoding="utf-8") as fh:
            return " ".join(fh.read().split())

    def test_the_changelog_has_no_old_failure_rules(self):
        changelog = self.read("CHANGELOG.md")
        for old in ("removes its staged file after any failure", "removes a run record written just before the folder "
                    "was moved", "that folder, the run stops with exit code 1 and \"the output folder was moved"):
            self.assertNotIn(old, changelog, "old statement present")
        self.assertIn("in a library save it removes its staged file after a failure, and in the command it leaves it in "
                      "place", changelog)
        self.assertIn("leaves the staging entry in place also where the output folder is used by name", changelog)

    def test_publication_is_atomic_only_for_library_saves(self):
        ram, module, outputs = (self.read("docs", "RAM_OPTIMIZATION.md"), self.read("lib", "streaming_interchange.py"),
                                self.read("docs", "OUTPUTS.md"))
        self.assertNotIn("The write is atomic", ram)
        self.assertIn("That copy is not atomic", ram)
        self.assertNotIn("Publication is atomic", module)
        # Pass L (continued), F15 after the F10 cleanup: an ordinary failure during the copy leaves nothing; a crash can.
        self.assertIn("on that copy route a failure while the copy is written or synced removes the partly written copy",
                      module)
        self.assertIn("but a crash during the copy can leave a partly written `mining_result.json.gz`", outputs)
        self.assertIn("This holds whether or not the folder is held open", outputs)


if __name__ == "__main__":
    unittest.main()
