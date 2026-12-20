# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Direct regression tests of the two corrections of this version (no compiled engine is loaded: the package's own Python
code runs with the faithful stand-in `_sgpminer` of test_python_boundary). Expected values come from the requirement
(the fixed texts; an extent is a set of objects), never from the package's helpers. No socket, no network, no device and
no process is made; the only files made are the stand-in package in the test's own temporary folder.

- Every public route that takes a caller's extent and does not save (fca.build, compute_intents, Miner.intents,
  fca.equivalence_classes, fca.full_lattice) refuses an extent that names the same object more than once, with the
  fixed texts of the save routes, in sgpminer.Error, before any compiled call; a member that is not a graph, outside the
  object universe, or outside the first `objects` graphs keeps its own text and precedence. Valid inputs reach the
  compiled call unchanged.
- fca.equivalence_classes compares extents as sets: [1, 0] and [0, 1] are one class (a transcription of the engine's
  grouping, which groups by the exact extent it is given, is used as the stand-in's answer). Classes keep their order of
  first appearance; an engine-made (ascending) population is passed unchanged.
- One extent-uniqueness check exists (source): _refuse_repeated_member, called from exactly the four route checks."""
import ast, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_python_boundary as PB  # noqa: E402
from test_python_boundary import g  # noqa: E402
from test_input_contract import result, gen  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()

PATTERN_REPEATED = "a pattern's extent names the same object more than once"
GP_REPEATED = "a graph pattern's extent names the same object more than once"
PATTERN_NOT_GRAPH = "a pattern's extent has a member that is not a graph"
PATTERN_OUTSIDE = "a pattern's extent has a member that is not in the object universe"
PREFIX = "fca.full_lattice refuses this population: its object universe does not start at the first graph (version 1.0)"
COMPILED = ("fca_build", "compute_intents", "fca_equivalence_classes", "fca_full_lattice")
PKG_SRC = os.path.join(os.path.dirname(HERE), "engine", "prebuilt", "sgpminer")


class Int(int):
    """An int subclass: the engine reads its stored value."""


def pop(*extents, labels=("A",)):
    return [{"id": "p%d" % i, "vertex_labels": list(labels), "edges": [], "extent": e} for i, e in enumerate(extents)]


def engine_classes(population):
    """Transcription of the engine's grouping (api/src/fca.cpp, EquivalenceClasses): a map keyed by the exact extent
    vector it is given, classes in order of first appearance, members by position. Every member of these one-vertex
    populations is support-closed within its class (same graph), as MaximalElements gives for equal graphs here."""
    index, out = {}, []
    for i, p in enumerate(population):
        key = tuple(int(x) for x in p["extent"])
        if key not in index:
            index[key] = len(out)
            out.append({"extent": list(key), "members": [], "support_closed": []})
        out[index[key]]["members"].append(i)
        out[index[key]]["support_closed"].append(i)
    return out


class Case(PB.Base):
    G = [g(1, []), g(1, []), g(1, [])]

    def routes(self):
        """(name, call(extent container), error text for a repeat) for every public route that takes a caller's extent
        without saving it."""
        s, G = self.s, self.G
        return [("fca.build", lambda e: s.fca.build(G, self.res(e)), PATTERN_REPEATED),
                ("compute_intents", lambda e: s.compute_intents(G, self.res(e)), PATTERN_REPEATED),
                ("Miner.intents", lambda e: s.Miner().intents(G, self.res(e)), PATTERN_REPEATED),
                ("fca.equivalence_classes", lambda e: s.fca.equivalence_classes(pop(e)), GP_REPEATED),
                ("fca.full_lattice", lambda e: s.fca.full_lattice(pop(e), 3), GP_REPEATED)]

    @staticmethod
    def res(extent):
        r = result([[0]], objects=3)
        r["patterns"][0]["extent"] = extent
        r["patterns"][0]["delta"] = min(1, len(extent))      # delta at most the extent's size, on every pattern
        return r

    def compiled_calls(self):
        return [c for c in self.e.CALLS if c[0] in COMPILED]


class RepeatedMembersOnEveryRoute(Case):
    def test_a_repeated_member_is_refused_before_any_compiled_call(self):
        for extent in ([0, 0, 1], [1, 0, 1], [2, 2], [0, 1, 2, 1], [Int(1), 1], [1, Int(1)]):
            for kind in (list, tuple):
                for name, call, text in self.routes():
                    with self.subTest(route=name, extent=extent, container=kind.__name__):
                        self.e.CALLS.clear()
                        with self.assertRaises(self.s.Error) as cm:
                            call(kind(extent))
                        self.assertIs(type(cm.exception), self.s.Error)
                        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                        self.assertEqual(self.e.CALLS, [], "a stand-in call ran before the refusal")

    def test_the_repeat_is_found_in_any_pattern_of_the_result_or_population(self):
        s, G = self.s, self.G
        r = result([[0], [1, 2], [2, 1, 2]], objects=3)
        for name, call, text in (("fca.build", lambda: s.fca.build(G, r), PATTERN_REPEATED),
                                 ("compute_intents", lambda: s.compute_intents(G, r), PATTERN_REPEATED),
                                 ("Miner.intents", lambda: s.Miner().intents(G, r), PATTERN_REPEATED),
                                 ("fca.equivalence_classes", lambda: s.fca.equivalence_classes(pop([0], [1, 2], [2, 1, 2])),
                                  GP_REPEATED),
                                 ("fca.full_lattice", lambda: s.fca.full_lattice(gen(pop([0], [1, 2], [2, 1, 2])), 3),
                                  GP_REPEATED)):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                self.assertTrue(self.refused(call))  # wording not compared (RD v1.0 §0.2)

    def test_an_invalid_member_keeps_its_text_and_precedence(self):
        # the first fault in stored order decides: a member that is not a graph (or outside the universe, or outside the
        # first `objects` graphs) before the repeat keeps its text; the repeat is refused before a later invalid member
        s, G = self.s, self.G
        for name, call in (("fca.build", lambda r: s.fca.build(G, r)),
                           ("compute_intents", lambda r: s.compute_intents(G, r)),
                           ("Miner.intents", lambda r: s.Miner().intents(G, r))):
            with self.subTest(route=name):
                self.assertTrue(self.refused(call, self.res([0, 7, 7])))  # wording not compared (RD v1.0 §0.2)
                self.assertTrue(self.refused(call, self.res([0, 0, 7])))  # wording not compared (RD v1.0 §0.2)
                inside = result([[0]], universe=(0, 1), objects=2)
                inside["patterns"][0]["extent"] = [2, 0, 0]
                self.assertTrue(self.refused(call, inside))  # wording not compared (RD v1.0 §0.2)
                inside["patterns"][0]["extent"] = [0, 0, 2]
                self.assertTrue(self.refused(call, inside))  # wording not compared (RD v1.0 §0.2)
        self.assertTrue(self.refused(s.fca.full_lattice, pop([0, 9, 9]), 3))  # wording not compared (RD v1.0 §0.2)
        self.assertTrue(self.refused(s.fca.full_lattice, pop([0, 0, 9]), 3))  # wording not compared (RD v1.0 §0.2)

    def test_members_the_engine_refuses_are_left_to_it(self):
        # not whole numbers from 0 below 2**64: as before, these population members reach the engine, which refuses them
        for extent in (["a", "a"], [-1, -1], [1 << 64, 1 << 64], [0.0, 0.0]):
            with self.subTest(extent=extent):
                self.e.CALLS.clear()
                self.s.fca.equivalence_classes(pop(list(extent)))
                (name, (sent,), _), = self.e.CALLS
                self.assertEqual((name, sent[0]["extent"]), ("fca_equivalence_classes", list(extent)))


class ValidInputsUnchanged(Case):
    def test_valid_extents_reach_the_compiled_call_unchanged(self):
        for extent in ([0, 1], [1, 0], [2], [], [0, 1, 2], [Int(2), 0]):
            for name, call, _text in self.routes():
                with self.subTest(route=name, extent=extent):
                    self.e.CALLS.clear()
                    call(list(extent))
                    (called, args, _), = self.compiled_calls()
                    if called in ("fca_build", "compute_intents"):
                        sent = args[1]["patterns"][0]["extent"]
                    else:
                        sent = args[0][0]["extent"]
                    if called == "fca_equivalence_classes":     # the set, in its one (ascending) form
                        self.assertEqual(list(sent), sorted(int(x) for x in extent))
                    else:                                       # as given
                        self.assertEqual(list(sent), list(extent))

    def test_an_engine_made_population_is_passed_unchanged(self):
        made = pop([0, 1], [0, 1], [1, 2], [0], [0, 1, 2], labels=("A",))
        for name, call in (("fca.equivalence_classes", lambda p: self.s.fca.equivalence_classes(p)),
                           ("fca.full_lattice", lambda p: self.s.fca.full_lattice(p, 3))):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                call(made)
                (_called, args, _), = self.compiled_calls()
                self.assertEqual(args[0], pop([0, 1], [0, 1], [1, 2], [0], [0, 1, 2]))

    def test_an_engine_made_result_is_passed_unchanged(self):
        r = result([[0, 1], [0, 1, 2], [2]], objects=3)
        for name, call in (("fca.build", lambda: self.s.fca.build(self.G, r)),
                           ("compute_intents", lambda: self.s.compute_intents(self.G, r)),
                           ("Miner.intents", lambda: self.s.Miner().intents(self.G, r))):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                call()
                (_called, args, _), = self.compiled_calls()
                self.assertEqual([p["extent"] for p in args[1]["patterns"]], [[0, 1], [0, 1, 2], [2]])

    def test_graph_pattern_extents_of_a_result_are_not_newly_checked_here(self):
        # graph-pattern extents of a result are not read by the engine on these routes (minimal scope; the save routes
        # check them)
        r = result([[0, 1]], objects=3, gps=[dict(g(1, []), id="x", extent=[1, 1])])
        for name, call in (("fca.build", lambda: self.s.fca.build(self.G, r)),
                           ("compute_intents", lambda: self.s.compute_intents(self.G, r))):
            with self.subTest(route=name):
                self.e.CALLS.clear()
                call()
                self.assertEqual(len(self.compiled_calls()), 1)

    def test_the_callers_objects_are_not_changed(self):
        given = pop([1, 0], [0, 1])
        self.s.fca.equivalence_classes(given)
        self.assertEqual([p["extent"] for p in given], [[1, 0], [0, 1]])


class EquivalenceClassesCompareSets(Case):
    def setUp(self):
        super().setUp()
        self.e.FAITHFUL["fca_equivalence_classes"] = engine_classes

    def classes(self, *extents):
        return self.s.fca.equivalence_classes(pop(*extents))

    def test_the_same_objects_in_another_order_are_one_class(self):
        # the defect: grouped by the exact vector, [0, 1] and [1, 0] were two classes of the same object set
        self.assertEqual(self.classes([0, 1], [1, 0]),
                         [{"extent": [0, 1], "members": [0, 1], "support_closed": [0, 1]}])
        self.assertEqual(self.classes([1, 0], [0, 1]),
                         [{"extent": [0, 1], "members": [0, 1], "support_closed": [0, 1]}])

    def test_every_order_of_the_same_set_gives_the_same_classes(self):
        import itertools
        want = [{"extent": [0, 1, 2], "members": [0, 1, 2, 3, 4, 5], "support_closed": [0, 1, 2, 3, 4, 5]}]
        self.assertEqual(self.classes(*[list(o) for o in itertools.permutations([0, 1, 2])]), want)

    def test_classes_keep_their_order_of_first_appearance(self):
        got = self.classes([2, 0], [0, 1], [0, 2], (1, 0), [1], [Int(1)])
        self.assertEqual(got, [{"extent": [0, 2], "members": [0, 2], "support_closed": [0, 2]},
                               {"extent": [0, 1], "members": [1, 3], "support_closed": [1, 3]},
                               {"extent": [1], "members": [4, 5], "support_closed": [4, 5]}])

    def test_different_sets_stay_different_classes(self):
        self.assertEqual([c["members"] for c in self.classes([0, 1], [0, 2], [1, 2], [0, 1, 2], [])],
                         [[0], [1], [2], [3], [4]])

    def test_an_engine_made_population_gives_the_engines_classes(self):
        made = pop([0, 1], [1, 2], [0, 1], [2], [1, 2])
        self.assertEqual(self.s.fca.equivalence_classes(made), engine_classes(pop([0, 1], [1, 2], [0, 1], [2], [1, 2])))

    def test_a_repeated_member_is_still_refused(self):
        self.assertTrue(self.refused(self.s.fca.equivalence_classes, pop([0, 1], [1, 0, 1])))  # wording not compared (RD v1.0 §0.2)


class OneUniquenessCheck(unittest.TestCase):
    """Source: one extent-uniqueness check, RULES' extent (R27; Pass C, D5: _refuse_repeated_member and its texts are
    gone), used by exactly the route checks _check_positions (__init__.py) and equivalence_classes and full_lattice
    (fca.py). The loaders' file checks (fca.load, load_result) are unchanged: one whole-file test per extent kind."""

    def tree(self, name):
        with open(os.path.join(PKG_SRC, name), encoding="utf-8") as f:
            return ast.parse(f.read())

    def callers(self, tree, target):
        found = []
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef):
                for node in ast.walk(fn):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == target:
                        found.append(fn.name)
        return sorted(found)

    def test_one_helper_called_from_the_four_route_checks(self):
        init, fca = self.tree("__init__.py"), self.tree("fca.py")
        defs = [n.name for t in (init, fca) for n in ast.walk(t)
                if isinstance(n, ast.FunctionDef) and n.name == "_refuse_repeated_member"]
        self.assertEqual(defs, [])
        # rc25: every save route reads its extents with RULES' R27 (_rules.extent); v1.5's _walk_extent is deleted;
        # Pass C: the snapshot routes too (RULES' skip mode); Pass D: the snapshot routes' graph-pattern extents (_snap_result)
        def extent_use(node):
            return isinstance(node, ast.Attribute) and node.attr == "extent" and isinstance(node.value, ast.Name) \
                and node.value.id == "_r"
        self.assertEqual(self.users(init, extent_use), {"_check_positions", "_snap_result"})
        self.assertEqual(self.users(fca, extent_use), {"equivalence_classes", "full_lattice"})

    def users(self, tree, test):
        found = set()
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef):
                for node in ast.walk(fn):
                    if test(node):
                        found.add(fn.name)
        return found

    def test_no_other_membership_test_against_a_seen_set(self):
        # every `x in seen` of the two files is the helper's (rc25 Dedup: the simple-graph edge check is RULES' R22)
        def seen_test(node):
            return (isinstance(node, ast.Compare) and any(isinstance(o, (ast.In, ast.NotIn)) for o in node.ops)
                    and any(isinstance(c, ast.Name) and c.id == "seen" for c in node.comparators))
        self.assertEqual(self.users(self.tree("__init__.py"), seen_test), set())   # Pass C: RULES' extent is the one
        self.assertEqual(self.users(self.tree("fca.py"), seen_test), set())

    def test_the_repeat_texts_are_used_only_by_the_route_checks(self):
        def text_test(node):
            return ((isinstance(node, ast.Name) and node.id in ("_PATTERN_REPEATED", "_GP_REPEATED"))
                    or (isinstance(node, ast.alias) and node.name in ("_PATTERN_REPEATED", "_GP_REPEATED")))
        # rc25: the save routes' texts are RULES' (R27); v1.5's _check_save_inputs and _walk_gp are deleted
        # Pass C (D5): the route checks use RULES' extent and its texts; the two package texts are gone
        self.assertEqual(self.users(self.tree("__init__.py"), text_test), set())
        self.assertEqual(self.users(self.tree("fca.py"), text_test), set())

    def test_the_loaders_file_checks_are_unchanged(self):
        # fca.load (pattern and concept extents) and load_result (pattern and graph-pattern extents): one whole-file
        # test each, a refusal of the file with the loader's fixed text (rc24 v1.2)
        # rc25 (L-A, LOAD-2): both loaders' file checks live in the one LOADER module, one E50 test per loader
        # (results: patterns and graph patterns through one element check; concept sets: patterns and concepts)
        with open(os.path.join(PKG_SRC, "_load.py"), encoding="utf-8") as f:
            # Pass C (duplication audit): the two loaders' identical extent check is one method of their base
            self.assertEqual(f.read().count("_need(len(set(ext)) == len(ext))"), 1)
        with open(os.path.join(PKG_SRC, "__init__.py"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("len(set(extent)) == len(extent)"), 0)


if __name__ == "__main__":
    unittest.main()
