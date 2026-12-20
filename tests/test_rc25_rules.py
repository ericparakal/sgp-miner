# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Unit tests of the rc25 RULES module (sgpminer/_rules.py), loaded by file path: no compiled engine is imported. For
each rule: valid inputs pass; representative invalid inputs are refused with the documented kind; the thirteen
resolutions (E-rc25-01 to -13) and the A+/E28 rows that live in RULES behave as registered. The one compiled call R49
needs (the containment pass) is a small Python stand-in here."""
import hashlib
import importlib.util
import itertools
import json
import os
import unittest
from collections.abc import Mapping

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "engine", "source", "python", "sgpminer", "_rules.py")
_spec = importlib.util.spec_from_file_location("rc25_rules_under_test", SRC)
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)


class I(int):
    pass


class L(list):
    pass


class T(tuple):
    pass


class D(dict):
    pass


class S(str):
    pass


class M(Mapping):
    def __init__(self, d):
        self._d = dict(d)

    def __getitem__(self, k):
        return self._d[k]

    def __iter__(self):
        return iter(self._d)

    def __len__(self):
        return len(self._d)


def G(labels=("C", "N", "O"), edges=((0, 1, "1"), (1, 2, "2")), **kw):
    g = {"vertex_labels": list(labels), "edges": [list(e) for e in edges]}
    g.update(kw)
    return g


def A(vertices=({"el": "C"}, {"el": "N"}), edges=((0, 1, {"o": "1"}),), **kw):
    g = {"vertex_attributes": [dict(v) for v in vertices], "edges": [list(e) for e in edges]}
    g.update(kw)
    return g


class Refuses:
    def refused(self, rule, kind, f, *args, **kw):
        with self.assertRaises(R.Refusal) as cm:
            f(*args, **kw)
        self.assertEqual((cm.exception.rule, cm.exception.kind), (rule, kind), str(cm.exception))
        return cm.exception


class Helpers(Refuses, unittest.TestCase):
    def test_whole(self):
        self.assertEqual(R.whole(3, "x"), 3)
        self.assertIs(type(R.whole(I(3), "x")), int)
        self.refused("R03", "type", R.whole, True, "x")
        self.refused("R03", "type", R.whole, 1.0, "x")
        self.refused("R03", "type", R.whole, "1", "x")

    def test_text(self):
        self.assertIs(type(R.text(S("a"), "x")), str)
        self.refused("R18", "type", R.text, b"a", "x")
        self.refused("R18", "rule", R.text, "\udcff", "x")         # E-rc25-01(b)
        self.refused("R18", "rule", R.text, "a\x00", "x", nul=True)

    def test_seq_and_mapping(self):
        self.assertEqual(R.seq(L([1]), "x"), [1])
        self.assertEqual(R.seq((1,), "x"), [1])
        self.refused("R15", "type", R.seq, range(2), "x")
        self.assertEqual(R.seq(range(2), "x", ranges=True), range(2))
        self.refused("R15", "type", R.seq, {1}, "x")
        self.assertEqual(R.mapping(D(a=1), "x"), {"a": 1})
        self.refused("R15", "type", R.mapping, M({"a": 1}), "x")
        self.assertEqual(R.mapping(M({"a": 1}), "x", mappings=True), {"a": 1})

# rc25 Fix 1: RULES' raise_as, check_names, spell, read_settings, resolve and pattern_id had no caller in the product (the
# save reader _read_save composes the rule functions itself; R01 names, R06 spellings and the R07 composition are the
# package's own, tested through the public routes, e.g. test_save_contract_matrix m1-m3). They were removed as dead code;
# their tests that exercised only them are gone, and the rest now call the live rule functions directly.
class Settings(Refuses, unittest.TestCase):
    def test_r03_r04_counts(self):
        out = {k: R.count(v, k) for k, v in {"objects": 0, "min_support": I(3), "delta_threshold": 0,
                                             "max_pattern_number": 1000, "max_graph_size": 2 ** 63 - 1}.items()}
        self.assertEqual(out["min_support"], 3)
        self.assertIs(type(out["min_support"]), int)                         # E-rc25-04(a)
        self.refused("R03", "type", R.count, True, "max_pattern_number")
        self.refused("R03", "type", R.count, 2.0, "min_support")
        for name, bad in (("min_support", 0), ("objects", -1), ("delta_threshold", 2 ** 64), ("max_graph_size", 2 ** 63)):
            self.refused("R04", "value", R.count, bad, name)
        # (no out-of-range cap case: no permitted cap value (1..1000) is out of range)

    def test_r05_true_false(self):                                          # E-rc25-04(b)
        for name in R.TRUE_FALSE:
            self.assertIs(R.true_false(False, name), False)
            for bad in (1, 0, "false", None):
                self.refused("R05", "type", R.true_false, bad, name)

    def test_r08_universe(self):                                            # E-rc25-03
        self.assertEqual(R.members([I(0)], 2), (0,))
        self.assertEqual(R.members(L([1, 0]), 2), (1, 0))
        self.assertEqual(R.members(range(0, 2), 2), range(0, 2))
        self.refused("R08", "rule", R.members, [], 2)
        self.refused("R08", "rule", R.members, range(0), 2)
        self.refused("R08", "rule", R.members, [0, 0], 2)
        self.refused("R08", "rule", R.members, [2], 2)
        self.refused("R08", "rule", R.members, range(1, 3), 2)
        self.refused("R08", "type", R.members, [True], 2)                    # E-rc25-02
        self.refused("R08", "type", R.members, [0.0], 2)
        self.refused("R08", "type", R.members, {0}, 2)

    def test_r09_scheme(self):
        s = R.scheme({"name": "el-ar_1", "vertex_attributes": ["el", "ar"], "token": object(), "definition": 5})
        self.assertEqual(s, {"name": "el-ar_1", "vertex_attributes": ("el", "ar"), "edge_attributes": ()})
        self.assertEqual(R.scheme(None), R.RAW_SCHEME)
        self.assertEqual(R.scheme({"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ("label",)}),
                         R.RAW_SCHEME)
        self.refused("R09", "type", R.scheme, D(name="x", vertex_attributes=["a"]))
        self.refused("R09", "type", R.scheme, {"name": "x", "vertex_attributes": ["a"], "other": 1})
        self.refused("R09", "key", R.scheme, {"name": "x"})
        self.refused("R09", "type", R.scheme, {"name": 1, "vertex_attributes": ["a"]})
        self.refused("R09", "type", R.scheme, {"name": "x", "vertex_attributes": [S("a")]})
        self.refused("R09", "rule", R.scheme, {"name": "x y", "vertex_attributes": ["a"]})
        self.refused("R09", "rule", R.scheme, {"name": "", "vertex_attributes": ["a"]})
        self.refused("R09", "rule", R.scheme, {"name": "x", "vertex_attributes": []})
        self.refused("R09", "rule", R.scheme, {"name": "raw", "vertex_attributes": ["el"]})
        self.refused("R09", "rule", R.scheme, {"name": "x", "vertex_attributes": ["\udcff"]})    # E-rc25-05

    def test_r10_token(self):
        s = R.scheme({"name": "el", "vertex_attributes": ["a\x00b"], "edge_attributes": ["o"]})
        self.assertEqual(R.scheme_definition(s["vertex_attributes"], s["edge_attributes"]), "v=[3:a\x00b];e=[1:o]")
        expect = "el~" + hashlib.sha256("v=[3:a\x00b];e=[1:o]".encode()).hexdigest()[:12]   # E6: NUL in full
        self.assertEqual(R.scheme_token(s), expect)
        self.assertEqual(R.scheme_token(R.RAW_SCHEME), "raw")

    def test_r11_provenance(self):
        self.assertEqual(R.provenance({"a": "b"}), {"a": "b"})
        self.refused("R11", "type", R.provenance, D(a="b"))
        self.refused("R11", "type", R.provenance, {"a": 1})
        self.refused("R11", "type", R.provenance, {S("a"): "b"})
        self.refused("R11", "rule", R.provenance, {"a\x00": "b"})

    def test_r12_object_id_scheme(self):
        self.assertEqual(R.object_id_scheme("inchi"), "inchi")
        self.assertIsNone(R.object_id_scheme(None))
        self.refused("R12", "type", R.object_id_scheme, 1)


class Graphs(Refuses, unittest.TestCase):
    def test_valid_labelled_and_subclasses(self):                           # E-rc25-01(a)
        g = D(vertex_labels=L([S("C"), "N"]), edges=T([L([I(0), 1, S("1")])]), vertex_sources=["s0", "s1"],
              object_id=S("o"), id=7, metadata={"m": 1})
        out = R.read_graphs(L([g]))
        self.assertEqual(out, [{"vertex_labels": ["C", "N"], "edges": [(0, 1, "1")], "vertex_sources": ["s0", "s1"],
                                "object_id": "o", "id": 7, "metadata": {"m": 1}}])
        self.assertTrue(all(type(x) is str for x in out[0]["vertex_labels"]))

    def test_private_copy(self):                                            # H1: what is checked is what is used
        g = G()
        out = R.read_graphs([g])
        g["vertex_labels"].append("X")
        g["edges"][0][0] = 99
        self.assertEqual(out[0]["vertex_labels"], ["C", "N", "O"])
        self.assertEqual(out[0]["edges"][0], (0, 1, "1"))

    def test_mapping_routes(self):
        self.refused("R15", "type", R.read_graphs, [M(G())])
        self.assertEqual(R.read_graphs([M(G())], mappings=True)[0]["vertex_labels"], ["C", "N", "O"])
        self.refused("R15", "type", R.read_graphs, {"a": G()})

    def test_r16_keys(self):                                                # E-rc25-01(c)
        self.refused("R16", "type", R.read_graphs, [G(extra=1)])

    def test_r17(self):
        self.refused("R17", "type", R.read_graph, dict(G(), vertex_attributes=[{"a": "b"}] * 3))
        self.refused("R17", "key", R.read_graph, {"edges": []})
        self.refused("R17", "value", R.read_graphs, [G(), A()])
        self.refused("R17", "rule", R.read_graphs, [A()], labelled_only="labelled graphs only")
        R.read_graphs([G()], labelled_only="labelled graphs only")

    def test_r17_both_keys_on_load_result(self):                            # Observation 2 (v1.5 accepts)
        both = dict(G(), vertex_attributes=[{"a": "b"}])                    # v1.5: rows not compared with the labels
        g = R.read_graphs([both], labelled_only="labelled graphs only", both_labelled=True)[0]
        self.assertEqual(g, R.read_graph(G()))                              # read as labelled; attributes not copied
        self.refused("R15", "type", R.read_graph, dict(G(), vertex_attributes=["x"]), both_labelled=True)
        self.refused("R18", "type", R.read_graph, dict(G(), vertex_attributes=[{"a": 1}]), both_labelled=True)
        self.refused("R17", "type", R.read_graph, both)                     # every other route: unchanged

    def test_r18_text(self):
        self.refused("R18", "type", R.read_graphs, [G(labels=("C", 1))])
        self.refused("R18", "rule", R.read_graphs, [G(labels=("C", "\udcff", "O"))])    # E-rc25-01(b)
        self.refused("R18", "type", R.read_graphs, [G(object_id=5)])
        self.refused("R18", "type", R.read_graphs, [A(vertices=({"el": 1},))])
        self.refused("R18", "type", R.read_graphs, [G(edges=((0, 1, 1),))])

    def test_r19_r20(self):
        self.refused("R19", "rule", R.read_graphs, [G(labels=(), edges=())])
        R.read_graphs([G(vertex_sources=[])])
        self.refused("R20", "rule", R.read_graphs, [G(vertex_sources=["a"])])

    def test_r21_edges(self):
        R.read_graphs([G(edges=())])
        self.refused("R21", "value", R.read_graphs, [G(edges=((0, 1),))])
        self.refused("R21", "type", R.read_graphs, [G(edges=((True, 1, "1"),))])      # E-rc25-02
        self.refused("R21", "type", R.read_graphs, [G(edges=((0.0, 1, "1"),))])
        self.refused("R21", "rule", R.read_graphs, [G(edges=((0, 3, "1"),))])
        self.refused("R21", "rule", R.read_graphs, [G(edges=((-1, 0, "1"),))])
        self.refused("R21", "type", R.read_graphs, [A(edges=((0, 1, "1"),))])
        self.assertEqual(R.read_graph(A(edges=((0, 1, "1"),)), edge_text=True)["edges"], [(0, 1, "1")])

    def test_r22_simple(self):
        R.check_simple(R.read_graph(G()))
        R.check_simple(R.read_graph(G(edges=((0, 0, "1"),))))
        self.refused("R22", "rule", R.check_simple, R.read_graph(G(edges=((0, 1, "1"), (1, 0, "2")))))


def _standin_contains(pattern, host):
    pl, pe = pattern["vertex_labels"], {(min(a, b), max(a, b)): x for a, b, x in pattern["edges"]}
    hl, he = host["vertex_labels"], {(min(a, b), max(a, b)): x for a, b, x in host["edges"]}
    for m in itertools.permutations(range(len(hl)), len(pl)):
        if all(hl[m[i]] == pl[i] for i in range(len(pl))) and \
                all(he.get((min(m[a], m[b]), max(m[a], m[b]))) == x for (a, b), x in pe.items()):
            return True
    return False


def standin_incidence(patterns, hosts):
    return [[int(_standin_contains(p[0], h)) for p in patterns] for h in hosts]


class Results(Refuses, unittest.TestCase):
    def setUp(self):
        self.graphs = R.read_graphs([G(vertex_sources=["a", "b", "c"]), G(labels=("C", "N", "S")), G(labels=("O",),
                                                                                                       edges=())])

    def universe(self, **record):
        return R.Universe(record, 3)

    def test_r25_r26(self):
        R.result_dict({"patterns": []})
        self.refused("R25", "type", R.result_dict, [])
        self.assertEqual(R.result_dict(M({"a": 1}), mappings=True), {"a": 1})
        R.need({"patterns": 1, "arcs": 1, "graph_patterns": 1, "record": 1}, "result", "result")
        R.need({}, None, "result")
        e = self.refused("R26", "rule", R.need, {"patterns": 1, "arcs": 1, "record": 1}, "result", "result")
        self.assertIn("graph_patterns", str(e))
        self.refused("R26", "rule", R.pattern, {"extent": [0]}, self.universe(objects=3), "result")

    def test_r27_extent(self):
        u = self.universe(objects=2, object_universe=[2, 0])
        self.assertEqual(R.extent(T([I(2), 0]), u), [2, 0])
        self.refused("R27", "type", R.extent, [True], u)                    # E-rc25-02
        self.refused("R27", "type", R.extent, [0.0], u)
        self.refused("R27", "rule", R.extent, [3], u)
        self.refused("R27", "rule", R.extent, [1], u)
        self.refused("R27", "rule", R.extent, [0, 2, 0], u)                 # E50
        self.refused("R27", "type", R.extent, {0}, u)
        R.extent([0, 1, 2], self.universe())                                # no count: not restricted
        self.refused("R27", "rule", R.extent, [0, 3], self.universe())      # ... but held to the 3 graphs
        self.refused("R27", "rule", R.extent, [-1, 0], self.universe())

    def test_r28_r29(self):
        u = self.universe(objects=3)
        # Pass N (E-rc25-37): the u64 boundary without an extent (with one, delta <= |extent|: test_rc25_passn)
        self.assertEqual(R.pattern({"delta": 2 ** 64 - 1}, u)["delta"], 2 ** 64 - 1)
        self.refused("R28", "value", R.pattern, {"extent": [0], "delta": 2 ** 64}, u)
        self.refused("R28", "type", R.pattern, {"extent": [0], "delta": True}, u)
        self.assertEqual(R.arc(L([0, I(1)]), 2), (0, 1))
        self.refused("R29", "rule", R.arc, [0, 1, 2], 3)
        self.refused("R29", "rule", R.arc, [0, 2], 2)
        self.refused("R29", "type", R.arc, [0, False], 2)

    def test_r30_graph_pattern(self):
        u = self.universe(objects=3)
        d = R.graph_pattern({"id": S("x"), "canonical": "c", "vertex_labels": ["C", "N"], "edges": [[0, 1, "1"]],
                             "vertex_sources": [], "extent": [0, 1]}, u)
        self.assertEqual(d["edges"], [(0, 1, "1")])
        self.refused("R30", "type", R.graph_pattern, {"id": 1}, u)
        self.refused("R21", "rule", R.graph_pattern, {"vertex_labels": ["C"], "edges": [[0, 1, "1"]]}, u)
        self.refused("R18", "type", R.graph_pattern, {"vertex_labels": ["C", "N"], "edges": [[0, 1, 2]]}, u)
        self.refused("R30", "type", R.graph_pattern, {"vertex_labels": ["C"], "vertex_sources": [1]}, u)
        R.graph_pattern({"vertex_labels": ["C"], "vertex_sources": [1]}, u, save=False)

    def test_r31_rows(self):
        u = self.universe(objects=3)
        hosts = R.Hosts(self.graphs)
        d = {"vertex_labels": ["C", "N"], "edges": [[0, 1, "1"]], "extent": [0, 1],
             "occurrences": [(0, [0, 1]), {"graph": 0, "host_vertex": [0, 1], "host_source": ["a", "b"]}, L([1, T([0, 1])])]}
        out = R.graph_pattern(d, u, hosts)
        self.assertEqual(out["occurrences"], [(0, (0, 1)), (0, (0, 1)), (1, (0, 1))])
        pat = (["C", "N"], [(0, 1, "1")])
        for row in ([0], {"graph": 0, "host_vertex": [0, 1]}, 5):
            self.refused("R31", "rule", R.check_row, row, hosts, pat)
        self.refused("R31", "type", R.check_row, (True, [0, 1]), hosts, pat)      # E-rc25-02
        self.refused("R31", "rule", R.check_row, (3, [0, 1]), hosts, pat)
        self.refused("R31", "rule", R.check_row, (0, [0, 3]), hosts, pat)
        self.refused("R31", "rule", R.check_row, {"graph": 0, "host_vertex": [0, 1], "host_source": ["a", "x"]},
                     hosts, pat)
        self.refused("R31", "rule", R.check_row, (0, [0, 0]), hosts, pat)         # not one-to-one
        self.refused("R31", "rule", R.check_row, (0, [0]), hosts, pat)
        self.refused("R31", "rule", R.check_row, (0, [1, 2]), hosts, pat)         # labels
        self.refused("R31", "rule", R.check_row, (0, [0, 1]), hosts, (["C", "N"], [(0, 1, "2")]))   # edge label
        self.refused("R31", "rule", R.check_row, (0, [0, 2]), hosts, (["C", "O"], [(0, 1, "1")]))   # no edge
        R.check_row((0, [1, 2]), hosts)                                           # shape and ranges only
        # E-rc25-10 (preferred): routes that do not use rows do not read them
        R.graph_pattern({"vertex_labels": ["C"], "occurrences": [(9, [9])]}, u, hosts=None)

    def test_r31_attributed_resolved_labels(self):                              # A+ E23
        graphs = R.read_graphs([A()])
        sch = R.scheme({"name": "x", "vertex_attributes": ["el"], "edge_attributes": ["o"]})
        ok = (["C", "N"], [(0, 1, "1")])
        R.check_row((0, [0, 1]), R.Hosts(graphs, sch), ok)
        self.refused("R31", "rule", R.check_row, (0, [0, 1]), R.Hosts(graphs, sch), (["N", "C"], [(0, 1, "1")]))
        R.check_row((0, [0, 1]), R.Hosts(graphs), (["N", "C"], [(0, 1, "1")]))   # no scheme: edges only, as v1.5

    def test_r32_record_universe(self):
        u = self.universe(objects=2, object_universe=range(1, 3))
        self.assertEqual((u.written, u.members), ((1, 2), range(1, 3)))
        u = self.universe(objects=2, object_universe=[])                          # an empty list: the first graphs
        self.assertEqual(u.written, (0, 1))
        u = self.universe(objects=0)                                              # E-rc25-08 (D-8): none
        self.assertEqual(u.written, ())
        self.refused("R27", "rule", R.extent, [0], u)
        self.refused("R32", "rule", self.universe, objects=4)
        self.refused("R32", "rule", self.universe, objects=-1)
        self.refused("R32", "type", self.universe, objects=True)
        self.refused("R32", "rule", self.universe, objects=1, object_universe=[0, 1])
        self.refused("R32", "rule", self.universe, objects=2, object_universe=[0, 0])
        self.refused("R32", "rule", self.universe, objects=1, object_universe=[3])
        record, u = R.read_record({"objects": 2, "input_graphs": 3, "final_threshold": 1, "engine_version": S("v"),
                                   "object_universe": L([2, 0])}, 3)
        self.assertEqual((record["object_universe"], type(record["engine_version"])), ((2, 0), str))
        self.refused("R32", "value", R.read_record, {"input_graphs": -1}, 3)
        self.refused("R32", "type", R.read_record, {"engine_version": 1}, 3)

    def test_r33_r34(self):
        record, _ = R.read_record({"provenance": {S("a"): S("b")}, "wall_seconds": 1, "diagnostics": {"d": 0.5}}, 1)
        self.assertEqual((record["provenance"], record["wall_seconds"], record["diagnostics"]),
                         ({"a": "b"}, 1.0, {"d": 0.5}))
        self.refused("R33", "type", R.read_record, {"provenance": {"a": 1}}, 1)
        self.refused("R33", "rule", R.read_record, {"provenance": {"a\x00": "b"}}, 1)
        self.refused("R34", "rule", R.read_record, {"wall_seconds": "1"}, 1)
        self.refused("R34", "rule", R.read_record, {"wall_seconds": float("nan")}, 1)
        self.refused("R34", "rule", R.read_record, {"wall_seconds": 1e300}, 1)  # '%.6f' text over 63 bytes
        self.refused("R34", "rule", R.read_record, {"diagnostics": {"d\x00": 1}}, 1)
        self.refused("R34", "type", R.read_record, {"diagnostics": {1: 1}}, 1)



def _ids_hex(c):
    return c * 64


def pattern_id(token, canonical):
    """R45: a graph pattern's id from its canonical text (a test-local helper since rc25 Fix 1)."""
    return "SGP1." + token + "." + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class RunReuse(Refuses, unittest.TestCase):
    def setUp(self):
        self.graphs = R.read_graphs([G(), G(labels=("C", "C", "C"))])

    def test_r42_forms(self):
        tok = R.scheme_token(R.scheme({"name": "el", "vertex_attributes": ["a"]}))
        self.assertTrue(R.token_ok("raw") and R.token_ok(tok))
        for bad in ("raw~" + "0" * 12, "el~" + "0" * 11, "el~" + "A" * 12, "e l~" + "0" * 12, 5):
            self.assertFalse(R.token_ok(bad), bad)
        pid = pattern_id("raw", "canon")
        self.assertEqual(R.pattern_id_token(pid), "raw")
        self.assertIsNone(R.pattern_id_token("SGP1.raw." + "0" * 63))
        self.assertTrue(R.adapter_method_ok("adapter:x"))
        self.assertFalse(R.adapter_method_ok("adapter:") or R.adapter_method_ok("adapter:a\x00"))

    def test_r42_identity(self):
        ids = R.object_ids(self.graphs, R.FALLBACK_METHOD, "raw")
        good = {"record": {"label_scheme_token": "raw"}, "object_stable_ids": list(ids),
                "object_id_method": R.FALLBACK_METHOD}
        self.assertEqual(R.Identity(good, 2).ids, ids)
        R.Identity({"record": {}}, 2)                                       # absent: not verified
        for bad in ({"record": {"input_graphs_sha256": "x"}},
                    {"record": {"label_scheme_token": "bad token"}},
                    {"record": {}, "object_stable_ids": list(ids)},                      # ids without a method
                    {"record": {}, "object_stable_ids": list(ids), "object_id_method": R.FALLBACK_METHOD},  # no token
                    dict(good, object_stable_ids=list(ids)[:1]),
                    {"record": {"effective_config": {"object_id_scheme": "b"}}, "object_stable_ids": ["SGPO1A." + "0" * 64] * 2,
                     "object_id_method": "adapter:a"},                                   # IC (R44)
                    {"record": {"effective_config": {"label_scheme": {"name": "raw", "vertex_attributes": ["label"],
                                                                      "edge_attributes": ["label"], "token": "x~000000000000"}}}},
                    {"record": {}, "graph_patterns": [{"id": "SGP1.raw.zz"}]}):
            self.refused("R42", "rule", R.Identity, bad, 2)

    def test_r43_tokens(self):
        ident = R.Identity({"record": {"label_scheme_token": "raw"},
                            "graph_patterns": [{"id": pattern_id("raw", "c")}]}, 2)
        R.check_tokens(ident, "raw")
        self.refused("R43", "rule", R.check_tokens, ident, "el~" + "0" * 12)

    def test_r44_r45(self):
        self.assertTrue(R.ic_ok("adapter:a", "a") and R.ic_ok("adapter:a", None) and R.ic_ok(R.FALLBACK_METHOD, "b"))
        self.assertFalse(R.ic_ok("adapter:a", "b"))

    def test_r46_digest_and_ids(self):
        d = R.graphs_digest(self.graphs)
        R.check_run(self.graphs, {"record": {"input_graphs": 2, "input_graphs_sha256": d}})
        self.assertIsNone(R.check_run(self.graphs, {}))
        self.refused("R46", "rule", R.check_run, self.graphs, {"record": {"input_graphs": 3}})
        self.refused("R46", "rule", R.check_run, self.graphs[:1] + self.graphs[:1], {"record": {"input_graphs_sha256": d}})
        ids = R.object_ids(self.graphs, R.FALLBACK_METHOD, "raw")
        res = {"record": {"label_scheme_token": "raw"}, "object_stable_ids": ids, "object_id_method": R.FALLBACK_METHOD}
        R.check_run(self.graphs, res)
        self.refused("R46", "rule", R.check_run, self.graphs[::-1], res)
        self.refused("R46", "rule", R.check_run, self.graphs, res, method="adapter:x")

    def test_r46_digest_independent(self):
        g = R.read_graphs([G(edges=((1, 2, "2"), (1, 0, "1")))])
        line = json.dumps([["C", "N", "O"], [[0, 1, "1"], [1, 2, "2"]], [], ""], ensure_ascii=True,
                          separators=(",", ":"))
        self.assertEqual(R.graphs_digest(g), hashlib.sha256(b"sgpminer-run-graphs-1\n" + line.encode() + b"\n").hexdigest())

    def test_r46_aplus_and_e28(self):                                       # E-rc25-14, -19, -21, -22
        sch = R.scheme({"name": "x", "vertex_attributes": ["el"], "edge_attributes": ["o"]})
        att = R.read_graphs([A()])
        twin = R.read_graphs([G(labels=("C", "N"), edges=((0, 1, "1"),))])
        d = R.graphs_digest(att, sch)
        self.assertEqual(d, R.graphs_digest(twin))                          # V-POS-twin
        R.check_run(att, {"record": {"input_graphs_sha256": d}}, sch, ms=True)
        R.check_run(twin, {"record": {"input_graphs_sha256": d}}, sch, ms=True)
        self.refused("R46", "rule", R.check_run, att, {"record": {"input_graphs_sha256": "0" * 64}}, sch, ms=True)
        e = self.refused("R46", "rule", R.check_run, att, {"record": {}}, sch, ms=True)          # E28
        self.assertIn("attributed", str(e))
        mixed = [R.read_graph(g, at) for at, g in enumerate((G(), A()))]      # a mixed population (no R17 here)
        self.refused("R46", "rule", R.check_run, mixed, {"record": {}}, sch, ms=True)            # E28 extension
        self.refused("R46", "rule", R.check_run, mixed, {"record": {"input_graphs_sha256": d}}, sch, ms=True)
        R.check_run(twin, {"record": {}}, sch, ms=True)                     # labelled without digest: unchanged
        self.refused("R46", "rule", R.check_run, att, {"record": {"input_graphs_sha256": d}})   # E29: intent routes
        self.refused("R42", "rule", R.check_run, att, {"record": {"input_graphs_sha256": "x"}}, sch, ms=True)  # T-BAD-ID
        missing = R.read_graphs([A(vertices=({"el": "C"}, {"x": "N"}))])
        self.assertIsNone(R.graphs_digest(missing, sch))

    def test_object_ids_and_universe_id(self):
        ids = R.object_ids(R.read_graphs([G(object_id="m1"), G(object_id="m2")]), "adapter:inchi", "raw")
        self.assertEqual(ids[0], "SGPO1A." + hashlib.sha256(b"5:inchi2:m1").hexdigest())
        mixed = R.read_graphs([G(object_id="m1"), G()])                     # Observation 1
        self.assertEqual(R.object_ids(mixed, "adapter:inchi", "raw")[1], "")                  # v1.5 Python routes
        self.assertEqual(R.object_ids(mixed, "adapter:inchi", "raw", hash_missing=True)[1],  # v1.5 compiled loader
                         "SGPO1A." + hashlib.sha256(b"5:inchi0:").hexdigest())
        self.assertEqual(R.object_id_method(R.read_graphs([G(object_id="a")]), "s"), "adapter:s")
        self.assertEqual(R.object_id_method(self.graphs, ""), R.FALLBACK_METHOD)
        self.refused("R46", "rule", R.object_id_method, R.read_graphs([G(object_id="a"), G()]), "s")
        self.refused("R46", "rule", R.object_id_method, R.read_graphs([G(object_id="a")]), "")
        self.refused("R46", "rule", R.object_id_method, R.read_graphs([A()]), "")
        ids = ("b", "a", "c")
        u1 = R.universe_id(ids, (0, 1), 3, "scientific")
        self.assertEqual(u1, "SGPU1." + hashlib.sha256(b"U:\na\nb\n").hexdigest())
        self.assertEqual(R.universe_id(ids, (0,), 3, "all"), "SGPU1." + hashlib.sha256(b"U:\nb\nS:\na\nc\n").hexdigest())
        self.assertEqual(R.universe_id(ids, (0,), 3, "scientific", "m"),
                         "SGPU1." + hashlib.sha256(b"method=m\nU:\nb\n").hexdigest())

    def test_r47_settings(self):                                            # E-rc25-06 (D-6), E15, E16
        run = {"min_support": 2, "max_graph_size": "-1", "include_single_vertex": True, "support_universe": "all",
               "label_scheme": {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}}
        names = ("min_support", "max_graph_size", "include_single_vertex", "support_universe", "label_scheme")
        R.check_settings({"min_support": 2, "support_universe": "all"}, {"effective_config": run}, names)
        R.check_settings({"min_support": 2, "support_universe": "all-transactions"},
                         {"effective_config": run}, names)
        R.check_settings({}, {}, names)                                     # absent: not compared
        self.refused("R47", "rule", R.check_settings, {"min_support": 3, "support_universe": "all"},
                     {"effective_config": run}, names)
        self.refused("R47", "rule", R.check_settings, {"min_support": 2}, {"effective_config": run}, names)
        self.refused("R47", "rule", R.check_settings, {"min_support": 2, "support_universe": "all"},
                     {"effective_config": dict(run, max_graph_size=-1)}, names)     # E15: unreadable scalar
        self.refused("R47", "rule", R.check_settings, {"min_support": 2, "support_universe": "all"},
                     {"effective_config": {k: v for k, v in run.items() if k != "min_support"}}, names)   # E16
        self.refused("R47", "rule", R.check_settings, {}, {"effective_config": []}, names)
        self.refused("R47", "rule", R.check_settings, {"min_support": 2, "support_universe": "all",
                                                       "label_scheme": R.scheme({"name": "x", "vertex_attributes": ["a"]})},
                     {"effective_config": run}, names)

    def test_r48_selection(self):                                           # E-rc25-07 (D-7), E35
        u = R.Universe({"objects": 2}, 3)
        self.assertIsNone(R.selection_used({}, 3, rebind=False))
        self.assertEqual(R.selection_used({}, 3, rebind=True), [0, 1, 2])
        R.check_selection({}, u, 3, rebind=False)                           # a save compares only a given one
        self.refused("R48", "rule", R.check_selection, {}, u, 3, rebind=True)
        R.check_selection({"objects": 2}, u, 3, rebind=False)
        R.check_selection({"object_universe": (1, 0)}, u, 3, rebind=True)
        self.refused("R48", "rule", R.check_selection, {"object_universe": (1, 2)}, u, 3, rebind=False)

    def test_r49_recheck(self):
        graphs = R.read_graphs([G(), G(labels=("C", "S", "O"))])
        u = R.Universe({"objects": 2}, 2)
        hosts = R.Hosts(graphs)
        d = R.graph_pattern({"vertex_labels": ["C", "N"], "edges": [[0, 1, "1"]], "extent": [0],
                             "occurrences": [(0, [0, 1])]}, u, hosts)
        R.recheck(graphs, [d], u.written, standin_incidence)
        R.recheck(graphs, [], u.written, None)                                  # no saved patterns
        wrong = dict(d, extent=[0, 1])
        self.refused("R49", "rule", R.recheck, graphs, [wrong], u.written, standin_incidence)
        self.refused("R49", "rule", R.recheck, graphs, [d], u.written, lambda p, h: [[2]] * len(h))   # bad answer
        self.refused("R22", "rule", R.recheck, R.read_graphs([G(edges=((0, 1, "1"), (1, 0, "1")))]), [d], (0,),
                     standin_incidence)


if __name__ == "__main__":
    unittest.main()
