# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Command checks: `--export-frequent-population` with an `--object-universe` that is not the
first input graphs is refused before mining. Stand-ins replace the engine (the harness of test_command_checks); no compiled engine
is loaded."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_command_checks as HARNESS  # noqa: E402

REASON = "the export with a non-prefix universe was not refused before mining"


class FrequentExport(HARNESS.Command):
    def test_a_non_prefix_universe_with_the_export_is_refused_before_mining(self):
        for universe in ("1", "1..1"):
            mined = []
            code, _, err = self.run_command({"final_threshold": 1}, "--object-universe", universe,
                                            "--export-frequent-population", during=lambda: mined.append(1))
            if code != 2 or mined or os.path.exists(self.out):
                self.fail(REASON)
            self.assertIn("FREQUENT POPULATION ERROR", err)
            self.assertIn("Nothing was mined.", err)
        HARNESS.no_engine()

    def test_first_graphs_and_runs_without_the_export_are_unchanged(self):
        for extra, files in ((("--object-universe", "0", "--export-frequent-population"), "frequent_population.json"),
                             (("--object-universe", "0,1", "--export-frequent-population"), "frequent_population.json"),
                             (("--export-frequent-population",), "frequent_population.json"),
                             (("--object-universe", "1"), "patterns.json")):
            with self.subTest(extra=extra):
                code, _, err = self.run_command({"final_threshold": 1}, *extra)
                self.assertEqual(code, 0, err)
                self.assertTrue(os.path.exists(os.path.join(self.out, files)))
                self.assertNotIn("FREQUENT POPULATION ERROR", err)
                import shutil
                shutil.rmtree(self.out)
        HARNESS.no_engine()


if __name__ == "__main__":
    unittest.main()
