# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Every accepted spelling of support_universe and tie_rule mines, and saves the same bytes with both result writers;
the accepted values are the same in the binding's source and in Python; enumeration ignores the cap and the tie rule.

These tests were moved unchanged, with the helpers they use, from an earlier test module that is not distributed.
"""
import gzip
import hashlib
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(PKG, "engine", "prebuilt"), os.path.join(PKG, "lib")]

import sgpminer                                                        # noqa: E402
import streaming_interchange as si                                     # noqa: E402

BASE = dict(min_support=12, delta_threshold=5, max_pattern_number=100000, adjust_threshold=True)
UNIVERSE = {"scientific": ("scientific",), "all-transactions": ("all", "all-transactions", "all_transactions")}
TIE = {"fail-closed": ("fail", "fail-closed"), "evict-all-tied": ("evict", "evict-all", "evict-all-tied")}
RAW = sgpminer.RAW_LABEL_SCHEME
TRIPLE = dict(include_single_vertex=False, support_universe="all", tie_rule="evict-all")


def graphs():
    with open(os.path.join(HERE, "data", "ram", "synthetic_main.json")) as f:
        return json.load(f)["graphs"]


def path(*labels):
    return {"vertex_labels": list(labels), "edges": [[i, i + 1, "e"] for i in range(len(labels) - 1)]}


def scientific_part(result):
    """The whole result, except two record fields. `wall_seconds` is the run time: it differs between separate mining
    runs, so this helper, which compares separate runs, leaves it out (other tests compare it within one run).
    `effective_config` is compared elsewhere: test_effective_config_record.py compares the carried
    and the saved configurations, and test_writer_settings_agreement.py checks the handling of setting names and the
    saved scientific and universe blocks (both in the default set). Those cross-references concern effective_config
    only, not the run time."""
    out = {k: v for k, v in result.items() if k != "record"}
    out["record"] = {k: v for k, v in result["record"].items() if k not in ("wall_seconds", "effective_config")}
    return out


def saved(result, gs, cfg):
    """(engine bytes, streaming bytes) for one mining result."""
    out = []
    with tempfile.TemporaryDirectory() as d:
        for name, save in (("engine", sgpminer.save_result), ("streaming", si.save_result_streaming)):
            p = os.path.join(d, name + ".json.gz")
            save(result, gs, p, label_scheme=RAW, **cfg)
            with open(p, "rb") as f:
                out.append(f.read())
    return out


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class SpellingParity(unittest.TestCase):
    def test_every_spelling_mines_and_saves_the_same_bytes(self):
        gs = graphs()
        for universe, us in UNIVERSE.items():
            for tie, ts in TIE.items():
                ref = ref_bytes = None
                for u in us:
                    for t in ts:
                        with self.subTest(support_universe=u, tie_rule=t):
                            cfg = dict(BASE, support_universe=u, tie_rule=t)
                            mined = sgpminer.mine(gs, **cfg)
                            if ref is None:
                                ref = mined
                            self.assertEqual(scientific_part(mined), scientific_part(ref))
                            engine, streaming = saved(ref, gs, cfg)
                            self.assertEqual(engine, streaming)
                            if ref_bytes is None:
                                ref_bytes = engine
                            self.assertEqual(engine, ref_bytes)
                            mp = json.loads(gzip.decompress(engine))["mining_parameters"]
                            self.assertEqual((mp["support_universe"], mp["tie_rule"]), (universe, tie))

    def test_every_spelling_of_the_three_settings_gives_the_same_bytes(self):
        gs = graphs()
        preset = dict(BASE, **TRIPLE)
        mined = sgpminer.mine(gs, **preset)
        want = saved(mined, gs, preset)
        self.assertEqual(want[0], want[1])
        for u in UNIVERSE["all-transactions"]:
            for t in TIE["evict-all-tied"]:
                with self.subTest(support_universe=u, tie_rule=t):
                    triple = dict(BASE, include_single_vertex=False, support_universe=u, tie_rule=t)
                    self.assertEqual(scientific_part(sgpminer.mine(gs, **triple)), scientific_part(mined))
                    self.assertEqual(saved(mined, gs, triple), want)


class ListParity(unittest.TestCase):
    """The lists in the binding's C++ source and in Python must be the same, in both directions.

    Calls can only try values that a test knows. A value added to the C++ lists alone could be missed by them, so
    the source itself is read here. This checks the source, not which compiled engine is loaded: the other tests check
    what the loaded engine does with the listed values.
    """

    @classmethod
    def setUpClass(cls):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "engine", "source", "python", "src", "_sgpminer.cpp"), encoding="utf-8") as f:
            text = f.read()
        # Comments go; text inside quotes stays.
        cls.source = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m.group(1) or " ", text, flags=re.S)

    def function(self, start):
        self.assertEqual(self.source.count(start), 1, start)
        begin = self.source.index(start)
        return self.source[begin:self.source.index("\n}\n", begin)]

    def test_the_accepted_values_are_the_same_in_both_directions(self):
        for setting, function, table in (("support_universe", "ParseSupportUniverse", sgpminer._r.SUPPORT_SPELLINGS),
                                         ("tie_rule", "ParseTieRule", sgpminer._r.TIE_SPELLINGS)):
            with self.subTest(setting=setting):
                body = self.function("int %s(PyObject* value, void* target) {" % function)
                literals = re.findall(r'"((?:\\.|[^"\\])*)"', body)
                message = ", ".join("'%s'" % name for name in table)
                self.assertEqual(sorted(literals), sorted(list(table) + [setting, message]))
                # The only conditions are these, so a value cannot be accepted in some other way.
                groups = [" || ".join('s == "%s"' % n for n in table if table[n] == c) for c in dict.fromkeys(table.values())]
                self.assertEqual(re.findall(r"\bif \((.*)\) *(?:\{|return)", body),
                                 ["SpellingText(value, s)"] + groups + ["PyErr_Occurred()"])
                self.assertEqual(re.findall(r"\breturn ([^;(]+)", body), ["1"] * len(groups) + ["0", "RefuseSpelling"])
                self.assertEqual(body.count("out = "), 1 + len(groups))      # its declaration, and one value for each group
                for word in ("?", "while", "for (", "switch", "goto", "else"):
                    self.assertNotIn(word, body)
                self.assertEqual(len(re.findall(r"\b%s\b" % function, self.source)),
                                 {"ParseSupportUniverse": 5, "ParseTieRule": 5}[function])

    def test_every_call_uses_these_two_functions_directly(self):
        # Not through another function that could accept more.
        self.assertEqual(sorted(re.findall(r"(\w+), &(?:settings\.)?universe, *\s*(?:accepted \? \w+ : )?(\w+), &(?:settings\.)?tie\b", self.source)),
                         [("ParseSupportUniverse", "ParseTieRule")] * 4)
        self.assertEqual(self.source.count("accepted ? AlreadyAccepted : "), 2)
        self.assertEqual(sorted(set(re.findall(r"\bint (\w+)\(PyObject\* ?\w*, void\* ?\w*\)", self.source))),
                         ["AlreadyAccepted", "ParseSupportUniverse", "ParseTieRule"])


class WholeOutputs(unittest.TestCase):
    def test_enumeration_ignores_the_cap_and_the_tie_rule(self):
        # One fixed value, from the engine before the change: every cap and tie rule gave the same whole result.
        want = ("17368a664dc0ddd97a6b2cf4ab04f679badf1d2afe054c5724b3fb1a8141491f", 3, 3, 0)
        graphs = [path("A", "B")] * 4 + [path("C", "D")] * 2 + [path("E", "F")] * 2
        for cap in (1, 2, 3, 100):
            for adjust in (True, False):
                for t in sum(TIE.values(), ()):
                    for single in (False,):                  # this fixed value is for single-vertex patterns left out
                        for u in sum(UNIVERSE.values(), ()):
                            with self.subTest(cap=cap, adjust=adjust, tie_rule=t, single=single, support_universe=u):
                                got = sgpminer.enumerate_frequent(
                                    graphs, None, None, min_support=1, delta_threshold=1, max_pattern_number=cap,
                                    adjust_threshold=adjust, include_single_vertex=single, tie_rule=t,
                                    support_universe=u)
                                self.assertEqual((digest(got), got["enumerated"], got["output"], got["pruned"]), want)


if __name__ == "__main__":
    unittest.main()
