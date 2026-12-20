# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Standalone acceptance tests for the support resolver."""
import math, unittest
from decimal import Decimal
from fractions import Fraction
from support_resolver import (resolve_support, percent_interval_for, cap_reached_message,
                              SupportConfigurationError)

class Fixture(unittest.TestCase):
    def test_percentage_resolves_and_records_every_field(self):
        r = resolve_support(population_size=340, population_identity="synthetic fixture",
                            requested_percent=10)
        self.assertEqual(r["resolved_min_support_count"], 34)
        for f in ("requested_support_percent","mining_population_size","mining_population_identity",
                  "support_rounding_rule","resolved_min_support_count","pattern_enumeration_cap"):
            self.assertIn(f, r)
        self.assertEqual(r["support_rounding_rule"], "ceil")

class Denominator(unittest.TestCase):
    """The percentage must apply to the ACTUAL mining population, not a larger source population."""
    def test_same_percent_different_population(self):
        for N, pct, expect in ((500,5,25),(1000,5,50),(250,7,18),(5075,5,254)):
            with self.subTest(N=N, pct=pct):
                r = resolve_support(population_size=N, population_identity=f"subset n={N}",
                                    requested_percent=pct)
                self.assertEqual(r["resolved_min_support_count"], expect)
                self.assertEqual(r["mining_population_size"], N)

    def test_ceiling_not_floor(self):
        # 7% of 250 = 17.5 -> 18, so "7%" means AT LEAST 7%
        r = resolve_support(population_size=250, population_identity="n=250", requested_percent=7)
        self.assertEqual(r["resolved_min_support_count"], 18)

class Boundaries(unittest.TestCase):
    def test_rejections(self):
        for kw in ({"requested_percent":0},{"requested_percent":-5},{"requested_percent":150},
                   {"requested_percent":"abc"},{"requested_percent":5,"requested_absolute":250},{},
                   {"requested_absolute":9999},{"requested_absolute":0},{"requested_absolute":-1}):
            with self.subTest(kw=kw):
                with self.assertRaises(SupportConfigurationError):
                    resolve_support(population_size=5075, population_identity="synthetic train", **kw)

    def test_invalid_population(self):
        with self.assertRaises(SupportConfigurationError):
            resolve_support(population_size=0, population_identity="empty", requested_percent=5)

    def test_support_of_one_permitted_but_warned(self):
        r = resolve_support(population_size=250, population_identity="n=250", requested_percent="0.01")
        self.assertEqual(r["resolved_min_support_count"], 1)
        self.assertIn("warning", r)

    def test_cap_message_names_the_request(self):
        r = resolve_support(population_size=5075, population_identity="synthetic train", requested_percent="4.9134")
        msg = cap_reached_message(r)
        self.assertIn("4.9134", msg)      # the request
        self.assertIn("250", msg)          # the resolved count
        self.assertIn("100000", msg)       # the cap
        self.assertIn("NOT silently adjusted", msg)

class ExactArithmetic(unittest.TestCase):
    def test_no_float_disagreement(self):
        """Binary float disagrees on ~0.9% of combinations; the resolver must match exact arithmetic."""
        disagreements = 0
        for N in (250, 340, 500, 1000, 5075):
            for k in range(1, 10001):
                pct = Decimal(k) / Decimal(100)
                if pct > 100: continue
                ex = Fraction(pct) * Fraction(N) / Fraction(100)
                exact = -((-ex.numerator) // ex.denominator)
                got = resolve_support(population_size=N, population_identity="t",
                                      requested_percent=str(pct))["resolved_min_support_count"]
                self.assertEqual(got, exact)
                if math.ceil(float(pct) * N / 100) != exact:
                    disagreements += 1
        self.assertGreater(disagreements, 0, "expected float to disagree somewhere, proving the point")

class BackwardCompatibility(unittest.TestCase):
    """A round percentage does NOT generally reproduce an earlier absolute support."""
    def test_derived_percentages_reproduce_earlier_absolute_supports(self):
        for target in (250, 500, 1000):
            iv = percent_interval_for(target, 5075)
            lo, hi = Decimal(iv["open_lower_bound_percent"]), Decimal(iv["inclusive_upper_bound_percent"])
            mid = ((lo + hi) / 2).quantize(Decimal("0.0001"))
            r = resolve_support(population_size=5075, population_identity="synthetic train",
                                requested_percent=str(mid))
            self.assertEqual(r["resolved_min_support_count"], target)

    def test_round_five_percent_is_not_250(self):
        r = resolve_support(population_size=5075, population_identity="synthetic train", requested_percent=5)
        self.assertEqual(r["resolved_min_support_count"], 254)

    def test_absolute_route_unchanged(self):
        r = resolve_support(population_size=5075, population_identity="synthetic train", requested_absolute=250)
        self.assertEqual(r["resolved_min_support_count"], 250)
        self.assertEqual(r["request_mode"], "absolute")

if __name__ == "__main__":
    unittest.main(verbosity=2)
