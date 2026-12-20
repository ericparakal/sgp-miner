# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass L (the class A corrections of the rc25 v2.3 review). Stand-in engine only; no compiled engine is loaded.
- F05: the graph queries of sgp_miner_api apply the registered graph rules to the graph as given (E-rc25-01(b)(c),
  E-rc25-02): a key that is not a graph key, an endpoint True or False and text that cannot be written as UTF-8 are
  refused with GraphContractError before any engine call; graph keys the queries do not use, object edges and the
  queries' own endpoint handling are unchanged.
- F07: the public streaming_interchange.emit is the package's one canonical writer (E-rc25-11): an integer outside 0 to
  2**64 - 1 is refused before any byte of it is yielded; subclasses and lazy arrays are written as before.
- F08: a save request computes its label-scheme definition and its run Identity once; effective_config takes the
  package's one settings resolution and returns the same values.
- F10: on the exclusive copy fallback, a failure while filling or syncing the copy leaves nothing at the final name,
  and a different entry put at that name is never removed."""
import errno, importlib, os, sys, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as PB  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402
import test_writer_run_checks as WR  # noqa: E402

setUpModule, tearDownModule = PB.module_isolation()

EDGE = {"vertex_labels": ["C", "C"], "edges": [[1, 2 - 2, "s"]]}
HOST = {"vertex_labels": ["C", "C", "O"], "edges": [[2 - 2, 1, "s"], [1, 2, "d"]]}
LONE = "\udcff"                                     # a lone surrogate: text that cannot be written as UTF-8


def pieces(gen):
    """(the pieces yielded, the exception raised or None)."""
    out = []
    try:
        for piece in gen:
            out.append(piece)
    except Exception as exc:                          # noqa: BLE001
        return out, exc
    return out, None


class GraphQueries(PB.Base):
    def setUp(self):
        super().setUp()
        self.api = importlib.import_module("sgp_miner_api")

    def queries(self, accepted=False):
        """The two queries; for accepted graphs contains_pattern only (the stand-in's occurrence answer is not the
        engine's form)."""
        both = (("contains_pattern", lambda p, h: self.api.contains_pattern(p, h)),
                ("find_occurrences", lambda p, h: self.api.find_occurrences(p, h)))
        return both[:1] if accepted else both

    def engine_queries(self):
        return [c[0] for c in self.e.CALLS if c[0] in ("contains_pattern", "find_occurrences")]

    def refused(self):
        one = {"vertex_labels": ["C", "C"]}
        cases = {"key " + k: {**EDGE, k: 1} for k in ("zzz", "label", "canonical")}
        cases.update({"bool list edge": {**one, "edges": [[True, 2 - 2, "s"]]},
                      "bool tuple edge": {**one, "edges": [(2 - 2, False, "s")]},
                      "bool object edge": {**one, "edges": [{"source": True, "target": 2 - 2, "label": "s"}]},
                      "lone vertex label": {**EDGE, "vertex_labels": ["C", LONE]},
                      "lone list-edge label": {**one, "edges": [[1, 2 - 2, LONE]]},
                      "lone tuple-edge label": {**one, "edges": [(1, 2 - 2, LONE)]},
                      "lone object-edge label": {**one, "edges": [{"source": 1, "target": 2 - 2, "label": LONE}]},
                      "lone object_id": {**EDGE, "object_id": LONE}})
        return cases

    def test_the_registered_graph_rules_refuse_before_any_engine_call(self):
        for name, bad in self.refused().items():
            for query, call in self.queries():
                for role in ("pattern", "host"):
                    with self.subTest(case=name, query=query, role=role):
                        self.e.CALLS.clear()
                        with self.assertRaises(self.api.GraphContractError) as cm:
                            call(bad, HOST) if role == "pattern" else call(EDGE, bad)
                        self.assertIs(type(cm.exception), self.api.GraphContractError)
                        self.assertEqual(self.engine_queries(), [])

    def test_graph_keys_the_queries_do_not_use_are_accepted_unchanged(self):
        extra = {**EDGE, "id": "x", "object_id": "o", "metadata": {"k": 1}, "vertex_sources": ["a", "b"]}
        for query, call in self.queries(accepted=True):
            with self.subTest(query=query):
                self.e.CALLS.clear()
                plain = call(EDGE, HOST)
                self.assertEqual(call(extra, {**HOST, "id": "h"}), plain)
                self.assertEqual(len(self.engine_queries()), 2)

    def test_the_queries_own_edge_forms_are_unchanged(self):
        """Not registered rows: object edges (an extra key in an edge object included), whole floats and digit text as
        endpoints, and labels that are not text (str()-ed) are accepted as before."""
        one = {"vertex_labels": ["C", "C"]}
        forms = {"object edge": {**one, "edges": [{"source": 1, "target": 2 - 2, "label": "s", "note": 1}]},
                 "float endpoint": {**one, "edges": [[1.0, 2 - 2, "s"]]},
                 "text endpoint": {**one, "edges": [["1", 2 - 2, "s"]]}}
        for name, g in forms.items():
            for query, call in self.queries(accepted=True):
                with self.subTest(case=name, query=query):
                    self.assertEqual(call(g, HOST), call(EDGE, HOST))
        number_labels = {"vertex_labels": [7, 7], "edges": [[1, 2 - 2, 5]]}
        self.assertEqual(self.api.contains_pattern(number_labels, number_labels), True)


class Emit(PB.Base):
    def setUp(self):
        super().setUp()
        self.si = importlib.import_module("streaming_interchange")

    def test_an_integer_outside_the_range_is_refused_before_any_of_its_bytes(self):
        big, neg = 2 ** 64, 1 - 2
        for value, before in ((big, []), (neg, []), ([1, big], [b"[", b"1", b","]), ({"a": neg}, [b"{", b'"a"', b":"]),
                              ((7, neg), [b"[", b"7", b","])):
            with self.subTest(value=repr(value)):
                got, exc = pieces(self.si.emit(value))
                self.assertIsInstance(exc, self.si.InterchangeError)
                self.assertEqual(got, before)
                self.assertNotIn(str(big).encode(), b"".join(got))
                self.assertNotIn(b"-", b"".join(got))

    def test_the_largest_whole_number_is_written(self):
        self.assertEqual(b"".join(self.si.emit([2 ** 64 - 1, 1])), b"[18446744073709551615,1]")

    def test_subclasses_and_lazy_arrays_are_written_as_their_type(self):
        I = type("I", (int,), {})
        S = type("S", (str,), {})
        D = type("D", (dict,), {})
        L = type("L", (list,), {})
        T = type("T", (tuple,), {})
        Z = type("Z", (self.si.Lazy,), {})
        doc = D({S("b"): L([I(3), S("x\n"), T((True, False))]), "a": Z(lambda: iter([I(1), {"k": ()}])),
                 "c": self.s._JLazy(lambda: iter([2]))})
        want = b'{"a":[1,{"k":[]}],"b":[3,"x\\n",[true,false]],"c":[2]}'
        self.assertEqual(b"".join(self.si.emit(doc)), want)

    def test_emit_is_the_package_writer(self):
        calls = []
        real = self.s._jemit

        def counted(*a, **k):
            calls.append(a[1:])
            return real(*a, **k)
        with mock.patch.object(self.s, "_jemit", counted):
            self.assertEqual(b"".join(self.si.emit({"a": [1]})), b'{"a":[1]}')
        self.assertTrue(calls)                        # the outer value and each nested value
        self.assertTrue(all(c[0] is self.si.InterchangeError for c in calls))


class OncePerRequest(PB.Base):
    def test_one_scheme_definition_and_one_identity_per_save(self):
        made, callers = [], []
        real, real_definition = self.s._r.Identity, self.s._r.scheme_definition

        def definition(*a):
            f = sys._getframe(1)
            callers.append((f.f_code.co_name, f.f_back.f_code.co_name))
            return real_definition(*a)

        class Counted(real):
            def __init__(self, *a, **k):
                made.append(1)
                super().__init__(*a, **k)
        for name, scheme in (("raw", None), ("named", {"name": "s", "vertex_attributes": ["label"],
                                                       "edge_attributes": ["label"]})):
            with self.subTest(scheme=name):
                del made[:], callers[:]
                token = self.s._r.scheme_token({"name": "raw"}) if scheme is None else self.s._r.scheme_token(scheme)
                with mock.patch.object(self.s._r, "scheme_definition", definition), \
                        mock.patch.object(self.s._r, "Identity", Counted):
                    try:
                        self.s.save_result(DV.mined(token, scheme), DV.graphs(), "r_%s.json" % name,
                                           label_scheme=scheme or DV.RAW, **DV.SETTINGS)
                    except self.s.Error:
                        pass                          # the counts are the point (a stand-in token may differ)
                self.assertEqual(len(made), 1, "the run Identity was made more than once")
                # the request's definition: once (the stored run token's own check in Identity is a separate value)
                self.assertEqual(sum("_rs_rechecks" in c for c in callers), 1, callers)

    def test_the_token_from_a_given_definition_is_the_same(self):
        for sch in ({"name": "raw", "vertex_attributes": ("label",), "edge_attributes": ("label",)},
                    {"name": "s", "vertex_attributes": ("a", "b"), "edge_attributes": ("label",)}):
            with self.subTest(name=sch["name"]):
                d = self.s._r.scheme_definition(sch["vertex_attributes"], sch["edge_attributes"])
                self.assertEqual(self.s._r.scheme_token(sch, d), self.s._r.scheme_token(sch))


class EffectiveConfig(PB.Base):
    def setUp(self):
        super().setUp()
        self.si = importlib.import_module("streaming_interchange")

    def test_the_values_of_the_one_settings_resolution(self):
        got = self.si.effective_config({"min_support": 2, "support_universe": "all", "tie_rule": "evict",
                                        "collect_occurrences": True}, 3)
        want = dict(self.s._DEFAULTS, min_support=2, support_universe="all-transactions", tie_rule="evict-all-tied",
                    object_id_scheme="", objects=3, collect_occurrences=True)
        self.assertEqual(got, want)
        self.assertEqual(list(got), list(want))       # the same order of the names too
        self.assertEqual(self.si.effective_config({"objects": 2}, None)["objects"], 2)

    def test_it_calls_the_package_resolution_once(self):
        with mock.patch.object(self.s, "_document_settings", wraps=self.s._document_settings) as resolution:
            self.si.effective_config({"min_support": 2}, 3)
        self.assertEqual(resolution.call_count, 1)


class CopyFallbackFailure(WR.Saving):
    def save(self, name):
        path = os.path.join(self.tmp, name)
        with mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            self.si.save_result_streaming(WR.result(1), WR.GRAPHS, path, label_scheme=WR.RAW, exclusive=True,
                                          **WR.settings())

    def setUp(self):
        super().setUp()
        self.si = importlib.import_module("streaming_interchange")

    def no_link(self):
        def link(*a, **k):
            raise OSError(errno.EPERM, "Operation not permitted")
        return mock.patch.object(self.s._publish.os, "link", link)

    def failing_copy(self, op, also=None):
        P, real = self.s._publish, self.s._publish._copy_exclusive

        def copy(src_fd, dfd, name):
            def fail(*a, **k):
                if also:
                    also(dfd, name)
                raise OSError(errno.ENOSPC, "No space left on device")
            with mock.patch.object(P.os, op, fail):
                return real(src_fd, dfd, name)
        return mock.patch.object(P, "_copy_exclusive", copy)

    def test_a_failed_fill_or_sync_leaves_nothing(self):
        for op in ("write", "fsync"):
            for name in ("c.json", "c.json.gz"):
                with self.subTest(op=op, name=name):
                    with self.no_link(), self.failing_copy(op), self.assertRaises(Exception):
                        self.save(name)
                    self.assertEqual(os.listdir(self.tmp), [], "a partial copy or a staged file was left")

    def test_a_different_entry_at_the_name_is_never_removed(self):
        def replace(dfd, name):
            os.rename(name, name + ".moved", src_dir_fd=dfd, dst_dir_fd=dfd)
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=dfd)
            os.close(fd)
        with self.no_link(), self.failing_copy("write", replace), self.assertRaises(Exception):
            self.save("d.json")
        self.assertIn("d.json", os.listdir(self.tmp), "an entry this save did not create was removed")


if __name__ == "__main__":
    unittest.main()
