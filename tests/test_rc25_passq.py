# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass Q: publication (findings 03, 04, 05), the engine load (14) and the test selection (12). Stand-in engine only;
name swaps, removals and replacements are simulated in a scratch folder only.

- 03: an ordinary save refuses a directory at its destination (IsADirectoryError, as v1.5's os.replace); the directory
  and its contents stay, nothing is staged.
- 04: one sample, one exchange, never retried; published only if the name is the verified file AND the displaced entry
  is the one sampled; published/restored/left from identities; no file this save did not make (another writer's, or
  the previous one) is ever removed, also in the compiled writer's private folder, which is then kept and reported;
  the destination is changed by one rename, ever, never undone, and nothing is moved back; an observation that fails
  is unknown.
- 05: the last-resort copy is published only while its name is still the verified copy; a name changed after a
  no-replace rename is never moved back and is reported as possibly not this save's file (Pass U).
- 14 and 12: see their classes. Pass U classes at the end: the reviewers' controls, each failing on the predecessor."""
import ast
import re
import errno
import hashlib
import os
import sys
import unittest
import unittest.mock as mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_rc25_publish as TP  # noqa: E402  (its bare _publish module P, Base, document())
P = TP.P
EARLIER, OTHER, SUBSTITUTE = b"earlier", b"another completed file", b"substitute"


def put(dfd, name, data):
    """A new file with `data` moved over the entry `name` in the folder `dfd`."""
    fd = os.open(".put", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=dfd)
    os.write(fd, data)
    os.close(fd)
    os.replace(".put", name, src_dir_fd=dfd, dst_dir_fd=dfd)


class Publication(TP.Base):
    WRITERS = ("streaming", "compiled")

    def setUp(self):
        super().setUp()
        self.target = os.path.join(self.out, "t.json")

    def files(self):
        """Every regular file under the output folder: {relative path: bytes}."""
        out = {}
        for top, _, names in os.walk(self.out):
            for n in names:
                p = os.path.join(top, n)
                out[os.path.relpath(p, self.out)] = TP.read(p)
        return out

    def hooked(self, first, later=None):
        """_renameat2 with `first(src_dfd, src)` run before the first call; `later` replaces every later call."""
        real, calls = P._renameat2, []

        def renameat2(src_dfd, src, dfd, name, flags):
            calls.append(flags)
            if len(calls) == 1:
                first(src_dfd, src)
                return real(src_dfd, src, dfd, name, flags)
            return (later or real)(src_dfd, src, dfd, name, flags)
        return mock.patch.object(P, "_renameat2", renameat2), calls

    def save(self, kind, exclusive=False):
        return getattr(self, kind)("t.json", TP.document(), exclusive)


class DirectoryDestination(Publication):
    def test_a_directory_at_the_destination_is_refused_and_kept(self):
        for kind in self.WRITERS:
            for contents in ((), ("keep",)):
                with self.subTest(writer=kind, contents=contents):
                    os.mkdir(self.target)
                    for n in contents:
                        with open(os.path.join(self.target, n), "wb") as fh:
                            fh.write(b"previous contents")
                    with self.assertRaises(IsADirectoryError):
                        self.save(kind)
                    self.assertEqual(self.entries(), ["t.json"])                 # nothing staged is left
                    self.assertEqual(sorted(os.listdir(self.target)), list(contents))
                    for n in contents:
                        self.assertEqual(TP.read(os.path.join(self.target, n)), b"previous contents")
                    for n in contents:
                        os.unlink(os.path.join(self.target, n))
                    os.rmdir(self.target)

    def test_v15_refuses_the_same_with_the_same_class(self):
        src = os.path.join(self.out, "f")
        with open(src, "wb") as fh:
            fh.write(b"x")
        os.mkdir(self.target)
        with self.assertRaises(IsADirectoryError):
            os.replace(src, self.target)


class Interference(Publication):
    def setUp(self):
        super().setUp()
        with open(self.target, "wb") as fh:
            fh.write(EARLIER)

    def test_an_arrival_before_the_exchange_is_not_displaced_silently(self):
        for kind in self.WRITERS:
            with self.subTest(writer=kind):
                def arrive(src_dfd, src):
                    os.rename(self.target, os.path.join(self.out, "moved-original"))
                    with open(self.target, "wb") as fh:
                        fh.write(b"concurrent save")
                patch, calls = self.hooked(arrive)
                with patch, self.assertRaises(P.ReplaceInterfered) as cm:
                    self.save(kind)
                e = cm.exception
                self.assertEqual((e.published, e.restored), (True, False))         # one rename, never undone
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.assertTrue(os.path.isabs(e.left))
                self.assertEqual(self.files(), {"t.json": TP.document(), "moved-original": EARLIER,
                                                os.path.relpath(e.left, os.path.realpath(self.out)): b"concurrent save"})
                os.unlink(e.left)                                                    # the arrival: kept, reported
                os.rmdir(os.path.dirname(e.left))   # both writers' private folder, kept
                os.unlink(os.path.join(self.out, "moved-original"))
                with open(self.target, "wb") as fh:
                    fh.write(EARLIER)
                self.assertEqual(self.entries(), ["t.json"])

    def substitute(self, src_dfd, src):
        os.unlink(src, dir_fd=src_dfd)
        fd = os.open(src, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=src_dfd)
        os.write(fd, SUBSTITUTE)
        os.close(fd)

    def test_a_substituted_entry_is_never_moved_back_and_the_previous_file_is_kept(self):
        for kind in self.WRITERS:
            with self.subTest(writer=kind):
                patch, calls = self.hooked(self.substitute)
                with patch, self.assertRaises(P.ReplaceInterfered) as cm:
                    self.save(kind)
                e = cm.exception
                self.assertEqual((e.published, e.restored), (False, False))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])                         # nothing moved after the exchange
                self.assertEqual(TP.read(self.target), SUBSTITUTE)                  # not this save's file: reported
                self.assertIn(P.REPLACED_LATER, str(e))
                self.assertTrue(os.path.isabs(e.left))
                self.assertEqual(TP.read(e.left), EARLIER)                          # the previous file: kept, reported
                self.assertEqual(sorted(self.files().values()), sorted([EARLIER, SUBSTITUTE]))
                self.assertIn(e.left, "\n".join(getattr(e, "__notes__", [])))
                os.rename(e.left, self.target + ".back")
                os.rmdir(os.path.dirname(e.left))   # both writers: the private folder was kept
                os.replace(self.target + ".back", self.target)
                self.assertEqual(self.entries(), ["t.json"])

    def test_another_writers_file_after_the_exchange_is_never_removed(self):
        for kind in self.WRITERS:
            with self.subTest(writer=kind):
                real = P._renameat2

                def exchange_then_replace(src_dfd, src, dfd, name, flags):
                    calls.append(flags)
                    real(src_dfd, src, dfd, name, flags)
                    if len(calls) == 1:
                        put(self.dfd, "t.json", OTHER)
                calls = []
                with mock.patch.object(P, "_renameat2", exchange_then_replace), \
                        self.assertRaises(P.ReplaceInterfered) as cm:
                    self.save(kind)
                e = cm.exception
                self.assertEqual((e.published, e.restored), (False, False))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])                         # never a second rename by name
                self.assertEqual(TP.read(self.target), OTHER)                        # the later writer's file stays
                self.assertEqual(TP.read(e.left), EARLIER)                           # the previous file: kept, reported
                os.rename(e.left, self.target + ".back")
                os.rmdir(os.path.dirname(e.left))   # both writers' private folder, kept
                os.replace(self.target + ".back", self.target)
                self.assertEqual(self.entries(), ["t.json"])

    def test_a_failed_rollback_never_removes_the_original(self):
        for kind in self.WRITERS:
            with self.subTest(writer=kind):
                def refuse(*a):
                    raise OSError(errno.EIO, "injected rollback failure")

                def arrive(src_dfd, src):
                    os.rename(self.target, os.path.join(self.out, "moved-original"))
                    with open(self.target, "wb") as fh:
                        fh.write(b"concurrent save")
                patch, calls = self.hooked(arrive, refuse)
                with patch, self.assertRaises(P.ReplaceInterfered) as cm:
                    self.save(kind)
                e = cm.exception
                self.assertEqual((e.published, e.restored), (True, False))       # never undone: our file stays
                self.assertEqual(calls, [P.RENAME_EXCHANGE])                      # the refusing second rename: never tried
                self.assertEqual(TP.read(self.target), TP.document())
                self.assertEqual(TP.read(e.left), b"concurrent save")                # the displaced entry: kept, reported
                self.assertIn(self.target + " refers to this save's verified file", str(e))   # what each name holds
                self.assertIn("is at the temporary name " + e.left + ", kept", str(e))
                self.assertNotIn("restored", str(e))
                self.assertEqual(TP.read(os.path.join(self.out, "moved-original")), EARLIER)
                os.unlink(e.left)
                os.rmdir(os.path.dirname(e.left))   # both writers' private folder, kept
                os.replace(os.path.join(self.out, "moved-original"), self.target)
                self.assertEqual(self.entries(), ["t.json"])

    def test_a_name_made_by_another_process_before_a_new_name_is_not_retried(self):
        os.unlink(self.target)
        for kind in self.WRITERS:
            with self.subTest(writer=kind):
                patch, calls = self.hooked(lambda d, s: put(self.dfd, "t.json", OTHER))
                with patch, self.assertRaises(P.ReplaceInterfered) as cm:
                    self.save(kind)
                self.assertEqual(calls, [P.RENAME_NOREPLACE])                          # one attempt, no resample
                self.assertEqual((cm.exception.published, cm.exception.left), (False, None))
                self.assertEqual(self.files(), {"t.json": OTHER})
                os.unlink(self.target)

    def test_an_undisturbed_replacement_publishes_and_removes_only_the_previous_file(self):
        for kind in self.WRITERS:
            with self.subTest(writer=kind):
                self.save(kind)
                self.assertEqual(self.files(), {"t.json": TP.document()})
                with open(self.target, "wb") as fh:
                    fh.write(EARLIER)


