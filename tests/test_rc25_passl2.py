# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass L (continued): document corrections only (no product behaviour changes here).
- F15: the documents state the re-enumerated attribute universe, the empty extent at min_support 1, the loaders' Python
  scheme check, the copy fallback's cleanup after an ordinary failure, and the publication interval without absolute
  claims.
- F17: the C++ test assertion messages state what the assertions observe (the frozen engine is not changed)."""
import os, re, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def text(*rel):
    with open(os.path.join(ROOT, *rel), encoding="utf-8") as fh:
        return re.sub(r"\s+", " ", fh.read())


class Documents(unittest.TestCase):
    def test_f15_statements(self):
        manual, outputs = text("docs", "MANUAL.md"), text("docs", "OUTPUTS.md")
        for phrase in ("These patterns (the attribute universe) are not read from the supplied result: the intent routes "
                       "enumerate them again from the graphs with the run's settings",
                       "with `min_support` = 1 they arise only for the empty extent (support 0), which a result can "
                       "retain.",
                       "That the label-scheme token and definition follow from the stored attributes is checked in "
                       "Python",
                       "so no published concept set is too large for `fca.load`",
                       "a failure while the copy is filled or synced removes the partly written copy (only while the "
                       "name still refers to it), but a crash during the copy can leave it",
                       # Pass N (E-rc25-41): publication by descriptor; the replacing route's residual race is
                       # documented (detected, not prevented) instead of the name-check interval
                       "residual race (detected, not prevented)",
                       "The failure is always reported; the save never reports success for a destination that is not "
                       "the checked file at the check"):
            with self.subTest(phrase=phrase[:40]):
                self.assertIn(phrase, manual)
        for gone in ("with `min_support` = 1 they cannot arise", "a very short interval in which nothing of SGP-Miner runs",
                     "each published file is complete and checked", "so every published concept set can be loaded",
                     "use the compiled helpers `label_scheme_token`", "which is not removed;",
                     "it publishes only a file that `fca.load` accepts"):
            with self.subTest(gone=gone):
                self.assertNotIn(gone, manual)
        self.assertNotIn("which is never removed by name", outputs)
        self.assertIn("the partly written copy is removed (only while the name still refers to it)", outputs)
        ram, module = text("docs", "RAM_OPTIMIZATION.md"), text("lib", "streaming_interchange.py")
        self.assertNotIn("a failed write, flush or close can leave", ram + module)
        self.assertNotIn("a failure during that copy can leave a partly written file", module)
        self.assertIn("a failure while the copy is written or synced removes the partly written copy", ram)

    def test_f17_messages(self):
        unit = text("engine", "source", "tests", "unit", "test_search_driver.cpp")
        integ = text("engine", "source", "tests", "integration", "test_pipeline_integration.cpp")
        self.assertNotIn("other parents reject", unit)
        self.assertNotIn("the other parents reject", integ)
        self.assertIn('"M: exactly ONE live record for the shared extent (the repeated report created no second record)"',
                      unit)


if __name__ == "__main__":
    unittest.main()
