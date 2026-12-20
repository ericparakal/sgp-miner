# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""fca.load and a concept-set file whose declared size does not match its own content (stand-in engine; no compiled
engine is loaded).

The engine sizes a bit set of `input_graph_count` positions (or `objects` when the count is 0) for every concept. A file
that declares more positions than the stable object IDs it lists is refused with the invalid-file text before any
stand-in call; files whose declared size fits their list reach the stand-in as before."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_python_boundary as _iso  # noqa: E402
import test_fca_load_checks as _fl  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()


class DeclaredSize(unittest.TestCase):
    setUp, tearDown = _fl.LoadChecks.setUp, _fl.LoadChecks.tearDown
    write, refused, accepted, changed = (_fl.LoadChecks.write, _fl.LoadChecks.refused, _fl.LoadChecks.accepted,
                                         _fl.LoadChecks.changed)

    def test_a_huge_declared_count_is_refused(self):           # 2147483647 declared in a small file
        self.refused(self.changed(lambda d: d["universe"].update(input_graph_count=2147483647)))

    def test_a_count_above_the_listed_ids_is_refused(self):
        for count in (5, 64, 1 << 40):
            with self.subTest(count=count):
                self.e.CALLS.clear()
                self.refused(self.changed(lambda d: d["universe"].update(input_graph_count=count)))

    def test_with_count_zero_objects_above_the_listed_ids_is_refused(self):
        for objects in (5, 2147483647):
            with self.subTest(objects=objects):
                self.e.CALLS.clear()
                self.refused(self.changed(lambda d: d["universe"].update(input_graph_count=0, objects=objects,
                                                                         object_universe=[])))

    def test_a_count_equal_to_the_listed_ids_is_accepted(self):
        self.accepted(self.changed(lambda d: d["universe"].update(input_graph_count=4)))

    def test_with_count_zero_objects_up_to_the_listed_ids_is_accepted(self):
        for objects in (3, 4):
            with self.subTest(objects=objects):
                self.e.CALLS.clear()
                self.accepted(self.changed(lambda d: d["universe"].update(input_graph_count=0, objects=objects,
                                                                          object_universe=list(range(objects)))))


if __name__ == "__main__":
    unittest.main()
