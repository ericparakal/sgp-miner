# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Removal pass D (duplication audit): observations of single implementations that no other test
observes directly. Stand-in engine only; no compiled engine is loaded."""
import os, sys, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as _iso  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

_GP = {"vertex_labels": ["A", "A"], "edges": [[0, 1, "x"]], "extent": [0, 1], "occurrences": [[0, [0, 1]]]}


def _graphs():
    return [_iso.g(2, [(0, 1, "x")]) for _ in range(3)]


def _result(arcs=(), **gp):
    r = _iso.result([0, 1, 2], [[0, 1]])
    r["arcs"] = [list(a) for a in arcs]
    r["graph_patterns"] = [dict(_GP, **gp)]
    return r


class SnapshotRoutes(_iso.Base):
    """N1: the intent/FCA routes check an arc and a graph-pattern extent by RULES' rules in the skip mode: the whole
    positions in range (True and False refused), the values the binding decides left to it, and a graph-pattern extent
    may name a member twice, as in v1.5 (sgpminer.Error; wording not compared). rc25 Pass M (E-rc25-10): an occurrence
    row of a result that is not a loaded one is no longer read on these routes (the loaded-result recheck still reads
    it: test_rc25_passm)."""

    ROUTES = (("compute_intents", lambda s: s.compute_intents), ("fca_build", lambda s: s.fca.build))

    def each(self, accepted, refused):
        for name, route in self.ROUTES:
            for r in accepted:
                with self.subTest(route=name, accepted=r):
                    self.e.CALLS.clear()
                    self.passed(name, route(self.s), _graphs(), r)
            for r in refused:
                with self.subTest(route=name, refused=r):
                    self.e.CALLS.clear()
                    self.refused(route(self.s), _graphs(), r)

    def test_a_graph_pattern_extent(self):
        self.each([_result(extent=x) for x in ([0, 0], [2, 0, 2], [0, "a", 0])],
                  [_result(extent=x) for x in ([0, 5], [True], ["a", 5])])

    def test_an_arc(self):
        # E-rc25-42: the accepted arc is a strict cover ([0] strictly inside [0, 1]); a self-arc is refused
        cover = _result(arcs=[[0, 1]])
        cover["patterns"] = _iso.result([0, 1, 2], [[0, 1], [0]])["patterns"]
        self.each([cover], [_result(arcs=[a]) for a in ([0, 0], [0, 1], [True, 0], ["a", 5], [0])])

    def test_an_occurrence_row(self):
        self.each([_result(occurrences=[o]) for o in ([0, [0, 1]], ["a", [0, 7]], [0, [0, 7]], [5, [0, 1]], [0, [True, 0]],
                                                      [0, [7, "a"]])], [])


class EngineUniverse(_iso.Base):
    """N3: the one derivation of the object universe as the engine derives it: the record's non-empty list, else the
    settings' non-empty object_universe, else None."""

    def test_the_derivation(self):
        u = self.s._engine_universe
        self.assertEqual(u([1, 0], {"object_universe": [0]}), [1, 0])
        self.assertEqual(u([], {"object_universe": (0, 1)}), (0, 1))
        self.assertEqual(u(None, {"object_universe": range(2)}), range(2))
        self.assertIsNone(u(None, {"object_universe": []}))
        self.assertIsNone(u(range(0), None))


class Spellings(_iso.Base):
    """N4: the memory-saving writer refuses an unknown spelling with the package's one check (its own class and text); a
    text subclass is read by its str() text, as before."""

    def test_the_writers_refusal(self):
        import streaming_interchange as si

        class T(str):
            def __str__(self):
                return "all"
        with mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            self.assertEqual(si._canonical("support_universe", T("x")), "all-transactions")
            for value, shown in (("no", "'no'"), (1.5, "<float object>"), ("\ud800", "'\\ud800'")):
                with self.subTest(value=shown), self.assertRaises(si.InterchangeError) as cm:
                    si._canonical("tie_rule", value)
                self.assertEqual(str(cm.exception), "tie_rule: unknown value " + shown + "; accepted values: " +
                                 ", ".join(repr(k) for k in self.s._r.SPELLINGS["tie_rule"]))


if __name__ == "__main__":
    unittest.main()
