# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass H: the public streaming_interchange.emit takes the documents build_document returns, whose
lazy arrays are the engine package's own class since rc25 (E-rc25-35(b)), exactly as v1.5's emit took v1.5's documents
(v1.5's Lazy). For representative inputs, emit(build_document(x)) gives v1.5's bytes; the references were produced by
v1.5's lib (rc24v15) with v1.5's own stand-in engine and are kept in tests/data/v15_reference/passh_emit_documents.json.
Stand-in engine only."""
import hashlib, importlib, json, os, sys, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
REFERENCE = os.path.join(HERE, "data", "v15_reference", "passh_emit_documents.json")
RAW = {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _cases(s):
    """(name, mined, graphs, settings, label_scheme, graph_contract, content_sha256) of the representative inputs;
    `s` is the loaded package (its canonical_serialization gives the pattern ids)."""
    def gp(labels, edges, extent, occurrences, token="raw"):
        g = {"vertex_labels": list(labels), "edges": [list(e) for e in edges]}
        canonical = s.canonical_serialization(g)
        return dict(g, id="SGP1.%s.%s" % (token, _sha(canonical)), canonical=canonical, extent=list(extent),
                    occurrences=occurrences)

    def record(n, universe, support=1, token="raw", **extra):
        rec = {"input_graphs": n, "objects": len(universe), "object_universe": list(universe), "final_threshold": 1,
               "engine_version": "x", "provenance": {"tool": "t", "é": "中"}, "wall_seconds": 0.5,
               "diagnostics": {"d": 1.25}, "label_scheme_token": token,
               "effective_config": {"min_support": support, "delta_threshold": 1, "max_pattern_number": 10,
                                    "adjust_threshold": True, "max_graph_size": "-1", "include_single_vertex": True,
                                    "support_universe": "scientific", "tie_rule": "fail-closed",
                                    "object_id_scheme": "", "label_scheme": dict(RAW, token=token)}}
        rec.update(extra)
        return rec

    two = [{"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}, {"vertex_labels": ["A"], "edges": []}]
    small = {"patterns": [{"extent": [0, 1], "delta": 1}], "arcs": [],
             "graph_patterns": [gp(["A"], [], [0, 1], [(0, [0]), (1, [0])])], "record": record(2, [0, 1])}
    three = [{"vertex_labels": ["A", "B", "é"], "edges": [[0, 1, "x"], [1, 2, "ß"]]},
             {"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}, {"vertex_labels": ["中", "A"], "edges": []}]
    larger = {"patterns": [{"extent": [0, 1, 2], "delta": 1}, {"extent": [0, 1], "delta": 1}, {"extent": [0], "delta": 1}],
              "arcs": [(0, 1), (1, 2)],
              "graph_patterns": [gp(["A"], [], [0, 1, 2], [(0, [0]), (1, [0]), (2, [1])]),
                                 gp(["A", "B"], [[0, 1, "x"]], [0, 1], [(0, [0, 1]), (1, [0, 1])]),
                                 gp(["B", "é"], [[0, 1, "ß"]], [0], [(0, [1, 2])])],
              "record": record(3, [0, 1, 2])}
    settings = {"min_support": 1, "delta_threshold": 1, "max_pattern_number": 10}
    out = [("small", small, two, settings, None, "GC1", None),
           ("small content_sha256", small, two, settings, None, "GC1", "ab" * 32),
           ("small raw scheme", small, two, settings, RAW, "GC1", None),
           ("small other contract", small, two, settings, None, "GCx", None),
           ("larger", larger, three, settings, None, "GC1", None),
           ("larger raw scheme universe", larger, three, dict(settings, object_universe=[0, 1, 2]), RAW, "GC1", None),
           ("larger arcs iterable", dict(larger, arcs=iter([(0, 1), (1, 2)])), three, settings, None, "GC1", None),
           ("no patterns", {"patterns": [], "arcs": [], "graph_patterns": [], "record": record(2, [0, 1])}, two,
            settings, None, "GC1", None)]
    return out


def observe(si, s):
    """{case: ["ok", the canonical text emit(build_document(x)) gives] or ["raise", class, message]}; `s` is the loaded
    package (installed as sys.modules['sgpminer'] while the documents are built and emitted)."""
    got = {}
    with mock.patch.dict(sys.modules, {"sgpminer": s}):
        for name, mined, graphs, settings, scheme, contract, content in _cases(s):
            try:
                doc = si.build_document(mined, graphs, dict(settings), scheme, contract, content_sha256=content)
                got[name] = ["ok", b"".join(si.emit(doc)).decode("utf-8")]
            except Exception as e:                          # noqa: BLE001  (the outcome is compared)
                got[name] = ["raise", type(e).__name__, str(e)]
    return got


def setUpModule():
    sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
    import test_python_boundary as iso
    setUpModule.iso = iso
    setUpModule.restore = iso.module_isolation()
    setUpModule.restore[0]()


def tearDownModule():
    setUpModule.restore[1]()


class EmitTakesBuildDocument(unittest.TestCase):
    def setUp(self):
        iso = setUpModule.iso
        iso.engine_not_loaded()
        self.s, self.e = iso.load_package()
        self.si = importlib.import_module("streaming_interchange")

    def tearDown(self):
        setUpModule.iso.engine_not_loaded()

    def test_emit_of_build_document_gives_v15s_bytes(self):
        with open(REFERENCE, encoding="utf-8") as fh:
            want = json.load(fh)
        got = observe(self.si, self.s)
        self.assertEqual(sorted(got), sorted(want))
        for case in sorted(want):
            with self.subTest(case=case):
                self.assertEqual(got[case], want[case])

    def test_every_case_is_accepted(self):
        """The cases are valid documents (so an agreement on refusals is not all)."""
        with open(REFERENCE, encoding="utf-8") as fh:
            want = json.load(fh)
        for case in sorted(want):
            with self.subTest(case=case):
                self.assertEqual(want[case][0], "ok")

    def test_emit_and_the_package_writer_agree(self):
        """emit's text of a document equals the package's one canonical writer's text of it (without its newline); each
        is given its own document (an arcs iterator is read once)."""
        def text(write, case):
            name, mined, graphs, settings, scheme, contract, content = case
            return b"".join(write(self.si.build_document(mined, graphs, dict(settings), scheme, contract,
                                                         content_sha256=content)))
        with mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            for one, two in zip(_cases(self.s), _cases(self.s)):
                with self.subTest(case=one[0]):
                    self.assertEqual(text(self.si.emit, one) + b"\n", text(self.s._jchunks, two))

    def test_only_the_packages_lazy_class_is_taken(self):
        """An object of another class with a `make` attribute is still refused (InterchangeError), as in v1.5."""
        class Other:
            def __init__(self, make):
                self.make = make
        with mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            self.assertEqual(b"".join(self.si.emit(self.s._JLazy(lambda: iter([1, "a"])))), b'[1,"a"]')
            with self.assertRaises(self.si.InterchangeError):
                b"".join(self.si.emit(Other(lambda: iter([1]))))

    def test_no_mining_or_writing_call_is_made(self):
        """Only the package's pure derivations are called (pattern texts for the inputs, the label-scheme token)."""
        observe(self.si, self.s)
        self.assertLessEqual({c[0] for c in self.e.CALLS}, {"canonical_serialization", "label_scheme_token"})


if __name__ == "__main__":
    unittest.main()
