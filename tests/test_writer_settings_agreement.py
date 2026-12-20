# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The two result writers agree on the settings they save, and setting names must be ordinary text.

Where these tests come from (test_effective_config.py and test_spelling_parity.py are earlier test modules that are not
distributed):
- EffectiveConfig.test_it_equals_both_writers_without_an_explicit_list and
  EffectiveConfig.test_an_explicit_list_follows_the_engine_writer_only: from test_effective_config.py, where they had been
  updated to version 1.0's behaviour before they were moved here (moved with that text, with the helpers they use).
- EveryEntryPoint.test_a_setting_name_must_be_an_ordinary_string: moved unchanged from test_spelling_parity.py.
- WholeOutputs.test_the_memory_saving_writer_agrees_with_the_engine_writer_for_every_setting: added for version 1.0 (first
  in test_spelling_parity.py); it now asserts the disposition of every listed configuration on its own.

The first two are held: not part of the default set and not run by tests/run_tests.py; see docs/MANUAL.md §1.
"""
import gzip
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.environ.get("SGP_MINER_ENGINE_DIR") or os.path.join(ROOT, "engine", "prebuilt"), os.path.join(ROOT, "lib")]

import sgpminer                                                        # noqa: E402
import sgp_miner_api as api                                            # noqa: E402
import result_writer                                                   # noqa: E402
import streaming_interchange as si                                     # noqa: E402

RAW = sgpminer.RAW_LABEL_SCHEME
KEYS = {"objects", "object_universe", "min_support", "delta_threshold", "max_pattern_number", "adjust_threshold",
        "max_graph_size", "include_single_vertex", "support_universe", "tie_rule", "backend", "measure",
        "collect_occurrences", "object_id_scheme", "label_scheme"}


def path(*labels):
    return {"vertex_labels": list(labels), "edges": [[i, i + 1, "e"] for i in range(len(labels) - 1)]}


GRAPHS = [path("A", "B", "C"), path("A", "B"), path("C", "D"), path("A", "B"), path("A", "B")]
TIED = [path("A", "B"), path("C", "D"), path("A", "B"), path("C", "D")]
BASE = dict(min_support=2, delta_threshold=1, max_pattern_number=1000)


def same(a, b):
    """Equal in value and in type, at every level (True is not 1, and 5 is not 5.0)."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(map(same, a, b))
    return a == b


TRIPLE = dict(include_single_vertex=False, support_universe="all", tie_rule="evict-all")

# A-B lies in two of the three objects and in four of the five graphs: at support 3 only the all-graphs universe has it.
UNKNOWN = "not_a_setting"                     # a name that is not one of the settings, on every route
OUTSIDE = [path("A", "B", "C"), path("A", "B"), path("C", "D"), path("A", "B"), path("A", "B")]
OUTSIDE_CFG = dict(objects=3, min_support=3, delta_threshold=1, max_pattern_number=1000, include_single_vertex=False)


class ClaimsTheFileName(str):
    """A name that says it equals `collect_occurrences`, and nothing else. It keeps its own hash."""
    __hash__ = str.__hash__

    def __eq__(self, other): return str.__eq__("collect_occurrences", other)

    def __ne__(self, other): return str.__ne__("collect_occurrences", other)


class ClaimsAKnownSetting(str):
    """A name that says it equals `provenance`, a valid setting, and has its hash, so it is found in a dictionary."""
    def __hash__(self): return hash("provenance")

    def __eq__(self, other): return str.__eq__("provenance", other)

    def __ne__(self, other): return str.__ne__("provenance", other)


class PlainSubclass(str):
    pass


class NeverEqual(str):
    """A name that says it equals nothing."""
    __hash__ = str.__hash__

    def __eq__(self, other): return False

    def __ne__(self, other): return True