class ExclusiveFallbacks(Publication):
    def unavailable(self):
        def no(*a, **k):
            raise NotImplementedError("injected: no link, no renameat2")
        return mock.patch.object(P, "_link_fd", no), mock.patch.object(P, "_renameat2", no)

    def test_the_copy_is_published_only_while_its_name_is_the_verified_copy(self):
        real, calls = P.verify_stored, []

        def verify(fd, *a):
            calls.append(1)
            digest = real(fd, *a)
            if len(calls) == 2:                                                 # the copy's check
                os.rename(self.target, os.path.join(self.out, "moved-copy"))
                with open(self.target, "wb") as fh:
                    fh.write(OTHER)
            return digest
        a, b = self.unavailable()
        with a, b, mock.patch.object(P, "verify_stored", verify), self.assertRaises(TP.RouteError) as cm:
            self.streaming("t.json", TP.document(), True)
        self.assertEqual(str(cm.exception), P.COPY_OTHER.format(self.target))   # never "the copy was removed"
        self.assertEqual((cm.exception.published, cm.exception.left), (False, self.target))
        self.assertEqual(TP.read(self.target), OTHER)                            # the other file stays

    def test_a_name_changed_after_the_no_replace_rename_is_never_moved_back(self):
        real, calls = P._renameat2, []

        def rename(src_dfd, src, dfd, name, flags):
            calls.append(flags)
            real(src_dfd, src, dfd, name, flags)
            if len(calls) == 1:
                put(dfd, name, OTHER)                                           # the name changed after the rename

        def no_link(*a, **k):
            raise NotImplementedError("injected: no link")
        with mock.patch.object(P, "_link_fd", no_link), mock.patch.object(P, "stage_unnamed", lambda dfd: None), \
                mock.patch.object(P, "_renameat2", rename), self.assertRaises(TP.RouteError) as cm:
            self.streaming("t.json", TP.document(), True)
        e = cm.exception
        self.assertIsNone(e.published)
        self.assertEqual(e.left, self.target)
        self.assertIn("may refer to a file this save did not verify", str(e))
        self.assertEqual(calls, [P.RENAME_NOREPLACE])                           # nothing moved back by name
        self.assertEqual(TP.read(self.target), OTHER)                           # the other entry stays at the name


import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
import mmap  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
import types  # noqa: E402
import engine_file_check as K  # noqa: E402


def _extension_file():
    """A small extension module file of this Python's standard library (not the engine), or None."""
    spec = importlib.util.find_spec("_bisect")
    origin = getattr(spec, "origin", None)
    return origin if origin and origin.endswith(tuple(importlib.machinery.EXTENSION_SUFFIXES)) else None


class EngineLoadBinding(unittest.TestCase):
    """14: the file that is hashed is the file that is loaded and mapped. Shown with a byte-identical copy of a small
    standard-library extension standing in for the engine file (no engine is loaded); the copy that replaces the path
    between the hash and the load is also byte-identical, so no second, different module is ever loaded."""

    def setUp(self):
        if not sys.platform.startswith("linux"):
            self.skipTest("Linux only: /proc/self/fd and /proc/self/maps")
        self.source = _extension_file()
        if self.source is None:
            self.skipTest("no standard-library extension file in this Python")
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.path = os.path.join(self.dir, os.path.basename(self.source))
        shutil.copyfile(self.source, self.path)

    def tearDown(self):
        self._tmp.cleanup()

    def replace_by_copy(self):
        """The path atomically replaced by a byte-identical copy (a new inode); returns that inode."""
        other = os.path.join(self.dir, "copy")
        shutil.copyfile(self.path, other)
        os.replace(other, self.path)
        st = os.lstat(self.path)
        return st.st_dev, st.st_ino

    @staticmethod
    def ident(fd):
        st = os.fstat(fd)
        return st.st_dev, st.st_ino

    def test_the_hashed_inode_is_the_one_mapped_after_a_replacement_between_hash_and_load(self):
        hold = []
        digest = K._read_regular(self.path, hold=hold)[0]
        try:
            hashed = self.ident(hold[0])
            new = self.replace_by_copy()
            module, ident = K._load_extension("passq_probe_bound._bisect", self.path, hold[0])
        finally:
            for fd in hold:
                os.close(fd)
        self.assertEqual(ident, hashed)
        self.assertNotEqual(new, hashed)
        self.assertTrue(K._mapped(hashed))
        self.assertFalse(K._mapped(new))                       # the replacement is not what was loaded
        self.assertEqual((module.__file__, module.__spec__.origin), (self.path, self.path))
        self.assertEqual(hashlib.sha256(TP.read(self.path)).hexdigest(), digest)   # byte-identical, as stated
        sys.modules.pop("passq_probe_bound._bisect", None)

    def checked_folder(self):
        """A selected engine folder (SGP_MINER_ENGINE_DIR) whose engine entry is a copy of the extension file, mapped
        into this process (mmap) and recorded as loaded, with a stand-in module object for it."""
        folder = os.path.join(self.dir, "engine_dir", "sgpminer")
        os.makedirs(folder)
        entry = os.path.join(folder, "_sgpminer" + importlib.machinery.EXTENSION_SUFFIXES[0])
        shutil.copyfile(self.source, entry)
        fd = os.open(entry, os.O_RDONLY)
        self.addCleanup(os.close, fd)
        view = mmap.mmap(fd, 0, mmap.MAP_PRIVATE, mmap.PROT_READ)
        self.addCleanup(view.close)
        module = types.ModuleType(K.MODULE)
        module.__file__ = entry
        module.__spec__ = types.SimpleNamespace(origin=entry)
        return os.path.dirname(folder), entry, module, self.ident(fd)

    def test_a_later_replacement_gives_changed_and_never_a_new_digest(self):
        top, entry, module, ident = self.checked_folder()
        environ, modules = {K.VARIABLE: top}, {K.MODULE: module}
        with mock.patch.dict(K._LOADED, {"module": module, "ident": ident, "file": ident, "sha256": "recorded"},
                             clear=True):
            self.assertEqual(K._check_loaded_engine(self.dir, modules, environ)["sha256"], "recorded")
            shutil.copyfile(entry, entry + ".new")
            os.replace(entry + ".new", entry)
            with self.assertRaises(K._EngineFileError) as cm:
                K._check_loaded_engine(self.dir, modules, environ)
            self.assertEqual(str(cm.exception), K.CHANGED)

    def test_control_without_the_record_the_path_is_hashed_again(self):
        top, entry, module, _ = self.checked_folder()
        shutil.copyfile(entry, entry + ".new")
        os.replace(entry + ".new", entry)
        with mock.patch.dict(K._LOADED, {}, clear=True):
            out = K._check_loaded_engine(self.dir, {K.MODULE: module}, {K.VARIABLE: top})
        self.assertEqual(out["sha256"], hashlib.sha256(TP.read(entry)).hexdigest())   # a digest of the new file


