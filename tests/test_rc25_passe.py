# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass E (duplication audit): the E-rc25-02 route-level cases the audit found untested, and the
one record-count rule (R32). A refused case raises sgpminer.Error before any compiled call; each refused case has an
accepted twin that reaches the stand-in, so only the True/False position refuses it. Stand-in engine only."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as _iso  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

_GP = {"vertex_labels": ["A", "A"], "edges": [[0, 1, "x"]], "extent": [0, 1], "occurrences": [[0, [0, 1]]]}


def _graphs(k=3):
    return [_iso.g(2, [(0, 1, "x")]) for _ in range(k)]


def _result(universe=(0, 1, 2), extents=([0, 1],), arcs=(), gps=()):
    r = _iso.result(list(universe), [list(e) for e in extents])
    r["arcs"], r["graph_patterns"] = [list(a) for a in arcs], [dict(d) for d in gps]
    return r


class Case(_iso.Base):
    def refused_then_accepted(self, name, call, bad, good):
        """`call(bad)` refused (sgpminer.Error, no stand-in call); `call(good)` reaches the stand-in's `name`."""
        self.e.CALLS.clear()
        self.refused(call, bad)
        self.e.CALLS.clear()
        call(good)
        self.assertIn(name, [c[0] for c in self.e.CALLS], "the accepted twin did not reach the stand-in")


class SettingsUniverse(Case):
    """(i) A True or False member of the settings' object_universe on compute_intents, Miner.intents and fca.build."""

    def test_a_settings_universe_member(self):
        s, r = self.s, _result(universe=(0, 1))
        routes = (("compute_intents", lambda u: s.compute_intents(_graphs(), r, object_universe=u)),
                  ("compute_intents", lambda u: s.Miner(object_universe=u).intents(_graphs(), r)),
                  ("fca_build", lambda u: s.fca.build(_graphs(), r, object_universe=u)))
        for at, (name, call) in enumerate(routes):
            for bad in ([0, True], [False, 1], (0, True)):
                with self.subTest(route=at, universe=bad):
                    self.refused_then_accepted(name, call, bad, [0, 1])


class MinerIntentsPositions(Case):
    """(ii) Miner.intents: a True or False position in the result (record universe, extent, arc, graph-pattern extent,
    occurrence graph and vertex)."""

    def test_a_result_position(self):
        gp = dict(_GP)
        cases = {"universe member": (_result(universe=(True, 0), extents=([0],)), _result(universe=(1, 0), extents=([0],))),
                 "extent member": (_result(extents=([True],)), _result(extents=([1],))),
                 "arc": (_result(extents=([0, 1], [0]), arcs=([0, True],)), _result(extents=([0, 1], [0]), arcs=([0, 1],))),
                 "graph-pattern extent": (_result(gps=(dict(gp, extent=[True]),)), _result(gps=(dict(gp, extent=[1]),))),
                 "occurrence graph": (_result(gps=(dict(gp, occurrences=[[True, [0, 1]]]),)),
                                      _result(gps=(dict(gp, occurrences=[[1, [0, 1]]]),))),
                 "occurrence vertex": (_result(gps=(dict(gp, occurrences=[[0, [True, 0]]]),)),
                                       _result(gps=(dict(gp, occurrences=[[0, [1, 0]]]),)))}
        for position, (bad, good) in cases.items():
            with self.subTest(position=position):
                if position.startswith("occurrence"):      # rc25 Pass M, E-rc25-10: a row of a result that is not a
                    for r in (bad, good):                 # loaded one is not read; both reach the stand-in, without rows
                        self.e.CALLS.clear()
                        self.s.Miner().intents(_graphs(), r)
                        made = [c for c in self.e.CALLS if c[0] == "compute_intents"]
                        self.assertEqual(len(made), 1)
                        self.assertNotIn("occurrences", made[0][1][1]["graph_patterns"][0])
                    continue
                self.refused_then_accepted("compute_intents", lambda r: self.s.Miner().intents(_graphs(), r), bad, good)


class GraphPatternEdge(Case):
    """(iii) A True or False endpoint inside a graph pattern's edges, on compute_intents, Miner.intents and fca.build."""

    def test_a_graph_pattern_edge_endpoint(self):
        s = self.s
        routes = (("compute_intents", lambda r: s.compute_intents(_graphs(), r)),
                  ("compute_intents", lambda r: s.Miner().intents(_graphs(), r)),
                  ("fca_build", lambda r: s.fca.build(_graphs(), r)))
        good = _result(gps=(dict(_GP, edges=[[1, 0, "x"]]),))
        for at, (name, call) in enumerate(routes):
            for edge in ([True, 0, "x"], [1, False, "x"]):
                with self.subTest(route=at, edge=edge):
                    self.refused_then_accepted(name, call, _result(gps=(dict(_GP, edges=[edge]),)), good)


class FindOccurrencesPattern(Case):
    """(iv) find_occurrences with a True or False endpoint in the PATTERN (the host side: test_python_boundary)."""

    def test_a_pattern_edge_endpoint(self):
        host = _iso.g(2, [(0, 1, "x")])
        for edge in ((True, 0, "x"), (1, False, "x")):
            with self.subTest(edge=edge):
                self.refused_then_accepted("find_occurrences", lambda p: self.s.find_occurrences(p, host),
                                           _iso.g(2, [edge]), _iso.g(2, [(1, 0, "x")]))


class RecordCount(Case):
    """R32: one rule for the record's object count (0 to the graph count), with v1.5's two texts on every route; the
    snapshot routes read it in the skip mode (a stored whole number; other values left to the binding)."""

    def test_the_one_rule(self):
        with open(os.path.join(HERE, "data", "v15_reference", "__init__.py"), encoding="utf-8") as f:
            v15 = f.read()
        r = self.s._r
        for v, skip in ((-1, False), (4, False), (-1, True), (4, True)):
            with self.subTest(value=v, skip=skip), self.assertRaises(r.Refusal) as cm:
                r.object_count(v, 3, skip=skip)
            self.assertEqual((cm.exception.rule, cm.exception.kind), ("R32", "rule"))
            self.assertIn('= "' + str(cm.exception) + '"', v15, "not one of v1.5's texts")
        self.assertEqual([r.object_count(v, 3, skip=True) for v in (0, 3, True, "a", None)], [0, 3, 1, None, None])
        with self.assertRaises(r.Refusal):
            r.object_count(True, 3)                     # the save routes: True and False are not counts


if __name__ == "__main__":
    unittest.main()
