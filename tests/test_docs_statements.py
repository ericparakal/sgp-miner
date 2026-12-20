# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The documents state the version 1.0 restrictions and the real state of this package, and claim no more than the
run record shows. Text only; nothing is loaded or run."""
import os, re, unittest

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def text(*parts):
    with open(os.path.join(PKG, *parts), encoding="utf-8") as fh:
        return re.sub(r"\s+", " ", fh.read())                   # line breaks and repeated spaces don't matter


class Restrictions(unittest.TestCase):
    def test_the_non_prefix_restrictions_are_stated(self):
        manual = text("docs", "MANUAL.md")
        self.assertIn("`fca.load` refuses a concept-set file whose object universe does not start at the first graph",
                      manual, "fca.load restriction not stated")
        self.assertIn("`fca.build` and `fca.save` refuse a result whose object universe is not exactly the first "
                      "`objects` graphs", manual, "fca.build and fca.save restriction not stated")
        self.assertIn("`fca.full_lattice(population, objects, limit=0, object_universe=None)` uses objects 0 to "
                      "`objects`-1", manual, "full_lattice declaration not stated")


class Claims(unittest.TestCase):
    def test_the_run_record_is_not_called_what_the_engine_executed(self):
        record = text("docs", "RUN_RECORD.md")
        self.assertNotIn("what the **engine** executed", record, "engine-executed claim present")
        self.assertIn("It is **not** a statement of what the engine executed", record, "engine-executed claim present")
        self.assertNotIn("check what ran, with which engine", text("docs", "PIPELINE_COMPONENT.md"), "engine-executed claim present")
        self.assertNotIn("(what ran, with which engine", text("README.md"), "engine-executed claim present")
        self.assertNotIn("[engine-reported]", text("lib", "cli.py"), "engine-executed claim present")

    def test_this_copy_is_described_as_it_is(self):
        self.assertNotIn("intentionally lacks `_sgpminer*.so`", text("README.md"))
        self.assertNotIn("Option A is verified in the packaging environment", text("INSTALL.md"))
        self.assertNotIn("its C++ writer is unchanged", text("lib", "result_writer.py"))
        api = text("docs", "PYTHON_API.md")
        self.assertTrue(api.startswith("# Python API (`sgp-miner-api-2`)"))
        self.assertNotIn("Two generic graph queries are the supported Python interface", api)
        self.assertNotIn("that engine function is **not** part of the supported Python API", text("docs", "OUTPUTS.md"))
        self.assertNotIn("sgp-miner-api-1", text("lib", "sgp_miner_api.py"))
        self.assertNotIn("carried through to the output", text("lib", "graph_input.py"))



class DigestWording(unittest.TestCase):
    """E-rc25-26 (digest-claim scope P1-P6): no text presents an in-memory digest as verification of the stored file, and
    the phrase "not independently verified" is gone; ARCH §3's qualification sentence is stated."""

    def test_the_withdrawn_phrase_is_gone(self):
        for parts in (("docs", "OUTPUTS.md"), ("docs", "RUN_RECORD.md"), ("lib", "cli.py"), ("lib", "streaming_interchange.py")):
            with self.subTest(file="/".join(parts)):
                self.assertNotIn("not independently verified", text(*parts))
        self.assertNotIn("Returns the sha256 of the file on disk", text("lib", "streaming_interchange.py"))

    def test_the_per_writer_statements_are_present(self):
        for parts in (("docs", "OUTPUTS.md"), ("docs", "RUN_RECORD.md")):
            with self.subTest(file="/".join(parts)):
                t = text(*parts)
                self.assertIn("confirmed by a read of the stored file before publication", t)
                self.assertIn("the compiled writer returns no digest", t)

    FORBIDDEN = ("not independently verified", "sha256 of the file on disk", "sha-256 of the file on disk",
                 "digest of the file on disk", "writer's own digest", "writer's own count", "its bytes were not")

    def product_python_files(self):
        """Every product Python file: lib/, bin/sgp-miner, and the engine package (source and prebuilt copy); not tests."""
        out = [os.path.join(PKG, "bin", "sgp-miner")]
        for folder in (("lib",), ("engine", "source", "python", "sgpminer"), ("engine", "prebuilt", "sgpminer")):
            d = os.path.join(PKG, *folder)
            if os.path.isdir(d):
                out += [os.path.join(d, n) for n in sorted(os.listdir(d)) if n.endswith(".py")]
        return [p for p in out if os.path.isfile(p)]

    def test_no_python_docstring_comment_or_message_makes_the_claim(self):
        """E-rc25-26 extended to the API: docstrings, inline comments and string literals (messages) of every product
        Python file. An in-memory digest is never presented as verification of the stored file."""
        import io, tokenize
        files = self.product_python_files()
        self.assertGreater(len(files), 5, "the product Python files were not found")
        for path in files:
            with open(path, encoding="utf-8") as fh:
                tokens = list(tokenize.generate_tokens(io.StringIO(fh.read()).readline))
            for tok in tokens:
                if tok.type not in (tokenize.COMMENT, tokenize.STRING):
                    continue
                flat = re.sub(r"\s+", " ", tok.string).lower()
                for phrase in self.FORBIDDEN:
                    with self.subTest(file=os.path.relpath(path, PKG), line=tok.start[0], phrase=phrase):
                        self.assertNotIn(phrase, flat)

    def test_the_streaming_writer_docstring_states_the_stored_file_check(self):
        import ast
        with open(os.path.join(PKG, "lib", "streaming_interchange.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        doc = [ast.get_docstring(f) for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "save_result_streaming"]
        self.assertEqual(len(doc), 1)
        flat = re.sub(r"\s+", " ", doc[0])
        self.assertIn("Returns the SHA-256 of the bytes written", flat)
        self.assertIn("the stored file is read once", flat)

    def test_the_qualification_limit_is_stated(self):
        sentence = ("Qualification-based verification is not a guarantee of correct serialization on every future "
                    "individual save.")
        for parts in (("docs", "MANUAL.md"), ("CHANGELOG.md",)):
            with self.subTest(file="/".join(parts)):
                self.assertIn(sentence, text(*parts))


if __name__ == "__main__":
    unittest.main()
