# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""REAL engine: regression tests for the Delta measure at threshold 0 and nearby cases. The engine the package would use is loaded (the bundled
build, or the folder named by SGP_MINER_ENGINE_DIR). Tiny fixed inputs only (tests/data/check2_regression/inputs.json:
at most 6 graphs of at most 5 vertices).

Every expectation comes from check2_reference.py, an independent brute-force reference computed from the definition
(closed extents = U and all intersections of pattern extents; Delta(P) = min over closed C strictly inside P of
|P| - |C|, or |P| if none; adaptive runs: the documented raise rule applied to that definition). The engine is never
used to compute an expectation.

1. Threshold 0: inputs whose maximal generator is not the top record, one where
   the error would spread to a descendant.
2. Empty extents at threshold 0 and at thresholds 1 and 2.
3. Duplicate admissions (one new extent reached by several live generators) at thresholds 0, 1 and 2.
4. Adaptive threshold increases from threshold 0 (both tie rules) and from threshold 1; a real equal-Delta tie at the
   cap (the reference gives the two tie rules different outcomes): 'fail' refuses with TieUnresolvedError and
   'evict-all' evicts the whole tie, with the reference's population and final threshold.
5. Controls at thresholds 1, 2 and 5 on every input.
Each mining call gives an explicit max_pattern_number (never -1, never zero)."""
import hashlib
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(PKG, "lib"), HERE]
import engine_file_check  # noqa: E402
PREBUILT = engine_file_check._select_engine_dir(PKG)[0]
sys.path.insert(0, PREBUILT)
import sgpminer  # noqa: E402
import check2_reference as ref  # noqa: E402

with open(os.path.join(HERE, "data", "check2_regression", "inputs.json")) as _fh:
    INPUTS = {k: v["graphs"] for k, v in json.load(_fh).items() if not k.startswith("_")}
CAP = 100                 # explicit cap for fixed-threshold runs (adjust_threshold False: the cap does not act)
BASE = dict(min_support=1, include_single_vertex=False, max_pattern_number=CAP, adjust_threshold=False,
            tie_rule="fail")


def mapped_engine():
    """The resolved path of the one mapped engine extension; checks it is the selected one (and, when
    SGP_MINER_EXPECTED_ENGINE_SHA256 is set, its SHA-256)."""
    found = engine_file_check._mapped_engine_files()   # the runner's sealed copy counts as the file it was checked at
    assert len(found) == 1 and found[0].startswith(os.path.realpath(PREBUILT) + os.sep), "not the selected engine"
    expected = os.environ.get("SGP_MINER_EXPECTED_ENGINE_SHA256")
    if expected:
        with open(found[0], "rb") as fh:
            assert hashlib.sha256(fh.read()).hexdigest() == expected, "not the expected engine"
    return found[0]


def mine(name, **cfg):
    graphs = json.loads(json.dumps(INPUTS[name]))          # a fresh copy for each call
    config = dict(BASE, **cfg)
    assert type(config["max_pattern_number"]) is int and config["max_pattern_number"] > 0
    return sgpminer.mine(graphs, **config)


def got(result):
    """{extent: delta} from the engine result; fails on a repeated extent."""
    rows = [(frozenset(p["extent"]), p["delta"]) for p in result["patterns"]]
    extents = [e for e, _ in rows]
    assert len(extents) == len(set(extents)), "an extent is reported more than once: %r" % rows
    return dict(rows)


class Check2Base(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        if not sys.platform.startswith("linux"):
            self.skipTest("Linux only: the engine check reads /proc/self/maps")

    def tearDown(self):
        mapped_engine()

    def assertStatic(self, name, theta):
        expected = ref.expected_static(INPUTS[name], theta)
        result = mine(name, delta_threshold=theta)
        self.assertEqual(ref.show(got(result)), ref.show(expected))
        self.assertEqual(result["record"]["final_threshold"], theta)

    def assertAdaptive(self, name, theta0, cap, tie_rule, tie=False):
        expected = ref.expected_adaptive(INPUTS[name], theta0, cap, tie_rule)
        if tie:   # a real equal-Delta tie at the cap: the reference gives the two tie rules different outcomes
            other = ref.expected_adaptive(INPUTS[name], theta0, cap, "evict-all" if tie_rule == "fail" else "fail")
            self.assertNotEqual(expected, other, "the reference finds no tie at this cap")
            self.assertIn(("tie",), (expected, other))
            if expected == ("tie",):
                with self.assertRaises(sgpminer.TieUnresolvedError):
                    mine(name, delta_threshold=theta0, adjust_threshold=True, max_pattern_number=cap, tie_rule=tie_rule)
                return
        self.assertEqual(expected[0], "ok", "the reference expects a tie refusal; this test expects a result")
        result = mine(name, delta_threshold=theta0, adjust_threshold=True, max_pattern_number=cap, tie_rule=tie_rule)
        self.assertEqual(ref.show(got(result)), ref.show(expected[2]))
        self.assertEqual(result["record"]["final_threshold"], expected[1])


class T1ThresholdZero(Check2Base):
    def test_t1a_counterexample_theta0(self):
        self.assertStatic("CE", 0)

    def test_t1b_chain_error_spreads_to_descendant_theta0(self):
        self.assertStatic("CHAIN", 0)

    def test_t1c_generator_is_an_intersection_theta0(self):
        self.assertStatic("INTERSECT", 0)


class T2EmptyExtents(Check2Base):
    def test_t2a_empty_extent_theta0(self):
        self.assertStatic("EMPTY", 0)
        self.assertIn(frozenset(), got(mine("EMPTY", delta_threshold=0)))

    def test_t2b_empty_record_theta0_every_input(self):
        # At threshold 0 the empty extent is reported, with Delta 0, exactly when the reference has it closed.
        for name in sorted(INPUTS):
            with self.subTest(input=name):
                self.assertEqual(got(mine(name, delta_threshold=0)).get(frozenset()),
                                 ref.expected_static(INPUTS[name], 0).get(frozenset()))

    def test_t2c_empty_extent_theta1(self):
        self.assertStatic("EMPTY", 1)

    def test_t2d_empty_extent_theta2(self):
        self.assertStatic("EMPTY", 2)

    def test_t2e_no_empty_extent_theta1_every_input(self):
        for name in sorted(INPUTS):
            with self.subTest(input=name):
                self.assertNotIn(frozenset(), got(mine(name, delta_threshold=1)))


class T3DuplicateAdmissions(Check2Base):
    def test_t3a_duplicate_admissions_theta0(self):
        self.assertStatic("DUP", 0)

    def test_t3b_duplicate_admissions_theta1(self):
        self.assertStatic("DUP", 1)

    def test_t3c_duplicate_admissions_theta2(self):
        self.assertStatic("DUP", 2)

    def test_t3d_no_repeated_extent_theta0_every_input(self):
        for name in sorted(INPUTS):
            with self.subTest(input=name):
                got(mine(name, delta_threshold=0))             # fails on a repeated extent


class T4AdaptiveIncreases(Check2Base):
    def test_t4a_adaptive_from_theta0_evict_all(self):
        self.assertAdaptive("CE", 0, 4, "evict-all")

    def test_t4b_adaptive_from_theta0_fail_closed(self):
        self.assertAdaptive("CE", 0, 4, "fail")

    def test_t4c_adaptive_from_theta1_fail_closed(self):
        self.assertAdaptive("SPREAD", 1, 2, "fail")

    def test_t4d_real_tie_at_cap_from_theta0_fail_closed(self):
        self.assertAdaptive("CE", 0, 3, "fail", tie=True)

    def test_t4e_real_tie_at_cap_from_theta0_evict_all(self):
        self.assertAdaptive("CE", 0, 3, "evict-all", tie=True)

    def test_t4f_real_tie_at_cap_intersection_fail_closed(self):
        self.assertAdaptive("INTERSECT", 0, 3, "fail", tie=True)

    def test_t4g_real_tie_at_cap_intersection_evict_all(self):
        self.assertAdaptive("INTERSECT", 0, 3, "evict-all", tie=True)


class T5Controls(Check2Base):
    pass


def _control(name, theta):
    def test(self):
        self.assertStatic(name, theta)
    return test


for _name in sorted(INPUTS):
    for _theta in (1, 2, 5):
        setattr(T5Controls, "test_t5_control_%s_theta%d" % (_name.lower(), _theta), _control(_name, _theta))


if __name__ == "__main__":
    unittest.main()
