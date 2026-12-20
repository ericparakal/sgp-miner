# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Documents: the new refusals and the version 1.0 limitations kept for compatibility are stated (no engine)."""
import os, unittest

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def text(name):
    with open(os.path.join(PKG, name), encoding="utf-8") as f:
        return " ".join(f.read().split())


class Manual(unittest.TestCase):
    def test_new_refusals_are_stated(self):
        m = text("docs/MANUAL.md")
        for s in ("compute_intents and Miner.intents refuse an object universe that is not the first graphs (version 1.0)",
                  "enumerate_frequent refuses an object universe that is not the first graphs (version 1.0)",
                  "FREQUENT POPULATION ERROR", "an edge endpoint is not a whole number",
                  "the result read differently on the writer's second pass (use lists, not one-pass iterators); nothing "
                  "was written",
                  "`fca.load` refuses a concept-set file with a pattern extent member outside its object universe"):
            self.assertIn(s, m, "refusal not stated")

    def test_kept_limitations_are_stated(self):
        m = text("docs/MANUAL.md")
        for s in ("**Known limitations of version 1.0", "`str` subclass", "Dict subclasses and other iterables",
                  "`str()`", "`\"0007\"`", "doesn't check the occurrences", "`input_graph_count` 0",
                  "output-name and engine-file refusals also give it"):
            self.assertIn(s, m, "limitation not stated")

    def test_changelog(self):
        c = text("CHANGELOG.md")
        for s in ("Version 1.0 refuses object universes that are not the first graphs", "Kept for compatibility"):
            self.assertIn(s, c, "changelog entry missing")


if __name__ == "__main__":
    unittest.main()
