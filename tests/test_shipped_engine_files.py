# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Tests: the shipped `engine/BUNDLED_ENGINE.sha256`, the check made before the engine is loaded, and the shipped engine
runtime check (`tests/check_engine_runtime.py`), each with the files as shipped (or a copy of them).

- DigestFile: the shipped digest file is one well-formed line, and its digest is the SHA-256 of the shipped engine file
  (read as bytes, never loaded). The parser accepts exactly one line (the digest, an optional file name, nothing else)
  of at most 4,096 bytes and refuses any other content, and refuses a path that is not a regular file (a link, a
  folder or a pipe) without waiting on it.
- BeforeLoading: `_engine_file` on a copy of the shipped engine folder and digest file accepts the copy as
  shipped, and refuses a damaged engine file and a changed digest file (digest message). The bundled engine is only the
  file named in the digest file: a missing file, a link (also inside the package), a folder, a pipe, a linked folder on
  the way, a file longer than the bound, a file not for this Python and an error while reading give the one fixed
  refusal (`_EngineLoadError`), and no other file is ever taken. With `SGP_MINER_ENGINE_DIR` (E1, E-rc25-15, -31) the
  file is the first entry `sgpminer/_sgpminer<suffix>` in `EXTENSION_SUFFIXES` order, and no folder is listed; an
  entry that is not a regular file (a folder, a link) gives `_EngineLoadError`; a folder it can't search (the entry
  can't be looked at, so it is not taken as absent) gives "the engine file could not be read". Nothing is loaded,
  except a non-loadable stand-in file in a child process.
