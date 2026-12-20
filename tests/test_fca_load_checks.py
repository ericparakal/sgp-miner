# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Python-side checks in sgpminer.fca.load. No engine is loaded: a stand-in `_sgpminer` records calls.

Every test proves at the start and the end that no compiled engine is loaded. Refusals must happen before any stand-in call.
Valid files are built here with the standard json module (sorted keys, no spaces), independently of the code under test.
"""
import builtins, copy, gzip, hashlib, importlib, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_python_boundary as _iso  # noqa: E402  (stand-in isolation: the sgpminer modules are put back afterwards)
setUpModule, tearDownModule = _iso.module_isolation()
SRC = os.path.join(os.path.dirname(HERE), "engine", "prebuilt", "sgpminer")

STANDIN = '''
import os
CALLS = []
FAIL = []
class Error(RuntimeError): pass
class TieUnresolvedError(Error): pass
class ResourceError(Error): pass
ENGINE_VERSION = "stand-in"
def fca_load_concept_set(path):
    with open(path, "rb") as f:
        CALLS.append(("fca_load_concept_set", path, f.read(), oct(os.stat(path).st_mode & 0o777), oct(os.stat(os.path.dirname(path)).st_mode & 0o777)))
    if FAIL:
        raise Error("stand-in engine failure")
    return {"concepts": [], "patterns": [], "sgp_arcs": [], "stable_poset_covers": [], "object_ids": [],
            "object_id_method": "", "object_universe_id": "", "universe_declaration": "", "has_intents": False}
def _rec(name):
    def f(*a, **k):
        CALLS.append((name, a, k)); return ("called", name)
    return f
for _n in ("read_graph_file", "label_scheme_token", "pattern_id", "canonical_serialization", "contains_pattern",
           "find_occurrences", "load_result", "maximal_elements", "enumerate_frequent", "compute_intents", "mine",
           "save_result", "fca_build", "fca_save_concept_set", "fca_concept_incidence", "fca_equivalence_classes", "fca_full_lattice"):
    globals()[_n] = _rec(_n)
'''
MSG = "the concept-set file is not a valid SGP-Miner concept set; nothing was loaded"


def engine_not_loaded():
    _iso.engine_not_loaded()                          # the shared proof (test_python_boundary)


def load_package():
    tmp = tempfile.mkdtemp()
    pkg = os.path.join(tmp, "sgpminer")
    os.mkdir(pkg)
    for name in ("__init__.py", "fca.py", "orchestration.py", "_rules.py", "_loadsplit.py", "_load.py", "_publish.py"):
        shutil.copy(os.path.join(SRC, name), pkg)
    with open(os.path.join(pkg, "_sgpminer.py"), "w") as f:
        f.write(STANDIN)
    sys.path.insert(0, tmp)
    sys.dont_write_bytecode = True
    for k in [k for k in sys.modules if k == "sgpminer" or k.startswith("sgpminer.")]:
        del sys.modules[k]
    return importlib.import_module("sgpminer"), sys.modules["sgpminer._sgpminer"], tmp


def text_of(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"


PLACEHOLDER_IDS = frozenset(("e", "d", "i", "e2", "d2", "i2"))     # valid_doc's ids, derived when the file is made
PLACEHOLDER_UNIVERSE_ID = "u"                                       # valid_doc's, derived (E-rc25-43(b))


def derive_ids(doc, only=None):
    """Pass N (E-rc25-38): the concepts' extent, description and instance ids as the engine derives them from the
    stated content (an independent copy of fca.cpp FromRun/AddCompleteIntents); a document of another shape is left.
    `only`: replace only ids that are one of these values (a test's own changed id is kept)."""
    try:
        u, sci = doc["universe"], doc["scientific"]
        ids, token = u["object_stable_ids"], doc["mining_parameters"]["label_scheme"]["token"]
        pids = [p["id"] for p in sci["patterns"]]
        if u["object_universe_id"] == PLACEHOLDER_UNIVERSE_ID:      # fca.cpp FromRun (an independent copy)
            members = u["object_universe"] or range(u["objects"])        # lazily: a huge declared count stops at once
            text = "method=" + u["object_id_method"] + "\nU:\n" + "".join(s + "\n" for s in sorted(ids[x] for x in members))
            if doc["mining_parameters"]["support_universe"] == "all-transactions":
                text += "S:\n" + "".join(s + "\n" for s in sorted(ids[i] for i in range(len(ids)) if i not in set(members)))
            u["object_universe_id"] = "SGPU1." + hashlib.sha256(text.encode()).hexdigest()
        for c in sci["concepts"]:
            if only is not None and not {c["extent_id"], c["description_id"], c["instance_id"]} <= only:
                continue
            c["extent_id"] = "SGPE1." + hashlib.sha256("".join(
                s + "\n" for s in sorted(ids[x] for x in c["extent"])).encode()).hexdigest()
            if sci["has_intents"]:
                c["description_id"] = "SGPD1." + hashlib.sha256(("GC1\n" + token + "\n" + "".join(
                    s + "\n" for s in sorted(pids[x] for x in c["description"]))).encode()).hexdigest()
                c["instance_id"] = "SGPI1." + hashlib.sha256("\n".join((
                    c["description_id"], sci["universe_declaration"], u["object_universe_id"], c["extent_id"])).encode()
                ).hexdigest()
    except (KeyError, IndexError, TypeError, AttributeError):
        pass
    return doc


def finish(doc, ids=True):
    doc = copy.deepcopy(doc)
    if ids:                                           # Pass N: identities follow from the content (E-rc25-38)
        derive_ids(doc, PLACEHOLDER_IDS)
    doc.pop("content_sha256", None)
    doc["content_sha256"] = hashlib.sha256(text_of(doc).encode("utf-8")).hexdigest()
    return text_of(doc).encode("utf-8")


# Native-valid: the real format name, versions, settings and universe declaration, and the real canonical text and
# identity of the graph A-B (x), as the engine writes them (tests/test_native_controls.py loads this document with the
# real loader).
CANONICAL_AB = "SGP1|n=2|m=1|V:1:A1:B|E:0-1:1:x;"
ID_AB = "SGP1.raw.f75613149773d965430cd5bfb656118323b3d3a733fb9abc5fb61558ebf5b231"
DECLARATION = "contract=GC1;scheme=3:raw;min_support=1;single_vertex=1;max_graph_size=-1;support_universe=scientific"
SETTINGS = {"objects": 3, "object_universe": [], "min_support": 1, "delta_threshold": 0, "max_pattern_number": 100,
            "adjust_threshold": True, "max_graph_size": "-1", "include_single_vertex": True,
            "support_universe": "scientific", "tie_rule": "fail-closed", "backend": "track_a",
            "measure": "delta_stability", "collect_occurrences": False, "object_id_scheme": "",
            "label_scheme": {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"], "token": "raw",
                             "definition": "v=[5:label];e=[5:label]"}}
SEMANTIC = {"graph_contract": "GC1", "pattern_id": "SGP1", "concept_ids": "SGPD1/SGPI1/SGPE1/SGPU1",
            "object_ids": "SGPO1A/SGPO1F", "backend": "track_a", "measure": "delta_stability"}


def valid_doc():
    import copy
    pat = {"id": ID_AB, "canonical": CANONICAL_AB, "vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]],
           "extent": [0, 1], "occurrences": [{"graph": 0, "host_vertex": [0, 1], "host_source": []}]}
    return {"format": "sgpminer-interchange", "format_version": "1.0", "kind": "concept-set", "engine_version": "e",
            "semantic_versions": dict(SEMANTIC), "mining_parameters": copy.deepcopy(SETTINGS),
            "universe": {"object_universe": [0, 1, 2], "objects": 3, "input_graph_count": 4, "support_universe": "scientific",
                         "object_stable_ids": ["a", "b", "c", "d"], "object_id_method": "fallback:as-supplied-serialization",
                         "object_universe_id": "u"},
            "provenance": {"k": "v"}, "non_scientific": {"wall_seconds": "0.100000", "diagnostics": {"d": "1.000000"}},
            "scientific": {"has_intents": True, "universe_declaration": DECLARATION, "patterns": [pat],
                           "concepts": [{"extent": [0, 1], "delta": 1, "extent_id": "e", "description_id": "d", "instance_id": "i",
                                         "intent": [0], "description": [0]},
                                        # Pass N (E-rc25-38): delta <= |extent|, description within intent
                                        # the arc [0, 1] is a strict cover ([0] inside [0, 1]; delta 1 <= 2 - 1)
                                        # and the intent member's extent [0, 1] contains the concept's extent (was [2])
                                        {"extent": [0], "delta": 1, "extent_id": "e2", "description_id": "d2", "instance_id": "i2",
                                         "intent": [0], "description": [0]}],
                           "sgp_arcs": [[0, 1]]}}


class LoadChecks(unittest.TestCase):
    def setUp(self):
        engine_not_loaded()
        self.s, self.e, self.pkgdir = load_package()
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        engine_not_loaded()
        shutil.rmtree(self.d)

    def write(self, raw, name="set.json"):
        p = os.path.join(self.d, name)
        with open(p, "wb") as f:
            f.write(raw)
        return p

    def refused(self, raw, name="set.json"):
        p = self.write(raw, name)
        with self.assertRaises(self.s.Error) as cm:
            self.s.fca.load(p)
        self.assertIs(type(cm.exception), self.s.Error)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def changed(self, f):
        doc = valid_doc()
        f(doc)
        return finish(doc)

    def accepted(self, raw, name="set.json"):
        p = self.write(raw, name)
        self.s.fca.load(p)
        self.assertEqual(len(self.e.CALLS), 1)
        _, path, seen, fmode, dmode = self.e.CALLS[0]
        self.assertNotEqual(os.path.realpath(path), os.path.realpath(p))
        self.assertEqual(seen, raw)                                   # the same bytes, not re-encoded
        self.assertEqual((fmode, dmode), ("0o600", "0o700"))
        self.assertEqual(path.endswith(".gz"), name.endswith(".gz"))
        self.assertFalse(os.path.exists(path))
        self.assertFalse(os.path.exists(os.path.dirname(path)))
        return path

    # ---- valid files -------------------------------------------------------------------------------------------
    def test_valid_plain_file_is_passed_unchanged(self):
        self.accepted(finish(valid_doc()))

    def test_valid_gzip_file_is_passed_unchanged(self):
        self.accepted(gzip.compress(finish(valid_doc()), mtime=0), "set.json.gz")

    def test_empty_universe_extents_below_count(self):
        self.accepted(self.changed(lambda d: d["universe"].update(object_universe=[])))

    def test_count_zero_uses_objects(self):
        self.accepted(self.changed(lambda d: d["universe"].update(input_graph_count=0, objects=4, object_universe=[0, 1, 2, 3])))

    def test_caller_file_read_once(self):
        p = self.write(finish(valid_doc()))
        real, seen = builtins.open, []

        def spy(f, *a, **k):
            if os.path.realpath(str(f)) == os.path.realpath(p):
                seen.append(f)
            return real(f, *a, **k)
        builtins.open = spy
        try:
            self.s.fca.load(p)
        finally:
            builtins.open = real
        self.assertEqual(len(seen), 1)

    def test_engine_error_still_removes_private_copy(self):
        self.e.FAIL.append(1)
        p = self.write(finish(valid_doc()))
        with self.assertRaises(self.s.Error):
            self.s.fca.load(p)
        path = self.e.CALLS[0][1]
        self.assertFalse(os.path.exists(path))
        self.assertFalse(os.path.exists(os.path.dirname(path)))

    # ---- refused before any engine call ------------------------------------------------------------------------
    def test_missing_file(self):
        with self.assertRaises(self.s.Error) as cm:
            self.s.fca.load(os.path.join(self.d, "secret-name.json"))
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertNotIn("secret-name", str(cm.exception))
        self.assertEqual(self.e.CALLS, [])

    def test_gzip_with_data_after_first_member(self):
        self.refused(gzip.compress(finish(valid_doc()), mtime=0) + gzip.compress(b"x", mtime=0), "set.json.gz")

    def test_gzip_name_but_plain_bytes(self):
        self.refused(finish(valid_doc()), "set.json.gz")

    def test_not_canonical(self):
        self.refused(finish(valid_doc()).replace(b'{"', b'{ "', 1))

    def test_missing_final_newline(self):
        self.refused(finish(valid_doc())[:-1])

    def test_wrong_hash(self):
        raw = finish(valid_doc())
        doc = json.loads(raw)
        doc["content_sha256"] = "0" * 64
        self.refused(text_of(doc).encode())

    def test_duplicate_key(self):
        raw = finish(valid_doc())
        self.refused(raw.replace(b'"provenance":{"k":"v"}', b'"provenance":{"k":"v","k":"v"}', 1))

    def test_float_negative_null(self):
        for bad in (1.5, -1, None):
            with self.subTest(bad=bad):
                self.e.CALLS.clear()
                self.refused(self.changed(lambda d: d["scientific"]["concepts"][0].update(delta=bad)))

    def test_invalid_utf8(self):
        self.refused(finish(valid_doc()).replace(b'"k":"v"', b'"k":"\xff"', 1))

    def test_deep_nesting(self):
        # Refused by the nesting limit before parsing, with its own fixed message (docs/MANUAL.md, section 5), and
        # still before any engine call.
        p = self.write(b"[" * 200000 + b"]" * 200000 + b"\n")
        with self.assertRaises(self.s.Error) as cm:
            self.s.fca.load(p)
        self.assertIs(type(cm.exception), self.s.Error)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.e.CALLS, [])

    def test_extent_at_or_above_count(self):
        self.refused(self.changed(lambda d: d["universe"].update(object_universe=[]) or d["scientific"]["concepts"][0].update(extent=[4])))

    def test_extent_outside_universe(self):
        self.refused(self.changed(lambda d: d["scientific"]["concepts"][0].update(extent=[3])))

    def test_a_universe_that_is_not_the_first_graphs_is_refused(self):
        def f(d):
            d["universe"].update(object_universe=[0, 2, 3])
            d["mining_parameters"].update(objects=0, object_universe=[0, 2, 3])
            d["scientific"]["patterns"][0].update(extent=[0, 2])
            d["scientific"]["concepts"][0].update(extent=[0, 2])
            d["scientific"]["concepts"][1].update(extent=[3])
        for universe in ([0, 2, 3], [1, 2, 3], [0, 0, 1]):
            with self.subTest(universe=universe):
                self.e.CALLS.clear()
                p = self.write(self.changed(lambda d: f(d) or d["universe"].update(object_universe=universe)))
                with self.assertRaises(self.s.Error) as cm:
                    self.s.fca.load(p)
                self.assertEqual(self.e.CALLS, [], "the native loader was reached")
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_the_first_graphs_in_any_order_are_accepted(self):
        self.accepted(self.changed(lambda d: d["universe"].update(object_universe=[2, 0, 1])))

    def test_an_empty_universe_bounds_extents_by_objects(self):
        p = self.write(self.changed(lambda d: d["universe"].update(object_universe=[]) or
                                    d["scientific"]["concepts"][1].update(extent=[3])))     # below the input count, not objects
        with self.assertRaises(self.s.Error) as cm:
            self.s.fca.load(p)
        self.assertEqual(self.e.CALLS, [], "the native loader was reached")
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_universe_member_at_or_above_count(self):
        self.refused(self.changed(lambda d: d["universe"].update(object_universe=[0, 4])))

    def test_universe_member_above_count_alone(self):
        def f(d):
            d["universe"].update(object_universe=[0, 4])
            d["scientific"]["patterns"][0].update(extent=[0])
            for c in d["scientific"]["concepts"]:
                c.update(extent=[0])
        self.refused(self.changed(f))

    def test_duplicate_key_refused_by_the_key_check(self):
        fca = importlib.import_module("sgpminer._loadsplit")  # rc25: the one key check of both loaders (LOADER L3)
        real, seen = fca._pairs, []
        def spy(items):
            try:
                return real(items)
            except Exception:
                seen.append(True)
                raise
        fca._pairs = spy
        try:
            raw = finish(valid_doc())
            self.refused(raw.replace(b'"provenance":{"k":"v"}', b'"provenance":{"k":"v","k":"v"}', 1))
        finally:
            fca._pairs = real
        self.assertTrue(seen, "Error not raised by the duplicate-key check")

    def test_huge_count(self):
        self.refused(self.changed(lambda d: d["universe"].update(input_graph_count=1 << 63)))

    def test_bad_arcs(self):
        for arcs in ([[0, 2]], [[0]], [[0, 1, 1]], [[0, "1"]], [[0, True]], {"a": 1}):
            with self.subTest(arcs=arcs):
                self.e.CALLS.clear()
                self.refused(self.changed(lambda d: d["scientific"].update(sgp_arcs=arcs)))

    def test_bad_intent_and_description(self):
        for k in ("intent", "description"):
            with self.subTest(k=k):
                self.e.CALLS.clear()
                self.refused(self.changed(lambda d: d["scientific"]["concepts"][0].update({k: [1]})))

    def test_bad_edges(self):
        for e in ([0, 2, "x"], [0, "1", "x"], [0, 1], [0, 1, 5]):
            with self.subTest(e=e):
                self.e.CALLS.clear()
                self.refused(self.changed(lambda d: d["scientific"]["patterns"][0].update(edges=[e])))

    def test_host_vertex_too_large(self):
        self.refused(self.changed(lambda d: d["scientific"]["patterns"][0]["occurrences"][0].update(host_vertex=[1 << 32])))

    def test_the_envelope_settings_and_identity_text_the_engine_checks(self):
        # The engine's loader refuses the first group after the engine call, and would cut the identity texts at a NUL;
        # the Python check now refuses all of them first.
        sem = lambda k, v: (lambda d: d["semantic_versions"].__setitem__(k, v))
        mp = lambda k, v: (lambda d: d["mining_parameters"].__setitem__(k, v))
        sci = lambda k, v: (lambda d: d["scientific"].__setitem__(k, v))
        con = lambda k, v: (lambda d: d["scientific"]["concepts"][0].__setitem__(k, v))
        for ch in (lambda d: d.__setitem__("format", "sgp-miner-interchange"), lambda d: d.__setitem__("format_version", "2.0"),
                   lambda d: d.__setitem__("kind", "mining-result"), sem("graph_contract", "g"), sem("pattern_id", "x"),
                   lambda d: d["universe"].__setitem__("object_id_method", "m"), mp("support_universe", "all"),
                   mp("tie_rule", "fail"), mp("max_graph_size", "x"), mp("objects", -1), lambda d: d["mining_parameters"].pop("label_scheme"),
                   lambda d: d.__setitem__("engine_version", 1), lambda d: d["non_scientific"].__setitem__("wall_seconds", 1),
                   sci("has_intents", 1), sci("universe_declaration", 5), con("delta", "1"), con("extent_id", 7),
                   con("extent_id", "e\x00"), con("description_id", "d\x00"), con("instance_id", "i\x00"),
                   sci("universe_declaration", "x\x00"), lambda d: d["scientific"]["patterns"][0].__setitem__("id", "p\x00"),
                   lambda d: d["universe"].__setitem__("object_universe_id", "u\x00"),
                   lambda d: d["universe"].__setitem__("object_id_method", "adapter:x\x00")):
            with self.subTest(ch=ch):
                self.e.CALLS.clear()
                try:
                    self.refused(self.changed(ch))
                except AssertionError:
                    self.fail("the native loader was reached")

    def test_wrong_kinds(self):
        cases = (lambda d: d["provenance"].update(k=1), lambda d: d["non_scientific"].update(diagnostics=[]),
                 lambda d: d["scientific"].update(patterns={}), lambda d: d["scientific"].update(concepts={}),
                 lambda d: d["universe"].update(object_stable_ids=[1]), lambda d: d["universe"].update(objects="3"))
        for i, f in enumerate(cases):
            with self.subTest(case=i):
                self.e.CALLS.clear()
                self.refused(self.changed(f))


if __name__ == "__main__":
    unittest.main()