UNITTEST = "unit" + "test"                   # built, so this file names no such child itself
M_UNITTEST = "-m " + UNITTEST
LOADERS = ("loadTests" + "FromName", "loadTests" + "FromNames", "loadTests" + "FromModule", "dis" + "cover")


def loader_findings(source, where):
    """Every test loader call in `source` (and in the code text it hands to a child: a string constant that names a
    loader) that is not directly wrapped in admit(...); a child that runs the unittest module (-m); or child code that
    cannot be read."""
    found = []

    def scan(text, label):
        try:                                       # child code given as a %-template: its fields read as a value
            tree = ast.parse(re.sub(r"%\(\w+\)[rsd]", "None", text))
        except SyntaxError:
            found.append("%s: code that names a test loader cannot be read" % label)
            return
        admitted = [n.args[0] for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id == "admit" and n.args]
        names = {a.id for a in admitted if isinstance(a, ast.Name)}
        wrapped = {id(a) for a in admitted}       # admit(loader(...)), or v = loader(...) with admit(v) in the same code
        wrapped |= {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Assign) and len(n.targets) == 1
                    and isinstance(n.targets[0], ast.Name) and n.targets[0].id in names}
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in LOADERS \
                    and id(n) not in wrapped:
                found.append("%s:%d: %s not through admit()" % (label, n.lineno, n.func.attr))
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and n is not tree:
                if any(x in n.value for x in LOADERS[:3]) and "\n" in n.value:
                    scan(n.value, "%s:%d(child code)" % (label, n.lineno))
                if M_UNITTEST in n.value:
                    found.append("%s:%d: a child runs the unittest module" % (label, n.lineno))
            if isinstance(n, (ast.List, ast.Tuple)):
                items = [e.value for e in n.elts if isinstance(e, ast.Constant)]
                if any(a == "-m" and b == UNITTEST for a, b in zip(items, items[1:])):
                    found.append("%s:%d: a child runs the unittest module" % (label, n.lineno))
    scan(source, where)
    return found


