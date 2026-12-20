# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Tests: the settings record in `regime.effective`. Python only, with a stand-in writer; no engine.

Rows 1-14 except the universe rows must come from this run's own result (`record` and its `effective_config`). The
rows not yet taken from this run's result (object_universe_size, object_universe_sha256, serialised_bytes) are kept from
the pattern-free temporary save, as before. Rows 17-19 are null. `derived` never means verified."""
import json, os, unittest, unittest.mock

import cli
import result_writer

ORDER = ["derived", "source", "support_universe", "tie_policy", "include_single_vertex", "min_support",
         "delta_threshold_requested", "final_threshold", "max_pattern_number", "adjust_threshold", "max_graph_size",
         "backend", "measure", "object_id_scheme", "object_id_method", "object_stable_ids_sha256", "input_graph_count",
         "objects", "object_universe_size", "object_universe_sha256", "object_universe_id", "serialised_bytes"]


def mined(**over):
    e = {"support_universe": "all-transactions", "tie_rule": "evict-all-tied", "include_single_vertex": False,
         "adjust_threshold": True, "measure": "delta_stability", "object_id_scheme": "own-scheme", "max_graph_size": "7",
         "min_support": 9, "delta_threshold": 9, "max_pattern_number": 9, "backend": "x", "objects": 0, "object_universe": []}
    r = {"input_graphs": 41, "objects": 5, "object_universe": [0, 1], "final_threshold": 9, "effective_config": e}
    for k, v in over.items():
        if k.startswith("record_"):
            r[k[len("record_"):]] = v
        else:
            (r if k in ("input_graphs", "effective_config") else e)[k] = v
    return {"patterns": [], "arcs": [], "graph_patterns": [], "record": r}


# The temporary save gives DIFFERENT values for the rows that must now come from the run, so a wrong source shows.
SAVED = {"mining_parameters": {"support_universe": "scientific", "tie_rule": "fail-closed", "include_single_vertex": True,
                               "adjust_threshold": False, "measure": "saved-measure", "object_id_scheme": "saved-scheme",
                               "max_graph_size": "-1", "min_support": 3, "delta_threshold": 2, "max_pattern_number": 100,
                               "backend": "track_a"},
         "universe": {"input_graph_count": 40, "objects": 40, "object_universe": [0, 1, 2],
                      "object_id_method": "adapter:raw", "object_stable_ids": ["a"], "object_universe_id": "u1"},
         "scientific": {"final_threshold": 2}}


def fake_writer(name="streaming", fail=False):
    def write(sgpminer, result, graphs, path, **config):
        if fail:
            raise OSError("stand-in write failure")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(SAVED, fh)
        return name
    return write


def regime(m=None, **kw):
    with unittest.mock.patch.object(result_writer, "_save_result", fake_writer(**kw)):
        return cli.effective_regime(None, m if m is not None else mined(), [], {})


class FromTheRun(unittest.TestCase):
    def test_rows_from_the_run_and_kept_rows_and_nulls(self):
        e = regime()
        self.assertIs(e["derived"], True)
        self.assertEqual(list(e), ORDER)
        own = {"support_universe": "all-transactions", "tie_policy": "evict-all-tied", "include_single_vertex": False,
               "adjust_threshold": True, "measure": "delta_stability", "object_id_scheme": "own-scheme",
               "input_graph_count": 41, "max_graph_size": 7, "min_support": 9, "delta_threshold_requested": 9,
               "final_threshold": 9, "max_pattern_number": 9, "backend": "x", "objects": 5}
        self.assertEqual({k: e[k] for k in own}, own)
        kept = {"object_universe_size": 3}
        self.assertEqual({k: e[k] for k in kept}, kept)
        self.assertEqual(e["object_universe_sha256"],
                         __import__("hashlib").sha256(b"[0,1,2]").hexdigest())
        for k in ("object_id_method", "object_stable_ids_sha256", "object_universe_id"):
            self.assertIsNone(e[k], k)
        self.assertEqual(e["serialised_bytes"], len(json.dumps(SAVED)))
        self.assertEqual(type(e["max_graph_size"]), int)

    def test_source_names_the_writer_and_never_claims_verification(self):
        for name in ("streaming", "engine"):
            s = regime(name=name)["source"]
            self.assertIn("written by the %s writer" % name, s)
            self.assertIn("No value here is verified", s)
            self.assertIn("pattern-free", s)
            self.assertNotIn("engine save_result", s)
            self.assertNotIn("verified engine", s.lower())

    def test_max_graph_size_text_converted_exactly(self):
        for text, want in (("-1", -1), ("0", 0), ("12", 12)):
            self.assertEqual(regime(mined(max_graph_size=text))["max_graph_size"], want)


class NothingGuessed(unittest.TestCase):
    def check_missing(self, field, m):
        e = regime(m)
        self.assertEqual(e, {"derived": False,
                             "reason": "a value from this run's own result was missing or had an unexpected type: " + field})

    def test_each_field_missing_or_wrong_type(self):
        cases = [("support_universe", {"support_universe": "other"}), ("support_universe", {"support_universe": 1}),
                 ("tie_rule", {"tie_rule": "fail"}), ("include_single_vertex", {"include_single_vertex": 0}),
                 ("adjust_threshold", {"adjust_threshold": 1}), ("measure", {"measure": None}),
                 ("object_id_scheme", {"object_id_scheme": 3}), ("input_graphs", {"input_graphs": True}),
                 ("input_graphs", {"input_graphs": 4.0}), ("max_graph_size", {"max_graph_size": -1}),
                 ("max_graph_size", {"max_graph_size": "abc"}), ("max_graph_size", {"max_graph_size": "1-2"}),
                 ("max_graph_size", {"max_graph_size": "--1"}), ("effective_config", {"effective_config": None}),
                 ("backend", {"backend": None}), ("min_support", {"min_support": "9"}),
                 ("delta_threshold", {"delta_threshold": 9.0}), ("max_pattern_number", {"max_pattern_number": None}),
                 ("final_threshold", {"record_final_threshold": None}), ("objects", {"record_objects": "5"})]
        for field, over in cases:
            with self.subTest(field=field, over=over):
                self.check_missing(field, mined(**over))

    def test_whole_numbers_are_not_true_or_false(self):
        for key in ("include_single_vertex", "adjust_threshold"):
            for v in (0, 1):
                with self.subTest(key=key, v=v):
                    e = regime(mined(**{key: v}))
                    self.assertEqual(e.get("reason"), "a value from this run's own result was missing or had an unexpected type: " + key,
                                     msg="whole number accepted as true/false: " + key)

    def test_record_without_effective_config_is_reported(self):
        m = mined(effective_config=None)
        try:
            regime(m)
        except Exception as x:
            self.fail("a record without effective_config was not reported (effective_config): %r" % (x,))
        self.check_missing("effective_config", m)

    def test_no_record_at_all(self):
        self.check_missing("effective_config", {"patterns": [], "record": None})

    def test_temporary_save_failure_is_as_before(self):
        # This check covers only the record: after a failed temporary save it is unchanged and accurate.
        # Temporary folders are made inside this test's own temporary directory.
        import tempfile
        with tempfile.TemporaryDirectory() as own:
            before, tempfile.tempdir = tempfile.tempdir, own
            try:
                e = regime(fail=True)
            finally:
                tempfile.tempdir = before
            self.assertEqual(os.listdir(own), [], "the temporary folder was left after a failed save")
        self.assertIs(e["derived"], False)
        self.assertEqual(sorted(e), ["derived", "reason"])
        self.assertIn("OSError", e["reason"])

    def test_values_are_taken_before_the_save(self):
        m = mined()
        def changing(sgpminer, result, graphs, path, **config):
            result["record"]["effective_config"]["measure"] = "changed"
            result["record"]["input_graphs"] = 1
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(SAVED, fh)
            return "streaming"
        with unittest.mock.patch.object(result_writer, "_save_result", changing):
            e = cli.effective_regime(None, m, [], {})
        self.assertEqual((e["measure"], e["input_graph_count"]), ("delta_stability", 41))


if __name__ == "__main__":
    unittest.main()
