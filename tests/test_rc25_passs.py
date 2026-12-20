# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass S: the registered differences E-rc25-42 and E-rc25-43 (stand-in engine only).

- E-rc25-42 (T-RD42): an arc is a strict cover (the specific extent strictly inside the general one) and the general
  pattern's delta is at most the number of objects its extent has beyond the specific one; refused by every result
  save, build_document (list and lazily iterated arcs), load_result and the snapshot routes (fca.build,
  compute_intents) before the engine is called. Valid covers, including delta exactly at the bound, are unchanged.
- E-rc25-43 (T-RD43): load_result refuses a file whose recorded support universe or recorded selection contradicts
  its universe (objects 0 with an empty list records no selection and is not compared); fca.load refuses an
  object-universe id that does not follow from the object ids, the universe, the support universe and the method."""
import hashlib
import json
import os
import sys
import unittest.mock as mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as PB  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402
import test_fca_load_checks as FL  # noqa: E402
import standin_engine_writer as W  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()


def result(patterns, arcs):
    r = DV.mined()
    r["patterns"] = [{"extent": list(e), "delta": d} for e, d in patterns]
    r["arcs"] = [list(a) for a in arcs]
    return r


VALID = (([0, 1], 1), ([0], 1))                       # [0,1] covers [0]: delta(0) <= 2 - 1
FAULTS = {
    "reversed arc": result(VALID, ((1, 0),)),
    "incomparable extents": result((([0], 1), ([1], 1)), ((0, 1),)),
    "equal extents": result((([0, 1], 1), ([0, 1], 1)), ((0, 1),)),
    "delta above the arc's bound": result((([0, 1], 2), ([0], 1)), ((0, 1),)),
}


def copy(r):
    return json.loads(json.dumps(r))


class Files(PB.Base):
    """A saved result file and its edited copies (canonical text and self-hash by the stand-in writer)."""

    def saved_doc(self, r=None):
        self.s.save_result(r or result(VALID, ((0, 1),)), DV.graphs(), "v.json", **DV.SETTINGS)
        with open("v.json", "rb") as fh:
            return json.loads(fh.read())

    def write(self, d, name="m.json"):
        d = copy(d)
        d.pop("content_sha256", None)
        with open(name, "wb") as fh:
            fh.write(W._finish(d))
        return name


# ---- E-rc25-42 ----
class StrictCovers(Files):
    def routes(self, r):
        out = list(DV.Rules.engine_routes(self, lambda: copy(r)))
        out.append(("R8T", lambda p: self.s.fca.save(DV.graphs(), copy(r), p, intents=[[0], [0]], **DV.SETTINGS)))
        return out

    def test_t_rd42_every_save_refuses_an_arc_that_is_not_a_strict_cover(self):
        import streaming_interchange as si
        for what, r in FAULTS.items():
            for name, save in self.routes(r):
                with self.subTest(route=name, fault=what):
                    want = si.InterchangeError if name in ("R1", "SRS") else self.s.Error
                    with self.assertRaises(want):
                        save("bad_%s.json" % name)
                    self.assertEqual(os.listdir("."), [], "something was written")

    def test_t_rd42_valid_covers_and_delta_at_the_bound_are_saved(self):
        for patterns, arcs in ((VALID, ((0, 1),)), ((([0, 1], 2), ([0], 1)), ()), ((([0, 1], 2), ([], 0)), ((0, 1),))):
            r = result(patterns, arcs)
            r["record"]["final_threshold"] = min(d for _, d in patterns)   # every retained delta at or above it
            for name, save in self.routes(r):
                with self.subTest(route=name, patterns=patterns, arcs=arcs):
                    path = "ok_%s.json" % name
                    save(path)
                    self.assertTrue(os.path.isfile(path))
                    os.unlink(path)

    def test_t_rd42_build_document_refuses_them_with_list_and_lazy_arcs(self):
        import streaming_interchange as si
        for what, r in FAULTS.items():
            for lazy in (False, True):
                with self.subTest(fault=what, lazy=lazy):
                    r2 = copy(r)
                    if lazy:
                        r2["arcs"] = iter([tuple(a) for a in r2["arcs"]])
                    with mock.patch.dict(sys.modules, {"sgpminer": self.s}), self.assertRaises(si.InterchangeError):
                        doc = si.build_document(r2, DV.graphs(), dict(DV.SETTINGS), DV.RAW, "GC1")
                        list(doc["scientific"]["arcs"].make())
        with mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            doc = si.build_document(result(VALID, ((0, 1),)), DV.graphs(), dict(DV.SETTINGS), DV.RAW, "GC1")
            self.assertEqual([list(a) for a in doc["scientific"]["arcs"].make()], [[0, 1]])

    def test_t_rd42_load_result_refuses_them(self):
        doc = self.saved_doc()
        self.assertEqual(self.s.load_result("v.json")["arcs"], [(0, 1)])
        for what, (pats, arcs) in {"reversed arc": (VALID, [[1, 0]]),
                                   "incomparable": ((([0], 1), ([1], 1)), [[0, 1]]),
                                   "delta above the arc's bound": ((([0, 1], 2), ([0], 1)), [[0, 1]])}.items():
            with self.subTest(fault=what):
                d = copy(doc)
                d["scientific"]["patterns"] = [{"extent": e, "delta": x} for e, x in pats]
                d["scientific"]["arcs"] = arcs
                path = self.write(d)
                with self.assertRaises(self.s.Error):
                    self.s.load_result(path)
                with self.assertRaises(self.s.Error):
                    self.s.load_result(path, DV.graphs())

    def test_t_rd42_snapshot_routes_refuse_them_before_the_engine(self):
        for what, r in FAULTS.items():
            for name, call in (("fca.build", lambda x: self.s.fca.build(DV.graphs(), x, **DV.SETTINGS)),
                               ("compute_intents", lambda x: self.s.compute_intents(DV.graphs(), x, **DV.SETTINGS))):
                with self.subTest(route=name, fault=what):
                    calls = len(self.e.CALLS)
                    with self.assertRaises(self.s.Error):
                        call(copy(r))
                    self.assertFalse([c for c in self.e.CALLS[calls:] if c[0] in ("fca_build", "compute_intents")],
                                     "the engine was called")


# ---- E-rc25-43 (a) ----
class ResultUniverseAgreement(Files):
    def test_t_rd43_load_result_refuses_a_contradicting_selection_or_support(self):
        doc = self.saved_doc()
        mp = doc["mining_parameters"]
        self.assertEqual((mp["objects"], mp["object_universe"]), (2, []))
        changes = {"support universe": lambda d: d["mining_parameters"].update(support_universe="all-transactions"),
                   "recorded object count": lambda d: d["mining_parameters"].update(objects=1),
                   "recorded selection list": lambda d: d["mining_parameters"].update(objects=0, object_universe=[1])}
        for what, change in changes.items():
            with self.subTest(fault=what):
                d = copy(doc)
                change(d)
                with self.assertRaises(self.s.Error):
                    self.s.load_result(self.write(d))

    def test_t_rd43_no_recorded_selection_or_an_agreeing_one_loads(self):
        doc = self.saved_doc()
        for what, change in {"objects 0 and no list (none recorded)":
                             lambda d: d["mining_parameters"].update(objects=0, object_universe=[]),
                             "the same selection as a list, any order":
                             lambda d: d["mining_parameters"].update(objects=0, object_universe=[1, 0])}.items():
            with self.subTest(case=what):
                d = copy(doc)
                change(d)
                self.assertEqual(self.s.load_result(self.write(d))["patterns"][0]["extent"], [0, 1])


# ---- E-rc25-43 (b) ----
def universe_id(ids, universe, n, support, method):
    """An independent copy of fca.cpp FromRun's object-universe id."""
    text = "method=" + method + "\nU:\n" + "".join(s + "\n" for s in sorted(ids[x] for x in universe))
    if support == "all-transactions":
        text += "S:\n" + "".join(s + "\n" for s in sorted(ids[i] for i in range(n) if i not in set(universe)))
    return "SGPU1." + hashlib.sha256(text.encode("utf-8")).hexdigest()


