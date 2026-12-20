# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Each lower-bound check of the input contract on its own. Each input below is refused by only one check:
the value is below the allowed range, and no other check refuses it.
Stand-in engine; no engine is loaded."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_python_boundary import Base, engine_not_loaded, g  # noqa: E402
from test_input_contract import result  # noqa: E402
import test_python_boundary as _iso  # noqa: E402  (stand-in isolation: the sgpminer modules are put back afterwards)
setUpModule, tearDownModule = _iso.module_isolation()


def gp(occ):
    return [{"id": "p", "vertex_labels": ["A"], "edges": [], "extent": [0], "occurrences": occ}]


class LowerBounds(Base):
    G = [g(1, []), g(1, []), g(1, [])]

    def test_s2_settings_universe_negative(self):
        self.refused(self.s.fca.build, self.G, result([[0]], universe=(0,)), object_universe=[-1, 0])

    def test_s3_arc_negative(self):
        self.refused(self.s.save_result, result([[0], [1]], arcs=[(0, -1)]), self.G, "out")

    def test_s4_occurrence_graph_negative(self):
        self.refused(self.s.save_result, result([[0]], gps=gp([(-1, [])])), self.G, "out")

    def test_s5_host_vertex_negative(self):
        self.refused(self.s.save_result, result([[0]], gps=gp([(0, [-1])])), self.G, "out")

    def test_s6_full_lattice_extent_negative(self):
        pop = [{"id": "a", "vertex_labels": ["A"], "edges": [], "extent": [-1]}]
        self.refused(self.s.fca.full_lattice, pop, 2)

    def test_s7_record_objects_negative(self):
        r = result([[0]], objects=-1)
        del r["record"]["object_universe"]
        self.refused(self.s.save_result, r, self.G, "out")

    def test_engine_never_loaded(self):
        engine_not_loaded()


if __name__ == "__main__":
    unittest.main()
