# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""mine()'s settings refusals that do not involve a pattern cap.
Requirement (tests/test_mine_checks.py, engine/prebuilt/sgpminer/__init__.py _check_mine): on every mine
route, before any compiled call, with exactly this class and text:
  duplicate object_universe positions -> Error "'object_universe' has a position more than once";
  objects with a non-empty object_universe -> Error "give 'objects' or 'object_universe', not both";
  an explicitly empty selection ([], (), range(0), and with objects=2) -> Error "the object selection is empty; ...";
  a label_scheme without name or vertex_attributes ({}, {"name": "a"}, {"vertex_attributes": ["x"]}) -> KeyError.
Pattern caps are not used here (see test_v11_a2_mine_cap_boundary)."""
import unittest

import v11_common as C

EMPTY = "the object selection is empty; give at least one object, or leave it out to use all graphs"


class MineSettingsRefusals(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.routes = C.mine_routes(self.calls, self.fail)

    def refused(self, graphs, config, kind, message):
        for route, s, call in self.routes:
            with self.subTest(route=route, config=repr(config)):
                del self.calls[:]
                with self.assertRaises(Exception) as e:
                    call(graphs, dict(config))
                self.assertEqual(self.calls, [], "a compiled call was made before the refusal")
                self.assertIs(type(e.exception), s.Error if kind == "Error" else kind)
                self.assertTrue(e.exception.args)  # wording not compared (RD v1.0 §0.2)

    def test_selection_and_scheme_refusals_come_before_the_engine(self):
        two = [C.graph(), C.graph()]
        self.refused(two, {"object_universe": [1, 1]}, "Error", "'object_universe' has a position more than once")
        self.refused(two, {"objects": 1, "object_universe": [0]}, "Error", "give 'objects' or 'object_universe', not both")
        for config in ({"object_universe": []}, {"object_universe": ()}, {"object_universe": range(0)},
                       {"objects": 2, "object_universe": []}):
            self.refused(two, config, "Error", EMPTY)
        for scheme in ({}, {"name": "a"}, {"vertex_attributes": ["x"]}):
            self.refused([C.attributed()], {"label_scheme": scheme}, KeyError,
                         "'label_scheme' needs 'name' and 'vertex_attributes'")

    def test_control_valid_settings_reach_the_stand_in_once(self):
        """Control: the same routes accept valid settings and call the (recording) stand-in mine exactly once."""
        for route, s, call in self.routes:
            with self.subTest(route=route):
                del self.calls[:]
                call([C.graph(), C.graph()], {"object_universe": [0, 1], "min_support": 1})
                self.assertEqual(self.calls, ["mine"])
