# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The documents state the current behaviour: the bundled engine is run from a separate copy; the exit-code-2 row;
the output folder and publication; where `objects` comes from in the run record; the API version; the size limit's
look-ahead; and the checks of saved concept sets and graph files. Text only; nothing is run."""
import os, re, unittest

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROW = ("| 2 | refused before mining: refused input; a JSON input file that cannot be opened or read for parsing, or is not "
       "valid UTF-8, as covered by the JSON reader's error rules; invalid options or support; invalid object universe or "
       "scheme | none |")


def text(rel):
    with open(os.path.join(PKG, rel), encoding="utf-8") as fh:
        return re.sub(r"\s+", " ", fh.read().replace("\n> ", " "))


class Documents(unittest.TestCase):
    def test_the_bundled_engine_is_run_from_a_separate_copy(self):
        readme = text("README.md")
        self.assertIn("copy `engine/prebuilt/sgpminer/` into a separate folder and name that folder with "
                      "`SGP_MINER_ENGINE_DIR`", readme, "a separate copy")
        self.assertNotIn("name its folder with `SGP_MINER_ENGINE_DIR`", readme, "a separate copy")

    def test_the_exit_code_2_row_is_exact(self):
        with open(os.path.join(PKG, "docs", "CLI_REFERENCE.md"), encoding="utf-8") as fh:
            rows = [line.rstrip("\n") for line in fh if line.startswith("| 2 |")]
        self.assertEqual(rows, [ROW])
        self.assertIn("Exit code 2 is also given, before mining, for an output name", text("docs/CLI_REFERENCE.md"))

    def test_the_output_folder_and_publication(self):
        outputs = text("docs/OUTPUTS.md")
        self.assertNotIn("can replace a file", outputs)
        self.assertIn("published only under a new name", outputs)
        self.assertIn("the output folder was moved or replaced during the run; no run record was written", outputs)

    def test_the_record_and_module_say_where_settings_come_from(self):
        self.assertIn("`input_graph_count` and `objects` from this run's result", text("docs/RUN_RECORD.md"))
        cli = text("lib/cli.py")
        self.assertNotIn("Effective values are taken from the engine's own serialised configuration", cli)
        self.assertIn("come from this run's own `mine()` result", cli)

    def test_api_version_and_the_facade_file(self):
        install = text("INSTALL.md")
        self.assertIn("`sgp-miner-api-2`", install)
        self.assertNotIn("`sgp-miner-api-1`", install)
        self.assertNotIn("identical in both packages", text("docs/PYTHON_API.md"))

    def test_the_manual_states_the_checks(self):
        manual = text("docs/MANUAL.md")
        for phrase in ("at most one byte past the limit is decompressed",
                       "doesn't check the occurrences stored with a concept set's patterns against the graphs",
                       "gives the native reader a private copy of those bytes",
                       "'label_scheme': 'name' must be letters, digits, '_' or '-'",
                       "'support_universe' must be text",
                       "limit must be None or a positive integer"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, manual)
        self.assertNotIn("They don't cover the native `.tve` reader", manual)


if __name__ == "__main__":
    unittest.main()