class DerivedUniverseId(PB.Base):
    def setUp(self):
        super().setUp()
        self.e.FAITHFUL["fca_load_concept_set"] = lambda p: W.fca_load_concept_set(p, self.e.Error)

    def write(self, doc, ids=True):
        with open("c.json", "wb") as fh:
            fh.write(FL.finish(doc, ids))
        return "c.json"

    def test_t_rd43_the_derived_universe_id_loads(self):
        doc = FL.valid_doc()
        u = doc["universe"]
        cs = self.s.fca.load(self.write(doc))
        self.assertEqual(cs.object_universe_id, universe_id(u["object_stable_ids"], u["object_universe"], 4,
                                                           "scientific", u["object_id_method"]))

    def test_t_rd43_a_universe_id_that_does_not_follow_is_refused(self):
        for what, change in {"well formed, not derived": lambda u: u.update(object_universe_id="SGPU1." + "0" * 64),
                             "derived without the method": lambda u: u.update(object_universe_id=universe_id(
                                 u["object_stable_ids"], u["object_universe"], 4, "scientific", "")),
                             "derived for another universe": lambda u: u.update(object_universe_id=universe_id(
                                 u["object_stable_ids"], [0, 1], 4, "scientific", u["object_id_method"]))}.items():
            with self.subTest(fault=what):
                doc = FL.derive_ids(FL.valid_doc())
                change(doc["universe"])
                FL.derive_ids(doc)                       # the other ids follow from the (changed) universe id
                with self.assertRaises(self.s.Error):
                    self.s.fca.load(self.write(doc, ids=False))