class EffectiveConfig(unittest.TestCase):
    def save(self, writer, result, graphs, config, suffix=".json"):
        f = {"engine": sgpminer.save_result, "streaming": si.save_result_streaming}[writer]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "o" + suffix)
            f(result, graphs, p, label_scheme=RAW, **config)
            with open(p, "rb") as fh:
                data = fh.read()
            loaded = sgpminer.load_result(p)
        doc = json.loads(gzip.decompress(data) if suffix.endswith(".gz") else data)
        self.assertNotIn(b"effective_config", gzip.decompress(data) if suffix.endswith(".gz") else data)
        return data, doc["mining_parameters"], loaded

    def check(self, config, graphs=GRAPHS, writers=("engine", "streaming")):
        result = sgpminer.mine(graphs, **config)
        carried = result["record"]["effective_config"]
        self.assertEqual(set(carried), KEYS)
        for writer in writers:
            for suffix in (".json", ".json.gz"):
                with self.subTest(writer=writer, suffix=suffix):
                    _, saved, loaded = self.save(writer, result, graphs, config, suffix)
                    self.assertTrue(same(carried, saved), (carried, saved))
                    self.assertTrue(same(loaded["record"]["effective_config"], saved))
        return carried

    def test_it_equals_both_writers_without_an_explicit_list(self):
        cases = [{}, dict(min_support=3), dict(objects=0), dict(objects=3), dict(objects=5), dict(TRIPLE),
                 dict(TRIPLE, objects=3), dict(objects=3, include_single_vertex=False, support_universe="all", tie_rule="evict-all"),
                 dict(TRIPLE, support_universe="all_transactions", tie_rule="evict"),
                 dict(adjust_threshold=False, max_graph_size=2), dict(max_graph_size=0), dict(object_id_scheme="doc-accession"),
                 dict(provenance={"dataset": "toy"}), dict(max_pattern_number=2 ** 63), dict(delta_threshold=0, adjust_threshold=False)]
        for case in cases:
            with self.subTest(**case):
                config = dict(BASE, **case)
                carried = self.check(config)
                self.assertEqual(carried["objects"], case.get("objects") or len(GRAPHS))
                self.assertEqual(carried["object_universe"], [])
                if config.get("include_single_vertex") is False:
                    self.assertEqual((carried["include_single_vertex"], carried["support_universe"], carried["tie_rule"]),
                                     (False, "all-transactions", "evict-all-tied"))
        carried = self.check({}, writers=("engine", "streaming"))       # every default
        self.assertEqual({k: carried[k] for k in ("min_support", "delta_threshold", "max_pattern_number", "adjust_threshold",
                                                  "max_graph_size", "include_single_vertex", "support_universe", "tie_rule",
                                                  "collect_occurrences")},
                         dict(min_support=20, delta_threshold=5, max_pattern_number=10000, adjust_threshold=True,
                              max_graph_size="-1", include_single_vertex=True, support_universe="scientific",
                              tie_rule="fail-closed", collect_occurrences=False))   # literal documented defaults
        self.assertEqual(self.check(dict(BASE), graphs=[])["objects"], 0)

    def test_an_explicit_list_follows_the_engine_writer_only(self):
        for name, universe, want in (("non-prefix", [1, 2, 4], (0, [1, 2, 4])), ("reordered", [4, 1, 2], (0, [1, 2, 4])),
                                     ("prefix", [0, 1, 2], (3, [])), ("reordered prefix", [2, 0, 1], (3, [])),
                                     ("every graph", [0, 1, 2, 3, 4], (5, []))):
            for more in ({}, TRIPLE):
                with self.subTest(name=name, **more):
                    config = dict(BASE, object_universe=universe, **more)
                    carried = self.check(config, writers=("engine",))
                    self.assertEqual((carried["objects"], carried["object_universe"]), want)
                    # A result loaded from the streaming writer's file shows that file's own settings (another form).
                    result = sgpminer.mine(GRAPHS, **config)
                    _, saved, loaded = self.save("streaming", result, GRAPHS, config)
                    self.assertTrue(same(loaded["record"]["effective_config"], saved))


