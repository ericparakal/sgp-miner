# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The base-folder checks of tests/run_tests.py, as unit tests of its own functions. The runner is not run here and no
engine is imported: the functions `_scratch_base`, `_package_dirs`, `_inside_package`, `_make_scratch`, `_made_in` and
`_cleanup` are read from the runner's source text and run on folders made inside this test's own temporary folder.

- t31: the base is resolved once, physically. With a folder `a/link` that is a link to `b/sub` and TMPDIR set to
  `a/link/..`, the base is `b` (not `a`, which the spelling would give); the runner's folder is made in `b`, and that
  same folder is the one the cleanup removes. Relative and nonexistent bases are refused.
- t32: a base whose ancestor is any folder of the package is refused, also when it is reached through a link or through
  another folder with the same identity (device and inode, as a second mount on the same device shows it)."""
import ast
import contextlib
import io
import os
import shutil
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(HERE, "run_tests.py")
NAMES = ("_scratch_base", "_package_dirs", "_inside_package", "_make_scratch", "_made_in", "_note", "_cleanup")


def runner_functions(**names):
    """The named functions of run_tests.py, compiled from its source alone into a fresh namespace (the runner's other
    statements, which load the engine, are not run). `names` replaces globals such as `os` or SCRATCH."""
    with open(RUNNER, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), RUNNER)
    found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in NAMES]
    if sorted(n.name for n in found) != sorted(NAMES):
        raise AssertionError("run_tests.py does not define each of %r once at top level" % (NAMES,))
    space = {"os": os, "tempfile": tempfile, "shutil": shutil, "sys": sys, "__name__": "run_tests_functions"}
    space.update(names)
    exec(compile(ast.Module(body=found, type_ignores=[]), RUNNER, "exec"), space)
    return space


def key(path):
    st = os.stat(path)
    return st.st_dev, st.st_ino


class Base(unittest.TestCase):
    def setUp(self):
        self.work = os.path.realpath(tempfile.mkdtemp(prefix="runner-base-"))
        self.addCleanup(shutil.rmtree, self.work, True)

    def folder(self, *parts):
        path = os.path.join(self.work, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def link(self, target, *parts):
        path = os.path.join(self.work, *parts)
        try:
            os.symlink(target, path, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest("folder links cannot be made here: %s" % exc)
        return path


class ScratchBase(Base):
    def test_t31_the_base_is_resolved_physically_and_its_folder_is_the_one_cleaned_up(self):
        a, b = self.folder("a"), self.folder("b")
        sub = self.folder("b", "sub")
        self.link(sub, "a", "link")
        spelled = os.path.join(a, "link", "..")
        f = runner_functions()
        base = f["_scratch_base"]({"TMPDIR": spelled})
        self.assertEqual(base, b)                                   # the file system resolves the link before '..'
        self.assertNotEqual(base, os.path.abspath(spelled))         # the spelling alone would give a
        made = f["_make_scratch"](base)
        self.assertEqual(os.path.dirname(made), b)
        self.assertTrue(f["_made_in"](made, base))
        self.assertEqual(sorted(os.listdir(a)), ["link"])           # nothing was made in a
        self.assertEqual(sorted(os.listdir(b)), sorted(["sub", os.path.basename(made)]))
        g = runner_functions(SCRATCH=made, CLEANUP_FAILURES=[], CLEANUP_DONE=[])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            g["_cleanup"]()
            g["_cleanup"]()                                         # a second call does nothing
        self.assertEqual((out.getvalue(), err.getvalue()), ("cleanup: 0 failures; folder left: no\n", ""))
        self.assertFalse(os.path.lexists(made))                     # the folder made is the folder removed
        self.assertEqual(sorted(os.listdir(b)), ["sub"])
        self.assertEqual(sorted(os.listdir(a)), ["link"])

    def test_t31_relative_and_nonexistent_bases_are_refused_before_anything_is_made(self):
        f = runner_functions()
        before = sorted(os.listdir(self.work))
        for value in ("relative/folder", ".", os.path.join(self.work, "missing"), os.path.join(self.work, "missing", "..")):
            with self.subTest(value=value):
                self.assertIsNone(f["_scratch_base"]({"TMPDIR": value}))
        afile = os.path.join(self.work, "a-file")
        open(afile, "w").close()
        self.assertIsNone(f["_scratch_base"]({"TMPDIR": afile}))
        self.assertEqual(sorted(os.listdir(self.work)), sorted(before + ["a-file"]))
        if os.path.isdir("/tmp"):
            for env in ({}, {"TMPDIR": ""}):
                with self.subTest(env=env):
                    self.assertEqual(f["_scratch_base"](env), os.path.realpath("/tmp"))

    def test_t31_a_folder_made_elsewhere_is_not_taken_for_one_made_in_the_base(self):
        f = runner_functions()
        b, c = self.folder("b"), self.folder("c")
        made = tempfile.mkdtemp(dir=c)
        self.assertFalse(f["_made_in"](made, b))
        self.assertTrue(f["_made_in"](made, c))
        self.assertFalse(f["_made_in"](os.path.join(self.work, "missing", "x"), b))


class PackageFolders(Base):
    def setUp(self):
        super().setUp()
        self.pkg = self.folder("pkg")
        self.sub = self.folder("pkg", "sub")
        self.deep = self.folder("pkg", "sub", "deep")
        self.out = self.folder("out")
        open(os.path.join(self.sub, "file.txt"), "w").close()

    def test_t32_every_package_folder_is_collected(self):
        f = runner_functions()
        dirs = f["_package_dirs"](self.pkg)
        self.assertEqual(dirs, {key(self.pkg), key(self.sub), key(self.deep)})
        self.assertNotIn(key(self.out), dirs)
        with self.assertRaises(OSError):
            f["_package_dirs"](os.path.join(self.work, "missing"))

    def test_t32_a_base_inside_the_package_is_refused_also_through_a_link(self):
        f = runner_functions()
        dirs = f["_package_dirs"](self.pkg)
        inside = f["_inside_package"]
        self.assertFalse(inside(self.out, self.pkg, dirs))
        self.assertFalse(inside(self.work, self.pkg, dirs))
        for path in (self.pkg, self.sub, self.deep, os.path.join(self.sub, "not-yet-made")):
            with self.subTest(path=path):
                self.assertTrue(inside(path, self.pkg, dirs))
        alias = self.link(self.sub, "alias")
        self.assertTrue(inside(alias, self.pkg, dirs))
        self.assertTrue(inside(os.path.join(alias, "deep"), self.pkg, dirs))
        self.assertTrue(inside(os.path.join(self.work, "missing", "x"), self.pkg, dirs))   # cannot be checked: refused
        f2 = runner_functions()
        self.assertEqual(f2["_scratch_base"]({"TMPDIR": os.path.join(alias, "deep")}), self.deep)

    def test_t32_a_same_device_alias_of_a_package_subfolder_is_refused(self):
        """A second mount of pkg/sub at `mnt` (same device and inode, another path) is shown by giving the functions an
        `os` whose stat reports pkg/sub's identity for `mnt`; every other call is the real one."""
        mnt = self.folder("mnt")
        below = self.folder("mnt", "tmp")
        real_stat = os.stat

        def stat(path, *args, **kwargs):
            return real_stat(self.sub if os.path.normpath(path) == mnt else path, *args, **kwargs)

        fake = types.SimpleNamespace(path=os.path, sep=os.sep, walk=os.walk, stat=stat)
        f = runner_functions(os=fake)
        dirs = f["_package_dirs"](self.pkg)
        self.assertTrue(f["_inside_package"](below, self.pkg, dirs))
        self.assertTrue(f["_inside_package"](mnt, self.pkg, dirs))
        self.assertFalse(f["_inside_package"](self.out, self.pkg, dirs))
        # A check of the package folder's own identity only would not see it:
        self.assertFalse(f["_inside_package"](below, self.pkg, {key(self.pkg)}))


if __name__ == "__main__":
    unittest.main()
