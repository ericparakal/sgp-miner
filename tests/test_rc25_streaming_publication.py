# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""rc25 integration, streaming family: the memory-saving writer publishes through PUB (sgpminer/_publish.py).
No compiled engine is loaded (the package's own Python code with the stand-in `_sgpminer`; test_writer_run_checks).

- F13 (E-rc25-23): a folder fsync that fails AFTER publication raises streaming_interchange.DurabilityUnconfirmed (an
  InterchangeError, published=True); the published file is kept (v1.5 swallowed the error and reported success).
- F9 (E-rc25-24): stored bytes that differ from the bytes written are refused before publication (InterchangeError);
  the destination is untouched and a library save leaves no staged file.
- The returned digest is the SHA-256 of the published file (the stored bytes read back), P1.
- E-rc25-23: a save that fails before publication removes its staged '<name>.partial-' file on every
  streaming route (v1.5 left it on the exclusive and held-folder routes); the destination name is not touched.
- The RULES reader keeps v1.5's graph decision: an attributed graph with no vertices is accepted by the memory-saving
  routes' reader, a labelled one refused (compared with v1.5's own _save_graphs, run from its verbatim copy)."""
import hashlib
import os
import sys
import unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import streaming_interchange as si  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
import test_writer_run_checks as WR  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()


class StreamingPublication(WR.Saving):
    def call(self, name="r.json", exclusive=False):
        path = os.path.join(self.tmp, name)
        with mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            return si.save_result_streaming(WR.result(1), WR.GRAPHS, path, label_scheme=WR.RAW, exclusive=exclusive,
                                            **WR.settings())

    def folder_fsync_fails(self):
        real = os.fsync
        folder = os.stat(self.tmp)

        def fsync(fd):
            if os.path.samestat(os.fstat(fd), folder):
                raise OSError(5, "Input/output error")
            return real(fd)
        return mock.patch.object(self.s._publish.os, "fsync", fsync)

    def test_the_digest_is_the_published_files(self):
        for name in ("r.json", "r.json.gz"):
            with self.subTest(name=name):
                digest = self.call(name)
                with open(os.path.join(self.tmp, name), "rb") as fh:
                    self.assertEqual(digest, hashlib.sha256(fh.read()).hexdigest())

    def test_f13_a_failed_folder_sync_after_publication_is_reported_and_the_file_kept(self):
        for exclusive in (False, True):
            with self.subTest(exclusive=exclusive):
                name = "x%d.json" % exclusive
                with self.folder_fsync_fails():
                    with self.assertRaises(si.DurabilityUnconfirmed) as cm:
                        self.call(name, exclusive)
                self.assertIsInstance(cm.exception, si.InterchangeError)
                self.assertIs(cm.exception.published, True)
                self.assertTrue(os.path.exists(os.path.join(self.tmp, name)), "the published file was removed")
                self.assertEqual([n for n in os.listdir(self.tmp) if ".partial-" in n or n.startswith(".sgp-")], [])

    def test_f9_stored_bytes_that_differ_are_never_published(self):
        pub = self.s._publish
        real = pub._pieces

        def flipped(fd, h=None):
            for i, piece in enumerate(real(fd)):
                if i == 0:
                    piece = bytes([piece[0] ^ 1]) + piece[1:]
                if h is not None:
                    h.update(piece)
                yield piece
        with open(os.path.join(self.tmp, "r.json"), "wb") as fh:
            fh.write(b"EARLIER")
        with mock.patch.object(pub, "_pieces", flipped):
            with self.assertRaises(si.InterchangeError) as cm:
                self.call("r.json")
        self.assertNotIsInstance(cm.exception, si.DurabilityUnconfirmed)
        with open(os.path.join(self.tmp, "r.json"), "rb") as fh:
            self.assertEqual(fh.read(), b"EARLIER")
        self.assertEqual(os.listdir(self.tmp), ["r.json"], "a staged file was left by a library save")

    def test_an_exclusive_failure_removes_its_staged_file(self):
        # E-rc25-23: the staged file is removed on the exclusive route too (v1.5 left it)
        with mock.patch.object(self.s._publish, "verify_stored", side_effect=self.s._publish._Bad()):
            with self.assertRaises(si.InterchangeError):
                self.call("n.json", exclusive=True)
        self.assertEqual(os.listdir(self.tmp), [])


class BuildDocumentArcs(WR.Saving):
    """build_document (not a save) keeps v1.5's acceptance of an arcs iterable that is not a list or tuple: each arc is
    checked (R29) as the document is built; a bad arc is refused then, with InterchangeError."""

    def document(self, arcs):
        mined = WR.result(1)
        mined["arcs"] = arcs
        gp = mined["graph_patterns"][0]
        gp["canonical"] = self.s.canonical_serialization({"vertex_labels": gp["vertex_labels"], "edges": gp["edges"]})
        with mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            doc = si.build_document(mined, WR.GRAPHS, WR.settings(), WR.RAW, "GC1")
            return list(doc["scientific"]["arcs"].make())

    def test_an_iterable_of_arcs_is_accepted_and_checked_as_it_is_read(self):
        # Pass N (E-rc25-37): a self-arc is refused; the iterable form keeps the list form's decision
        self.assertEqual(self.document(iter([(0, 1)])), [[0, 1]])
        self.assertEqual(self.document(iter([(0, 1)])), self.document([(0, 1)]))
        with self.assertRaises(si.InterchangeError):
            self.document(iter([(1, 1)]))
        with self.assertRaises(si.InterchangeError):
            self.document(iter([(0, 0), (0, 5)]))


class _Reached(Exception):
    pass


class ZeroVertexGraphs(WR.Saving):
    def v15_decision(self, graphs):
        import ast
        import test_rc25_load as L
        scope = {"__name__": "v15_save_graphs", "Error": RuntimeError}
        for n in L._tree.body:
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                for a in n.names:
                    scope[(a.asname or a.name).split(".")[0]] = L._compiled_stub
        exec(compile(ast.Module(body=L._closure("_save_graphs"), type_ignores=[]), "v1.5 _save_graphs", "exec"), scope)
        try:
            scope["_save_graphs"](graphs, si.InterchangeError, True)
        except si.InterchangeError:
            return "refused"
        return "accepted"

    def rc25_decision(self, graphs):
        """The streaming reader's graph step: reaching the result step (_as_map) means the graphs were accepted."""
        route = self.s._Route(fail=si.InterchangeError, mappings=True, top="t", unknown=si._unknown_names,
                              cap_error=si.InterchangeError, engine=False, streaming=True, compared=())
        with mock.patch.object(self.s, "_as_map", side_effect=_Reached):
            try:
                self.s._read_save(route, {}, graphs, {})
            except _Reached:
                return "accepted"
            except si.InterchangeError:
                return "refused"

    def test_zero_vertex_graphs_as_v15(self):
        for graphs, want in (([{"vertex_attributes": [], "edges": []}], "accepted"),
                             ([{"vertex_labels": [], "edges": []}], "refused"),
                             ([{"vertex_attributes": [{"a": "x"}], "edges": []}], "accepted")):
            with self.subTest(graphs=graphs):
                self.assertEqual(self.v15_decision(graphs), want)
                self.assertEqual(self.rc25_decision(graphs), want)


