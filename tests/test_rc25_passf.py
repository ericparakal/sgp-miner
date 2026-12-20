# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass F (the requirement of test_streaming_occurrence_positions t28, real engine): load_result
refuses a file with an edited occurrence row before ANY compiled call. The stored-canonical check (one compiled
canonical_serialization call per graph pattern) runs only after every Python check of the file. Stand-in engine only
(test_rc25_load's loader-under-test and v1.5 reference); each refused case has the same decision and class as v1.5, and
the unedited file is accepted with one canonical call per graph pattern (the twin that makes the empty call log mean
something)."""
import os, sys, types, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_rc25_load as L  # noqa: E402

ROW = {"graph": 0, "host_source": [], "host_vertex": [0, 1]}     # graph 0: A at 0, B at 1, edge 0-1 'e'
EDITS = (("short", dict(host_vertex=[0])), ("long", dict(host_vertex=[0, 1, 2])),
         ("repeated", dict(host_vertex=[0, 0])), ("sources", dict(host_source=["s0"])))
AGAINST_GRAPHS = (("labels", dict(host_vertex=[1, 0])),)        # well formed; R31 refuses it against the graphs only


def _engine(calls):
    def rec(name, f):
        def g(*a, **k):
            calls.append(name)
            return f(*a, **k)
        return g
    e = L.ENGINE
    return types.SimpleNamespace(Error=e.Error,
                                 canonical_serialization=rec("canonical_serialization", e.canonical_serialization),
                                 fca_concept_incidence=rec("fca_concept_incidence", e.fca_concept_incidence))


def _doc(change=None):
    """all_default_engine.json (4 graph patterns, the last A-B) with one occurrence row on the LAST pattern."""
    doc = L.read_doc("all_default_engine.json")
    gps = doc["scientific"]["graph_patterns"]
    assert len(gps) == 4 and gps[-1]["vertex_labels"] == ["A", "B"]
    gps[-1]["occurrences"] = [dict(ROW, **(change or {}))]
    return doc


class OccurrenceRowsBeforeCompiledCalls(L.Scratch):
    def load(self, path, graphs):
        calls = []
        try:
            L.LOAD.load_result(path, graphs, engine=_engine(calls))
            return "accepted", calls
        except L.StandInError:
            return "refused", calls

    def test_the_unedited_file_is_accepted_with_one_canonical_call_per_graph_pattern(self):
        for name in ("r.json", "r.json.gz"):
            path = self.write(L.document_bytes(_doc()), name)
            for graphs in (None, L.MANIFEST["graphs"]):
                with self.subTest(name=name, graphs=graphs is not None):
                    self.assertEqual(self.agree(path, graphs), "accepted")
                    decision, calls = self.load(path, graphs)
                    self.assertEqual(decision, "accepted")
                    self.assertEqual(calls.count("canonical_serialization"), 4)

    def test_an_edited_occurrence_row_is_refused_before_any_compiled_call(self):
        for name in ("r.json", "r.json.gz"):
            for label, change in EDITS + AGAINST_GRAPHS:
                path = self.write(L.document_bytes(_doc(change)), "%s_%s" % (label, name))
                only_with_graphs = (label, change) in AGAINST_GRAPHS
                for graphs in ((L.MANIFEST["graphs"],) if only_with_graphs else (None, L.MANIFEST["graphs"])):
                    with self.subTest(name=name, case=label, graphs=graphs is not None):
                        self.assertEqual(self.agree(path, graphs, label), "refused")       # v1.5's decision and class
                        self.assertEqual(self.load(path, graphs), ("refused", []))


if __name__ == "__main__":
    unittest.main()
