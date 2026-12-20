# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The command's output folder (stand-ins replace the engine; no compiled engine is loaded).

- The folder is made with mode 0700 and its (device, inode) is recorded right after it is made.
- A folder put in place of it (empty, same owner) before it is opened is refused.
- A parent folder that other users can write to, without the sticky bit, is refused before anything is made.
- A link put at the name is refused."""
import os, stat, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
import test_python_boundary as _iso  # noqa: E402
import test_command_checks as HARNESS  # noqa: E402
cli = HARNESS.cli
setUpModule, tearDownModule = _iso.module_isolation()

PARENT = "the parent folder can be written by other users; choose a parent folder that only you can write to"


class OutputFolderSafety(unittest.TestCase):
    def setUp(self):
        HARNESS.no_engine()
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = d.name
        self.addCleanup(os.chmod, self.root, 0o700)

    def test_the_folder_is_private_and_its_identity_is_recorded(self):
        path = os.path.join(self.root, "out")
        refused, identity = cli._make_output_folder(path)
        self.assertIsNone(refused)
        info = os.lstat(path)
        self.assertEqual(stat.S_IMODE(info.st_mode), 0o700)
        self.assertEqual(identity, (info.st_dev, info.st_ino))
        folder = cli._Folder(path, identity)
        self.addCleanup(folder.close)
        self.assertTrue(folder.same())

    def test_a_substitute_empty_folder_is_refused(self):
        path = os.path.join(self.root, "out")
        refused, identity = cli._make_output_folder(path)
        self.assertIsNone(refused)
        os.rename(path, os.path.join(self.root, "moved"))
        os.mkdir(path, 0o700)                                   # empty and of the same owner: only the identity differs
        with self.assertRaises(OSError):
            cli._Folder(path, identity)
        self.assertEqual(os.listdir(path), [])

    def test_a_link_at_the_name_is_refused(self):
        path = os.path.join(self.root, "out")
        refused, identity = cli._make_output_folder(path)
        self.assertIsNone(refused)
        os.rename(path, os.path.join(self.root, "moved"))
        os.symlink(os.path.join(self.root, "moved"), path)
        with self.assertRaises(OSError):
            cli._Folder(path, identity)

    def test_a_parent_writable_by_others_is_refused(self):
        for mode in (0o770, 0o707, 0o777, 0o720, 0o702):
            with self.subTest(mode=oct(mode)):
                parent = os.path.join(self.root, "p%o" % mode)
                os.mkdir(parent)
                os.chmod(parent, mode)
                self.assertEqual(cli._make_output_folder(os.path.join(parent, "out")), (PARENT, None))
                self.assertEqual(os.listdir(parent), [])
                os.chmod(parent, 0o700)

    def test_a_sticky_or_private_parent_is_accepted(self):
        for mode in (0o700, 0o755, 0o1777, 0o1770):
            with self.subTest(mode=oct(mode)):
                parent = os.path.join(self.root, "p%o" % mode)
                os.mkdir(parent)
                os.chmod(parent, mode)
                refused, identity = cli._make_output_folder(os.path.join(parent, "out"))
                self.assertIsNone(refused)
                self.assertIsNotNone(identity)
                os.chmod(parent, 0o700)

    def test_the_command_refuses_a_shared_parent_and_mines_nothing(self):
        parent = os.path.join(self.root, "shared")
        os.mkdir(parent)
        os.chmod(parent, 0o777)
        self.assertEqual(cli._make_output_folder(os.path.join(parent, "a", "out"))[0], None)   # its own new parent: private
        refused = cli._make_output_folder(os.path.join(parent, "out"))
        self.assertEqual(refused, (PARENT, None))
        self.assertFalse(os.path.lexists(os.path.join(parent, "out")))
        os.chmod(parent, 0o700)


import unittest.mock as mock  # noqa: E402
import test_new_output_folder as NOF  # noqa: E402


class Command(NOF.Base):
    def test_a_substitute_folder_stops_the_command_before_mining(self):
        made = cli._make_output_folder

        def substituted(path):
            result = made(path)
            os.rename(path, os.path.join(self.root, "moved"))
            os.mkdir(path, 0o700)                           # empty, same owner, new identity
            return result
        with mock.patch.object(cli, "_make_output_folder", substituted):
            code, _, err = self.run_command()
        self.assertEqual((code, err, self.mined), (2, NOF.REFUSED % "the output folder was moved or replaced before mining", 0))
        self.assertEqual((os.listdir(self.out), os.listdir(os.path.join(self.root, "moved"))), ([], []))

    def test_a_shared_parent_stops_the_command_before_mining(self):
        parent = os.path.join(self.root, "shared")
        os.mkdir(parent)
        os.chmod(parent, 0o777)
        self.addCleanup(os.chmod, parent, 0o700)
        self.refused(os.path.join(parent, "out"), PARENT)

    def test_a_normal_run_writes_into_a_private_folder(self):
        code, _, err = self.run_command()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(stat.S_IMODE(os.lstat(self.out).st_mode), 0o700)
        self.assertEqual(sorted(os.listdir(self.out)), NOF.DEFAULT_FILES + ["run_record.json"])


if __name__ == "__main__":
    unittest.main()
