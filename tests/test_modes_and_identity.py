# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Serializer equivalence across BOTH settings combinations and BOTH object-identity schemes.

The equivalence suite in `test_ram_equivalence.py` covers Scientific mode with fallback
object identifiers. That leaves three code paths it cannot reach, and each one is a path a
real caller can take:

  * The alternative settings, which differ from the defaults in three conventions at once --
    single-vertex patterns excluded, support counted over all input graphs rather than the
    object universe, and ties at the pattern cap evicted rather than failing the run.
  * Supplied ("adapter") object identifiers, written as `SGPO1A.`, which a caller selects
    by putting an `object_id` on every graph and naming an `object_id_scheme`. Only the
    `SGPO1F.` fallback is exercised elsewhere.
  * A label scheme other than the raw one, whose token and definition therefore differ.

In every case the engine's own `sgpminer.save_result` is the authority and the streaming
serializer has to match it byte for byte. One mining run feeds both, so any difference is
the serializer's.
"""
import gzip
import hashlib
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(PKG, "engine", "prebuilt"), os.path.join(PKG, "lib")]

import sgpminer                                                        # noqa: E402
from streaming_interchange import save_result_streaming                # noqa: E402

CORPUS = os.path.join(HERE, "data", "ram", "synthetic_main.json")
CHECK2_INPUTS = os.path.join(HERE, "data", "check2_regression", "inputs.json")
SCIENTIFIC = dict(min_support=12, delta_threshold=5, max_pattern_number=100000,
                  include_single_vertex=True, support_universe="scientific",
                  tie_rule="fail", adjust_threshold=True)
ALTERNATIVE = dict(SCIENTIFIC, include_single_vertex=False, support_universe="all", tie_rule="evict-all")
RAW = sgpminer.RAW_LABEL_SCHEME


def graphs():
    with open(CORPUS) as f:
        return json.load(f)["graphs"]


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def read(path):
    with gzip.open(path, "rb") as f:
        return json.loads(f.read().decode())


def check2_reference():
    """The independent brute-force reference tests/check2_reference.py (pure Python; it never calls the engine), loaded
    from its file without changing sys.path."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("check2_reference_for_modes", os.path.join(HERE, "check2_reference.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ModeAndIdentityEquivalence(unittest.TestCase):

    def save_both(self, mined, gs, cfg, label_scheme=RAW):
        """Serialize ONE mining result with each writer (no mining here); return (engine_doc, streaming_doc, same)."""
        a = tempfile.mkstemp(suffix=".engine.json.gz")[1]
        b = tempfile.mkstemp(suffix=".streaming.json.gz")[1]
        try:
            sgpminer.save_result(mined, gs, a, label_scheme=label_scheme, **cfg)
            save_result_streaming(mined, gs, b, label_scheme=label_scheme, **cfg)
            return read(a), read(b), sha(a) == sha(b)
        finally:
            for p in (a, b):
                if os.path.exists(p):
                    os.unlink(p)

    def both(self, gs, cfg, label_scheme=RAW):
        """Mine once, serialize with each, return (engine_doc, streaming_doc, same, mined)."""
        mined = sgpminer.mine(gs, **cfg)
        return self.save_both(mined, gs, cfg, label_scheme) + (mined,)

    # ---- alternative settings ------------------------------------------------------------

    def test_alternative_settings_are_byte_identical(self):
        _, _, same, _ = self.both(graphs(), ALTERNATIVE)
        self.assertTrue(same, "alternative settings: the two serializers differ")

    def test_alternative_settings_apply_all_three_conventions(self):
        """The document must record all three settings that were passed, by the engine's names."""
        doc, _, same, _ = self.both(graphs(), ALTERNATIVE)
        self.assertTrue(same)
        mp = doc["mining_parameters"]
        self.assertFalse(mp["include_single_vertex"],
                         "The alternative settings must exclude single-vertex patterns")
        self.assertEqual(mp["support_universe"], "all-transactions",
                         "The alternative settings count support over all input graphs")
        self.assertEqual(mp["tie_rule"], "evict-all-tied",
                         "The alternative settings evict all tied patterns at the cap")

    def test_single_vertex_present_in_scientific_absent_in_alternative(self):
        """The two conventions must actually differ in the result, not only in the
        recorded parameters -- otherwise the test proves nothing about the engine."""
        def single_vertex(mined):
            return [g for g in (mined.get("graph_patterns") or [])
                    if len(g.get("vertex_labels") or []) == 1 and not (g.get("edges") or [])]

        _, _, sci_same, sci = self.both(graphs(), SCIENTIFIC)
        _, _, alt_same, alt = self.both(graphs(), ALTERNATIVE)
        self.assertTrue(sci_same and alt_same)
        self.assertGreater(len(single_vertex(sci)), 0,
                           "Scientific mode produced no single-vertex pattern, so this "
                           "comparison would be vacuous")
        self.assertEqual(len(single_vertex(alt)), 0,
                         "The alternative settings must exclude single-vertex patterns")

    def test_alternative_support_universe_is_recorded_in_the_universe_block(self):
        doc, other, same, _ = self.both(graphs(), ALTERNATIVE)
        self.assertTrue(same)
        self.assertEqual(doc["universe"]["support_universe"], "all-transactions")
        self.assertEqual(doc["universe"], other["universe"])

    def test_alternative_settings_at_a_low_pattern_cap(self):
        """A pattern cap of 3 with threshold adjustment OFF, in both modes. With a fixed threshold the engine gives the
        search no adaptive policy: the cap is recorded as configuration but does not act (nothing is evicted and no tie
        can be raised). So both modes must mine without error, keep their starting threshold, give more patterns than
        the cap, and be compared; any error fails the test. Each configuration is mined ONCE and that result is saved by
        both writers. This covers the cap as recorded configuration only; an ACTIVE cap (threshold adjustment on, the
        cap reached, including a real tie) is covered by test_an_active_pattern_cap_against_the_reference."""
        compared = []
        for mode, base in (("alternative", ALTERNATIVE), ("scientific", SCIENTIFIC)):
            cfg = dict(base, max_pattern_number=3, adjust_threshold=False)
            gs = graphs()
            mined = sgpminer.mine(gs, **cfg)
            self.assertEqual(mined["record"]["final_threshold"], cfg["delta_threshold"],
                             "%s mode: a fixed threshold changed" % mode)
            self.assertGreater(len(mined["patterns"]), cfg["max_pattern_number"],
                               "%s mode: the cap acted although threshold adjustment is off" % mode)
            _, _, same = self.save_both(mined, gs, cfg)
            self.assertTrue(same, "%s mode at a low cap: serializers differ" % mode)
            compared.append(mode)
        self.assertEqual(compared, ["alternative", "scientific"])

    def test_an_active_pattern_cap_against_the_reference(self):
        """Threshold adjustment ON with a cap that is reached, on the tiny inputs of tests/data/check2_regression, with
        both tie rules, including a real equal-Delta tie at the cap. Every expectation comes from the independent
        brute-force reference tests/check2_reference.py, which never calls the engine: where the reference gives a tie,
        'fail' must refuse with TieUnresolvedError (and nothing is saved); every result must equal the reference's
        patterns (extent and Delta) and final threshold, the reference must show that the cap acted (a raised threshold
        or fewer patterns than at the fixed threshold), and the two writers must give byte-identical files for that one
        result. Every case is checked; the counts of compared results, tie refusals and tie evictions are fixed."""
        ref = check2_reference()
        with open(CHECK2_INPUTS) as fh:
            inputs = {k: v["graphs"] for k, v in json.load(fh).items() if not k.startswith("_")}
        cases = (("CE", 0, 4, "evict-all"), ("CE", 0, 4, "fail"), ("SPREAD", 1, 2, "fail"), ("SPREAD", 1, 2, "evict-all"),
                 ("CE", 0, 3, "fail"), ("CE", 0, 3, "evict-all"), ("INTERSECT", 0, 3, "fail"), ("INTERSECT", 0, 3, "evict-all"))
        seen = {"compared": 0, "tie_refused": 0, "tie_evicted": 0}
        for name, theta0, cap, rule in cases:
            with self.subTest(input=name, theta=theta0, cap=cap, tie_rule=rule):
                expected = ref.expected_adaptive(inputs[name], theta0, cap, rule)
                other = ref.expected_adaptive(inputs[name], theta0, cap, "evict-all" if rule == "fail" else "fail")
                fixed = ref.expected_static(inputs[name], theta0)
                tie = ("tie",) in (expected, other)
                cfg = dict(min_support=1, include_single_vertex=False, delta_threshold=theta0, adjust_threshold=True,
                           max_pattern_number=cap, tie_rule=rule)
                self.assertTrue(type(cap) is int and cap > 0)
                gs = json.loads(json.dumps(inputs[name]))
                if expected == ("tie",):
                    with self.assertRaises(sgpminer.TieUnresolvedError):
                        sgpminer.mine(gs, **cfg)
                    seen["tie_refused"] += 1
                    continue
                self.assertTrue(expected[1] > theta0 or len(expected[2]) < len(fixed), "the cap does not act here")
                mined = sgpminer.mine(gs, **cfg)
                rows = [(frozenset(p["extent"]), p["delta"]) for p in mined["patterns"]]
                self.assertEqual(len(rows), len({e for e, _ in rows}), "an extent is reported more than once")
                self.assertEqual(ref.show(dict(rows)), ref.show(expected[2]))
                self.assertEqual(mined["record"]["final_threshold"], expected[1])
                self.assertEqual(mined["record"]["effective_config"]["delta_threshold"], theta0)   # the requested Δ, not the final one
                _, _, same = self.save_both(mined, gs, cfg)
                self.assertTrue(same, "active cap %s: serializers differ" % ((name, theta0, cap, rule),))
                seen["compared"] += 1
                seen["tie_evicted"] += tie
        self.assertEqual(seen, {"compared": 6, "tie_refused": 2, "tie_evicted": 2})

    # ---- supplied (adapter) object identifiers --------------------------------------

    def test_supplied_object_identifiers(self):
        gs = [dict(g, object_id="OBJ-%04d" % i) for i, g in enumerate(graphs())]
        cfg = dict(SCIENTIFIC, object_id_scheme="test-scheme")
        doc, other, same, _ = self.both(gs, cfg)
        self.assertTrue(same, "supplied object ids: the two serializers differ")
        self.assertEqual(doc["universe"]["object_id_method"], "adapter:test-scheme")
        self.assertTrue(all(i.startswith("SGPO1A.")
                            for i in doc["universe"]["object_stable_ids"]),
                        "supplied ids must use the SGPO1A. adapter prefix")
        self.assertEqual(doc["universe"], other["universe"])

    def test_supplied_object_identifiers_with_non_ascii(self):
        """Length prefixes in the adapter identifier are byte counts, as in the engine.
        A character count gives wrong identifiers for any non-ASCII object_id or scheme
        name, and this case is what establishes it."""
        gs = [dict(g, object_id="objet-%04d-été" % i)
              for i, g in enumerate(graphs())]
        cfg = dict(SCIENTIFIC, object_id_scheme="schéma")
        doc, _, same, _ = self.both(gs, cfg)
        self.assertTrue(same, "non-ASCII supplied object ids: the two serializers differ")
        self.assertEqual(doc["universe"]["object_id_method"], "adapter:schéma")

    def test_supplied_object_identifiers_with_the_alternative_settings(self):
        gs = [dict(g, object_id="OBJ-%04d" % i) for i, g in enumerate(graphs())]
        cfg = dict(ALTERNATIVE, object_id_scheme="test-scheme")
        doc, _, same, _ = self.both(gs, cfg)
        self.assertTrue(same)
        self.assertEqual(doc["mining_parameters"]["support_universe"],
                         "all-transactions")
        self.assertTrue(all(i.startswith("SGPO1A.")
                            for i in doc["universe"]["object_stable_ids"]))

    def test_a_partial_object_id_set_is_refused(self):
        """Either every graph supplies an object_id or none does. A half-supplied set
        must stop the run rather than silently fall back."""
        gs = graphs()
        gs = [dict(g, object_id="OBJ-%04d" % i) if i % 2 else dict(g)
              for i, g in enumerate(gs)]
        cfg = dict(SCIENTIFIC, object_id_scheme="test-scheme")
        mined = sgpminer.mine(gs, **cfg)
        out = tempfile.mkstemp(suffix=".json.gz")[1]
        try:
            with self.assertRaises(Exception):
                save_result_streaming(mined, gs, out, label_scheme=RAW, **cfg)
        finally:
            if os.path.exists(out):
                os.unlink(out)

    # ---- label schemes ---------------------------------------------------------------

    def test_a_non_raw_label_scheme(self):
        """A scheme with a different name has a different token and definition, so this
        exercises code that every raw-scheme case leaves untouched."""
        scheme = {"name": "custom_v1", "vertex_attributes": ["label"],
                  "edge_attributes": ["label"]}
        doc, other, same, _ = self.both(graphs(), SCIENTIFIC, label_scheme=scheme)
        self.assertTrue(same, "custom label scheme: the two serializers differ")
        token, definition = sgpminer.label_scheme_token(scheme)
        self.assertEqual(doc["mining_parameters"]["label_scheme"]["token"], token)
        self.assertEqual(doc["mining_parameters"]["label_scheme"]["definition"],
                         definition)
        self.assertEqual(doc["mining_parameters"]["label_scheme"],
                         other["mining_parameters"]["label_scheme"])

    def test_the_label_scheme_comes_from_the_argument_not_the_record(self):
        """The engine derives the token and definition from the scheme it is PASSED.
        This writer once read them from the mining record instead, which agreed in
        normal use and diverged when a caller passed a different scheme. The engine's
        reading is authoritative; this pins it."""
        gs = graphs()
        mined = sgpminer.mine(gs, **SCIENTIFIC)          # mined under the raw scheme
        other = {"name": "custom_v1", "vertex_attributes": ["label"],
                 "edge_attributes": ["label"]}
        a = tempfile.mkstemp(suffix=".json.gz")[1]
        b = tempfile.mkstemp(suffix=".json.gz")[1]
        try:
            sgpminer.save_result(mined, gs, a, label_scheme=other, **SCIENTIFIC)
            save_result_streaming(mined, gs, b, label_scheme=other, **SCIENTIFIC)
            self.assertEqual(sha(a), sha(b),
                             "a label scheme differing from the record's must still be "
                             "serialized identically by both")
            token, definition = sgpminer.label_scheme_token(other)
            got = read(a)["mining_parameters"]["label_scheme"]
            self.assertEqual(got["token"], token)
            self.assertEqual(got["definition"], definition)
        finally:
            for p in (a, b):
                if os.path.exists(p):
                    os.unlink(p)


if __name__ == "__main__":
    unittest.main(verbosity=2)
