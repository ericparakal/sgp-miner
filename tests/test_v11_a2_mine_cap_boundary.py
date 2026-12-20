# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""mine()'s pattern-cap checks at the settings boundary ONLY.
Nothing is mined: the boundary function _checked_mine_inputs is called directly, and every compiled function of the
stand-in fails the test if called (mine included, for the acceptance part).
Requirement (engine/prebuilt/sgpminer/__init__.py _check_mine): max_pattern_number True is refused with TypeError
"'max_pattern_number' is True or False, not a whole number" before any compiled call, on every mine route; the
permitted caps 1 and 1000 pass the boundary unchanged (exact int, same value).
Not used here: False (a zero cap), 0, negative caps, 2**64 - 1 and every cap >= 2**64."""
import unittest

import v11_common as C


class MineCapBoundary(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.routes = C.mine_routes(self.calls, self.fail)

    def test_a_true_cap_is_refused_before_the_engine(self):
        for route, s, call in self.routes:
            with self.subTest(route=route):
                del self.calls[:]
                with self.assertRaises(TypeError) as e:
                    call([C.graph()], {"max_pattern_number": True})
                self.assertTrue(e.exception.args)  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(self.calls, [])

    def test_permitted_caps_pass_the_boundary_unchanged(self):
        packages = {id(s): s for _r, s, _c in self.routes}.values()
        for s in packages:
            for cap in (1, 1000):
                with self.subTest(package=s.__file__, cap=cap):
                    del self.calls[:]
                    try:
                        _g, config = s._checked_mine_inputs([C.graph()], {"max_pattern_number": cap})
                    except Exception as e:                      # a refusal of a permitted cap is a FAIL, not an error
                        self.fail("the permitted cap %d was refused: %s: %s" % (cap, type(e).__name__, e))
                    self.assertIs(type(config["max_pattern_number"]), int)
                    self.assertEqual(config["max_pattern_number"], cap)
                    self.assertEqual(self.calls, [], "the boundary check made a compiled call")
