# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""fca.full_lattice refuses a population whose object universe does not start at the first
graph, before any engine call. compute_intents refuses such universes too. Stand-in engine; no engine is loaded."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_python_boundary import Base, engine_not_loaded, g  # noqa: E402
from test_input_contract import result, gen  # noqa: E402
import test_python_boundary as _iso  # noqa: E402  (stand-in isolation: the sgpminer modules are put back afterwards)
setUpModule, tearDownModule = _iso.module_isolation()

MSG = "fca.full_lattice refuses this population: its object universe does not start at the first graph (version 1.0)"


def pop(*extents):
    return [{"id": "p%d" % i, "vertex_labels": ["A"], "edges": [], "extent": list(e)} for i, e in enumerate(extents)]


class FullLattice(Base):
    def test_prefix_population_is_passed_unchanged(self):
        p = pop([0, 1], [1])
        self.s.fca.full_lattice(p, 2, 5)
        (name, (sent, objects, limit), _), = self.e.CALLS
        self.assertEqual((name, sent, objects, limit), ("fca_full_lattice", pop([0, 1], [1]), 2, 5))

    def test_non_prefix_population_is_refused(self):
        self.assertTrue(self.refused(self.s.fca.full_lattice, pop([0], [1, 2]), 2))  # wording not compared (RD v1.0 §0.2)

    def test_every_pattern_is_checked(self):
        self.refused(self.s.fca.full_lattice, pop([0], [0], [3]), 2)

    def test_every_container_is_checked(self):
        self.refused(self.s.fca.full_lattice, gen(pop([0], [5])), 2)
        self.refused(self.s.fca.full_lattice, tuple(pop([0], [5])), 2)

    def test_objects_limits(self):
        for bad in (-1, 1 << 63):
            self.refused(self.s.fca.full_lattice, pop([0]), bad)
        self.s.fca.full_lattice(pop([0]), (1 << 63) - 1)
        self.assertEqual(len(self.e.CALLS), 1)


class OtherRoutesUnchanged(Base):
    G = [g(1, []), g(1, []), g(1, [])]

    def test_build_and_save_refuse_a_non_prefix_universe(self):
        # Version 1.0 refuses it on these routes too (the covers index a bit set sized for the first `objects` graphs).
        msg = "fca.build and fca.save refuse this result: its object universe is not the first 'objects' graphs (version 1.0)"
        for call in (lambda r, **c: self.s.fca.build(self.G, r, **c), lambda r, **c: self.s.fca.save(self.G, r, "x.json", **c)):
            self.assertTrue(self.refused(call, result([[1, 2], [2]], universe=(1, 2)), object_universe=[1, 2]))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_compute_intents_refuses_a_non_prefix_universe(self):
        # the intent route takes the first graphs only (version 1.0).
        msg = "compute_intents and Miner.intents refuse an object universe that is not the first graphs (version 1.0)"
        self.assertTrue(self.refused(self.s.compute_intents, self.G, result([[1, 2]], universe=(1, 2))))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_engine_never_loaded(self):
        engine_not_loaded()


if __name__ == "__main__":
    unittest.main()
