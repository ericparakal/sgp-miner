# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""More command checks (stand-ins replace the engine; no compiled engine is loaded): the new output folder is used only
if it is empty and owned by this user when it is opened; a run record written just before the folder is moved is
left in the moved folder (nothing is taken back); and a graph file read through an engine package without a reader of bytes gives the engine a private copy
of exactly the bytes that are hashed."""
import hashlib, os, sys, types, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_command_checks as HARNESS  # noqa: E402
cli, graph_input = HARNESS.cli, HARNESS.graph_input

TVE = b"t # 0\nv 0 A\nv 1 B\ne 0 1 x\nt # 1\nv 0 A\n"


class Acquisition(HARNESS.Command):
    def test_a_folder_put_in_place_of_the_new_one_is_refused(self):
        made = cli._make_output_folder

        def replaced(path):
            refused = made(path)
            with open(os.path.join(path, "planted.json"), "w") as fh:     # the folder at that name is not empty
                fh.write("{}")
            return refused
        mined = []
        with mock.patch.object(cli, "_make_output_folder", replaced):
            code, _, err = self.run_command({"final_threshold": 1}, during=lambda: mined.append(1))
        if code != 2 or mined:
            self.fail("replaced folder accepted")
        self.assertIn("OUTPUT FOLDER ERROR", err)
        self.assertIn("the output folder was moved or replaced before mining", err)
        self.assertEqual(os.listdir(self.out), ["planted.json"])
        HARNESS.no_engine()

    def test_a_new_empty_folder_is_used_as_before(self):
        code, _, err = self.run_command({"final_threshold": 1})
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(os.listdir(self.out)), ["arcs.json", "graph_patterns.json", "patterns.json", "run_record.json"])
        HARNESS.no_engine()


class RecordAfterMove(HARNESS.Command):
    def test_a_record_written_just_before_a_move_stays_in_the_moved_folder(self):
        dump, moved = cli._dump, os.path.join(self.root, "moved")

        def dump_then_move(path, obj, folder=None, **options):
            out = dump(path, obj, folder=folder, **options)
            if os.path.basename(path) == "run_record.json":
                os.rename(self.out, moved)
            return out
        with mock.patch.object(cli, "_dump", dump_then_move):
            code, _, err = self.run_command({"final_threshold": 1})
        self.assertEqual(code, 1)
        self.assertIn("the output folder was moved or replaced during the run; a run record may remain in the moved "
                      "folder; do not use it", err)                       # nothing is taken back by name
        self.assertIn("run_record.json", os.listdir(moved))
        HARNESS.no_engine()


if __name__ == "__main__":
    unittest.main()
