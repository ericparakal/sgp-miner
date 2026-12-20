# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Private copies used by read_graph_file, load_result and fca.load: the real result or error always wins, cleanup
always runs, and a cleanup problem is reported with fixed text. Stand-ins replace the engine; it is never loaded."""
import importlib
import os, shutil, sys, tempfile, types, unittest, warnings
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_python_boundary as _iso  # noqa: E402  (stand-in isolation: the sgpminer modules are put back afterwards)
setUpModule, tearDownModule = _iso.module_isolation()
PKG = os.path.join(os.path.dirname(HERE), "engine", "source", "python")
NOTE = "a temporary private copy could not be removed"


def load_package(**native):
    for name in [m for m in sys.modules if m == "sgpminer" or m.startswith("sgpminer.")]:
        del sys.modules[name]
    fake = types.ModuleType("sgpminer._sgpminer")

    class Error(Exception):
        pass
    fake.Error, fake.TieUnresolvedError, fake.ResourceError, fake.ENGINE_VERSION = Error, type("T", (Error,), {}), type("R", (Error,), {}), "stand-in"
    for n in ("read_graph_file", "label_scheme_token", "pattern_id", "canonical_serialization", "contains_pattern",
              "find_occurrences", "load_result", "maximal_elements", "enumerate_frequent", "compute_intents", "mine",
              "save_result", "fca_save_concept_set", "fca_load_concept_set", "fca_build", "fca_concept_incidence",
              "fca_equivalence_classes", "fca_full_lattice"):
        setattr(fake, n, native.get(n, lambda *a, **k: (_ for _ in ()).throw(AssertionError("not expected"))))
    sys.modules["sgpminer._sgpminer"] = fake
    if PKG not in sys.path:
        sys.path.insert(0, PKG)
    import sgpminer
    import sgpminer.fca
    return sgpminer


VALID_TVE = b"t # 0\nv 0 1\nv 1 2\ne 0 1 3\nt # 1\nv 0 1\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.tmp = os.path.join(self.top, "tmp")
        os.mkdir(self.tmp)
        self._old = tempfile.tempdir
        tempfile.tempdir = self.tmp                   # every private folder is made here, so leftovers can be seen
        self.s = load_package()
        self.helper = lambda raw, prefix, name, call: importlib.import_module(self.s.__name__ + "._load")._private_copy(  # the one private copy (Pass A)
            name, lambda out: out.write(raw), call, prefix)

    def tearDown(self):
        tempfile.tempdir = self._old
        shutil.rmtree(self.top)                       # the test's own folder only

    def left(self):
        return os.listdir(self.tmp)


class Helper(Base):
    def test_success_returns_the_result_and_leaves_nothing(self):
        seen = {}

        def call(path):
            with open(path, "rb") as f:
                seen["bytes"] = f.read()
            seen["mode"] = oct(os.stat(path).st_mode & 0o777)
            return "the result"
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            self.assertEqual(self.helper(b"abc", "p-", "x.json", call), "the result")
        self.assertEqual(seen, {"bytes": b"abc", "mode": "0o600"})
        self.assertEqual(self.left(), [])
        self.assertEqual([str(x.message) for x in w], [])

    def test_engine_error_is_the_same_error_and_cleanup_runs(self):
        err = ValueError("engine said no")

        def call(path):
            raise err
        with self.assertRaises(ValueError) as cm:
            self.helper(b"abc", "p-", "x.json", call)
        self.assertIs(cm.exception, err)
        self.assertEqual(getattr(cm.exception, "__notes__", []), [])
        self.assertEqual(self.left(), [])

    def test_unlink_failure_on_success_is_warned_and_result_kept(self):
        with mock.patch("os.unlink", side_effect=PermissionError(13, "no")):
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                self.assertEqual(self.helper(b"abc", "p-", "x.json", lambda p: 7), 7)
        self.assertEqual([(x.category, str(x.message)) for x in w], [(RuntimeWarning, NOTE)])

    def test_rmdir_failure_on_success_is_warned_and_result_kept(self):
        with mock.patch("os.rmdir", side_effect=PermissionError(13, "no")):
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                self.assertEqual(self.helper(b"abc", "p-", "x.json", lambda p: 8), 8)
        self.assertEqual([str(x.message) for x in w], [NOTE])

    def test_cleanup_failure_on_error_keeps_the_error_and_adds_a_note(self):
        err = KeyError("real")

        def call(path):
            raise err
        with mock.patch("os.unlink", side_effect=PermissionError(13, "no")):
            with self.assertRaises(KeyError) as cm:
                self.helper(b"abc", "p-", "x.json", call)
        self.assertIs(cm.exception, err)
        self.assertEqual(cm.exception.__notes__, [NOTE])

    def test_warning_turned_into_error_does_not_replace_the_result(self):
        with mock.patch("os.rmdir", side_effect=PermissionError(13, "no")):
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                self.assertEqual(self.helper(b"abc", "p-", "x.json", lambda p: 9), 9)

    def test_fdopen_failure_closes_the_descriptor_and_cleans_up(self):
        opened = []
        real_open = os.open

        def spy(*a, **k):
            fd = real_open(*a, **k)
            opened.append(fd)
            return fd
        with mock.patch("os.open", side_effect=spy), mock.patch("os.fdopen", side_effect=OSError(5, "boom")):
            with self.assertRaises(OSError):
                self.helper(b"abc", "p-", "x.json", lambda p: self.fail("must not be called"))
        self.assertEqual(len(opened), 2)              # Pass A: the one private copy (LOADER) holds its folder too
        for fd in opened:
            with self.assertRaises(OSError):
                os.fstat(fd)                          # every descriptor is closed
        self.assertEqual(self.left(), [])

    def test_failed_create_never_unlinks(self):
        unlinked = []
        with mock.patch("os.open", side_effect=OSError(28, "full")), mock.patch("os.unlink", side_effect=lambda p: unlinked.append(p)):
            with self.assertRaises(OSError):
                self.helper(b"abc", "p-", "x.json", lambda p: self.fail("must not be called"))
        self.assertEqual(unlinked, [])
        self.assertEqual(self.left(), [])

    def test_a_link_put_in_place_of_the_copy_is_removed_but_not_followed(self):
        outside = os.path.join(self.top, "outside.txt")
        with open(outside, "wb") as f:
            f.write(b"keep")

        def call(path):
            os.unlink(path)
            os.symlink(outside, path)
            return "ok"
        self.assertEqual(self.helper(b"abc", "p-", "x.json", call), "ok")
        with open(outside, "rb") as f:
            self.assertEqual(f.read(), b"keep")
        self.assertEqual(self.left(), [])

    def test_a_link_put_in_place_of_the_private_folder_is_never_followed(self):
        other = os.path.join(self.top, "other")
        os.mkdir(other)
        keep = os.path.join(other, "x.json")
        with open(keep, "wb") as f:
            f.write(b"keep")

        def call(path):
            folder = os.path.realpath(os.path.dirname(path))          # the private folder the given path leads to
            os.rename(folder, folder + ".moved")          # the private folder is replaced by a link to another folder
            os.symlink(other, folder)
            self.moved = folder + ".moved"
            return "ok"
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            self.assertEqual(self.helper(b"abc", "p-", "x.json", call), "ok")
        self.assertTrue(os.path.exists(keep), "a file outside the private folder was removed")
        with open(keep, "rb") as f:
            self.assertEqual(f.read(), b"keep", "a file outside the private folder was removed")
        self.assertEqual(os.listdir(self.moved), [], "the private copy was not removed from its own folder")
        self.assertEqual([str(x.message) for x in w], [NOTE])          # the link is not removed: a cleanup problem
        for name in os.listdir(self.tmp):
            p = os.path.join(self.tmp, name)
            os.unlink(p) if os.path.islink(p) else os.rmdir(p)

    def test_the_cleanup_text_shows_no_path(self):
        err = RuntimeError("x")

        def call(path):
            self.path = path
            raise err
        with mock.patch("os.rmdir", side_effect=PermissionError(13, "no")):
            with self.assertRaises(RuntimeError) as cm:
                self.helper(b"abc", "p-", "x.json", call)
        for note in cm.exception.__notes__:
            self.assertNotIn(self.tmp, note)
            self.assertNotIn(os.path.dirname(self.path), note)
        self.assertEqual(cm.exception.__notes__, [NOTE])


class Routes(Base):
    def test_tve_route_valid_passes_and_leaves_nothing(self):
        want = [{"vertex_labels": ["1", "2"], "edges": [(0, 1, "3")]}, {"vertex_labels": ["1"], "edges": []}]
        s = load_package(read_graph_file=lambda p: want)
        path = os.path.join(self.top, "g.tve")
        with open(path, "wb") as f:
            f.write(VALID_TVE)
        self.assertIs(s.read_graph_file(path), want)
        self.assertEqual(self.left(), [])

    def test_tve_route_native_error_is_unchanged_and_cleanup_runs(self):
        def native(p):
            raise sys.modules["sgpminer._sgpminer"].Error("native message")
        s = load_package(read_graph_file=native)
        path = os.path.join(self.top, "g.tve")
        with open(path, "wb") as f:
            f.write(VALID_TVE)
        with self.assertRaises(s.Error) as cm:
            s.read_graph_file(path)
        self.assertEqual(str(cm.exception), "native message")
        self.assertEqual(self.left(), [])

if __name__ == "__main__":
    unittest.main()