- Launcher: on such a copy with a damaged engine file, or with a pipe at the digest file's path, `bin/sgp-miner
  --version` stops with exit code 2 and the digest message before the engine is imported (no import message); with a
  missing, linked, unreadable or non-loadable engine file it stops with exit code 2 and the one fixed import message,
  without a traceback; the launcher and the test runner make the check and load before their import (read from their
  text; the test runner is not run here).
- ExplicitLoad: in a child process, the bundled engine is loaded from the named file and registered as
  `sgpminer._sgpminer`, `import sgpminer` takes it from `sys.modules`, and no finder is asked for it (a recording
  finder sees no request); this loads the engine and is skipped if this system cannot load it.
- RunnerConsistency: as `tests/run_tests.py` does (it is not run), the selected engine is loaded first; the stand-in
  modules `test_command_checks` and `test_python_boundary` then pass in that same process (Linux only; skipped if this
  system cannot load the selected engine).
- VerificationScript: `RUN_ME.sh` makes the same check and load before its first import of the engine (read from its
  text); its check command, taken word for word from `RUN_ME.sh` and run alone, refuses a damaged engine file. Its
  second command (the engine version), also taken word for word and run alone, gives the version for the copy as
  shipped and refuses a damaged or non-loadable engine file with the same one-line message and no traceback.
  `RUN_ME.sh` is not run.
- SelectedEngine: test modules run on their own use the engine folder the package would use (`SGP_MINER_ENGINE_DIR`
  when it is set): shown with a stand-in folder whose package only reports that it was imported. No engine is loaded.
- RuntimeCheckRefusals: the shipped runtime check refuses a symbolic link at `sgpminer`, `sgpminer/__init__.py` or the
  engine file before loading anything: exit code 1, the failure footer, no loaded engine file and no fixed run; in the
  same child process, after the check, no `sgpminer` module is in `sys.modules`, no engine file is mapped, and a copied
  initializer that leaves a mark as its very first statement (before any import) has left none; the control shows that
  an initializer that starts and then fails at its first import leaves the mark.
- RuntimeCheckShipped: the shipped runtime check on the selected engine folder (the bundled one, or
  `SGP_MINER_ENGINE_DIR`) with `--expect` set to that engine's expected digest gives `RESULT: OK` with the engine file
  inside that folder, and the same child process shows the engine loaded and mapped (the control for the refusals);
  with another digest it gives `RESULT: FAILED` and the fixed run is not started. These two load the engine, in a child
  process; if this system cannot load the selected engine (for example the bundled engine with an older glibc or
  libstdc++), they are skipped with the loader's message.
- LinuxOnly: on another platform the tests that read `/proc/self/maps` or use `/dev/full` are skipped with the reason
  "Linux only", and `test_fixture_isolation`, which runs the stand-in modules in its own child, passes with those skips
  (shown by running them in a child process that reports another platform).
- Documents: the documents state the check before loading, the digest file's form, the runtime check's platform, the
  other-platform instructions and the bundled engine's designation as the release engine of version 1.0.0.
Every copy a test makes is given owner write permission (`u+w`) after copying, so the tests also work from a read-only
package (its modes are copied with it); only the copies are changed. Child processes use this Python with `-I -B`, a clean environment (no `SGP_MINER_ENGINE_DIR` unless a test sets it) and a
120-second limit. The runtime-check tests are Linux only."""
import errno, hashlib, importlib.machinery, json, os, re, shutil, stat, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "lib")]
import engine_file_check as K  # noqa: E402
ENGINE_NAME = "_sgpminer.cpython-312-x86_64-linux-gnu.so"
SHIPPED_FOLDER = os.path.join(ROOT, "engine", "prebuilt", "sgpminer")
SHIPPED_ENGINE = os.path.join(SHIPPED_FOLDER, ENGINE_NAME)
SHIPPED_DIGEST = os.path.join(ROOT, "engine", "BUNDLED_ENGINE.sha256")
RUNTIME_CHECK = os.path.join(HERE, "check_engine_runtime.py")
DIGEST_ERROR = "\nENGINE ERROR\n  %s\n\nNothing was mined.\n" % K.BUNDLED_MISMATCH
NOT_IMPORTED = ("sgp-miner: the engine could not be imported from the selected engine folder.\n  This Python is %s on %s. The "
                "bundled engine needs CPython 3.12 on Linux x86-64; otherwise build it from engine/source/ and set "
                "SGP_MINER_ENGINE_DIR (INSTALL.md).\n" % (sys.version.split()[0], sys.platform))
SELECTED_DIR = K._select_engine_dir(ROOT)[0]      # the engine folder the package would use (bundled, or the variable)
LINUX = sys.platform.startswith("linux")
LINUX_ONLY = "Linux only: the runtime check and these checks read /proc/self/maps"
# Run in a child: the shipped runtime check (runpy), then report from the same process which sgpminer modules are loaded
# and how many engine files are mapped.
PROBE = r'''import json, runpy, sys
check = sys.argv[1]
sys.argv = sys.argv[1:]
code = 0
try:
    runpy.run_path(check, run_name="__main__")
except SystemExit as stop:
    code = stop.code
loaded = sorted(n for n in sys.modules if n == "sgpminer" or n.startswith("sgpminer."))
with open("/proc/self/maps") as fh:
    mapped = sorted({line.split()[-1] for line in fh if "_sgpminer" in line})
print("PROBE " + json.dumps({"modules": loaded, "mapped": len(mapped)}))
sys.exit(code)
'''


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def writable(top):
    """Give the owner write permission (u+w) on a private test copy and on everything in it (links are left alone), so a
    test can change its copy also when the package itself is read-only."""
    for folder, _, files in os.walk(top):
        for path in [folder] + [os.path.join(folder, f) for f in files]:
            if not os.path.islink(path):
                os.chmod(path, stat.S_IMODE(os.lstat(path).st_mode) | stat.S_IWUSR)


def shipped_text():
    with open(SHIPPED_DIGEST, "rb") as fh:
        return fh.read().decode("ascii")


def child(args, cwd, extra=None):
    env = {"PATH": "/usr/bin:/bin", "HOME": cwd, "TMPDIR": cwd, "LC_ALL": "C.UTF-8"}
    env.update(extra or {})
    return subprocess.run([sys.executable, "-I", "-B"] + args, capture_output=True, text=True, env=env, cwd=cwd, timeout=120)


def probe(args, cwd):
    """The runtime check with these arguments in a child, and what that child had loaded and mapped afterwards."""
    r = child(["-c", PROBE, RUNTIME_CHECK] + args, cwd)
    lines = r.stdout.splitlines()
    found = json.loads(lines[-1][6:]) if lines and lines[-1].startswith("PROBE ") else None
    return r, lines[:-1] if found is not None else lines, found


def needs_this_python(case):
    if ENGINE_NAME not in ["_sgpminer" + s for s in importlib.machinery.EXTENSION_SUFFIXES]:
        case.skipTest("the shipped engine file is for CPython 3.12 on Linux x86-64")


def loadable(path, cwd):
    """(True, "") if a child process can load this engine file by its path, else (False, the loader's last line)."""
    r = child(["-c", "import importlib.util, sys; s = importlib.util.spec_from_file_location('sgpminer._sgpminer', "
                     "sys.argv[1]); importlib.util.module_from_spec(s)", path], cwd)
    return (True, "") if r.returncode == 0 else (False, (r.stderr.strip().splitlines() or [""])[-1])


def skip_unless_loadable(case, path, cwd):
    ok, last = loadable(path, cwd)
    if not ok:
        if last.startswith("ImportError"):
            case.skipTest("this system cannot load the selected engine: " + last[:300])
        case.fail("loading the selected engine failed: " + last[:300])


def oracle(folder):
    """CPython's own choice (FileFinder with the import system's loaders and suffix order) of `sgpminer._sgpminer` in
    `folder`: the file's name, or None. Nothing is loaded."""
    M = importlib.machinery
    finder = M.FileFinder(folder, (M.ExtensionFileLoader, M.EXTENSION_SUFFIXES), (M.SourceFileLoader, M.SOURCE_SUFFIXES),
                          (M.SourcelessFileLoader, M.BYTECODE_SUFFIXES))
    spec = finder.find_spec("sgpminer._sgpminer")
    return os.path.basename(spec.origin) if spec is not None and spec.origin else None


class Copy(unittest.TestCase):
    """A temporary package root with copies of the shipped launcher, lib/, digest file and engine folder."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = folder.name
        self.root = os.path.join(self.tmp, "package")
        shutil.copytree(os.path.join(ROOT, "lib"), os.path.join(self.root, "lib"))
        shutil.copytree(os.path.join(ROOT, "bin"), os.path.join(self.root, "bin"))
        shutil.copytree(SHIPPED_FOLDER, os.path.join(self.root, "engine", "prebuilt", "sgpminer"))
        shutil.copyfile(SHIPPED_DIGEST, os.path.join(self.root, "engine", "BUNDLED_ENGINE.sha256"))
        writable(self.root)
        self.engine = os.path.join(self.root, "engine", "prebuilt", "sgpminer", ENGINE_NAME)
        self.digest = os.path.join(self.root, "engine", "BUNDLED_ENGINE.sha256")

    def damage(self):
        with open(self.engine, "rb") as fh:
            data = fh.read()
        os.chmod(self.engine, 0o644)
        with open(self.engine, "wb") as fh:
            fh.write(data[:len(data) // 2])                 # a truncated copy, as an incomplete transfer leaves it
        self.assertNotEqual(sha(self.engine), sha(SHIPPED_ENGINE))

    def write_digest(self, text):
        with open(self.digest, "wb") as fh:
            fh.write(text if isinstance(text, bytes) else text.encode("ascii"))

    def not_loadable(self):
        """The engine file replaced by a file that is not ELF (no loader can load it), named in a matching digest file."""
        os.chmod(self.engine, 0o644)
        with open(self.engine, "wb") as fh:
            fh.write(b"not an engine file\n" * 64)
        self.write_digest("%s  prebuilt/sgpminer/%s\n" % (sha(self.engine), ENGINE_NAME))

    def pipe_at_digest(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("this system cannot make a named pipe")
        os.unlink(self.digest)
        os.mkfifo(self.digest)                              # nobody ever writes to it: opening it to read would wait


class DigestFile(Copy):
    def test_the_shipped_digest_file_is_one_line_for_the_shipped_engine_file(self):
        text = shipped_text()
        self.assertEqual(text.count("\n"), 1)
        self.assertTrue(text.endswith("\n"))
        self.assertIsNotNone(K._DIGEST_LINE.fullmatch(text))
        self.assertEqual(K._expected_bundled(ROOT), sha(SHIPPED_ENGINE))
        self.assertEqual(text, "%s  prebuilt/sgpminer/%s\n" % (sha(SHIPPED_ENGINE), ENGINE_NAME))

    def test_accepted_forms(self):
        d = sha(SHIPPED_ENGINE)
        for text in (shipped_text(), d, d + "\n", d + "  " + ENGINE_NAME, d + " *" + ENGINE_NAME + "\n", d + "  other_name\n"):
            with self.subTest(text=text[60:]):
                self.write_digest(text)
                self.assertEqual(K._expected_bundled(self.root), d)

    def test_every_other_content_is_refused(self):
        d = sha(SHIPPED_ENGINE)
        line = shipped_text()
        for text in ("", "\n", line + "\n", line + line, line + "extra\n", line.rstrip("\n") + " extra\n",
                     d + " " + ENGINE_NAME + "\n", d + "\t" + ENGINE_NAME + "\n", d + "   " + ENGINE_NAME + "\n",
                     d + "  \n", d + " *\n", " " + line, d.upper() + "\n", line.replace("\n", "\r\n"), d[:63] + "\n",
                     d + "0\n", d + "\n\n", "\n" + line, "#" + line, "x" * 5000):
            with self.subTest(text=text[:70]):
                self.write_digest(text)
                self.assertIsNone(K._expected_bundled(self.root))
        for data in (line.encode("ascii").replace(b"prebuilt", "prébuilt".encode("utf-8")), b"\xff" + line.encode("ascii")):
            with self.subTest(data=data[:20]):
                self.write_digest(data)
                self.assertIsNone(K._expected_bundled(self.root))

    def test_the_length_bound_is_4096_bytes_for_a_line_that_matches_the_grammar(self):
        d = sha(SHIPPED_ENGINE)
        for size, accepted in ((4096, True), (4097, False)):
            with self.subTest(size=size):
                text = d + "  " + "n" * (size - 64 - 2 - 1) + "\n"           # the right digest and a long file name
                self.assertEqual(len(text.encode("ascii")), size)
                self.assertIsNotNone(K._DIGEST_LINE.fullmatch(text))          # the grammar alone accepts both
                self.write_digest(text)
                self.assertEqual(K._expected_bundled(self.root), d if accepted else None)

    def test_a_path_that_is_not_a_regular_file_is_refused_without_waiting(self):
        d = sha(SHIPPED_ENGINE)
        good = os.path.join(self.tmp, "digest_elsewhere")
        with open(good, "w") as fh:
            fh.write(d + "\n")
        os.unlink(self.digest)
        os.symlink(good, self.digest)                                       # a link, even to a good file
        self.assertIsNone(K._expected_bundled(self.root))
        os.unlink(self.digest)
        os.mkdir(self.digest)                                               # a folder
        self.assertIsNone(K._expected_bundled(self.root))
        os.rmdir(self.digest)
        with open(self.digest, "w") as fh:
            fh.write(d + "\n")
        self.pipe_at_digest()                                               # a pipe, in a child with a time limit
        r = child(["-c", "import sys; sys.path.insert(0, sys.argv[1]); import engine_file_check as K; "
                         "print(K._expected_bundled(sys.argv[2]))", os.path.join(self.root, "lib"), self.root], self.tmp)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "None\n", ""))

    def test_a_refused_digest_file_refuses_the_bundled_engine_before_loading(self):
        needs_this_python(self)
        for text in (shipped_text() + "extra\n", shipped_text().replace("  ", " "), "", shipped_text().upper()):
            with self.subTest(text=text[60:]):
                self.write_digest(text)
                with self.assertRaises(K._EngineFileError) as ctx:
                    K._engine_file(self.root, {})[1]
                self.assertTrue(str(ctx.exception))  # wording not compared (RD v1.0 §0.2)


class BeforeLoading(Copy):
    def setUp(self):
        super().setUp()
        needs_this_python(self)
        self.folder = os.path.dirname(self.engine)

    def refused(self, message, environ=None, error=K._EngineFileError):
        with self.assertRaises(error) as ctx:
            K._engine_file(self.root, {} if environ is None else environ)[1]
        self.assertIs(type(ctx.exception), error)
        self.assertTrue(str(ctx.exception))  # wording not compared (RD v1.0 §0.2)

    def not_loaded(self):
        self.refused(K.LOAD_REFUSED, error=K._EngineLoadError)

    def variable(self):
        return {K.VARIABLE: os.path.dirname(self.folder)}       # SGP_MINER_ENGINE_DIR naming this copy's engine/prebuilt

    def test_the_copy_as_shipped_is_accepted_without_loading(self):
        before = {n for n in sys.modules if n == "sgpminer" or n.startswith("sgpminer.")}
        self.assertEqual(K._engine_file(self.root, {})[1], sha(SHIPPED_ENGINE))
        self.assertEqual({n for n in sys.modules if n == "sgpminer" or n.startswith("sgpminer.")}, before)

    def test_a_damaged_engine_file_is_refused(self):
        self.damage()
        self.refused(K.BUNDLED_MISMATCH)

    def test_a_missing_digest_file_is_refused(self):
        os.unlink(self.digest)
        self.refused(K.BUNDLED_MISMATCH)

    def test_a_linked_engine_file_is_refused_also_inside_the_package(self):
        for where in (os.path.join(self.tmp, "outside.so"), os.path.join(self.folder, "_sgpminer.copy")):
            with self.subTest(target=os.path.basename(where)):
                os.replace(self.engine, where)
                os.symlink(where, self.engine)
                self.not_loaded()
                os.unlink(self.engine)
                os.replace(where, self.engine)
        outside = os.path.join(self.tmp, "outside.so")                 # SGP_MINER_ENGINE_DIR: a link is refused (E-rc25-31)
        os.replace(self.engine, outside)
        os.symlink(outside, self.engine)
        self.refused(None, self.variable(), error=K._EngineLoadError)

    def test_a_linked_folder_on_the_way_is_refused(self):
        for rel in (("engine", "prebuilt", "sgpminer"), ("engine", "prebuilt")):
            with self.subTest(folder="/".join(rel)):
                here = os.path.join(self.root, *rel)
                moved = os.path.join(self.tmp, "elsewhere_" + rel[-1])
                os.replace(here, moved)
                os.symlink(moved, here)
                self.not_loaded()
                os.unlink(here)
                os.replace(moved, here)
        moved = os.path.join(self.tmp, "elsewhere_sgpminer")           # SGP_MINER_ENGINE_DIR: as before
        os.replace(self.folder, moved)
        os.symlink(moved, self.folder)
        self.refused(K.FILE_OUTSIDE, self.variable())

    def test_an_engine_file_that_is_not_a_regular_file_is_refused(self):
        os.unlink(self.engine)
        os.mkdir(self.engine)
        self.assertIsNone(oracle(self.folder))                              # the import would find nothing
        self.not_loaded()
        self.refused(None, self.variable(), error=K._EngineLoadError)       # the entry is chosen and refused (RD v1.1)
        os.rmdir(self.engine)
        if hasattr(os, "mkfifo"):
            os.mkfifo(self.engine)                                          # a pipe: refused, never opened
            self.not_loaded()

    def test_a_missing_engine_file_gives_the_fixed_refusal(self):
        os.unlink(self.engine)
        self.not_loaded()
        self.refused(None, self.variable(), error=K._EngineLoadError)   # SGP_MINER_ENGINE_DIR: no extension file (E-rc25-15)

    def test_the_bundled_engine_is_only_the_file_named_in_the_digest_file(self):
        later = [s for s in importlib.machinery.EXTENSION_SUFFIXES if "_sgpminer" + s != ENGINE_NAME]
        self.assertTrue(later)
        second = os.path.join(self.folder, "_sgpminer" + later[0])
        shutil.copyfile(self.engine, second)                                # a good copy under another usable name
        os.unlink(self.engine)
        os.mkdir(self.engine)                                               # a folder at the named path
        self.assertEqual(oracle(self.folder), os.path.basename(second))     # the import system would take the copy
        self.not_loaded()                                                   # the bundled route never does
        os.rmdir(self.engine)
        shutil.copyfile(second, self.engine)
        self.damage()
        self.write_digest("%s  prebuilt/sgpminer/%s\n" % (sha(SHIPPED_ENGINE), os.path.basename(second)))
        self.assertEqual(K._engine_file(self.root, {})[1], sha(SHIPPED_ENGINE))     # the named file is taken
        self.assertEqual(K._bundled_engine_file(self.root)[0], os.path.join(os.path.realpath(self.folder), os.path.basename(second)))
        d = sha(SHIPPED_ENGINE)
        for text in (d + "\n", d + "  " + ENGINE_NAME + "\n", d + "  prebuilt/sgpminer/../sgpminer/" + ENGINE_NAME + "\n",
                     d + "  prebuilt/other/" + ENGINE_NAME + "\n", d + "  /prebuilt/sgpminer/" + ENGINE_NAME + "\n",
                     d + "  prebuilt/sgpminer/sub/" + ENGINE_NAME + "\n", d + "  prebuilt/sgpminer/__init__.py\n"):
            with self.subTest(text=text[64:]):
                self.write_digest(text)
                self.refused(K.BUNDLED_MISMATCH)                            # no usable name: the digest file is refused
        other = "_sgpminer.cpython-399-x86_64-linux-gnu.so"                 # a name for another Python
        shutil.copyfile(SHIPPED_ENGINE, os.path.join(self.folder, other))
        self.write_digest("%s  prebuilt/sgpminer/%s\n" % (d, other))
        self.not_loaded()

    def test_the_engine_file_length_bound(self):
        size = os.path.getsize(SHIPPED_ENGINE)
        for bound, accepted in ((size, True), (size - 1, False)):
            with self.subTest(bound=bound), mock.patch.object(K, "_ENGINE_FILE_LIMIT", bound):
                if accepted:
                    self.assertEqual(K._engine_file(self.root, {})[1], sha(SHIPPED_ENGINE))
                else:
                    self.not_loaded()
        self.assertEqual(K._ENGINE_FILE_LIMIT, 64 << 20)

    def test_a_read_error_gives_the_fixed_refusal(self):
        real_open, real_lstat = os.open, os.lstat
        def bad_open(path, *a, **k):
            if str(path).endswith(ENGINE_NAME):
                raise OSError(errno.EIO, "injected")
            return real_open(path, *a, **k)
        def bad_lstat(path, *a, **k):
            if str(path).endswith("prebuilt"):
                raise OSError(errno.EIO, "injected")
            return real_lstat(path, *a, **k)
        for name, fake in (("open", bad_open), ("lstat", bad_lstat)):
            with self.subTest(call=name), mock.patch.object(K.os, name, fake):
                self.not_loaded()

    def test_the_engine_file_is_opened_without_waiting(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("this system cannot make a named pipe")
        os.unlink(self.engine)
        os.mkfifo(self.engine)                       # lstat is made to report a regular file: only O_NONBLOCK avoids a wait
        code = ("import os, stat, sys; sys.path.insert(0, sys.argv[1]); import engine_file_check as K\n"
                "real = os.lstat\n"
                "def lstat(p, *a, **k):\n    s = real(p, *a, **k)\n"
                "    return os.stat_result((stat.S_IFREG | 0o644,) + tuple(s)[1:]) if str(p).endswith(sys.argv[3]) else s\n"
                "K.os.lstat = lstat\n"
                "try: K._engine_file(sys.argv[2], {})[1]; print('ACCEPTED')\n"
                "except K._EngineLoadError as e: print('REFUSED', e)")
        r = subprocess.run([sys.executable, "-I", "-B", "-c", code, os.path.join(self.root, "lib"), self.root, ENGINE_NAME],
                           capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"}, cwd=self.tmp, timeout=20)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "REFUSED %s\n" % K.LOAD_REFUSED, ""))

    def test_a_file_that_cannot_be_loaded_gives_the_fixed_refusal_and_leaves_nothing(self):
        self.not_loadable()
        self.assertEqual(K._engine_file(self.root, {})[1], sha(self.engine))   # its digest matches
        code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import engine_file_check as K\n"
                "try: K._load_selected_engine(sys.argv[2], {}); print('LOADED')\n"
                "except K._EngineLoadError as e: print(json.dumps([str(e), sorted(n for n in sys.modules if 'sgpminer' in n)]))")
        r = child(["-c", code, os.path.join(self.root, "lib"), self.root], self.tmp)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, json.dumps([K.LOAD_REFUSED, []]) + "\n", ""))

    def test_the_bundled_route_never_lists_the_folder(self):
        with mock.patch("posix.listdir", side_effect=OSError(errno.EIO, "injected")):
            self.assertEqual(K._engine_file(self.root, {})[1], sha(SHIPPED_ENGINE))

    def test_with_the_variable_no_folder_is_listed(self):
        # E1 (E-rc25-15): the named entry is taken; no finder is emulated, so a listing error or a folder that can't be
        # listed (but can be searched) changes nothing.
        def outcome():
            try:
                return K._engine_file(self.root, self.variable())[1]
            except (K._EngineFileError, K._EngineLoadError) as exc:
                return type(exc)
        found = outcome()
        self.assertEqual(found, sha(self.engine) if os.path.exists(self.engine) else K._EngineLoadError)
        with mock.patch("posix.listdir", side_effect=OSError(errno.EIO, "injected")), \
                mock.patch("posix.scandir", side_effect=OSError(errno.EIO, "injected")):
            self.assertEqual(outcome(), found)
        os.chmod(self.folder, 0o311)
        self.addCleanup(os.chmod, self.folder, 0o755)
        self.assertEqual(outcome(), found)

    def test_a_folder_that_cannot_be_searched_is_refused_with_the_variable(self):
        prebuilt = os.path.dirname(self.folder)
        for folder, mode in ((self.folder, 0o000), (self.folder, 0o600), (prebuilt, 0o600)):
            with self.subTest(folder=os.path.basename(folder), mode=oct(mode)):
                os.chmod(folder, mode)
                try:
                    try:
                        os.lstat(self.engine)
                        self.skipTest("this user can look into a folder without the search permission")
                    except PermissionError:
                        pass
                    self.refused(K.FILE_UNREADABLE, self.variable())
                finally:
                    os.chmod(folder, 0o755)

    def test_an_engine_chosen_with_the_variable_is_not_compared_with_the_bundled_digest(self):
        user = os.path.join(self.tmp, "user_build")
        shutil.copytree(self.folder, os.path.join(user, "sgpminer"))
        self.write_digest("0" * 64 + "\n")
        self.assertEqual(K._engine_file(self.root, {K.VARIABLE: user})[1], sha(SHIPPED_ENGINE))

    def test_with_the_variable_only_the_extension_file_is_chosen(self):
        # E-rc25-15 (E1): with SGP_MINER_ENGINE_DIR, only <dir>/sgpminer/_sgpminer<suffix> for a suffix in
        # importlib.machinery.EXTENSION_SUFFIXES (the first that exists, in that order) is hashed and loaded with
        # ExtensionFileLoader. The import-finder emulation (_engine_file_candidate) is removed, so the v1.5 cases that
        # followed CPython's FileFinder (a folder or a dangling link at the first suffix) are no longer pinned here.
        env = self.variable()
        with open(os.path.join(self.folder, "_sgpminer.py"), "w") as fh:
            fh.write("raise SystemExit('a Python file in place of the engine')\n")
        self.assertEqual(K._engine_file(self.root, env)[1], sha(SHIPPED_ENGINE))   # the extension file is chosen
        os.unlink(self.engine)
        self.refused(None, env, error=K._EngineLoadError)   # only a pure-Python module: refused (E-rc25-15, exit 2)
        os.unlink(os.path.join(self.folder, "_sgpminer.py"))
        # E-rc25-15 clarification (RD v1.1): a folder at the first suffix is that suffix's entry: refused, no later
        # suffix tried. (Link cases, E-rc25-31: test_engine_file_check.VariableEntry.)
        later = [s for s in importlib.machinery.EXTENSION_SUFFIXES if "_sgpminer" + s != ENGINE_NAME]
        second = os.path.join(self.folder, "_sgpminer" + later[0])
        with open(SHIPPED_ENGINE, "rb") as src, open(second, "wb") as dst:
            dst.write(src.read())                                    # a real engine file at a later suffix
        os.mkdir(self.engine)
        try:
            self.refused(None, env, error=K._EngineLoadError)
        finally:
            os.rmdir(self.engine)


class Launcher(Copy):
    def test_a_damaged_engine_file_gives_the_digest_error_before_the_import(self):
        needs_this_python(self)
        self.damage()
        for args in (["--version"], ["--input", "x.json", "--validate-only"]):
            with self.subTest(args=args):
                r = child([os.path.join(self.root, "bin", "sgp-miner")] + args, self.tmp)
                self.assertEqual((r.returncode, r.stderr, r.stdout), (2, DIGEST_ERROR, ""))
                self.assertNotIn("could not be imported", r.stderr)

    def test_a_refused_digest_file_gives_the_digest_error_before_the_import(self):
        needs_this_python(self)
        self.write_digest(shipped_text() + "extra\n")
        r = child([os.path.join(self.root, "bin", "sgp-miner"), "--version"], self.tmp)
        self.assertEqual((r.returncode, r.stderr, r.stdout), (2, DIGEST_ERROR, ""))

    def test_a_pipe_at_the_digest_file_gives_the_digest_error_without_waiting(self):
        needs_this_python(self)
        self.pipe_at_digest()
        r = child([os.path.join(self.root, "bin", "sgp-miner"), "--version"], self.tmp)
        self.assertEqual((r.returncode, r.stderr, r.stdout), (2, DIGEST_ERROR, ""))

    def test_an_engine_file_that_cannot_be_used_gives_the_one_fixed_refusal(self):
        needs_this_python(self)
        os.chmod(self.engine, 0o644)
        cases = (("not loadable", self.not_loadable, None),
                 ("missing", lambda: os.unlink(self.engine), None),
                 ("a link", lambda: (os.replace(self.engine, self.engine + ".real"), os.symlink(self.engine + ".real", self.engine)), None),
                 ("a read error", lambda: None, "import os, runpy, sys, errno\nreal = os.open\n"
                  "def bad(p, *a, **k):\n    if str(p).endswith(%r): raise OSError(errno.EIO, 'injected')\n    return real(p, *a, **k)\n"
                  "os.open = bad\nsys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')" % ENGINE_NAME))
        launcher = os.path.join(self.root, "bin", "sgp-miner")
        for label, make, wrap in cases:
            with self.subTest(case=label):
                make()
                r = child((["-c", wrap, launcher] if wrap else [launcher]) + ["--version"], self.tmp)
                self.assertEqual((r.returncode, r.stderr, r.stdout), (2, NOT_IMPORTED, ""))
                for path in (self.engine, self.engine + ".real"):              # back to the copy as shipped
                    if os.path.lexists(path):
                        os.unlink(path)
                shutil.copyfile(SHIPPED_ENGINE, self.engine)
                self.write_digest(shipped_text())

    def test_the_check_comes_before_the_import_in_the_launcher_and_the_test_runner(self):
        for rel in (("bin", "sgp-miner"), ("tests", "run_tests.py")):
            with self.subTest(file="/".join(rel)):
                with open(os.path.join(ROOT, *rel), encoding="utf-8") as fh:
                    text = fh.read()
                self.assertEqual(text.count("engine_file_check._load_selected_engine(ROOT)"), 1)
                self.assertNotIn("_check_before_loading", text)
                self.assertEqual(text.count("    import sgpminer"), 1)
                self.assertLess(text.index("engine_file_check._load_selected_engine(ROOT)"), text.index("    import sgpminer"))
                self.assertLess(text.index("engine_file_check._load_selected_engine(ROOT)"), text.index("sys.path.insert(0, engine_dir)")
                                if "sys.path.insert(0, engine_dir)" in text else text.index("sys.path[:0] = [HERE, engine_dir]"))
                self.assertIn("except engine_file_check._EngineLoadError:", text)


class VerificationScript(Copy):
    CHECK = re.compile(r'if ! "\$PY" -I -B -c "([^"]*_load_selected_engine[^"]*)"')
    SECOND = re.compile(r'EV="\$\("\$PY" -I -B -c "([^"]*_load_selected_engine[^"]*)" 2>>')

    def script(self):
        with open(os.path.join(ROOT, "RUN_ME.sh"), encoding="utf-8") as fh:
            return fh.read()

    def test_the_check_comes_before_the_first_import_of_the_engine(self):
        text = "\n".join(l for l in self.script().splitlines() if not l.lstrip().startswith("#"))
        self.assertEqual(len(self.CHECK.findall(text)), 1)
        self.assertEqual(text.count("import sgpminer"), 1)
        check = self.CHECK.search(text)
        self.assertLess(check.end(), text.index("import sgpminer"))
        self.assertEqual(text[text.rindex("\n", 0, check.start()) + 1:check.start()], "")      # the script tests its result
        self.assertIn("\n    exit 2\n", text[check.end():text.index("import sgpminer")])   # a refusal stops it there
        line = text[text.rindex("\n", 0, text.index("import sgpminer")):text.index("import sgpminer")]
        self.assertIn("K._load_selected_engine(os.getcwd(), {})", line)                   # the import line loads it the same way
        self.assertNotIn("_check_before_loading", text)

    def test_its_check_command_refuses_a_damaged_engine_file(self):
        needs_this_python(self)
        code = self.CHECK.search(self.script()).group(1)
        r = child(["-c", code], self.root)
        self.assertEqual(r.returncode, 0, r.stderr[-600:])
        self.damage()
        r = child(["-c", code], self.root)
        self.assertEqual((r.returncode, r.stderr, r.stdout), (1, "ENGINE ERROR: %s\n" % K.BUNDLED_MISMATCH, ""))
        self.not_loadable()
        r = child(["-c", code], self.root)
        self.assertEqual((r.returncode, r.stderr, r.stdout), (1, "ENGINE ERROR: %s\n" % K.LOAD_REFUSED, ""))
        self.assertFalse(os.path.exists(os.path.join(self.root, "lib", "__pycache__")))

    def test_its_second_command_refuses_without_a_traceback(self):
        needs_this_python(self)
        found = self.SECOND.findall(self.script())
        self.assertEqual(len(found), 1)
        code = found[0]
        r = child(["-c", code], self.root)
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stderr[-600:])
        self.assertTrue(r.stdout.strip())                                   # the engine version
        self.damage()
        r = child(["-c", code], self.root)
        self.assertEqual((r.returncode, r.stderr, r.stdout), (1, "ENGINE ERROR: %s\n" % K.BUNDLED_MISMATCH, ""))
        self.not_loadable()
        r = child(["-c", code], self.root)
        self.assertEqual((r.returncode, r.stderr, r.stdout), (1, "ENGINE ERROR: %s\n" % K.LOAD_REFUSED, ""))
        self.assertFalse(os.path.exists(os.path.join(self.root, "lib", "__pycache__")))


class ExplicitLoad(unittest.TestCase):
    """The bundled engine loaded as the launcher loads it, in a child process (this loads the engine)."""
    CODE = r'''import json, sys
asked = []
class Recorder:
    def find_spec(self, name, path=None, target=None):
        asked.append(name)
        return None
sys.meta_path.insert(0, Recorder())
hooks = list(sys.path_hooks)
def hook(entry):
    for h in hooks:
        try:
            finder = h(entry)
        except ImportError:
            continue
        class Wrapped:
            def find_spec(self, name, target=None):
                asked.append(name)
                return finder.find_spec(name, target)
            def invalidate_caches(self):
                return finder.invalidate_caches()
        return Wrapped()
    raise ImportError(entry)
sys.path_hooks[:] = [hook]
sys.path_importer_cache.clear()
sys.path.insert(0, sys.argv[1] + "/lib")
import engine_file_check as K
digest = K._load_selected_engine(sys.argv[1], {})
engine = sys.modules[K.MODULE]
sys.path.insert(0, sys.argv[1] + "/engine/prebuilt")
import sgpminer
mapped = K._mapped_engine_files()            # the sealed copy that is mapped, by the path it was checked at
print("RESULT " + json.dumps({"digest": digest, "file": engine.__file__, "origin": engine.__spec__.origin,
      "same": sgpminer._sgpminer is engine and sys.modules[K.MODULE] is engine, "asked": asked, "mapped": mapped,
      "version": sgpminer.ENGINE_VERSION, "check": K._check_loaded_engine(sys.argv[1], environ={})}))
'''

    def test_the_named_file_is_loaded_by_its_path_and_no_finder_is_asked(self):
        if not LINUX:
            self.skipTest(LINUX_ONLY)
        needs_this_python(self)
        with tempfile.TemporaryDirectory() as tmp:
            skip_unless_loadable(self, SHIPPED_ENGINE, tmp)
            r = child(["-c", self.CODE, ROOT], tmp)
        lines = [l for l in r.stdout.splitlines() if l.startswith("RESULT ")]
        self.assertEqual((r.returncode, len(lines)), (0, 1), r.stderr[-800:])
        out = json.loads(lines[0][7:])
        named = os.path.join(os.path.realpath(ROOT), "engine", "prebuilt", "sgpminer", ENGINE_NAME)
        self.assertEqual((out["file"], out["origin"]), (named, named))
        self.assertEqual(out["digest"], shipped_text().split("  ")[0])
        self.assertTrue(out["same"])
        self.assertNotIn(K.MODULE, out["asked"])                           # no finder was asked for the engine
        self.assertIn("sgpminer", out["asked"])                            # the control: the recorder sees requests
        self.assertEqual(out["mapped"], [named])
        self.assertEqual(out["check"], {"sha256": out["digest"], "authorised_match": K.MATCHED})


class RunnerConsistency(unittest.TestCase):
    """As tests/run_tests.py does before it finds the tests (it is not run here): the selected engine is loaded, then the
    stand-in modules run in that same process and must pass."""
    CODE = r'''import os, sys, unittest
sys.dont_write_bytecode = True
root = sys.argv[1]
sys.path.insert(0, os.path.join(root, "lib"))
import engine_file_check as K
engine_dir, _ = K._select_engine_dir(root)
K._load_selected_engine(root)
sys.path[:0] = [os.path.join(root, "tests"), engine_dir]
import sgpminer
with open("/proc/self/maps") as fh:
    print("MAPPED", sum(1 for line in fh if "_sgpminer.cpython" in line) > 0)
for name in ("test_command_checks", "test_python_boundary"):
    from _selection import admit
    suite = unittest.defaultTestLoader.loadTestsFromName(name)
    r = unittest.TextTestRunner(stream=open(os.devnull, "w")).run(admit(suite))
    print("MODULE", name, r.testsRun, len(r.failures) + len(r.errors), len(r.skipped))
'''

    def test_the_stand_in_modules_pass_after_the_runner_has_loaded_the_engine(self):
        if not LINUX:
            self.skipTest(LINUX_ONLY)
        engine = os.path.join(SELECTED_DIR, "sgpminer", "_sgpminer" + importlib.machinery.EXTENSION_SUFFIXES[0])
        if not os.path.isfile(engine):
            self.skipTest("no engine file for this Python in the selected engine folder")
        extra = {K.VARIABLE: os.environ[K.VARIABLE]} if os.environ.get(K.VARIABLE) else {}
        with tempfile.TemporaryDirectory() as tmp:
            skip_unless_loadable(self, engine, tmp)
            r = child(["-c", self.CODE, ROOT], tmp, extra)
        lines = r.stdout.splitlines()
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertIn("MAPPED True", lines)                                # the engine was loaded first, as the runner does
        modules = [l.split() for l in lines if l.startswith("MODULE ")]
        self.assertEqual([m[1] for m in modules], ["test_command_checks", "test_python_boundary"])
        for m in modules:
            with self.subTest(module=m[1]):
                self.assertGreater(int(m[2]), 0)
                self.assertEqual((int(m[3]), int(m[4])), (0, 0), r.stdout[-800:])


class SelectedEngine(unittest.TestCase):
    @staticmethod
    def engine_header(path):
        """The top-level statements of a test module before its first top-level `import sgpminer`, as source text, if
        that part chooses the engine folder (_select_engine_dir) and holds only a docstring, imports, assignments and
        sys.path.insert calls; else None. Nothing of the module after it (no test class, no test) is included."""
        import ast
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        lines = text.splitlines(keepends=True)
        for node in ast.parse(text).body:
            if isinstance(node, ast.Import) and [a.name for a in node.names] == ["sgpminer"]:
                header = "".join(lines[:node.lineno - 1])
                return header if "_select_engine_dir(PKG)[0]" in header else None
            plain = isinstance(node, (ast.Import, ast.ImportFrom, ast.Assign)) or isinstance(node, ast.Expr) and (
                isinstance(node.value, ast.Constant) or
                isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "sys.path.insert")
            if not plain:
                return None
        return None

    def test_isolated_test_modules_use_the_selected_engine_folder(self):
        """A test module run on its own imports the engine from the selected folder (SGP_MINER_ENGINE_DIR here): the
        module's own lines up to its `import sgpminer` run in a child, under a neutral module name, as the module's
        own file (its __file__), followed by that import. No test module is imported and no test is loaded."""
        names = sorted(n for n in os.listdir(HERE) if n.endswith(".py") and self.engine_header(os.path.join(HERE, n)))
        self.assertGreaterEqual(len(names), 2, names)
        with tempfile.TemporaryDirectory() as tmp:
            stand_in = os.path.join(tmp, "stand_in", "sgpminer")
            os.makedirs(stand_in)
            with open(os.path.join(stand_in, "__init__.py"), "w") as fh:
                fh.write("raise ImportError('STAND-IN ENGINE FOLDER IMPORTED')\n")
            for at, name in enumerate(names):
                with self.subTest(module=name):
                    neutral = os.path.join(tmp, "neutral_%d" % at)
                    os.makedirs(neutral)
                    with open(os.path.join(neutral, "isolated_header.py"), "w", encoding="utf-8") as fh:
                        fh.write("__file__ = %r\n" % os.path.join(HERE, name) + self.engine_header(os.path.join(HERE, name))
                                 + "import sgpminer\n")
                    r = child(["-c", "import sys; sys.path.insert(0, sys.argv[1]); import isolated_header", neutral], tmp,
                              {K.VARIABLE: os.path.dirname(stand_in)})
                    self.assertEqual(r.returncode, 1)
                    self.assertIn("ImportError: STAND-IN ENGINE FOLDER IMPORTED", r.stderr)


class RuntimeCheckRefusals(unittest.TestCase):
    def setUp(self):
        if not LINUX:
            self.skipTest(LINUX_ONLY)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = folder.name
        self.real = os.path.join(self.tmp, "real")                      # a copy of the shipped engine folder
        shutil.copytree(SHIPPED_FOLDER, os.path.join(self.real, "sgpminer"))
        writable(self.real)
        self.mark = os.path.join(self.tmp, "initializer_ran")
        init = os.path.join(self.real, "sgpminer", "__init__.py")
        with open(init, encoding="utf-8") as fh:
            text = fh.read()
        with open(init, "w", encoding="utf-8") as fh:                    # the mark is its very first statement,
            fh.write("open(%r, 'w').close()\n" % self.mark + text)         # before any import
        self.chosen = os.path.join(self.tmp, "chosen")

    def refused(self, reason):
        r, lines, found = probe([self.chosen], self.tmp)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(lines[-1], "RESULT: FAILED")
        self.assertEqual(lines[-2], "FAILED: " + reason)
        for started in ("engine file:", "engine sha256:", "loaded libstdc++", "mined", "IMPORT FAILED"):
            self.assertFalse(any(l.startswith(started) for l in lines), started)
        self.assertEqual(r.stderr, "")
        self.assertEqual(found, {"modules": [], "mapped": 0})            # nothing was loaded or mapped in that process
        self.assertFalse(os.path.exists(self.mark))                      # the initializer never ran

    def test_the_mark_shows_an_initializer_that_starts_and_then_fails(self):
        control = os.path.join(self.tmp, "control")                      # the control: the engine file is not loadable,
        shutil.copytree(os.path.join(self.real, "sgpminer"), os.path.join(control, "sgpminer"))   # so the import fails
        engine = os.path.join(control, "sgpminer", "_sgpminer" + importlib.machinery.EXTENSION_SUFFIXES[0])
        if os.path.exists(engine):
            os.chmod(engine, 0o644)
        with open(engine, "wb") as fh:
            fh.write(b"not an engine file\n")
        with open(os.path.join(control, "sgpminer", "__init__.py"), encoding="utf-8") as fh:
            self.assertEqual(fh.readline(), "open(%r, 'w').close()\n" % self.mark)
        r = child(["-c", "import sys; sys.path.insert(0, sys.argv[1]); import sgpminer", control], self.tmp)
        self.assertEqual(r.returncode, 1)
        self.assertIn("ImportError", r.stderr)
        self.assertTrue(os.path.exists(self.mark))                       # it started, then failed: the mark is there

    def test_a_linked_package_folder_is_refused_before_loading(self):
        os.makedirs(self.chosen)
        os.symlink(os.path.join(self.real, "sgpminer"), os.path.join(self.chosen, "sgpminer"))
        self.refused("a symbolic link is not accepted: sgpminer; nothing was loaded")

    def test_a_linked_initializer_is_refused_before_loading(self):
        shutil.copytree(os.path.join(self.real, "sgpminer"), os.path.join(self.chosen, "sgpminer"))
        init = os.path.join(self.chosen, "sgpminer", "__init__.py")
        os.unlink(init)
        os.symlink(os.path.join(self.real, "sgpminer", "__init__.py"), init)
        self.refused("a symbolic link is not accepted: sgpminer/__init__.py; nothing was loaded")

    def test_a_linked_engine_file_is_refused_before_loading(self):
        needs_this_python(self)
        shutil.copytree(os.path.join(self.real, "sgpminer"), os.path.join(self.chosen, "sgpminer"))
        engine = os.path.join(self.chosen, "sgpminer", ENGINE_NAME)
        os.unlink(engine)
        os.symlink(os.path.join(self.real, "sgpminer", ENGINE_NAME), engine)
        self.refused("a symbolic link is not accepted: sgpminer/%s; nothing was loaded" % ENGINE_NAME)


class RuntimeCheckShipped(unittest.TestCase):
    """The shipped runtime check with the selected engine folder (the engine is loaded, in a child process)."""
    loads = None                                                        # (True, "") or (False, the loader's message)

    def setUp(self):
        if not LINUX:
            self.skipTest(LINUX_ONLY)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = folder.name
        self.engine = os.path.join(SELECTED_DIR, "sgpminer", "_sgpminer" + importlib.machinery.EXTENSION_SUFFIXES[0])
        if not os.path.isfile(self.engine):
            self.skipTest("no engine file for this Python in the selected engine folder")
        if RuntimeCheckShipped.loads is None:
            r = child(["-c", "import importlib.util, sys; s = importlib.util.spec_from_file_location('sgpminer._sgpminer', "
                             "sys.argv[1]); importlib.util.module_from_spec(s)", self.engine], self.tmp)
            last = (r.stderr.strip().splitlines() or [""])[-1]
            RuntimeCheckShipped.loads = (r.returncode == 0, "" if r.returncode == 0 else last)
        if not RuntimeCheckShipped.loads[0]:
            if RuntimeCheckShipped.loads[1].startswith("ImportError"):
                self.skipTest("this system cannot load the selected engine: " + RuntimeCheckShipped.loads[1][:300])
            self.fail("loading the selected engine failed: " + RuntimeCheckShipped.loads[1][:300])

    def expected(self):
        if os.path.realpath(SELECTED_DIR) == os.path.realpath(os.path.join(ROOT, "engine", "prebuilt")):
            return shipped_text().split("  ")[0]                          # the bundled engine: the shipped digest file
        return sha(self.engine)                                           # an engine named by SGP_MINER_ENGINE_DIR

    def test_the_expected_digest_is_matched_by_the_shipped_runtime_check(self):
        expected = self.expected()
        r, lines, found = probe([SELECTED_DIR, "--expect", expected], self.tmp)
        self.assertEqual((r.returncode, lines[-1]), (0, "RESULT: OK"), r.stdout[-800:])
        self.assertIn("engine file: %s (in the engine folder and the only one mapped)" % os.path.realpath(self.engine), lines)
        self.assertIn("engine sha256: " + expected, lines)
        self.assertIn("expected sha256: matched", lines)
        self.assertEqual(len([l for l in lines if l.startswith("mined generic_40.json:")]), 1)
        self.assertIn("sgpminer._sgpminer", found["modules"])              # the control: a load is seen by the probe
        self.assertEqual(found["mapped"], 1)

    def test_another_digest_withholds_the_fixed_run(self):
        r, lines, found = probe([SELECTED_DIR, "--expect", "0" * 64], self.tmp)
        self.assertEqual((r.returncode, lines[-1]), (1, "RESULT: FAILED"))
        self.assertIn("expected sha256: DIFFERENT", lines)
        self.assertTrue(lines[-2].startswith("FAILED: ") and lines[-2].endswith("the fixed run was not started"), lines[-2])
        self.assertFalse(any(l.startswith("mined") for l in lines))
        self.assertEqual(found, {"modules": [], "mapped": 0})            # compared before anything is loaded


class LinuxOnly(unittest.TestCase):
    """Stand-in modules in a child process that reports another platform: their Linux-only checks are skipped with the
    reason, and nothing opens /proc/self/maps or /dev/full (an audit hook refuses it). No engine is loaded."""
    CODE = r'''import json, sys, unittest
sys.platform = "darwin"
def hook(event, args):
    if event == "open" and isinstance(args[0], str) and args[0] in ("/proc/self/maps", "/dev/full"):
        raise RuntimeError("opened " + args[0])
sys.addaudithook(hook)
sys.path.insert(0, sys.argv[1])
from _selection import admit
suite = unittest.defaultTestLoader.loadTestsFromNames(sys.argv[2:])
suite = admit(suite)
result = unittest.TextTestRunner(verbosity=0, stream=sys.stdout).run(suite)
print("RAN", result.testsRun, "SKIPPED", len(result.skipped), "FAILED", len(result.failures) + len(result.errors))
print("REASONS " + json.dumps(sorted({reason for _, reason in result.skipped})))
'''

    def test_the_tests_that_need_linux_are_skipped_elsewhere_with_the_reason(self):
        names = ["test_python_boundary.Endpoints", "test_command_checks.Publication",
                 "test_shipped_engine_files.RuntimeCheckRefusals", "test_shipped_engine_files.RuntimeCheckShipped"]
        with tempfile.TemporaryDirectory() as tmp:
            r = child(["-c", self.CODE, HERE] + names, tmp)
        lines = r.stdout.splitlines()
        counts = [l for l in lines if l.startswith("RAN ")]
        self.assertEqual(len(counts), 1, r.stdout[-800:] + r.stderr[-800:])
        ran, skipped, failed = (int(x) for x in counts[0].split()[1::2])
        self.assertEqual((failed, skipped), (0, ran), r.stdout[-800:] + r.stderr[-800:])
        self.assertGreater(ran, 0)
        reasons = json.loads(lines[-1][len("REASONS "):])
        self.assertTrue(reasons and all(x.startswith("Linux only") for x in reasons), reasons)
        self.assertNotIn("opened /", r.stdout + r.stderr)

    def test_the_fixture_isolation_test_passes_elsewhere_with_those_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = child(["-c", self.CODE, HERE, "test_fixture_isolation"], tmp)
        counts = [l for l in r.stdout.splitlines() if l.startswith("RAN ")]
        self.assertEqual(len(counts), 1, r.stdout[-800:] + r.stderr[-800:])
        self.assertEqual(tuple(int(x) for x in counts[0].split()[1::2]), (1, 0, 0), r.stdout[-1500:] + r.stderr[-800:])
        self.assertNotIn("opened /", r.stdout + r.stderr)

    def test_the_linux_only_checks_are_written_to_skip_elsewhere(self):
        for rel, text in ((("tests", "test_native_controls.py"), 'self.skipTest("Linux only: '),
                          (("tests", "test_command_checks.py"), 'raise unittest.SkipTest("Linux only: '),
                          (("tests", "test_python_boundary.py"), 'raise unittest.SkipTest("Linux only: ')):
            with self.subTest(file="/".join(rel)):
                with open(os.path.join(ROOT, *rel), encoding="utf-8") as fh:
                    self.assertIn(text, fh.read())


class Documents(unittest.TestCase):
    @staticmethod
    def text(*rel):
        with open(os.path.join(ROOT, *rel), encoding="utf-8") as fh:
            return re.sub(r"\s+", " ", fh.read().replace("\n> ", " "))

    def test_the_check_before_loading_and_the_digest_file_form_are_stated(self):
        install, cli_ref, changes = self.text("INSTALL.md"), self.text("docs", "CLI_REFERENCE.md"), self.text("CHANGELOG.md")
        self.assertIn("Before it loads the engine, for every use of the command (also `--version` and `--help`), the command "
                      "checks the bundled engine file against `engine/BUNDLED_ENGINE.sha256`.", install)
        self.assertIn("That file must be a regular file of at most 4,096 bytes holding exactly one line: the SHA-256 as 64 "
                      "lower-case hexadecimal digits, optionally followed by two spaces (or a space and `*`) and a file "
                      "name, with an optional final newline. For the bundled engine the file name is required: it names "
                      "the one engine file, relative to `engine/` (`prebuilt/sgpminer/_sgpminer.cpython-312-x86_64-linux-gnu.so`), "
                      "and that file is checked and then loaded from a sealed in-memory copy of the bytes that were checked, "
                      "never by its path (this needs Linux with `/proc` mounted and in-memory files with seals; otherwise "
                      "nothing is loaded and the command stops with exit code 2); nothing searches for another file.", install)
        self.assertIn("it stops with exit code 2 and the message that the engine could not be imported", install)
        self.assertIn("it is checked and then loaded from a sealed in-memory copy of the bytes that were checked, never by "
                      "its path (this needs Linux with `/proc` mounted and in-memory files with seals; otherwise nothing is "
                      "loaded and the command stops with exit code 2), and nothing searches for another file", cli_ref)
        self.assertNotIn("loaded by its path", install + cli_ref)          # the superseded statement is gone
        self.assertNotIn("the file name is not used", install + cli_ref)
        self.assertIn("`tests/run_tests.py` makes the same check before it loads the engine", install)
        self.assertIn("Before the engine is imported, for every use of the command (also `--version` and `--help`)", cli_ref)
        self.assertIn("The digest file must be a regular file of at most 4,096 bytes holding exactly one line", cli_ref)
        self.assertIn("The digest file must be exactly one line", changes)

    def test_the_runtime_check_is_linux_only_and_option_b_names_what_to_run_elsewhere(self):
        install = self.text("INSTALL.md")
        self.assertIn("The engine runtime check (`tests/check_engine_runtime.py`) runs on Linux only, because it reads "
                      "`/proc/self/maps`. On another platform, leave out that line and run exactly these two commands "
                      "instead, in the package folder with `SGP_MINER_ENGINE_DIR` set as above: `python3 tests/run_tests.py` "
                      "and `bin/sgp-miner --input tests/data/generic_40.json --min-support 3 --delta 2 --output "
                      "/tmp/sgp_check_source`.", install)
        self.assertIn("# Linux only: which engine file and libraries this Python loads", install)
        self.assertIn("Linux only", self.text("tests", "check_engine_runtime.py"))

    def test_the_run_path_paragraph_names_both_entries_and_the_loader_order(self):
        install = self.text("INSTALL.md")
        self.assertIn("records it as `RPATH` or `RUNPATH`", install)
        self.assertIn("`tests/check_engine_runtime.py` shows the files actually loaded", install)
        self.assertIn("On Linux with glibc (the bundled engine's platform), for a library named by its name:", install)
        self.assertIn("Other platforms and C libraries differ (macOS, for example, uses its own loader, dyld, with other "
                      "rules)", install)
        self.assertIn("if it satisfies the lookup", install)
        self.assertNotIn("records an RPATH and loads that toolchain's libstdc++", install)

    def test_the_bundled_engine_designation_is_stated(self):
        for rel in (("README.md",), ("INSTALL.md",), ("CHANGELOG.md",), ("docs", "CLI_REFERENCE.md")):
            with self.subTest(file="/".join(rel)):
                text = " ".join(self.text(*rel).replace(">", " ").split())
                self.assertIn("the designated release engine of version 1.0.0 (decided on 4 December 2026)", text)
                self.assertNotIn("pending its formal designation", text)
                self.assertNotIn("version 1.0.0 is pending", text)
        for rel in (("README.md",), ("INSTALL.md",), ("CHANGELOG.md",), ("docs", "CLI_REFERENCE.md")):
            with self.subTest(file="/".join(rel)):
                self.assertNotIn("authorised SHA-256", self.text(*rel))
                self.assertNotIn("the bundled engine is authorised", self.text(*rel))

    def test_the_bundled_default_agrees_with_the_launcher(self):
        readme = self.text("README.md")
        self.assertIn("so the command uses the bundled engine by default (recorded as `matched`)", readme)
        self.assertEqual(K._select_engine_dir(ROOT, {}), (os.path.join(ROOT, "engine", "prebuilt"), K.BUNDLED_LABEL))
        self.assertEqual(K._expected_bundled(ROOT), sha(SHIPPED_ENGINE))

    def test_the_golden_default_row_is_the_required_row(self):
        with open(os.path.join(ROOT, "engine", "source", "tests", "golden", "README.md"), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        self.assertEqual(lines[2], "| Settings | Core references | Extended references |")
        self.assertEqual(lines[4], "| default | — | 6 synthetic datasets (general labelled/tree/ring/symmetric) |")


if __name__ == "__main__":
    unittest.main()