class SelectionGuard(unittest.TestCase):
    """12: every test loader in tests/ goes through the one selection rule (tests/_selection.py admit); the module that
    re-runs whole modules in a child is not in the default set."""

    def test_every_loader_goes_through_admit(self):
        findings = []
        for name in sorted(os.listdir(HERE)):
            if name.endswith(".py"):
                with open(os.path.join(HERE, name), encoding="utf-8") as fh:
                    findings += loader_findings(fh.read(), name)
        self.assertEqual(findings, [])

    def test_the_fixture_child_is_held_out_of_the_default_set(self):
        with open(os.path.join(HERE, "run_tests.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        default = [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                   and [getattr(t, "id", None) for t in n.targets] == ["DEFAULT_MODULES"]]
        self.assertEqual(len(default), 1)
        import _selection
        self.assertIn("test_fixture_isolation", _selection.HELD_MODULES)
        self.assertFalse(set(default[0]) & set(_selection.HELD_MODULES + _selection.PROHIBITED_MODULES))
        self.assertIn("test_rc25_passq", default[0])

    def test_controls_an_unwrapped_loader_and_a_child_are_found(self):
        call = "unittest.defaultTestLoader." + LOADERS[0]
        self.assertEqual(loader_findings("admit(%s('x'))\n" % call, "ok"), [])
        self.assertEqual(len(loader_findings("r = %s('x')\n" % call, "bad")), 1)
        child = "CODE = %r\n" % ("import unittest\ns = %s('x')\n" % call)
        self.assertEqual(len(loader_findings(child, "child")), 1)
        self.assertEqual(len(loader_findings("a = ['-m', '%s', 'x']\n" % UNITTEST, "m")), 1)
        self.assertEqual(len(loader_findings("a = %r\n" % M_UNITTEST, "m2")), 1)
        self.assertEqual(loader_findings("s = %s('x')\ns = admit(s)\n" % call, "two-step"), [])
        self.assertEqual(len(loader_findings("s = %s('x')\nr = run(s)\n" % call, "unadmitted")), 1)

    def test_admit_removes_prohibited_tests_and_refuses_prohibited_modules(self):
        import _selection

        class Entry:
            """A stand-in entry of a loaded suite: it carries a test ID and is never run (no test is built or loaded
            here; the only suites are the ones admit() itself returns)."""
            def __init__(self, ident):
                self.ident = ident

            def id(self):
                return self.ident

            def __call__(self, *args):
                raise AssertionError("a stand-in entry was run")
        first = Entry("test_rc25_passq.SelectionGuard.test_every_loader_goes_through_admit")
        second = Entry("test_rc25_passq.SelectionGuard.test_the_fixture_child_is_held_out_of_the_default_set")
        with mock.patch.object(_selection, "PROHIBITED_TESTS", (first.id(),)), \
                mock.patch.object(_selection, "PROHIBITED_MODULES", ()):
            inner = _selection.admit([first, second])                  # a suite that admit() itself returned
            self.assertEqual(list(_selection._ids(inner)), [second.id()])
            self.assertEqual(list(_selection._ids(_selection.admit([inner, first]))), [second.id()])
        with mock.patch.object(_selection, "PROHIBITED_TESTS", ()), \
                mock.patch.object(_selection, "PROHIBITED_MODULES", (second.id().split(".")[0],)):
            with self.assertRaises(_selection.Refused):
                _selection.admit([second])


class Documents(unittest.TestCase):
    """09: the manual states the publication guarantees as the code gives them, and no more."""

    def test_the_manual_states_the_real_guarantees(self):
        with open(os.path.join(os.path.dirname(HERE), "docs", "MANUAL.md"), encoding="utf-8") as fh:
            text = " ".join(fh.read().split())
        for phrase in ("a directory there is refused with `IsADirectoryError` before anything is moved",
                       "it is never retried",
                       "Such an entry (another program's file, or the original file) is never removed",
                       "If the destination is not the checked file after the exchange, nothing is moved back",
                       "The destination is changed by exactly one rename, ever: it is never retried and never undone",
                       "is reported as unknown, never as absent",
                       "writes its private copy while the pre-check reads",
                       "the private folder that holds it is kept",
                       "`published = None` (unknown)",
                       "a stand-in run tests the Python steps only and does not show native bytes",
                       "`tests/test_fixture_isolation.py` is held out of the default set"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)
        for gone in ("the previous file (or the absence of one) is put back", "A path that is not text goes to the engine",
                     "run on the released candidate, that also detect", "undone once", "the one undo",
                     "the exchange is undone"):
            with self.subTest(gone=gone):
                self.assertNotIn(gone, text)


# ---- Pass U: the reviewers' controls of findings 03, 04, 05, 14 and 16, each a test that fails on the predecessor ----

class ObservationErrors(Publication):
    """04: an observation that fails is reported as unknown (None), never as absent, and nothing is moved because of
    it; the private folder is removed only while its name is still the folder held."""

    def setUp(self):
        super().setUp()
        with open(self.target, "wb") as fh:
            fh.write(EARLIER)

    def test_the_identity_rule_tells_absence_from_an_error(self):
        self.assertIsNone(P._ident(None, self.dfd, "missing"))
        self.assertIsNone(P._ident(None, self.dfd, os.path.join("t.json", "below")))    # ENOTDIR: absent
        real = os.stat

        def failing(*a, **k):
            raise OSError(errno.EIO, "injected")
        with mock.patch.object(P.os, "stat", failing):
            self.assertIs(P._ident(None, self.dfd, "t.json"), P.UNKNOWN)
        self.assertIs(os.stat, real)
        self.assertNotEqual(P.UNKNOWN, P.UNKNOWN)                    # an unknown identity never matches, not even itself
        self.assertNotEqual(P._ident(None, self.dfd, "t.json"), P.UNKNOWN)

    def test_a_failed_observation_after_the_exchange_is_unknown_and_moves_nothing(self):
        for kind in self.WRITERS:
            with self.subTest(writer=kind):
                real_rename, real_stat, calls = P._renameat2, os.stat, []

                def rename(src_dfd, src, dfd, name, flags):
                    calls.append(flags)
                    real_rename(src_dfd, src, dfd, name, flags)

                def stat(path, *a, **k):
                    if calls and path == "t.json":
                        raise OSError(errno.EIO, "injected observation failure")
                    return real_stat(path, *a, **k)
                with mock.patch.object(P, "_renameat2", rename), mock.patch.object(P.os, "stat", stat), \
                        self.assertRaises(P.ReplaceInterfered) as cm:
                    self.save(kind)
                e = cm.exception
                self.assertEqual((e.published, e.restored), (None, None))     # unknown, never False
                self.assertEqual(calls, [P.RENAME_EXCHANGE])                   # nothing moved because of it
                self.assertIn(P.NOT_DETERMINED, str(e))
                self.assertEqual(TP.read(self.target), TP.document())
                self.assertEqual(TP.read(e.left), EARLIER)                     # the previous file: kept, reported
                os.unlink(e.left)
                os.rmdir(os.path.dirname(e.left))   # both writers' private folder, kept
                with open(self.target, "wb") as fh:
                    fh.write(EARLIER)
                self.assertEqual(self.entries(), ["t.json"])

    def test_a_replaced_private_folder_is_not_removed(self):
        with self.assertRaises(RuntimeError) as cm:
            with P.Publication(self.dfd, "t.json", writer=P.COMPILED, exclusive=False, fail=TP.RouteError,
                               unconfirmed=TP.RouteDurability, display=self.target) as pub:
                folder = pub.folder
                os.rename(os.path.join(self.out, folder), os.path.join(self.out, "moved-private"))
                os.mkdir(os.path.join(self.out, folder))                   # another folder now has that name
                raise RuntimeError("stand-in writer failure")
        self.assertTrue(os.path.isdir(os.path.join(self.out, folder)), "a folder this save did not make was removed")
        self.assertIn("a private staging file or folder could not be removed", cm.exception.__notes__)
        os.rmdir(os.path.join(self.out, folder))
        for n in os.listdir(os.path.join(self.out, "moved-private")):
            os.unlink(os.path.join(self.out, "moved-private", n))
        os.rmdir(os.path.join(self.out, "moved-private"))
        self.assertEqual(self.entries(), ["t.json"])

    def test_an_undisturbed_private_folder_is_still_removed(self):
        self.save("compiled")
        self.assertEqual(self.files(), {"t.json": TP.document()})
        self.assertEqual(self.entries(), ["t.json"])


class ExclusiveFallbackTruth(Publication):
    """05: the no-replace fallback publishes only the verified file and never moves anything back by name; the copy
    fallback reports what the name holds after its cleanup."""

    def no_link(self):
        def no(*a, **k):
            raise NotImplementedError("injected: no link")
        return mock.patch.object(P, "_link_fd", no)

    def test_a_substituted_stage_is_never_renamed_into_the_name(self):
        real_verify, real_rename, calls = P.verify_stored, P._renameat2, []

        def verify(fd, *a):
            digest = real_verify(fd, *a)
            private = [n for n in os.listdir(self.out) if n.startswith(".sgp-stage-")][0]   # the private folder
            staged = [os.path.join(private, n) for n in os.listdir(os.path.join(self.out, private)) if n.startswith("staged-")]
            os.unlink(os.path.join(self.out, staged[0]))
            with open(os.path.join(self.out, staged[0]), "wb") as fh:  # another process's entry at the staged name
                fh.write(SUBSTITUTE)
            return digest

        def rename(*a):
            calls.append(a[-1])
            return real_rename(*a)
        with self.no_link(), mock.patch.object(P, "stage_unnamed", lambda dfd: None), \
                mock.patch.object(P, "verify_stored", verify), mock.patch.object(P, "_renameat2", rename), \
                self.assertRaises(TP.RouteError) as cm:
            self.streaming("t.json", TP.document(), True)
        self.assertEqual(str(cm.exception), P.STORED_MISMATCH)
        self.assertEqual(calls, [])                                    # never exposed under the name
        self.assertFalse(os.path.lexists(self.target))

    def test_a_copy_that_cannot_be_removed_is_reported_as_an_unverified_copy(self):
        real_verify, real_unlink, checks = P.verify_stored, os.unlink, []

        def verify(fd, *a):
            checks.append(1)
            if len(checks) == 2:                                       # the copy's check fails
                raise P._Bad()
            return real_verify(fd, *a)

        def unlink(path, *a, **k):
            if path == "t.json":
                raise OSError(errno.EIO, "injected unlink failure")
            return real_unlink(path, *a, **k)
        no = mock.patch.object(P, "_renameat2", lambda *a: (_ for _ in ()).throw(NotImplementedError("no renameat2")))
        with self.no_link(), no, mock.patch.object(P, "verify_stored", verify), mock.patch.object(P.os, "unlink", unlink), \
                self.assertRaises(TP.RouteError) as cm:
            self.streaming("t.json", TP.document(), True)
        e = cm.exception
        self.assertEqual(str(e), P.COPY_LEFT.format(self.target))      # never "the copy was removed"
        self.assertEqual((e.published, e.left), (None, self.target))
        self.assertTrue(os.path.lexists(self.target))
        os.unlink(self.target)


class ConceptQueriesUseTheGraphRules(unittest.TestCase):
    """03: ConceptSet.incidence (and transform) and concept_occurrences check the caller's graphs with RULES' graph keys
    and UTF-8 text, as the pattern functions do; valid graphs reach the engine unchanged. Stand-in engine only."""

    @classmethod
    def setUpClass(cls):
        import test_python_boundary as iso
        import test_private_copy_cleanup as pc
        cls._up, cls._down = iso.module_isolation()
        cls._up()
        cls.seen = []
        cls.s = pc.load_package(fca_concept_incidence=lambda d, g: cls.seen.append(("incidence", d, g)) or [[1]],
                                find_occurrences=lambda m, g: cls.seen.append(("occurrences", m, g)) or [])

    @classmethod
    def tearDownClass(cls):
        cls._down()

    def concept_set(self):
        cs = object.__new__(self.s.fca.ConceptSet)
        cs.patterns = [{"vertex_labels": ["A"], "edges": []}]
        cs.concepts = [{"description": [0]}]
        cs.has_intents = True
        return cs

    def test_an_extra_key_or_a_lone_surrogate_is_refused(self):
        good = {"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]]}
        for bad in (dict(good, extra=1), dict(good, vertex_labels=["A", "\ud800"])):
            with self.assertRaises(Exception) as pattern_function:     # what a pattern function refuses it with
                self.s.canonical_serialization(bad)
            for name, call in (("incidence", lambda g: self.concept_set().incidence([g])),
                               ("transform", lambda g: self.concept_set().transform([g])),
                               ("concept_occurrences", lambda g: self.concept_set().concept_occurrences(0, g))):
                with self.subTest(bad=sorted(bad), call=name):
                    del self.seen[:]
                    with self.assertRaises(type(pattern_function.exception)) as cm:
                        call(bad)
                    self.assertEqual(re.sub(r"\b(graph|host)( \d+)?\b", "G", str(cm.exception)),
                                     re.sub(r"\b(graph|host)( \d+)?\b", "G", str(pattern_function.exception)))
                    self.assertEqual(self.seen, [], "the engine was reached")

    def test_valid_graphs_reach_the_engine_unchanged(self):
        good = {"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]]}
        del self.seen[:]
        self.assertEqual(self.concept_set().incidence([good]), [[1]])
        self.assertEqual(self.concept_set().concept_occurrences(0, good), [[]])
        self.assertEqual(self.seen[0][2], [good])
        self.assertEqual(self.seen[1][2], good)


class EngineLoadFromASealedCopy(unittest.TestCase):
    """14: the engine is loaded from a sealed in-memory copy made while the file is hashed, so the bytes loaded are the
    bytes hashed; where /proc/self/fd/N does not lead to that copy, nothing is loaded (no load by path)."""
    setUp, tearDown, ident = EngineLoadBinding.setUp, EngineLoadBinding.tearDown, staticmethod(EngineLoadBinding.ident)

    @staticmethod
    def own_number(fd, at):
        """fd duplicated to a number no earlier load in this process used: the loader of the C library treats a path
        it has loaded before (/proc/self/fd/N) as the same object, so each probe gets its own N."""
        import fcntl
        return fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC if hasattr(fcntl, "F_DUPFD_CLOEXEC") else fcntl.F_DUPFD, at)

    def test_an_unverifiable_descriptor_path_refuses_before_anything_is_initialised(self):
        hold, name = [], "passu_probe_refused._bisect"
        K._read_regular(self.path, hold=hold)
        real = os.stat

        def stat(path, *a, **k):
            if isinstance(path, str) and path.startswith("/proc/self/fd/"):
                raise OSError(errno.ENOENT, "injected: no /proc/self/fd")
            return real(path, *a, **k)
        hold.append(self.own_number(hold[0], 731))
        try:
            held = self.ident(hold[-1])
            with mock.patch.object(K.os, "stat", stat), self.assertRaises(ImportError):
                K._load_extension(name, self.path, hold[-1])
        finally:
            for fd in hold:
                os.close(fd)
        self.assertNotIn(name, sys.modules)
        self.assertFalse(K._mapped(held))
        st = os.lstat(self.path)
        self.assertFalse(K._mapped((st.st_dev, st.st_ino)), "the file was loaded by its path")

    def test_the_bytes_loaded_are_the_bytes_hashed_after_a_change_in_place(self):
        hold, name = [], "passu_probe_sealed._bisect"
        digest = K._read_regular(self.path, hold=hold)[0]
        try:
            with open(self.path, "ab") as fh:                          # the same inode, other bytes
                fh.write(b"\0" * 64)
            hold.append(self.own_number(hold[0], 733))
            module, ident = K._load_extension(name, self.path, hold[-1])
            size, parts = 0, []
            while True:
                piece = os.pread(hold[0], 1 << 20, size)
                if not piece:
                    break
                parts.append(piece)
                size += len(piece)
            with self.assertRaises(OSError):                           # sealed: it cannot be changed
                os.pwrite(hold[0], b"x", 0)
        finally:
            for fd in hold:
                os.close(fd)
        self.assertEqual(hashlib.sha256(b"".join(parts)).hexdigest(), digest)
        self.assertNotEqual(hashlib.sha256(TP.read(self.path)).hexdigest(), digest)
        self.assertTrue(K._mapped(ident))
        self.assertEqual(module.__file__, self.path)
        with mock.patch.dict(K._LOADED, {"module": module, "ident": ident, "file": hold[0].file, "sha256": digest},
                             clear=True):
            self.assertIn(os.path.realpath(self.path), K._mapped_engine_files())
        sys.modules.pop(name, None)


# ---- Pass U2: the message of the one undo states what each name holds and never says 'restored' ----

class UndoMessage(Publication):
    """The branch that used to undo once (this save's file at the name, another entry displaced) no longer renames
    anything a second time: the error states what is at the destination and at the temporary name, and never says
    that the previous state was restored. (The class and test names are kept from the undo they used to cover.)"""
    OTHER = "an entry another program made is at the temporary name {}, kept, never removed"

    def setUp(self):
        super().setUp()
        with open(self.target, "wb") as fh:
            fh.write(EARLIER)

    def arrive(self, src_dfd, src):
        os.rename(self.target, os.path.join(self.out, "moved-original"))
        with open(self.target, "wb") as fh:
            fh.write(b"concurrent save")

    def reset(self, kind, left=None):
        if left is not None:
            os.unlink(left)
            os.rmdir(os.path.dirname(left))   # both writers' private folder, kept
        os.replace(os.path.join(self.out, "moved-original"), self.target)
        self.assertEqual(self.entries(), ["t.json"])

    def test_after_an_arrival_the_message_states_each_name(self):
        for kind in self.WRITERS:
            with self.subTest(writer=kind):
                patch, calls = self.hooked(self.arrive)
                with patch, self.assertRaises(P.ReplaceInterfered) as cm:
                    self.save(kind)
                e, text = cm.exception, str(cm.exception)
                self.assertEqual((e.published, e.restored), (True, False))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])                                  # one rename, never undone
                self.assertEqual(self.files(), {"t.json": TP.document(), "moved-original": EARLIER,
                                                os.path.relpath(e.left, os.path.realpath(self.out)): b"concurrent save"})
                self.assertNotIn("restored", text)
                self.assertNotIn("undone once", text)
                self.assertIn(self.target + " refers to this save's verified file", text)
                self.assertIn(self.OTHER.format(e.left), text)
                self.reset(kind, e.left)

    def test_a_third_writers_file_moved_by_the_undo_is_named_and_restored_is_never_said(self):
        for kind in self.WRITERS:
            with self.subTest(writer=kind):
                real, calls = P._renameat2, []

                def arrive_rename_third(src_dfd, src, dfd, name, flags):
                    calls.append(flags)
                    if len(calls) == 1:
                        self.arrive(src_dfd, src)
                    real(src_dfd, src, dfd, name, flags)
                    if len(calls) == 1:
                        put(dfd, name, b"third writer")               # at the name right after the one rename
                with mock.patch.object(P, "_renameat2", arrive_rename_third), \
                        self.assertRaises(P.ReplaceInterfered) as cm:
                    self.save(kind)
                e, text = cm.exception, str(cm.exception)
                self.assertEqual((e.published, e.restored), (False, False))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])                                  # never a second rename
                self.assertEqual(TP.read(self.target), b"third writer")                       # never moved
                self.assertEqual(TP.read(e.left), b"concurrent save")                         # kept, never removed
                self.assertNotIn("restored", text)
                self.assertIn(self.target + " holds an entry another program made", text)
                self.assertIn(self.OTHER.format(e.left), text)
                self.assertIn(e.left, "\n".join(getattr(e, "__notes__", [])))
                self.reset(kind, e.left)

    def test_an_unobservable_name_after_the_undo_is_unknown_and_the_temporary_name_is_stated(self):
        for kind in self.WRITERS:
            with self.subTest(writer=kind):
                real_stat = os.stat
                patch, calls = self.hooked(self.arrive)

                def stat(path, *a, **k):
                    if calls and path == "t.json":                                    # after the one rename
                        raise OSError(errno.EIO, "injected observation failure")
                    return real_stat(path, *a, **k)
                with patch, mock.patch.object(P.os, "stat", stat), self.assertRaises(P.ReplaceInterfered) as cm:
                    self.save(kind)
                e, text = cm.exception, str(cm.exception)
                self.assertEqual((e.published, e.restored), (None, None))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.assertIn(P.NOT_DETERMINED, text)
                self.assertNotIn("restored", text)
                self.assertIn(self.target + " could not be checked", text)
                self.assertEqual(TP.read(e.left), b"concurrent save")                         # kept, reported
                self.assertIn(self.OTHER.format(e.left), text)
                self.reset(kind, e.left)


