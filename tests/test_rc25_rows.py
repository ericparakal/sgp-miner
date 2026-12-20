# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The registered rows on the intent/FCA routes, enumerate_frequent and the pattern functions (STEP3 registered
differences v1.4: E-rc25-01(b)(c), -03, -04(b), -05, -08; the snapshot boundary of E-rc25-09). Stand-in engine only (no
compiled engine is loaded); a refusal is checked by its class and by no stand-in call (wording not compared, RD §0.2)."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as _iso  # noqa: E402
from object_id_oracle import run_graphs_sha256  # noqa: E402  (Pass C: the removed _graphs_sha256)
setUpModule, tearDownModule = _iso.module_isolation()

RUN = dict(min_support=2, delta_threshold=1, max_pattern_number=1000)
EFFECTIVE = {"objects": 3, "object_universe": [], "min_support": 2, "delta_threshold": 1, "max_pattern_number": 1000,
             "adjust_threshold": True, "max_graph_size": "-1", "include_single_vertex": True,
             "support_universe": "scientific", "tie_rule": "fail-closed", "backend": "track_a",
             "measure": "delta_stability", "collect_occurrences": False, "object_id_scheme": "",
             "label_scheme": {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"], "token": "raw",
                              "definition": "v=[5:label];e=[5:label]"}}


class I(int):
    pass


class _iso_list(list):
    pass


