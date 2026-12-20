# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""`sgpminer.read_graph_file` reads a .tve file once, gives the native reader a private copy of the same bytes,
and refuses a result whose record counts don't match the bytes. Stand-ins replace the native reader; the real engine
is never loaded here."""
import os, sys, tempfile, types, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_python_boundary as _iso  # noqa: E402  (stand-in isolation: the sgpminer modules are put back afterwards)
setUpModule, tearDownModule = _iso.module_isolation()
PKG = os.path.join(os.path.dirname(HERE), "engine", "source", "python")


def load_package(native_reader):
    """Imports the package with a stand-in `_sgpminer` module, so the engine is never loaded."""
    for name in [m for m in sys.modules if m == "sgpminer" or m.startswith("sgpminer.")]:
        del sys.modules[name]
    fake = types.ModuleType("sgpminer._sgpminer")

    class Error(Exception):
        pass
    fake.Error, fake.TieUnresolvedError, fake.ResourceError, fake.ENGINE_VERSION = Error, type("T", (Error,), {}), type("R", (Error,), {}), "stand-in"
    for n in ("label_scheme_token", "pattern_id", "canonical_serialization", "contains_pattern", "find_occurrences",
              "load_result", "maximal_elements", "enumerate_frequent", "compute_intents", "mine", "save_result",
              "fca_save_concept_set", "fca_load_concept_set", "fca_build", "fca_concept_incidence",
              "fca_equivalence_classes", "fca_full_lattice"):
        setattr(fake, n, lambda *a, **k: (_ for _ in ()).throw(AssertionError("not expected")))
    fake.read_graph_file = native_reader
    sys.modules["sgpminer._sgpminer"] = fake
    sys.path.insert(0, PKG)
    import sgpminer
    return sgpminer


VALID = b"t # 0\nv 0 1\nv 1 2\ne 0 1 3\nt # 1\nv 0 1\n"


def full_result(path):
    return [{"vertex_labels": ["1", "2"], "edges": [(0, 1, "3")]}, {"vertex_labels": ["1"], "edges": []}]


class ReadGraphFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "g.tve")
        with open(self.path, "wb") as f:
            f.write(VALID)
        self.seen = []

    def native(self, result_for):
        def reader(path):
            self.seen.append(path)
            with open(path, "rb") as f:
                self.copy_bytes = f.read()
            return result_for(path)
        return reader

    def test_valid_file_passes_through_unchanged(self):
        want = full_result(None)
        s = load_package(self.native(lambda p: want))
        self.assertIs(s.read_graph_file(self.path), want)

    def test_native_reader_gets_a_private_copy_of_the_same_bytes(self):
        s = load_package(self.native(full_result))
        s.read_graph_file(self.path)
        self.assertNotEqual(self.seen[0], self.path)
        self.assertEqual(self.copy_bytes, VALID)
        self.assertFalse(os.path.exists(self.seen[0]))
        self.assertFalse(os.path.exists(os.path.dirname(self.seen[0])))

    def test_fewer_graphs_are_refused(self):
        s = load_package(self.native(lambda p: full_result(p)[:1]))
        with self.assertRaises(s.Error) as cm:
            s.read_graph_file(self.path)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_fewer_vertices_are_refused(self):
        s = load_package(self.native(lambda p: [{"vertex_labels": ["1"], "edges": []}, full_result(p)[1]]))
        with self.assertRaises(s.Error):
            s.read_graph_file(self.path)

    def test_fewer_edges_are_refused(self):
        s = load_package(self.native(lambda p: [{"vertex_labels": ["1", "2"], "edges": []}, full_result(p)[1]]))
        with self.assertRaises(s.Error):
            s.read_graph_file(self.path)

    def test_an_unreadable_path_is_refused_with_the_existing_text(self):
        s = load_package(self.native(full_result))
        with self.assertRaises(s.Error) as cm:
            s.read_graph_file(self.dir)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.seen, [])

    def test_wrong_arguments_go_to_the_binding_unchanged(self):
        calls = []
        s = load_package(lambda *a, **k: calls.append((a, k)) or "binding")
        self.assertEqual(s.read_graph_file(5), "binding")
        self.assertEqual(s.read_graph_file("a\x00b"), "binding")
        self.assertEqual(s.read_graph_file(path=self.path), "binding")
        self.assertEqual(len(calls), 3)

    def test_copy_is_removed_after_a_native_error(self):
        def boom(p):
            self.seen.append(p)
            raise RuntimeError("native")
        s = load_package(boom)
        with self.assertRaises(RuntimeError):
            s.read_graph_file(self.path)
        self.assertFalse(os.path.exists(os.path.dirname(self.seen[0])))

    def test_crlf_and_no_final_newline_count_the_same(self):
        with open(self.path, "wb") as f:
            f.write(b"t # 0\r\nv 0 1\r\nv 1 2\r\ne 0 1 3\r\nt # 1\r\nv 0 1")
        s = load_package(self.native(full_result))
        self.assertEqual(len(s.read_graph_file(self.path)), 2)

    def test_a_short_read_with_a_cleanup_problem_carries_the_note(self):
        s = load_package(self.native(lambda p: full_result(p)[:1]))
        import unittest.mock as mock
        old, tempfile.tempdir = tempfile.tempdir, self.dir             # the private folder is made in this test's folder
        try:
            with mock.patch("os.rmdir", side_effect=PermissionError(13, "no")), self.assertRaises(s.Error) as cm:
                s.read_graph_file(self.path)
        finally:
            tempfile.tempdir = old
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(getattr(cm.exception, "__notes__", []), ["a temporary private copy could not be removed"])
        for name in os.listdir(self.dir):                              # the folder the simulated failure left
            if name.startswith("sgp_tve_"):
                os.rmdir(os.path.join(self.dir, name))

    def test_signature_is_one_positional_path(self):
        import inspect
        s = load_package(self.native(full_result))
        self.assertEqual(str(inspect.signature(s.read_graph_file)), "(path, /)")


if __name__ == "__main__":
    unittest.main()
