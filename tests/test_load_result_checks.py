# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks in sgpminer.load_result (rc25 L-A: the Python loader builds the result from the bytes it checks; there is no
compiled loader call and no private copy, E-rc25-27). No engine is loaded: a stand-in `_sgpminer` records calls; its
canonical_serialization is the faithful one (tests/standin_engine_writer.py), the one compiled helper the loader uses.

Every test proves at the start and the end that no compiled engine is loaded. A refused file reaches no compiled loader.
Valid files are built here with the standard json module (sorted keys, no spaces), independently of the code under test.
"""
import copy, gzip, hashlib, importlib, json, os, shutil, sys, tempfile, unittest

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
def load_result(path, *rest):
    if not isinstance(path, str):                 # the real engine refuses other path types before reading
        CALLS.append(("load_result", path, None, None, None, rest)); return {"loaded": False}
    with open(path, "rb") as f:
        CALLS.append(("load_result", path, f.read(), oct(os.stat(path).st_mode & 0o777),
                      oct(os.stat(os.path.dirname(path)).st_mode & 0o777), rest))
    if FAIL:
        raise Error("stand-in engine failure")
    return {"loaded": True}
def _rec(name):
    def f(*a, **k):
        CALLS.append((name, a, k)); return ("called", name)
    return f
import standin_engine_writer as _W
def canonical_serialization(g):                    # faithful (the loader checks each stored canonical text with it)
    CALLS.append(("canonical_serialization", (g,), {})); return _W.canonical_serialization(g)
for _n in ("read_graph_file", "label_scheme_token", "pattern_id", "contains_pattern",
           "find_occurrences", "maximal_elements", "enumerate_frequent", "compute_intents", "mine",
           "save_result", "fca_build", "fca_save_concept_set", "fca_load_concept_set", "fca_concept_incidence",
           "fca_equivalence_classes", "fca_full_lattice"):
    globals()[_n] = _rec(_n)
'''
MSG = "the result file is not a valid SGP-Miner mining result; nothing was loaded"
OPEN_MSG = "cannot open or read the result file"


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


def finish(doc):
    doc = copy.deepcopy(doc)
    doc.pop("content_sha256", None)
    doc["content_sha256"] = hashlib.sha256(text_of(doc).encode("utf-8")).hexdigest()
    return text_of(doc).encode("utf-8")


# Native-valid: the real format name, versions and settings, the raw scheme's real token and definition, and the
# real canonical text and identity of the graph A-B (x), as the engine writes them (tests/test_native_controls.py loads
# this document with the real loader).
CANONICAL_AB = "SGP1|n=2|m=1|V:1:A1:B|E:0-1:1:x;"
ID_AB = "SGP1.raw.f75613149773d965430cd5bfb656118323b3d3a733fb9abc5fb61558ebf5b231"
RAW_SCHEME = {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"], "token": "raw",
              "definition": "v=[5:label];e=[5:label]"}
SEMANTIC = {"graph_contract": "GC1", "pattern_id": "SGP1", "concept_ids": "SGPD1/SGPI1/SGPE1/SGPU1",
            "object_ids": "SGPO1A/SGPO1F", "backend": "track_a", "measure": "delta_stability"}


def valid_doc():
    gp = {"id": ID_AB, "canonical": CANONICAL_AB, "vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]],
          "extent": [0, 2], "occurrences": [{"graph": 0, "host_vertex": [0, 1], "host_source": []}]}
    return {"format": "sgpminer-interchange", "format_version": "1.1", "kind": "mining-result", "engine_version": "e",
            "semantic_versions": dict(SEMANTIC),
            "mining_parameters": {"objects": 0, "object_universe": [0, 2, 3], "min_support": 1, "delta_threshold": 0,
                                  "max_pattern_number": 100, "adjust_threshold": False, "max_graph_size": "-1",
                                  "include_single_vertex": True, "support_universe": "scientific", "tie_rule": "fail-closed",
                                  "backend": "track_a", "measure": "delta_stability", "collect_occurrences": True,
                                  "object_id_scheme": "", "label_scheme": dict(RAW_SCHEME)},
            "universe": {"object_universe": [0, 2, 3], "objects": 3, "input_graph_count": 4, "support_universe": "scientific",
                         "object_stable_ids": ["a", "b", "c", "d"], "object_id_method": "fallback:as-supplied-serialization",
                         "object_universe_id": "u"},
            "provenance": {"k": "v"}, "non_scientific": {"wall_seconds": "0.100000", "diagnostics": {"d": "1.000000"}},
            # a retained delta is at or above the final threshold (delta 0 below: final_threshold 0)
            "scientific": {"final_threshold": 0, "patterns": [{"extent": [0, 2], "delta": 1}, {"extent": [2], "delta": 0}],
                           "arcs": [[0, 1]], "graph_patterns": [gp], "occurrences_collected": True}}


class LoadResultChecks(unittest.TestCase):
    def setUp(self):
        engine_not_loaded()
        self.s, self.stub, self.tmp = load_package()
        self.dir = self.top = tempfile.mkdtemp()

    def tearDown(self):
        engine_not_loaded()
        sys.path.remove(self.tmp)
        shutil.rmtree(self.tmp)
        shutil.rmtree(self.top)

    def write(self, data, name="r.json"):
        p = os.path.join(self.dir, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def refused(self, doc=None, data=None, name="r.json"):
        del self.stub.CALLS[:]
        self.dir = tempfile.mkdtemp(dir=self.top)
        if data is None:
            data = finish(doc)
        p = self.write(data, name)
        with self.assertRaises(self.stub.Error) as cm:
            self.s.load_result(p)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual([c for c in self.stub.CALLS if c[0] != "canonical_serialization"], [])   # no compiled loader
        self.assertEqual(os.listdir(self.dir), [name])

    def test_valid_file_is_loaded_from_its_own_bytes_without_a_copy(self):   # E-rc25-27 (was: ..._in_a_private_copy)
        data = finish(valid_doc())
        p = self.write(data)
        before = set(os.listdir(tempfile.gettempdir()))
        r = self.s.load_result(p)
        self.assertEqual(r["patterns"], [{"extent": [0, 2], "support": 2, "delta": 1}, {"extent": [2], "support": 1, "delta": 0}])
        self.assertEqual(r["object_stable_ids"], ["a", "b", "c", "d"])
        self.assertEqual([c[0] for c in self.stub.CALLS], ["canonical_serialization"])   # no compiled loader
        self.assertEqual(set(os.listdir(tempfile.gettempdir())), before)                 # no private copy was made
        self.assertEqual(os.listdir(self.dir), ["r.json"])
        with open(p, "rb") as f:
            self.assertEqual(f.read(), data)

    def test_valid_gzip_file_gives_the_same_result(self):                   # was: ..._keeps_its_ending (a copy's name)
        data = finish(valid_doc())
        plain = self.s.load_result(self.write(data))
        self.assertEqual(self.s.load_result(self.write(gzip.compress(data), "r.json.gz")), plain)

    def test_graphs_are_checked_against_the_saved_run(self):                # was: test_graphs_are_passed_on (the engine)
        p = self.write(finish(valid_doc()))
        with self.assertRaises(self.stub.Error):                             # one graph; the run had four
            self.s.load_result(p, [{"vertex_labels": ["A"], "edges": []}])
        self.assertNotIn("fca_concept_incidence", [c[0] for c in self.stub.CALLS])

    def test_a_path_that_is_not_text_is_refused_as_the_engine_did(self):    # the binding's TypeError (no file read)
        with self.assertRaises(TypeError):
            self.s.load_result(b"x.json")
        self.assertEqual(self.stub.CALLS, [])

    def test_a_missing_file_is_refused_before_the_engine(self):
        with self.assertRaises(self.stub.Error) as cm:
            self.s.load_result(os.path.join(self.dir, "missing.json"))
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.stub.CALLS, [])

    def test_damaged_bytes_are_refused(self):
        good = finish(valid_doc())
        self.refused(data=good.replace(b'"e"', b'"f"', 1))                     # hash no longer matches
        self.refused(data=good[:-1])                                             # not canonical
        self.refused(data=b"\xff" + good[1:])                                    # not UTF-8
        self.refused(data=gzip.compress(good) + b"x", name="r.json.gz")          # trailing data

    def check(self, change):
        doc = valid_doc()
        change(doc)
        self.refused(doc)

    def test_edge_endpoints_must_be_whole_numbers_inside_the_pattern(self):
        def e(v):
            return lambda d: d["scientific"]["graph_patterns"][0]["edges"][0].__setitem__(0, v)
        for v in ("0", 1.0, True, -1, 2, 1 << 32, None):
            with self.subTest(v=v):
                self.check(e(v))

    def test_edge_labels_and_shapes(self):
        gp = lambda d: d["scientific"]["graph_patterns"][0]
        for ch in (lambda d: gp(d)["edges"][0].__setitem__(2, 5), lambda d: gp(d)["edges"].__setitem__(0, [0, 1]),
                   lambda d: gp(d)["edges"].__setitem__(0, {"a": 0})):
            with self.subTest(ch=ch):
                self.check(ch)

    def test_arcs_must_be_pairs_of_pattern_positions(self):
        for v in ([["0", 1]], [[0, 2]], [[0]], [[0, True]]):
            with self.subTest(v=v):
                self.check(lambda d: d["scientific"].__setitem__("arcs", v))

    def test_occurrences(self):
        occ = lambda d: d["scientific"]["graph_patterns"][0]["occurrences"][0]
        for ch in (lambda d: occ(d).__setitem__("graph", 4), lambda d: occ(d).__setitem__("host_vertex", [0, 1 << 32]),
                   lambda d: occ(d).__setitem__("host_source", [1])):
            with self.subTest(ch=ch):
                self.check(ch)

    def test_text_values_that_the_engine_converts(self):
        for ch in (lambda d: d["provenance"].__setitem__("k", 1),
                   lambda d: d["non_scientific"].__setitem__("wall_seconds", "x"),
                   lambda d: d["non_scientific"].__setitem__("wall_seconds", "1" * 400 + ".000000"),
                   lambda d: d["non_scientific"]["diagnostics"].__setitem__("d", 1),
                   lambda d: d["mining_parameters"].__setitem__("max_graph_size", "9" * 20),
                   lambda d: d["mining_parameters"].__setitem__("max_graph_size", "x")):
            with self.subTest(ch=ch):
                self.check(ch)

    def test_no_nul_in_values_passed_as_c_strings(self):
        for ch in (lambda d: d["scientific"]["graph_patterns"][0].__setitem__("id", "a\x00b"),
                   lambda d: d["universe"].__setitem__("object_id_method", "m\x00"),
                   lambda d: d["universe"]["object_stable_ids"].__setitem__(1, "b\x00")):
            with self.subTest(ch=ch):
                self.check(ch)

    def test_the_envelope_and_settings_the_engine_checks(self):
        # The engine's loader refuses each of these after the engine call; the Python check now refuses them first.
        sem = lambda k, v: (lambda d: d["semantic_versions"].__setitem__(k, v))
        mp = lambda k, v: (lambda d: d["mining_parameters"].__setitem__(k, v))
        for ch in (lambda d: d.__setitem__("format", "sgp-miner-interchange"), lambda d: d.__setitem__("format_version", "2.0"),
                   lambda d: d.__setitem__("format_version", "11.0"), lambda d: d.__setitem__("kind", "concept-set"),
                   sem("graph_contract", "g"), sem("pattern_id", "SGP2"), sem("concept_ids", "x"), sem("object_ids", "x"),
                   sem("backend", "x"), sem("measure", "x"), lambda d: d["semantic_versions"].pop("pattern_id"),
                   lambda d: d["universe"].__setitem__("object_id_method", "m"), mp("support_universe", "all"),
                   mp("tie_rule", "fail"), mp("backend", "x"), mp("measure", "x")):
            with self.subTest(ch=ch):
                try:
                    self.check(ch)
                except AssertionError:
                    self.fail("the native loader was reached")

    def test_extents_and_universe(self):
        for ch in (lambda d: d["scientific"]["graph_patterns"][0].__setitem__("extent", [1]),
                   lambda d: d["scientific"]["patterns"][0].__setitem__("extent", [1]),
                   lambda d: d["universe"].__setitem__("object_universe", [0, 2, 4]),
                   lambda d: d["universe"].__setitem__("objects", 2),
                   lambda d: d["universe"]["object_stable_ids"].pop(),
                   lambda d: d["scientific"].__setitem__("final_threshold", -1)):
            with self.subTest(ch=ch):
                self.check(ch)


if __name__ == "__main__":
    unittest.main()