def graphs():
    return [{"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}, {"vertex_labels": ["A"], "edges": []},
            {"vertex_labels": ["B", "C", "A"], "edges": [[0, 1, "y"], [2, 1, "z"]]}]


class Rows(_iso.Base):
    def result(self, gs=None, **record):
        rec = {"objects": 3, "object_universe": [0, 1, 2], "input_graphs": 3, "final_threshold": 1, "engine_version": "e",
               "wall_seconds": 0.0, "diagnostics": {}, "provenance": {}, "label_scheme_token": "raw",
               "effective_config": dict(EFFECTIVE), "input_graphs_sha256": run_graphs_sha256(self.s, gs or graphs())}
        rec.update(record)
        return {"patterns": [{"extent": [0, 2], "delta": 1}], "arcs": [], "graph_patterns": [], "record": rec}

    def graph_routes(self, gs):
        s, ex, other = self.s, gs[0], {"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}
        return {"compute_intents": lambda: s.compute_intents(gs, self.result(gs), **RUN),
                "Miner.intents": lambda: s.Miner(**RUN).intents(gs, self.result(gs)),
                "fca.build": lambda: s.fca.build(gs, self.result(gs), **RUN),
                "fca.build(intents=False)": lambda: s.fca.build(gs, self.result(gs), False, **RUN),
                "enumerate_frequent": lambda: s.enumerate_frequent(gs, **RUN),
                "pattern_id": lambda: s.pattern_id(ex), "canonical_serialization": lambda: s.canonical_serialization(ex),
                "contains_pattern": lambda: s.contains_pattern(ex, other),
                "find_occurrences": lambda: s.find_occurrences(other, ex),
                "maximal_elements": lambda: s.maximal_elements([ex])}

    def refused_as(self, kind, call):
        self.e.CALLS.clear()
        with self.assertRaises(Exception) as cm:
            call()
        self.assertIs(type(cm.exception), kind)
        self.assertEqual([c[0] for c in self.e.CALLS if c[0] != "label_scheme_token"], [], "reached the stand-in")

    def accepted(self, call):
        self.e.CALLS.clear()
        call()
        self.assertTrue([c[0] for c in self.e.CALLS if c[0] != "label_scheme_token"], "did not reach the stand-in")

    def test_rd01c_an_unknown_graph_key_is_refused(self):                   # E-rc25-01(c), TypeError (R16 'type')
        for key in ("colour", "canonical", "extent"):
            gs = graphs()
            gs[0] = dict(gs[0], **{key: "x"})
            for route, call in self.graph_routes(gs).items():
                with self.subTest(route=route, key=key):
                    self.refused_as(TypeError, call)
        gs = graphs()
        gs[0] = dict(gs[0], id="g0", metadata={"k": "v"}, object_id="o", vertex_sources=["a", "b"])
        for route, call in self.graph_routes(gs).items():
            with self.subTest(route=route, keys="defined"):
                self.accepted(call)

    def test_rd01b_text_that_is_not_utf8_is_refused_in_python(self):        # E-rc25-01(b), sgpminer.Error
        changes = {"vertex label": lambda g: dict(g, vertex_labels=["\udcff", "B"]),
                   "edge label": lambda g: dict(g, edges=[[0, 1, "\udcff"]]),
                   "vertex source": lambda g: dict(g, vertex_sources=["a", "\udcff"]),
                   "object_id": lambda g: dict(g, object_id="\udcff")}
        for what, change in changes.items():
            gs = graphs()
            gs[0] = change(gs[0])
            for route, call in self.graph_routes(gs).items():
                with self.subTest(route=route, text=what):
                    self.refused_as(self.s.Error, call)
        member = {"vertex_labels": ["\udcff"], "edges": [], "id": "p", "extent": [0]}
        for route, call in (("fca.equivalence_classes", lambda: self.s.fca.equivalence_classes([member])),
                            ("fca.full_lattice", lambda: self.s.fca.full_lattice([member], 1))):
            with self.subTest(route=route):
                self.refused_as(self.s.Error, call)

    def test_rd03_universe_membership(self):                                 # E-rc25-03
        s = self.s
        for universe in ([1, 1, 2], (2, 1, 2), [2, 2]):                       # a repeat: the membership rule, Error
            for route, call in (("compute_intents", lambda u=universe: s.compute_intents(graphs(), self.result(),
                                                                                       object_universe=u, **RUN)),
                                ("compute_intents record", lambda u=universe: s.compute_intents(
                                    graphs(), self.result(object_universe=u), **RUN)),
                                ("fca.build", lambda u=universe: s.fca.build(graphs(), self.result(), object_universe=u,
                                                                             **RUN)),
                                ("enumerate_frequent", lambda u=universe: s.enumerate_frequent(graphs(),
                                                                                             object_universe=u, **RUN)),
                                ("fca.full_lattice", lambda u=universe: s.fca.full_lattice(
                                    [{"vertex_labels": ["A"], "edges": [], "id": "p", "extent": [1]}], 3,
                                    object_universe=u))):
                with self.subTest(route=route, universe=universe):
                    self.refused_as(s.Error, call)
                    with self.assertRaises(s.Error) as cm:                # named by the membership rule (T-REP)
                        call()
                    self.assertIn("more than once", str(cm.exception))
        pop = [{"vertex_labels": ["A"], "edges": [], "id": "p", "extent": [1]}]
        self.accepted(lambda: s.fca.full_lattice(pop, 2, object_universe=[I(1), 0]))   # an int subclass by its value
        for bad in ([1.0, 0], [True, 0], {0, 1}, _iso_list([1, 0])):           # not whole members, or not a list/tuple/range
            with self.subTest(full_lattice=repr(bad)):
                self.refused_as(TypeError, lambda b=bad: s.fca.full_lattice(pop, 2, object_universe=b))

    def test_rd04b_enumerate_frequent_flags_are_exactly_true_or_false(self):   # E-rc25-04(b), sgpminer.Error
        for name in ("adjust_threshold", "include_single_vertex", "occurrences", "collect_occurrences"):
            for bad in (1, "false", None):
                with self.subTest(name=name, value=bad):
                    self.refused_as(self.s.Error, lambda: self.s.enumerate_frequent(graphs(), **{name: bad}, **RUN))
        self.accepted(lambda: self.s.enumerate_frequent(graphs(), include_single_vertex=False, **RUN))

    def test_rd05_label_scheme_text_is_utf8_in_python(self):                 # E-rc25-05, sgpminer.Error
        for scheme in ({"name": "s", "vertex_attributes": ["\udcff"]},
                       {"name": "s", "vertex_attributes": ["label"], "edge_attributes": ["\udcff"]},
                       {"name": "\udcff", "vertex_attributes": ["label"]}):
            for route, call in (("enumerate_frequent", lambda sch=scheme: self.s.enumerate_frequent(
                                    graphs(), label_scheme=sch, **RUN)),
                                ("label_scheme_token", lambda sch=scheme: self.s.label_scheme_token(sch)),
                                ("compute_intents", lambda sch=scheme: self.s.compute_intents(
                                    graphs(), self.result(), label_scheme=sch, **RUN))):
                with self.subTest(route=route, scheme=repr(scheme)):
                    self.refused_as(self.s.Error, call)

    def test_rd08_the_load_recheck_takes_an_empty_universe_as_no_objects(self):    # E-rc25-08, load_result(path, graphs)
        # The loader's recheck is given the file's universe list (its object count is the list's length): an empty list
        # means no objects, so an empty saved extent is consistent (v1.5 rechecked it against every graph: refused).
        r, hosts_seen = self.s._r, []

        class Engine:
            @staticmethod
            def fca_concept_incidence(patterns, hosts):
                hosts_seen.append(len(hosts))
                return [[1 if p[0]["vertex_labels"][0] in h["vertex_labels"] else 0 for p in patterns] for h in hosts]
        G = [r.read_graph(g, at) for at, g in enumerate(graphs())]
        method = r.FALLBACK_METHOD
        ids = list(r.object_ids(G, method, "raw", hash_missing=True))
        import importlib
        builder = importlib.import_module("sgpminer._load")._Builder(Engine, G)
        builder.against_graphs(method, "raw", ids, [], [{"vertex_labels": ["A"], "edges": [], "extent": []}])
        self.assertEqual(hosts_seen, [0])
        with self.assertRaises(Exception):                                   # a non-empty universe is rechecked as before
            builder.against_graphs(method, "raw", ids, [1, 2], [{"vertex_labels": ["A"], "edges": [], "extent": []}])


class CanonicalTextWriter(unittest.TestCase):
    def test_rd11_an_integer_outside_the_range_is_refused_before_any_byte(self):    # E-rc25-11 (T-RD11)
        # the one canonical text writer of both writers (Pass A: sgpminer._jemit; the streaming writer's emit was its copy)
        import test_python_boundary as PB
        s, _e = PB.load_package()
        for v in (2 ** 64, 2 ** 64 + 7, -1, [2 ** 64]):
            got = []
            with self.subTest(value=v), self.assertRaises(ValueError):
                for piece in s._jemit(v):
                    got.append(piece)
            self.assertEqual(got if type(v) is int else got[1:], [], "a byte of a refused number was yielded")
        self.assertEqual(b"".join(s._jemit(2 ** 64 - 1)), b"18446744073709551615")



class Documentation(unittest.TestCase):
    def test_rd20_the_withdrawn_a_plus_sentences_are_gone(self):        # E-rc25-20 (E27): contract section 8, withdrawn part
        root = os.path.dirname(HERE)
        for rel, sentence in (("docs/MANUAL.md", "a result of attributed graphs (they have no labelled form in Python)"),
                              ("docs/MANUAL.md", "(the labels that the label scheme makes are not rechecked)"),
                              ("engine/prebuilt/sgpminer/__init__.py",
                               "is a digest of the labelled graphs the engine was given (not for attributed graphs)")):
            with open(os.path.join(root, rel), encoding="utf-8") as fh:
                text = " ".join(fh.read().split())
            with self.subTest(file=rel, sentence=sentence):
                self.assertNotIn(sentence, text)


if __name__ == "__main__":
    unittest.main()
