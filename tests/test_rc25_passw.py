# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The loader and save checks of the retained delta, the concept-set universe and intents, and the concept-set
arcs (stand-in engine only).

- Retained delta: every retained pattern's delta is at or above the run's final threshold (the engine's retention rule);
  refused by load_result and by every result save and fca.save; a delta exactly at the threshold is unchanged.
- Impossible delta on the snapshot routes: a pattern whose delta exceeds its extent's size is refused by fca.build and
  compute_intents before the engine, also when no arc leaves it.
- fca.load: the universe's support universe must be the recorded one; with intents, a description is empty exactly when
  the intent is, and every intent member's stored extent contains the concept's extent; every arc of sgp_arcs is a strict
  cover with the general concept's delta within it (the arc rule of results; not the covering minimality).
Valid files and results are accepted as before. The selection-list rule of result files is unchanged."""
import copy
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as PB  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402
import test_fca_load_checks as FL  # noqa: E402
import test_rc25_passs as PS  # noqa: E402
import standin_engine_writer as W  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()


def result(patterns, arcs, final=1):
    r = PS.result(patterns, arcs)
    r["record"]["final_threshold"] = final
    return r


# ---- retained delta: load_result and the saves ----
class RetainedDelta(PS.Files):
    def test_t_rdw_load_result_refuses_a_delta_below_the_final_threshold(self):
        doc = self.saved_doc()
        self.assertEqual(self.s.load_result(self.write(doc))["record"]["final_threshold"], 1)
        d = copy.deepcopy(doc)
        d["scientific"]["final_threshold"] = 2                       # the pattern's delta 1 is below it
        path = self.write(d)
        with self.assertRaises(self.s.Error):
            self.s.load_result(path)
        with self.assertRaises(self.s.Error):
            self.s.load_result(path, DV.graphs())

    def test_t_rdw_a_delta_at_the_final_threshold_loads(self):
        doc = self.saved_doc(result((([0, 1], 1), ([0], 1)), ((0, 1),), final=1))
        self.assertEqual([p["delta"] for p in self.s.load_result(self.write(doc))["patterns"]], [1, 1])
        d = copy.deepcopy(doc)
        d["scientific"]["final_threshold"] = 0
        self.assertEqual(len(self.s.load_result(self.write(d))["patterns"]), 2)

    def test_t_rdw_every_save_refuses_a_delta_below_the_final_threshold(self):
        import streaming_interchange as si
        bad = result((([0, 1], 1), ([0], 1)), ((0, 1),), final=2)
        for name, save in PS.StrictCovers.routes(self, bad):
            with self.subTest(route=name):
                want = si.InterchangeError if name in ("R1", "SRS") else self.s.Error
                with self.assertRaises(want):
                    save("bad_%s.json" % name)
                self.assertEqual(os.listdir("."), [], "something was written")

    def test_t_rdw_every_save_keeps_a_delta_at_the_final_threshold(self):
        for final, patterns, arcs in ((1, (([0, 1], 1), ([0], 1)), ((0, 1),)), (0, (([0, 1], 2), ([], 0)), ((0, 1),))):
            for name, save in PS.StrictCovers.routes(self, result(patterns, arcs, final)):
                with self.subTest(route=name, final=final):
                    path = "ok_%s.json" % name
                    save(path)
                    self.assertTrue(os.path.isfile(path))
                    os.unlink(path)


# ---- impossible delta on the snapshot routes, with no arc ----
class SnapshotDelta(PB.Base):
    def test_t_rdw_snapshot_routes_refuse_an_impossible_delta_without_an_arc(self):
        r = result((([0, 1], 3),), ())
        for name, call in (("fca.build", lambda x: self.s.fca.build(DV.graphs(), x, **DV.SETTINGS)),
                           ("compute_intents", lambda x: self.s.compute_intents(DV.graphs(), x, **DV.SETTINGS))):
            with self.subTest(route=name):
                calls = len(self.e.CALLS)
                with self.assertRaises(self.s.Error):
                    call(copy.deepcopy(r))
                self.assertFalse([c for c in self.e.CALLS[calls:] if c[0] in ("fca_build", "compute_intents")],
                                 "the engine was called")

    def test_t_rdw_snapshot_routes_accept_a_delta_equal_to_the_extent_size_without_an_arc(self):
        r = result((([0, 1], 2),), ())
        calls = len(self.e.CALLS)
        self.s.compute_intents(DV.graphs(), copy.deepcopy(r), **DV.SETTINGS)
        self.assertTrue([c for c in self.e.CALLS[calls:] if c[0] == "compute_intents"], "the engine was not called")


# ---- fca.load ----
def concept_doc(concepts, arcs, pattern_extent=(0, 1), support="scientific"):
    """A valid_doc variant: `concepts` as (extent, delta, intent, description); one pattern (A-B) with `pattern_extent`."""
    doc = FL.valid_doc()
    sci = doc["scientific"]
    sci["patterns"][0]["extent"] = list(pattern_extent)
    sci["patterns"][0]["occurrences"] = [{"graph": g, "host_vertex": [0, 1], "host_source": []} for g in pattern_extent]
    sci["concepts"] = [{"extent": list(e), "delta": d, "extent_id": "e", "description_id": "d", "instance_id": "i",
                        "intent": list(i), "description": list(s)} for e, d, i, s in concepts]
    sci["sgp_arcs"] = [list(a) for a in arcs]
    doc["universe"]["support_universe"] = support
    return doc


VALID_SET = (((0, 1), 1, (0,), (0,)), ((0,), 1, (0,), (0,)))      # [0,1] covers [0]: delta 1 <= 2 - 1
ARC_FAULTS = {
    "self-arc": (VALID_SET, ((0, 0),)),
    "reversed arc": (VALID_SET, ((1, 0),)),
    "incomparable extents": ((((0,), 1, (0,), (0,)), ((1,), 1, (0,), (0,))), ((0, 1),)),
    "delta above the arc's bound": ((((0, 1), 2, (0,), (0,)), ((0,), 1, (0,), (0,))), ((0, 1),)),
}


class ConceptSetLoad(PB.Base):
    def setUp(self):
        super().setUp()
        self.e.FAITHFUL["fca_load_concept_set"] = lambda p: W.fca_load_concept_set(p, self.e.Error)

    def write(self, doc):
        FL.derive_ids(doc)
        with open("c.json", "wb") as fh:
            fh.write(FL.finish(doc, ids=False))
        return "c.json"

    def test_t_rdw_a_valid_concept_set_loads(self):
        for arcs in (((0, 1),), ()):
            with self.subTest(arcs=arcs):
                cs = self.s.fca.load(self.write(concept_doc(VALID_SET, arcs)))
                self.assertEqual([list(a) for a in cs.sgp_arcs], [list(a) for a in arcs])
        cs = self.s.fca.load(self.write(concept_doc((((0, 1), 2, (0,), (0,)), ((), 0, (0,), (0,))), ((0, 1),))))
        self.assertEqual(len(cs.concepts), 2)                        # delta at the bound, an arc to the empty extent

    def test_t_rdg3_arcs_that_are_not_strict_covers_are_refused(self):
        for what, (concepts, arcs) in ARC_FAULTS.items():
            with self.subTest(fault=what):
                with self.assertRaises(self.s.Error):
                    self.s.fca.load(self.write(concept_doc(concepts, arcs)))

    def test_t_rdw_a_contradicting_support_universe_is_refused(self):
        with self.assertRaises(self.s.Error):
            self.s.fca.load(self.write(concept_doc(VALID_SET, ((0, 1),), support="all-transactions")))

    def test_t_rdw_an_intent_member_whose_extent_misses_a_concept_object_is_refused(self):
        with self.assertRaises(self.s.Error):
            self.s.fca.load(self.write(concept_doc((((0, 1, 2), 1, (0,), (0,)),), (), pattern_extent=(0, 1))))

    def test_t_rdw_an_empty_description_of_a_non_empty_intent_is_refused(self):
        with self.assertRaises(self.s.Error):
            self.s.fca.load(self.write(concept_doc((((0, 1), 1, (0,), ()),), ())))

    def test_t_rdw_an_empty_intent_with_an_empty_description_loads(self):
        cs = self.s.fca.load(self.write(concept_doc((((0, 1, 2), 1, (), ()),), ())))
        self.assertEqual(cs.concepts[0]["intent"], [])