class EveryEntryPoint(unittest.TestCase):
    ALL = dict(OUTSIDE_CFG, support_universe="all", tie_rule="evict-all")

    def test_a_setting_name_must_be_an_ordinary_string(self):
        # Replaces test_only_the_text_of_a_setting_name_counts: a name that is not exactly a str is refused on every
        # route, whatever its text, before any file is opened.
        good = {**self.ALL, **TRIPLE}
        mined = sgpminer.mine(OUTSIDE, **good)
        in_call = "a setting or argument name is not an ordinary text string"
        in_dict = "unknown configuration keys: a name that is not text"
        def names(cls, cfg):                           # the same settings, with every name an object of `cls`
            return {cls(k): v for k, v in cfg.items()}
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "o.json")
            routes = {"save_result_streaming": (si.InterchangeError, in_call, lambda c: si.save_result_streaming(
                          mined, OUTSIDE, out, label_scheme=RAW, **c)),
                      "api.save_result": (TypeError, in_call, lambda c: api.save_result(mined, OUTSIDE, out, **c)),
                      "build_document": (si.InterchangeError, in_dict, lambda c: si.build_document(
                          mined, OUTSIDE, c, RAW, si.GRAPH_CONTRACT)),
                      "effective_config": (si.InterchangeError, in_dict, lambda c: si.effective_config(c, len(OUTSIDE)))}
            for existing in (False, True):
                if existing:
                    with open(out, "wb") as f:
                        f.write(b"existing")
                    before = os.stat(out)

                def refused(error, message, call, cfg):
                    with self.assertRaises((TypeError, si.InterchangeError)) as e:
                        call(cfg)
                    self.assertIs(type(e.exception), error)
                    self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
                    self.assertEqual(os.listdir(d), ["o.json"] if existing else [])
                    if existing:
                        after = os.stat(out)
                        self.assertEqual((after.st_ino, after.st_mtime_ns), (before.st_ino, before.st_mtime_ns))
                        with open(out, "rb") as f:
                            self.assertEqual(f.read(), b"existing")

                for route, (error, message, call) in routes.items():
                    for writer in (("streaming", "engine") if route == "api.save_result" else ("streaming",)):
                        with mock.patch.object(result_writer, "SELECTED", writer):
                            for cls in (ClaimsTheFileName, ClaimsAKnownSetting, NeverEqual, PlainSubclass):
                                for bad in ("min_suport", "collect_occurrence"):      # names refused before too
                                    for value in (True, False):
                                        with self.subTest(route=route, writer=writer, cls=cls.__name__, bad=bad, value=value,
                                                          existing=existing):
                                            refused(error, message, call, {**good, cls(bad): value})
                            for cls in (NeverEqual, PlainSubclass):                                 # valid names, once accepted
                                with self.subTest(route=route, writer=writer, valid=cls.__name__, existing=existing):
                                    refused(error, message, call, names(cls, good))
                            with self.subTest(route=route, writer=writer, twice=True, existing=existing):   # one text, given twice
                                refused(error, message, call, {**good, NeverEqual("objects"): 2})
            os.unlink(out)
            # Ordinary names still work, and give the same settings and file however the dictionary was made.
            want = si.effective_config(dict(good), len(OUTSIDE))
            si.save_result_streaming(mined, OUTSIDE, out, label_scheme=RAW, **good)
            with open(out, "rb") as f:
                file = f.read()
            again = {"".join(list(k)): v for k, v in good.items()}
            got = si.effective_config(again, len(OUTSIDE))
            self.assertEqual(got, want)
            self.assertEqual({type(k) for k in got}, {str})
            si.save_result_streaming(mined, OUTSIDE, out, label_scheme=RAW, **again)
            with open(out, "rb") as f:
                self.assertEqual(f.read(), file)


class WholeOutputs(unittest.TestCase):
    PART = dict(object_universe=[1, 2, 4], min_support=3, delta_threshold=1, max_pattern_number=1000,
                include_single_vertex=False)
    PART_TIED = dict(object_universe=[1, 2], min_support=1, delta_threshold=1, max_pattern_number=1,
                     include_single_vertex=False)

    # Every compared configuration, with its expected disposition on each fixture: "compared" (mined, then saved by both
    # writers with both suffixes) or "tie" (fail-closed stops with an unresolved tie; nothing to save). Each case is
    # listed once (no repeats): support universe x tie rule with single-vertex patterns left out (the base setting), plus
    # the same four with single-vertex patterns included.
    CASES = [dict(support_universe=u, tie_rule=t, include_single_vertex=v)
             for v in (False, True) for u in ("scientific", "all") for t in ("fail", "evict-all")]
    EXPECTED = {("universe", v, u, t): "compared" for v in (False, True) for u in ("scientific", "all") for t in ("fail", "evict-all")}
    EXPECTED.update({("tie", v, u, t): ("tie" if t == "fail" else "compared")
                     for v in (False, True) for u in ("scientific", "all") for t in ("fail", "evict-all")})

    def test_the_memory_saving_writer_agrees_with_the_engine_writer_for_every_setting(self):
        # Each configuration is mined, and that run is saved by both writers (both suffixes): the saved 'scientific' and
        # 'universe' parts must be equal. The disposition of every case is asserted on its own (not only the totals).
        self.assertEqual(len({tuple(sorted(c.items())) for c in self.CASES}), len(self.CASES))      # no repeated case
        got = {}
        for label, gs, base in (("universe", OUTSIDE, self.PART), ("tie", TIED, self.PART_TIED)):
            for more in self.CASES:
                cfg = dict(base, **more)
                key = (label, more["include_single_vertex"], more["support_universe"], more["tie_rule"])
                try:
                    mined = sgpminer.mine(gs, **cfg)
                except sgpminer.TieUnresolvedError:
                    got[key] = "tie"
                    continue
                with tempfile.TemporaryDirectory() as d:
                    for suffix in (".json.gz", ".json"):
                        with self.subTest(label=label, settings=more, suffix=suffix):
                            a, b = os.path.join(d, "streaming" + suffix), os.path.join(d, "engine" + suffix)
                            si.save_result_streaming(mined, gs, a, label_scheme=RAW, **cfg)
                            sgpminer.save_result(mined, gs, b, label_scheme=RAW, **cfg)
                            x, y = (json.loads(gzip.decompress(open(q, "rb").read()) if suffix == ".json.gz" else open(q, "rb").read())
                                    for q in (a, b))
                            self.assertEqual((x["scientific"], x["universe"]), (y["scientific"], y["universe"]))
                got[key] = "compared"
        self.assertEqual(got, self.EXPECTED)


if __name__ == "__main__":
    unittest.main()