class ArrayText(WR.Saving):
    """Fix 2: an array of whole numbers is written in bounded runs (the package's _jemit, the one canonical text writer
    of both writers since Pass A). The text must be the element-by-element text exactly, at the run boundaries too;
    anything else (True/False, an int subclass, a negative or too large number) takes the element-by-element path."""

    def element_text(self, v):
        return b"[" + b",".join(b"%d" % x for x in v) + b"]"

    def test_the_text_is_the_element_by_element_text(self):
        run = self.s._J_RUN
        for v in ([0], [7] * run, list(range(run + 1)), tuple(range(2 * run + 3)), [2 ** 64 - 1, 0, 5]):
            with self.subTest(n=len(v)):
                self.assertEqual(b"".join(self.s._jemit(v)), self.element_text(v))
        for v in ([1, True], [1, False]):
            self.assertEqual(b"".join(self.s._jemit(v)), b"[1," + (b"true]" if v[1] else b"false]"))
        for v in ([0, -1], [2 ** 64]):
            with self.assertRaises(ValueError):
                b"".join(self.s._jemit(v))

    def test_the_chunks_pass_on_the_text_unchanged(self):
        doc = {"a": "x" * 1000, "b": "y" * (self.s._EMIT_CHUNK + 5), "c": list(range(3))}
        got = list(self.s._jchunks(doc))
        self.assertEqual(b"".join(got), b"".join(self.s._jemit(doc)) + b"\n")
        self.assertTrue(all(type(x) is bytes for x in got))
        self.assertEqual([len(x) for x in got[:1]], [len(b"".join(self.s._jemit(doc))) - len(b',"c":[0,1,2]}')])
        self.assertEqual(self.s._EMIT_CHUNK, 1 << 20)   # about 1 MiB (docs/RAM_OPTIMIZATION.md)


if __name__ == "__main__":
    unittest.main()
