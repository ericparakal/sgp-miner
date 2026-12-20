# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Direct regression tests of the correction of this version (no compiled engine is loaded: the package's own Python
code runs with the faithful stand-in `_sgpminer` of test_python_boundary). Expected behaviour comes from the engine's
readers (engine/source/python/src/_sgpminer.cpp: compute_intents reads each result pattern's extent; fca_build's reader
reads each pattern's extent and then its delta; the population reader reads each member's graph (vertex_labels), then
its id (text), then its extent; every one is required, read in stored order, and the first fault is refused), never
from the package's helpers. No file, socket, device or process is made.

- On fca.build, compute_intents, Miner.intents, fca.equivalence_classes and fca.full_lattice, the repeated-member check
  (E50) stops at the first item the engine's reader refuses: a malformed earlier pattern or population member followed
  by a later repeat reaches the engine as before (the engine's refusal of the earlier item comes first).
- A repeat that the engine's reader meets before the malformed item is still refused (E50).
- Valid patterns and members never stop the check: a repeat after any number of valid ones is refused."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_python_boundary as PB  # noqa: E402
from test_python_boundary import g  # noqa: E402
from test_input_contract import result  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()

PATTERN_REPEATED = "a pattern's extent names the same object more than once"
GP_REPEATED = "a graph pattern's extent names the same object more than once"
COMPILED = ("fca_build", "compute_intents", "fca_equivalence_classes", "fca_full_lattice")


class Int(int):
    """An int subclass: the engine reads its stored value."""


class Text(str):
    """A str subclass: the engine reads it as text."""


def member(i, extent):
    return {"id": "p%d" % i, "vertex_labels": ["A"], "edges": [], "extent": list(extent)}


class Case(PB.Base):
    G = [g(1, []), g(1, []), g(1, [])]

    def result_routes(self, delta_read):
        """(name, call(result)) of the result routes; with delta_read only fca.build (its reader reads the delta)."""
        s, G = self.s, self.G
        routes = [("fca.build", lambda r: s.fca.build(G, r))]
        if not delta_read:
            routes += [("compute_intents", lambda r: s.compute_intents(G, r)),
                       ("Miner.intents", lambda r: s.Miner().intents(G, r))]
        return routes

    def population_routes(self):
        s = self.s
        return [("fca.equivalence_classes", lambda p: s.fca.equivalence_classes(p)),
                ("fca.full_lattice", lambda p: s.fca.full_lattice(p, 3))]

    def reaches(self, call, arg):
        self.e.CALLS.clear()
        try:
            call(arg)
        except self.s.Error as e:
            if str(e) in (PATTERN_REPEATED, GP_REPEATED):
                self.fail("the repeat check refused before the engine's refusal of an earlier item")
            raise
        return [c[0] for c in self.e.CALLS if c[0] in COMPILED]

    def refused_as_repeat(self, call, arg, text):
        self.e.CALLS.clear()
        with self.assertRaises(self.s.Error) as cm:
            call(arg)
        self.assertIs(type(cm.exception), self.s.Error)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual([c for c in self.e.CALLS if c[0] in COMPILED], [], "a compiled call ran before the refusal")


def faulty_results():
    """(label, edit of an earlier pattern, read by every result route?) The engine's result readers refuse each."""
    return [("pattern not a dict", lambda r: r["patterns"].__setitem__(0, 5), True),
            ("pattern a list", lambda r: r["patterns"].__setitem__(0, [0]), True),
            ("pattern None", lambda r: r["patterns"].__setitem__(0, None), True),
            ("no extent", lambda r: r["patterns"][0].pop("extent"), True),
            ("no delta", lambda r: r["patterns"][0].pop("delta"), False),
            ("delta text", lambda r: r["patterns"][0].update(delta="1"), False),
            ("delta -1", lambda r: r["patterns"][0].update(delta=-1), False),
            ("delta 2**64", lambda r: r["patterns"][0].update(delta=1 << 64), False),
            ("delta 1.0", lambda r: r["patterns"][0].update(delta=1.0), False)]


def faulty_members():
    """(label, edit of an earlier population member). The engine's population reader refuses each."""
    return [("no vertex_labels", lambda p: p.pop("vertex_labels")),
            ("no id", lambda p: p.pop("id")),
            ("id not text", lambda p: p.update(id=5)),
            ("no extent", lambda p: p.pop("extent"))]


class RepeatsTheReaderMeetsFirstAreStillRefused(Case):
    def test_a_repeat_before_the_malformed_pattern(self):
        for label, edit, every_route in faulty_results():
            for name, call in self.result_routes(delta_read=not every_route):
                with self.subTest(route=name, fault=label):
                    r = result([[1, 1], [0]], objects=3)
                    holder = {"patterns": r["patterns"][1:]}
                    edit(holder)
                    r["patterns"][1:] = holder["patterns"]
                    self.refused_as_repeat(call, r, PATTERN_REPEATED)
        for label, edit in faulty_members():
            for name, call in self.population_routes():
                with self.subTest(route=name, fault=label):
                    later = member(1, [0])
                    edit(later)
                    self.refused_as_repeat(call, [member(0, [1, 1]), later], GP_REPEATED)

    def test_fca_build_reads_the_extent_before_the_delta_of_the_same_pattern(self):
        for label, edit, every_route in faulty_results():
            if every_route:
                continue
            with self.subTest(fault=label):
                r = result([[1, 1]], objects=3)
                edit(r)
                self.refused_as_repeat(lambda x: self.s.fca.build(self.G, x), r, PATTERN_REPEATED)

    def test_a_delta_the_intent_routes_do_not_read_does_not_stop_the_check(self):
        for label, edit, every_route in faulty_results():
            if every_route:
                continue
            for name, call in self.result_routes(delta_read=False)[1:]:
                with self.subTest(route=name, fault=label):
                    r = result([[0], [1, 1]], objects=3)
                    edit(r)
                    self.refused_as_repeat(call, r, PATTERN_REPEATED)


class ValidItemsNeverStopTheCheck(Case):
    def test_result_routes(self):
        for delta in (0, 1, True, False, Int(2), (1 << 64) - 1):
            for name, call in self.result_routes(delta_read=False):
                with self.subTest(route=name, delta=delta):
                    r = result([[0], [1], [2, 0, 2]], objects=3)
                    for p in r["patterns"]:
                        p["delta"] = delta
                    self.refused_as_repeat(call, r, PATTERN_REPEATED)

    def test_population_routes(self):
        for ident in ("p", Text("p"), ""):
            for name, call in self.population_routes():
                with self.subTest(route=name, id=ident):
                    pop = [dict(member(0, [0]), id=ident), dict(member(1, [1, 0]), id=ident), member(2, [2, 1, 2])]
                    self.refused_as_repeat(call, pop, GP_REPEATED)

    def test_valid_inputs_reach_the_engine_unchanged(self):
        for name, call in self.result_routes(delta_read=False):
            with self.subTest(route=name):
                self.assertEqual(len(self.reaches(call, result([[0], [1], [0, 2]], objects=3))), 1)
        for name, call in self.population_routes():
            with self.subTest(route=name):
                self.assertEqual(len(self.reaches(call, [member(0, [0]), member(1, [0, 1])])), 1)


if __name__ == "__main__":
    unittest.main()
