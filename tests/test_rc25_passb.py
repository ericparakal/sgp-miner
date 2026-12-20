# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Removal pass B: the routes that reuse a run without saving it (compute_intents, Miner.intents, fca.build) recheck
through RULES' one implementation (R42, R46-R49), with v1.5's accept/refuse decision and class (sgpminer.Error) kept.
Stand-in engine only; a refusal is checked by its class and by no stand-in call (wording not compared, RD §0.2)."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as _iso  # noqa: E402
import test_rc25_rows as _rows  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

RUN = _rows.RUN
FALLBACK = "fallback:as-supplied-serialization"


class Rebind(_iso.Base):
    result, refused_as, accepted = _rows.Rows.result, _rows.Rows.refused_as, _rows.Rows.accepted

    def routes(self, gs, result, **given):
        s, k = self.s, {**RUN, **given}
        return {"compute_intents": lambda: s.compute_intents(gs, result, **k),
                "Miner.intents": lambda: s.Miner(**k).intents(gs, result),
                "fca.build": lambda: s.fca.build(gs, result, **k),
                "fca.build(intents=False)": lambda: s.fca.build(gs, result, False, **k)}

    def by_ids(self, gs, gps=None):
        """A result identified by its stored object ids (no digest): the saved patterns are rechecked (R31, R49)."""
        r = self.result(gs)
        del r["record"]["input_graphs_sha256"]
        r["object_id_method"] = FALLBACK
        r["object_stable_ids"] = list(self.s._object_ids(gs, FALLBACK, "raw"))
        if gps is not None:
            r["graph_patterns"] = gps
        return r

    def check(self, kind, gs, result, **given):
        for route, call in self.routes(gs, result, **given).items():
            with self.subTest(route=route):
                if kind is None:
                    self.accepted(call)
                else:
                    self.refused_as(kind, call)

    def test_a_count_given_as_a_float_is_not_the_runs(self):          # v1.5: MISMATCH (not a whole number)
        self.check(self.s.Error, _rows.graphs(), self.result(), min_support=2.0)
        self.check(None, _rows.graphs(), self.result(), min_support=2)

    def test_an_unreadable_effective_config_is_refused(self):
        for value in (None, 5, []):
            with self.subTest(effective_config=value):
                self.check(self.s.Error, _rows.graphs(), self.result(effective_config=value))

    def test_parallel_edges_are_refused_on_the_object_id_path(self):  # R22, before any compiled call
        gs = _rows.graphs()
        gs[2]["edges"] = [[0, 1, "y"], [1, 0, "w"]]
        self.check(self.s.Error, gs, self.by_ids(gs))
        self.check(None, _rows.graphs(), self.by_ids(_rows.graphs()))

    def test_a_saved_row_that_is_not_an_embedding_is_refused(self):   # R31 on the object-id path
        gp = {"id": "SGP1.raw." + "0" * 64, "canonical": "c", "vertex_labels": ["A"], "edges": [], "extent": [0, 1, 2],
              "occurrences": [[0, [1]], [1, [0]], [2, [2]]]}            # graph 0's vertex 1 is 'B', not 'A'
        self.check(self.s.Error, _rows.graphs(), self.by_ids(_rows.graphs(), [gp]))

    def test_ids_must_be_a_list_and_the_token_is_read_only_where_used(self):     # v1.5's rebind scope
        r = self.by_ids(_rows.graphs())
        r["object_stable_ids"] = tuple(r["object_stable_ids"])
        self.check(self.s.Error, _rows.graphs(), r)
        self.check(None, _rows.graphs(), self.result(label_scheme_token="not a token"))     # a digest: token not used

    def test_the_run_selection_is_the_listed_universe_when_there_is_one(self):  # v1.5: objects not read then
        self.check(None, _rows.graphs(), self.result(objects="3"))
        routes = self.routes(_rows.graphs(), self.result(object_universe=[], objects="3"))
        for route in ("compute_intents", "Miner.intents", "fca.build"):     # the routes that compare the selection
            with self.subTest(route=route):
                self.refused_as(self.s.Error, routes[route])


class EngineText(_iso.Base):
    """Pass B step 4: the save fold gate's spelling read (_spelling) takes the text the binding reads: a str or a subclass
    by its text, None when it cannot be written as UTF-8 (RULES' one UTF-8 test, _rules._encodes)."""

    def test_the_text_the_binding_reads(self):
        class T(str):
            pass
        self.assertEqual(self.s._engine_text("all"), "all")
        self.assertEqual(type(self.s._engine_text(T("all"))), str)
        self.assertIsNone(self.s._engine_text("\udcff"))
        self.assertIsNone(self.s._engine_text(T("\udcff")))
        self.assertIsNone(self.s._engine_text(7))


if __name__ == "__main__":
    unittest.main()
