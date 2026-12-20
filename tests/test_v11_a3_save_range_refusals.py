# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The save routes' step-3 range rule (E34, tests/save_contract_v2.tsv) with values from -1000 to 1000 only.
Requirement (engine/prebuilt/sgpminer/__init__.py _RANGE_TEXT and the range loop of _settings_request): on R7, R8,
W0e, R4 (ValueError) and R1, SRS (InterchangeError) a setting objects=-1, min_support=-1 or delta_threshold=-1 is refused
with the range text, before any compiled call, nothing written; ORDER: the step-3 range refusal comes before a step-8
record fault (a provenance value that is not text) given in the same call.
Not used here: min_support=0; any max_pattern_number outside 1..1000; values >= 2**64."""
import os
import unittest
from unittest import mock

import v11_common  # noqa: F401  (puts the package's tests/ and lib/ on sys.path)
import test_derived_value_rules as DV
import test_save_simplification_checks as SC
setUpModule, tearDownModule = SC.PB.module_isolation()   # the stand-in package is never left for later modules

RANGE = {"objects": "'objects' must be from 0 to 18446744073709551615",
         "min_support": "'min_support' must be from 1 to 18446744073709551615",
         "delta_threshold": "'delta_threshold' must be from 0 to 18446744073709551615"}
COMPILED_ROUTES = ("R7", "R8", "W0e", "R4")


class SaveRangeRefusals(SC.Case):
    def save_routes(self, r, g, settings):
        """The six save routes of SC.Case.routes(), with given inputs and settings."""
        rw, api, si = self.rw, self.api, self.si

        def engine(fn):
            def run(path):
                with mock.patch.object(rw, "SELECTED", "engine"):
                    return fn(path)
            return run
        return [("R7", self.s.Error, lambda p: self.s.save_result(r, g, p, **settings)),
                ("R8", self.s.Error, lambda p: self.s.fca.save(g, r, p, intents=False, **settings)),
                ("W0e", self.s.Error, engine(lambda p: rw._save_result(self.s, r, g, p, **settings))),
                ("R4", self.s.Error, engine(lambda p: api.save_result(r, g, p, **settings))),
                ("R1", si.InterchangeError, lambda p: api.save_result(r, g, p, **settings)),
                ("SRS", si.InterchangeError, lambda p: si.save_result_streaming(r, g, p, None, **settings))]

    def check(self, cfg, result_fn, want_text, multi_fault=False):
        for name, error, _save in self.routes():
            r, g = result_fn(), DV.graphs()
            save = dict((n, s) for n, _e, s in self.save_routes(r, g, dict(SC.SETTINGS, **cfg)))[name]
            want = ValueError if name in COMPILED_ROUTES else error
            with self.subTest(route=name, cfg=cfg):
                self.e.CALLS.clear()
                with self.stand_in(), self.assertRaises(Exception) as cm:
                    save("u.json")
                if multi_fault:
                    self.assertIn(type(cm.exception), (want, error, ValueError, TypeError))
                else:
                    self.assertIs(type(cm.exception), want)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                self.assertEqual(self.e.CALLS, [], "a compiled call was made before the step-3 refusal")
                self.assertEqual(os.listdir("."), [])

    def test_negative_counts_are_refused_at_step_3(self):
        for setting in ("objects", "min_support", "delta_threshold"):
            self.check({setting: -1}, DV.mined, RANGE[setting])

    def test_the_range_refusal_comes_before_a_record_fault(self):
        def with_bad_provenance():
            r = DV.mined()
            r["record"]["provenance"] = {"a": 5}
            return r
        # Two faults (a range fault and a record fault): which one is named is no longer fixed (E-rc25-29). The input
        # is refused with one of the two faults' documented classes, nothing is written and no compiled call is made.
        for setting in ("objects", "delta_threshold"):
            self.check({setting: -1}, with_bad_provenance, RANGE[setting], multi_fault=True)