class SupportExample(unittest.TestCase):
    """16: the support module's float example is a true one, checked by computing both values."""

    def test_the_example_is_computed_as_stated(self):
        import math
        from fractions import Fraction
        with open(os.path.join(os.path.dirname(HERE), "lib", "support_resolver.py"), encoding="utf-8") as fh:
            text = " ".join(fh.read().split())
        self.assertIn("`ceil(0.07 * 100)` returns 8 by float and **7** exactly", text)
        self.assertIn("7.000000000000001", text)
        self.assertNotIn("0.644 * 250", text)
        self.assertEqual(repr(0.07 * 100), "7.000000000000001")
        self.assertEqual((math.ceil(0.07 * 100), math.ceil(Fraction(7, 100) * 100)), (8, 7))


# ---- Pass X: the destination is changed by one rename, ever; every name's content is stated with its path ----

W_FILE, Z_FILE = b"another program's file W", b"another program's file Z"


class SingleRename(Publication):
    """A replacing save changes the destination by exactly one rename and never undoes it. Whatever another program
    does at each step, nothing is moved back, and no file of another program is overwritten, moved or removed by the
    save; when the name no longer holds the verified file, the original file stays under the temporary name; the error
    states exactly what is at the name and at the temporary name, with each path and its condition. Expected messages
    are spelled out here, independently of the module's text."""
    LATER = ("{} was changed by another process while it was being replaced; it did not refer to the verified file "
             "afterwards: nothing was moved back (an entry another process put at the name is never moved); the name "
             "may refer to a file this save did not verify; do not use it")
    ARRIVED = ("{} was changed by another process while it was being replaced: the entry at the temporary name after "
               "the rename was not the one found at the name just before; the one rename is never undone, so nothing "
               "was moved back")
    KEPT_AFTER = ("{} was published; the original file could not be removed (Input/output error) and is kept at {}; "
                  "remove it when no save is running")
    NOT_RENAMED = ("{} was changed by another process before the one rename, which did not take place; nothing was "
                   "moved and nothing was published")
    UNKNOWN_AFTER = ("the state of the name could not be determined; do not use it; {} could not be checked after the "
                     "rename; nothing was moved back")
    UNKNOWN_BEFORE = ("the state of the name could not be determined; do not use it; {} could not be checked before "
                      "the rename; nothing was moved and nothing was published")
    DISPLACED_UNKNOWN = ("{} refers to this save's verified file, but the entry the rename displaced could not be "
                         "checked; nothing was moved back")
    NO_RENAMEAT2 = ("{} did not hold the verified file after the rename: its content is not the verified file's; the "
                    "entry found at that name before the rename was replaced by it, which cannot be undone")
    # (the fallback rename's report states what is at the name; before the drive-save correction: "... was changed by
    # another process while it was being replaced; ... the rename replaced the entry that was there ...")
    N_VERIFIED = "{} refers to this save's verified file"
    N_OTHER = ("{} holds an entry another program made, which this save did not verify; do not use it as this save's "
               "output; this save's file was not published")
    N_NOTHING = "nothing is at {}; this save's file was not published"
    N_UNKNOWN = "{} could not be checked (unknown); it may refer to a file this save did not verify; do not use it"
    T_ORIGINAL = ("the original file (the one found at {} before the rename) is at the temporary name {}, kept, never "
                  "removed")
    T_OTHER = "an entry another program made is at the temporary name {}, kept, never removed"
    T_MINE = "this save's verified file is at the temporary name {}, which this save removes"
    T_NOTHING = "nothing is at the temporary name {}"
    T_UNKNOWN = "the temporary name {} could not be checked (unknown); whatever is there is kept"

    def setUp(self):
        super().setUp()
        self.reset()

    def reset(self):
        """The output folder emptied (it is this test's own scratch folder) and the original file written again."""
        for top, dirs, names in os.walk(self.out, topdown=False):
            for n in names:
                os.unlink(os.path.join(top, n))
            for d in dirs:
                os.rmdir(os.path.join(top, d))
        with open(self.target, "wb") as fh:
            fh.write(EARLIER)
        self.original, self.others = self.ident(self.target), {}

    @staticmethod
    def ident(path):
        st = os.lstat(path)
        return st.st_dev, st.st_ino

    def other(self, dfd, name, data):
        """Another program installs its complete file `data` at `name` in `dfd` atomically; its identity is recorded."""
        put(dfd, name, data)
        st = os.stat(name, dir_fd=dfd, follow_symlinks=False)
        self.others[data] = (st.st_dev, st.st_ino)

    def race(self, kind, before=None, after=None):
        """One ordinary save; `before(tdfd, tmp)` runs just before its rename, `after(tdfd, tmp)` just after it.
        Returns (the ReplaceInterfered raised, every rename call's flags, the temporary name's absolute path). The
        folder is reset first, so every subtest starts from the original file alone."""
        self.reset()
        real, calls, seen = P._renameat2, [], []

        def renameat2(src_dfd, src, dfd, name, flags):
            calls.append(flags)
            if len(calls) == 1:
                seen.append(os.path.join(os.readlink("/proc/self/fd/%d" % src_dfd), src))
                if before:
                    before(src_dfd, src)
            result = real(src_dfd, src, dfd, name, flags)
            if len(calls) == 1 and after:
                after(src_dfd, src)
            return result
        with mock.patch.object(P, "_renameat2", renameat2), self.assertRaises(P.ReplaceInterfered) as cm:
            self.save(kind)
        return cm.exception, calls, seen[0]

    def message(self, lead, at_name, at_tmp, tmp):
        tail = at_tmp.format(self.target, tmp) if at_tmp == self.T_ORIGINAL else at_tmp.format(tmp)
        return "{}. Afterwards: {}; {}".format(lead.format(self.target), at_name.format(self.target), tail)

    def check_others(self, where):
        """Each file another program made is at `where[data]`: the same inode, its bytes, one link (never overwritten,
        never copied, never removed)."""
        for data, path in where.items():
            self.assertEqual(self.ident(path), self.others[data])
            self.assertEqual(TP.read(path), data)
            self.assertEqual(os.lstat(path).st_nlink, 1)

    def check_original_at(self, tmp):
        """The original file stays under the temporary name: the same inode, its bytes."""
        self.assertEqual(self.ident(tmp), self.original)
        self.assertEqual(TP.read(tmp), EARLIER)

    def check_text(self, e, expected):
        text = str(e)
        self.assertEqual(text, expected)
        for word in ("restored", "undone once", "the undo"):
            self.assertNotIn(word, text)
        if e.left is not None:
            self.assertIn(P.LEFT.format(e.left), getattr(e, "__notes__", []))

    def test_a_third_writer_at_each_step_is_never_moved_back_or_removed(self):
        T = self.target
        for kind in self.WRITERS:
            with self.subTest(writer=kind, step="the name replaced between the sample and the rename"):
                e, calls, tmp = self.race(kind, before=lambda d, s: self.other(self.dfd, "t.json", W_FILE))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.assertEqual((e.published, e.restored, e.left), (True, False, tmp))
                self.assertEqual(TP.read(T), TP.document())
                self.check_others({W_FILE: tmp})
                self.check_text(e, self.message(self.ARRIVED, self.N_VERIFIED, self.T_OTHER, tmp))
                self.reset()
            with self.subTest(writer=kind, step="the temporary entry replaced before the rename"):
                e, calls, tmp = self.race(kind, before=lambda d, s: self.other(d, s, W_FILE))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.assertEqual((e.published, e.restored, e.left), (False, False, tmp))
                self.check_others({W_FILE: T})
                self.check_original_at(tmp)
                self.check_text(e, self.message(self.LATER, self.N_OTHER, self.T_ORIGINAL, tmp))
                self.reset()
            with self.subTest(writer=kind, step="the name replaced right after the rename"):
                e, calls, tmp = self.race(kind, after=lambda d, s: self.other(self.dfd, "t.json", W_FILE))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.assertEqual((e.published, e.restored, e.left), (False, False, tmp))
                self.check_others({W_FILE: T})
                self.check_original_at(tmp)
                self.check_text(e, self.message(self.LATER, self.N_OTHER, self.T_ORIGINAL, tmp))
                self.reset()
            with self.subTest(writer=kind, step="the temporary name replaced right after the rename"):
                e, calls, tmp = self.race(kind, after=lambda d, s: self.other(d, s, W_FILE))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.assertEqual((e.published, e.restored, e.left), (True, False, tmp))
                self.assertEqual(TP.read(T), TP.document())
                self.check_others({W_FILE: tmp})
                self.check_text(e, self.message(self.ARRIVED, self.N_VERIFIED, self.T_OTHER, tmp))
                self.reset()
            with self.subTest(writer=kind, step="one program before the rename and a second right after it"):
                e, calls, tmp = self.race(kind, before=lambda d, s: self.other(self.dfd, "t.json", W_FILE),
                                          after=lambda d, s: self.other(self.dfd, "t.json", Z_FILE))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.assertEqual((e.published, e.restored, e.left), (False, False, tmp))
                self.check_others({Z_FILE: T, W_FILE: tmp})
                self.check_text(e, self.message(self.LATER, self.N_OTHER, self.T_OTHER, tmp))
                self.reset()
            with self.subTest(writer=kind, step="the name removed before the rename"):
                e, calls, tmp = self.race(kind, before=lambda d, s: os.unlink(T))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.assertEqual((e.published, e.restored, e.left), (False, False, None))
                self.assertEqual(self.entries(), [])                    # this save's file removed; nothing else made
                self.check_text(e, self.message(self.NOT_RENAMED, self.N_NOTHING, self.T_MINE, tmp))
                self.reset()

    def reuse_after_the_look(self):
        """Right after the save's look at the destination: another program removes the original and makes files until
        one gets the freed inode number (ext4 gives it at once; elsewhere it may not), and puts that file at the name."""
        real_open, real_stat, done = os.open, os.stat, []

        def attack():
            done.append(1)
            os.unlink(self.target)
            for i in range(200):
                n = ".reuse-%d" % i
                fd = real_open(n, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=self.dfd)
                os.write(fd, W_FILE)
                os.close(fd)
                if real_stat(n, dir_fd=self.dfd, follow_symlinks=False).st_ino == self.original[1]:
                    os.rename(n, "t.json", src_dir_fd=self.dfd, dst_dir_fd=self.dfd)
                    return
                os.unlink(n, dir_fd=self.dfd)
            put(self.dfd, "t.json", W_FILE)

        held_look = hasattr(P, "_look")          # the identity comes from the held open (else from os.stat)

        def opened(path, flags, *a, **k):
            r = real_open(path, flags, *a, **k)
            if held_look and not done and path == "t.json" and flags & getattr(os, "O_PATH", 0):
                attack()
            return r

        def looked(path, *a, **k):
            r = real_stat(path, *a, **k)
            if not held_look and not done and path == "t.json":
                attack()
            return r
        return mock.patch.object(P.os, "open", opened), mock.patch.object(P.os, "stat", looked)

    def test_an_inode_number_reused_after_the_look_is_never_removed(self):
        for kind in self.WRITERS:
            with self.subTest(writer=kind):
                self.reset()
                a, b = self.reuse_after_the_look()
                with a, b, self.assertRaises(P.ReplaceInterfered) as cm:   # never reported as an undisturbed save
                    self.save(kind)
                e = cm.exception
                self.assertEqual((e.published, e.restored), (True, False))
                self.assertEqual(TP.read(self.target), TP.document())
                self.assertEqual(TP.read(e.left), W_FILE)                  # the other program's file: kept, reported
                self.assertTrue(str(e).startswith(self.ARRIVED.format(self.target) + ". Afterwards: "))
                self.assertIn(self.T_OTHER.format(e.left), str(e))
                self.reset()

    def test_a_failed_removal_of_the_original_after_success_is_reported(self):
        import warnings
        for kind in self.WRITERS:
            with self.subTest(writer=kind):
                self.reset()
                real_unlink, real_rename, seen = os.unlink, P._renameat2, []

                def rename(src_dfd, src, dfd, name, flags):
                    seen.append((src_dfd, src, os.path.join(os.readlink("/proc/self/fd/%d" % src_dfd), src)))
                    return real_rename(src_dfd, src, dfd, name, flags)

                def unlink(path, *a, **k):
                    if seen and path == seen[0][1] and k.get("dir_fd") == seen[0][0]:
                        raise OSError(errno.EIO, os.strerror(errno.EIO), path)
                    return real_unlink(path, *a, **k)
                with mock.patch.object(P, "_renameat2", rename), mock.patch.object(P.os, "unlink", unlink), \
                        warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    self.save(kind)                                         # published: no exception
                tmp = seen[0][2]
                self.assertEqual(TP.read(self.target), TP.document())
                self.check_original_at(tmp)                                 # kept where it is
                texts = [str(w.message) for w in caught if issubclass(w.category, RuntimeWarning)]
                self.assertEqual(texts, [self.KEPT_AFTER.format(self.target, tmp)])
                self.reset()

    def test_the_folder_case(self):
        T = self.target
        for kind in self.WRITERS:
            with self.subTest(writer=kind, step="a folder put at the name right after the rename"):
                folder = {}

                def folder_at_name(d, s):
                    os.rename(T, os.path.join(self.out, "moved-away"))
                    os.mkdir(T)
                    with open(os.path.join(T, "inside"), "wb") as fh:
                        fh.write(W_FILE)
                    folder["id"] = self.ident(T)
                e, calls, tmp = self.race(kind, after=folder_at_name)
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.assertEqual((e.published, e.restored, e.left), (False, False, tmp))
                self.assertEqual(self.ident(T), folder["id"])                          # the folder stays, untouched
                self.assertEqual(os.listdir(T), ["inside"])
                self.assertEqual(TP.read(os.path.join(T, "inside")), W_FILE)
                self.check_original_at(tmp)
                self.check_text(e, self.message(self.LATER, self.N_OTHER, self.T_ORIGINAL, tmp))
                private = os.path.dirname(tmp)                                          # both writers'
                self.assertTrue(os.path.basename(private).startswith(".sgp-stage-"))   # private folder is kept
                self.assertEqual(os.path.dirname(private), os.path.realpath(self.out))
                self.assertEqual(os.listdir(private), [os.path.basename(tmp)])
                self.assertIn("the private folder was kept: " + os.path.join(private, ""), e.__notes__)
                self.reset()
            with self.subTest(writer=kind, step="a folder put at the temporary name right after the rename"):
                folder = {}

                def folder_at_tmp(d, s):
                    os.rename(s, "moved-away", src_dir_fd=d, dst_dir_fd=self.dfd)
                    os.mkdir(s, dir_fd=d)
                    folder["id"] = self.ident(os.path.join(os.readlink("/proc/self/fd/%d" % d), s))
                e, calls, tmp = self.race(kind, after=folder_at_tmp)
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.assertEqual((e.published, e.restored, e.left), (True, False, tmp))
                self.assertEqual(TP.read(T), TP.document())
                self.assertEqual(self.ident(tmp), folder["id"])                        # kept, never removed
                self.assertEqual(os.listdir(tmp), [])
                self.assertEqual(TP.read(os.path.join(self.out, "moved-away")), EARLIER)
                self.check_text(e, self.message(self.ARRIVED, self.N_VERIFIED, self.T_OTHER, tmp))
                self.reset()

    def test_another_programs_files_are_never_overwritten_moved_or_removed(self):
        T = self.target
        for kind in self.WRITERS:
            with self.subTest(writer=kind, where="at the temporary name"):
                e, calls, tmp = self.race(kind, after=lambda d, s: self.other(d, s, W_FILE))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.check_others({W_FILE: tmp})
                self.assertEqual(TP.read(T), TP.document())
                self.assertEqual(e.left, tmp)
                self.reset()
            with self.subTest(writer=kind, where="at the temporary name and at the name"):
                def both(d, s):
                    self.other(d, s, W_FILE)
                    self.other(self.dfd, "t.json", Z_FILE)
                e, calls, tmp = self.race(kind, after=both)
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.check_others({W_FILE: tmp, Z_FILE: T})
                self.assertEqual((e.published, e.left), (False, tmp))
                self.check_text(e, self.message(self.LATER, self.N_OTHER, self.T_OTHER, tmp))
                self.reset()
            with self.subTest(writer=kind, where="at the name before the rename"):
                e, calls, tmp = self.race(kind, before=lambda d, s: self.other(self.dfd, "t.json", W_FILE))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.check_others({W_FILE: tmp})                         # displaced once, never moved back
                self.assertEqual(TP.read(T), TP.document())
                self.reset()

    def test_the_message_states_each_name_with_its_path_and_condition(self):
        T = self.target
        real_stat = os.stat
        for kind in self.WRITERS:
            with self.subTest(writer=kind, case="the destination could not be checked when sampled"):
                self.reset()
                def no_sample(path, *a, **k):
                    if path == "t.json":
                        raise OSError(errno.EIO, "injected observation failure")
                    return real_stat(path, *a, **k)
                real_open = os.open

                def no_open(path, flags, *a, **k):
                    if path == "t.json" and flags & getattr(os, "O_PATH", 0):
                        raise OSError(errno.EIO, "injected observation failure")
                    return real_open(path, flags, *a, **k)
                with mock.patch.object(P.os, "stat", no_sample), mock.patch.object(P.os, "open", no_open):
                    with self.assertRaises(P.ReplaceInterfered) as cm:
                        self.save(kind)
                e = cm.exception
                self.assertEqual((e.published, e.restored, e.left), (False, None, None))
                self.assertEqual(TP.read(T), EARLIER)
                self.assertEqual(self.entries(), ["t.json"])                  # this save's file removed
                text = str(e)
                prefix = self.UNKNOWN_BEFORE.format(T) + ". Afterwards: " + self.N_UNKNOWN.format(T) + "; "
                self.assertTrue(text.startswith(prefix), text)
                self.assertRegex(text[len(prefix):], r"^this save's verified file is at the temporary name /.+, "
                                                     r"which this save removes$")
                self.reset()
            with self.subTest(writer=kind, case="the destination could not be checked after the rename"):
                calls = []

                def after_stat(path, *a, **k):
                    if calls and path == "t.json":
                        raise OSError(errno.EIO, "injected observation failure")
                    return real_stat(path, *a, **k)
                with mock.patch.object(P.os, "stat", after_stat):
                    e, calls_seen, tmp = self.race(kind, after=lambda d, s: calls.append(1))
                self.assertEqual(calls_seen, [P.RENAME_EXCHANGE])
                self.assertEqual((e.published, e.restored, e.left), (None, None, tmp))
                self.assertEqual(TP.read(T), TP.document())
                self.check_original_at(tmp)
                self.check_text(e, self.message(self.UNKNOWN_AFTER, self.N_UNKNOWN, self.T_ORIGINAL, tmp))
                self.reset()
            with self.subTest(writer=kind, case="the temporary name could not be checked after the rename"):
                names = []

                def tmp_stat(path, *a, **k):
                    if names and path == names[0]:
                        raise OSError(errno.EIO, "injected observation failure")
                    return real_stat(path, *a, **k)
                with mock.patch.object(P.os, "stat", tmp_stat):
                    e, calls, tmp = self.race(kind, after=lambda d, s: names.append(s))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])
                self.assertEqual((e.published, e.restored, e.left), (True, False, tmp))
                self.assertEqual(TP.read(T), TP.document())
                self.check_original_at(tmp)                                   # not removed while unknown
                self.check_text(e, self.message(self.DISPLACED_UNKNOWN, self.N_VERIFIED, self.T_UNKNOWN, tmp))
                self.reset()
        with self.subTest(writer="streaming", case="no renameat2: the one os.replace, then another program's file"):
            self.reset()
            real_replace, seen = os.replace, []

            def replace(src, dst, *, src_dir_fd=None, dst_dir_fd=None):
                if src_dir_fd is not None and src.startswith("bound-"):  # the temporary name in the private folder
                    seen.append(os.path.join(os.readlink("/proc/self/fd/%d" % src_dir_fd), src))
                    real_replace(src, dst, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
                    self.other(dst_dir_fd, dst, W_FILE)                  # right after the one rename
                    return None
                return real_replace(src, dst, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
            with mock.patch.object(P, "_renameat2", side_effect=NotImplementedError("renameat2")), \
                    mock.patch.object(P.os, "replace", replace), self.assertRaises(P.ReplaceInterfered) as cm:
                self.save("streaming")
            e = cm.exception
            self.assertEqual((e.published, e.restored, e.left), (False, False, None))
            self.check_others({W_FILE: T})
            self.check_text(e, self.message(self.NO_RENAMEAT2, self.N_OTHER, self.T_NOTHING, seen[0]))
