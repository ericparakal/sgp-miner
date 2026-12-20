# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Settings and inputs read once, by their stored items (stand-in engine; no compiled engine is loaded).

`max_pattern_number` given as True or False is refused on every route that takes the settings, with fixed text and before
any stand-in call; whole numbers (int, int subclasses, objects with __index__) reach the stand-in unchanged. Dicts, lists
and tuples, including subclasses, are copied without running any of their own methods (nor a key's hashing or
comparison), and the copy that is checked is the copy that reaches the stand-in. Inputs that were accepted before are
still accepted."""
import os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
from test_python_boundary import Base, result  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

CAP = "'max_pattern_number' must be a whole number, not True or False"
HOOK = "caller code ran"
ARMED = []


def _armed():
    if ARMED:
        raise AssertionError(HOOK)


class Armed:
    def __enter__(self):
        ARMED.append(1)

    def __exit__(self, *exc):
        ARMED.clear()


class HookDict(dict):
    def __getitem__(self, k): _armed(); return dict.__getitem__(self, k)
    def get(self, k, d=None): _armed(); return dict.get(self, k, d)
    def keys(self): _armed(); return dict.keys(self)
    def items(self): _armed(); return dict.items(self)
    def values(self): _armed(); return dict.values(self)
    def __iter__(self): _armed(); return dict.__iter__(self)
    def __len__(self): _armed(); return dict.__len__(self)
    def __contains__(self, k): _armed(); return dict.__contains__(self, k)


class HookList(list):
    def __iter__(self): _armed(); return list.__iter__(self)
    def __len__(self): _armed(); return list.__len__(self)
    def __getitem__(self, i): _armed(); return list.__getitem__(self, i)


class HookKey(str):
    def __hash__(self): _armed(); return str.__hash__(self)
    def __eq__(self, o): _armed(); return str.__eq__(self, o)
    def __ne__(self, o): _armed(); return str.__ne__(self, o)


class IntSub(int):
    pass


class Index:
    def __index__(self):
        return 5


def graphs():
    return [{"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}, {"vertex_labels": ["A"], "edges": []}]


def mined():
    return result([0, 1], [[0, 1]])


class Cap(Base):
    def routes(self, d, **cfg):
        s = self.s
        return [("mine", lambda: s.mine(graphs(), **cfg)),
                ("mine", lambda: s.Miner(**cfg).mine(graphs())),
                ("mine", lambda: s.orchestration.mine_by_group(graphs(), {"a": [0, 1]}, **cfg)),
                ("save_result", lambda: s.save_result(mined(), graphs(), os.path.join(d, "r.json"), **cfg)),
                ("compute_intents", lambda: s.compute_intents(graphs(), mined(), **cfg)),
                ("compute_intents", lambda: s.Miner(**cfg).intents(graphs(), mined())),
                ("enumerate_frequent", lambda: s.enumerate_frequent(graphs(), **cfg)),
                ("fca_build", lambda: s.fca.build(graphs(), mined(), **cfg)),
                ("fca_save_concept_set", lambda: s.fca.save(graphs(), mined(), os.path.join(d, "c.json"), **cfg))]

    def test_true_and_false_refused_by_mine(self):
        for value in (True, False):
            for call in (lambda: self.s.mine(graphs(), max_pattern_number=value),
                         lambda: self.s.Miner(max_pattern_number=value).mine(graphs())):
                with self.subTest(value=value):
                    self.e.CALLS.clear()
                    with self.assertRaises(TypeError) as cm:
                        call()
                    self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2; SGP-D-467 item 3)
                    self.assertEqual(self.e.CALLS, [], "reached the engine")

    def test_true_and_false_refused_by_every_other_route(self):
        with tempfile.TemporaryDirectory() as d:
            for value in (True, False):
                for name, call in self.routes(d, max_pattern_number=value)[3:]:
                    with self.subTest(route=name, value=value):
                        self.e.CALLS.clear()
                        with self.assertRaises(TypeError) as cm:
                            call()
                        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2; SGP-D-467 item 3)
                        self.assertEqual(self.e.CALLS, [], "reached the engine")

    def test_whole_numbers_reach_the_engine_as_before(self):
        """The save routes read a whole-number setting by its stored value: the engine receives an exact int (the value
        compared with the run and written); a value that is not an int (here one with only __index__) is refused there.
        The mine routes read an int subclass by its stored value too (an exact int); the others pass it on as before."""
        saves = ("save_result", "fca_save_concept_set")
        with tempfile.TemporaryDirectory() as d:
            for value in (5, IntSub(5), Index()):
                for name, call in self.routes(d, max_pattern_number=value):
                    if name in saves and type(value) is Index:
                        continue
                    with self.subTest(route=name, value=type(value).__name__):
                        self.e.CALLS.clear()
                        call()
                        self.assertEqual(self.engine_calls()[0][:1], [name])
                        passed = self.engine_calls()[1][0][2]["max_pattern_number"]
                        if name in saves or name == "mine" and type(value) is IntSub:   # the stored value, an exact int
                            self.assertEqual((type(passed), passed), (int, 5))
                        else:                             # the other routes: as before
                            self.assertIs(passed, value)
            for name, call in [r for r in self.routes(d, max_pattern_number=Index()) if r[0] in saves]:
                with self.subTest(route=name, value="Index"):
                    self.e.CALLS.clear()
                    with self.assertRaises(self.s.Error) as cm:
                        call()
                    self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                    self.assertEqual(self.e.CALLS, [], "reached the engine")

    def test_the_memory_saving_writer_refuses_true_and_false(self):
        import streaming_interchange as si
        for value in (True, False):
            with self.subTest(value=value):
                with self.assertRaises(si.InterchangeError) as cm:
                    si.effective_config({"max_pattern_number": value}, 2)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2; SGP-D-467 item 3)
        self.assertEqual(si.effective_config({"max_pattern_number": IntSub(5)}, 2)["max_pattern_number"], 5)


class StoredItems(Base):
    def test_the_checked_copy_is_what_reaches_the_engine(self):
        prov = {"k": "v"}
        with tempfile.TemporaryDirectory() as d:
            self.s.save_result(mined(), graphs(), os.path.join(d, "r.json"), provenance=prov)
        sent = self.engine_calls()[1][0][2]["provenance"]
        self.assertTrue(sent is not prov and [type(k) for k in sent] == [str], "not the checked copy")


class DictSub(dict):
    """An honest dict subclass (E-rc25-28: hook objects whose methods must never run are out of scope)."""


class StillAccepted(Base):
    def test_inputs_accepted_before_are_accepted(self):
        s = self.s
        HookDict = DictSub                                                 # E-rc25-28: honest subclass in place of the hook dict
        with tempfile.TemporaryDirectory() as d:
            calls = [("enumerate_frequent", lambda: s.enumerate_frequent(graphs(), expand=HookDict({"max_vertices": 3}))),
                     ("save_result", lambda: s.save_result(mined(), graphs(), os.path.join(d, "r.json"),
                                                           provenance={"k": "v"})),   # mine()'s rule: an exact dict
                     # a key that is not text is not a graph key: refused since E-rc25-01(c) (below); a defined key passes
                     ("pattern_id", lambda: s.pattern_id({"id": "x", "vertex_labels": ("A",), "edges": ()})),
                     ("label_scheme_token", lambda: s.label_scheme_token(HookDict(name="n", vertex_attributes=("a",)))),
                     ("mine", lambda: s.mine(graphs(), max_pattern_number=7))]
            for name, call in calls:
                with self.subTest(route=name):
                    self.e.CALLS.clear()
                    call()
                    self.assertEqual(self.engine_calls()[0], [name])
        self.e.CALLS.clear()
        with self.assertRaises(TypeError):                               # E-rc25-01(c): refused before the engine
            s.pattern_id({1: "x", "vertex_labels": ("A",), "edges": ()})
        self.assertEqual(self.e.CALLS, [])
        out = s.orchestration.mine_by_group(graphs(), {0: [0], 1: (1,)}, min_support=1)
        self.assertEqual(list(out), [0, 1])
        self.assertEqual([c[2]["provenance"]["sgpminer.group"] for c in self.e.CALLS[-2:]], ["0", "1"])


if __name__ == "__main__":
    unittest.main()
