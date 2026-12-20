# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""rc25 registered interface change T-RD32 (E-rc25-32): result_writer.write_result is private.
The old public name is gone; sgp_miner_api.save_result stays public with its v1.5 signature. No engine is loaded."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))


class WriteResultIsPrivate(unittest.TestCase):
    def test_the_old_public_name_cannot_be_imported(self):
        import result_writer
        with self.assertRaises(ImportError):
            exec("from result_writer import write_result", {})
        self.assertFalse(hasattr(result_writer, "write_result"))
        self.assertTrue(callable(result_writer._save_result))

    def test_the_public_facade_is_unchanged(self):
        import ast
        with open(os.path.join(os.path.dirname(HERE), "lib", "sgp_miner_api.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        (fn,) = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "save_result"]
        a = fn.args
        self.assertEqual([x.arg for x in a.args], ["result", "graphs", "path", "label_scheme"])
        self.assertEqual(a.kwarg.arg, "config")
        self.assertEqual(len(a.defaults), 1)


if __name__ == "__main__":
    unittest.main()
