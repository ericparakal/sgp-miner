# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Tests of the rc25 LOADER (engine/source/python/sgpminer/_load.py), stand-in only: the compiled engine is never
loaded, and neither is the package's __init__.py.

The module under test is imported as a submodule of a bare package object whose path is the source folder (so its
`from . import _loadsplit, _rules` resolve there). The compiled helpers it calls (Error, canonical_serialization,
fca_concept_incidence) are the stand-in's (tests/standin_engine_writer.py) and a brute-force containment.

The v1.5 reference is built from two parts:
  * v1.5's own Python code, executed from verbatim copies in tests/data/v15_reference: fca.py's limited read, gunzip, depth and
    canonical helpers, and from __init__.py the functions _check_result_bytes (the pre-check) and _check_saved_result
    with its helpers (the recheck against graphs), extracted by name with ast;
  * the compiled part (interchange.cpp LoadResult, ConfigFromJson, GraphPatternFromJson, VerifyAgainstGraphs and
    fca.cpp ObjectStableId*; _sgpminer.cpp py_load_result, ResultToPy, ConfigToPy), transliterated below from the C++.
The real compiled loader is compared only in the separate real-engine run (see the build note)."""
import ast
import gzip
import hashlib
import importlib
import importlib.util
import json
import math
import os
import random
import sys
import tempfile
import tracemalloc
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKGDIR = os.path.join(os.path.dirname(HERE), "engine", "source", "python", "sgpminer")
V15DIR = os.path.join(HERE, "data", "v15_reference")   # v1.5's __init__.py and fca.py, verbatim (the reference)
DATA = os.path.join(HERE, "data", "interchange_1x")
F1 = os.path.join(HERE, "data", "fca_valid_concept_set_F1.json.gz")
with open(os.path.join(DATA, "MANIFEST.json"), encoding="utf-8") as _f:
    MANIFEST = json.load(_f)
FILES = sorted(e["file"] for e in MANIFEST["files"])


def _bare_package(name, where=PKGDIR):
    pkg = types.ModuleType(name)
    pkg.__path__ = [where]
    sys.modules[name] = pkg
    return pkg


_spec = importlib.util.spec_from_file_location("standin_engine_for_load", os.path.join(HERE, "standin_engine_writer.py"))
SI = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SI)


class StandInError(Exception):
    """The stand-in for sgpminer.Error."""


def _contains(p, h):
    """Non-induced subgraph containment with exact labels (brute force; the stand-in for the compiled search)."""
    pl, hl = list(p["vertex_labels"]), list(h["vertex_labels"])
    hedges = {(min(a, b), max(a, b)): x for a, b, x in h.get("edges", ())}
    pedges = [(a, b, x) for a, b, x in p.get("edges", ())]
    m = {}

    def ok(v):
        return all(hedges.get((min(m[a], m[b]), max(m[a], m[b]))) == x for a, b, x in pedges if a in m and b in m
                   and max(a, b) == v)

    def go(v):
        if v == len(pl):
            return True
        for w in range(len(hl)):
            if hl[w] == pl[v] and w not in m.values():
                m[v] = w
                if ok(v) and go(v + 1):
                    return True
                del m[v]
        return False
    return go(0)


def incidence(patterns, hosts):
    return [[int(all(_contains(g, h) for g in pat)) for pat in patterns] for h in hosts]


def fca_load_concept_set(path):
    """The stand-in compiled concept-set loader, with the SHA-256 of the bytes it read (the copy it was given)."""
    with open(path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    return dict(SI.fca_load_concept_set(path, StandInError), read_sha256=digest, read_name=os.path.basename(path))


ENGINE = types.SimpleNamespace(Error=StandInError, canonical_serialization=SI.canonical_serialization,
                               fca_concept_incidence=incidence, fca_load_concept_set=fca_load_concept_set)

_bare_package("rc25_load_under_test")
LOAD = importlib.import_module("rc25_load_under_test._load")
SPLIT = importlib.import_module("rc25_load_under_test._loadsplit")

# ---- the v1.5 reference: v1.5's Python code, run from this tree's sources ----
_ref = _bare_package("v15_load_reference", V15DIR)
_ref._exact_names = lambda f: f
for _n in ("_snap_graph", "_snap_graphs", "_snap_list", "_u64_value", "_whole", "_graphs_and_result"):
    setattr(_ref, _n, None)
_ref._sgpminer = ENGINE
FCA = importlib.import_module("v15_load_reference.fca")
_WANT = {"_check_result_bytes", "_stored", "_engine_text", "_ABSENT", "_whole", "_labelled_graph", "_check_simple",
         "_check_simple_list", "_PARALLEL_EDGE", "_NOT_SAVED_GRAPHS", "_saved_patterns", "_saved_universe",
         "_check_saved_result", "_saved_hosts", "_saved_containment", "_Verdict", "_MATCH", "_require",
         "_RESULT_MSG", "_RESULT_OPEN_MSG"}


def _names_of(node):
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
        return {node.name}
    if isinstance(node, ast.Assign):
        out = set()
        for t in node.targets:
            out |= {e.id for e in (t.elts if isinstance(t, ast.Tuple) else [t]) if isinstance(e, ast.Name)}
        return out
    return set()


with open(os.path.join(V15DIR, "__init__.py"), encoding="utf-8") as _f:
    _tree = ast.parse(_f.read())
_body = [n for n in _tree.body if _names_of(n) & _WANT]
V15 = {"__name__": "v15_load_reference._init_part", "__package__": "v15_load_reference", "Error": StandInError,
       "_sgpminer": ENGINE}
exec(compile(ast.Module(body=_body, type_ignores=[]), "v1.5 __init__.py (extracted)", "exec"), V15)
assert _WANT <= set(V15) | {"_MATCH"}, _WANT - set(V15)


def _closure(start):
    """v1.5's top-level definitions that `start` needs (by name), in file order; imported names become stubs."""
    defs = {}
    for n in _tree.body:
        for x in _names_of(n):
            defs.setdefault(x, n)
    need, todo = set(), [start]
    while todo:
        x = todo.pop()
        if x not in need and x in defs:
            need.add(x)
            todo += [m.id for m in ast.walk(defs[x]) if isinstance(m, ast.Name)]
    return [n for n in _tree.body if n in {defs[x] for x in need}]


def _compiled_stub(*args, **kwargs):
    """A compiled function: never reached by v1.5's graph reader on valid input."""
    raise RuntimeError("a compiled function was called")


V15G = {"__name__": "v15_load_reference._graphs_part", "Error": StandInError}
for _n in _tree.body:
    if isinstance(_n, (ast.Import, ast.ImportFrom)):
        for _a in _n.names:
            V15G[(_a.asname or _a.name).split(".")[0]] = _compiled_stub
V15G.update(functools=__import__("functools"), inspect=__import__("inspect"), Error=StandInError)
exec(compile(ast.Module(body=_closure("_load_graphs"), type_ignores=[]), "v1.5 __init__.py (graph reader)", "exec"),
     V15G)


def _c(s):
    return s.split("\x00", 1)[0]


def compiled_oracle(raw, gz, graphs):
    """interchange.cpp LoadResult (+ VerifyAgainstGraphs) and _sgpminer.cpp ResultToPy, after v1.5's pre-check passed."""
    j = json.loads((gzip.decompress(raw) if gz else raw).decode("utf-8"))
    mp, u, sci = j["mining_parameters"], j["universe"], j["scientific"]
    ls = mp["label_scheme"]
    token = SI.token(ls["name"], list(ls["vertex_attributes"]), list(ls["edge_attributes"]), StandInError)
    definition = SI.definition(ls["vertex_attributes"], ls["edge_attributes"])
    if token != ls["token"] or definition != ls["definition"]:
        raise StandInError("the stored label-scheme token or definition does not match its attributes")
    for g in sci["graph_patterns"]:
        if SI.canonical_serialization({"vertex_labels": g["vertex_labels"], "edges": g["edges"]}) != g["canonical"]:
            raise StandInError("a stored canonical serialization does not match its graph")
    igc, ids = u["input_graph_count"], u["object_stable_ids"]
    if graphs is not None:
        if len(graphs) != igc:
            raise StandInError("provenance mismatch: count")
        method = u["object_id_method"]
        for i, g in enumerate(graphs):
            if method.startswith("adapter:"):
                sch, oid = mp["object_id_scheme"], g.get("object_id", "")
                got = "SGPO1A." + hashlib.sha256(("%d:%s%d:%s" % (len(sch.encode()), sch, len(oid.encode()), oid))
                                                 .encode()).hexdigest()
            else:
                s = "SGPOF1|contract=GC1|scheme=%d:%s|n=%d|V:" % (len(token.encode()), token, len(g["vertex_labels"]))
                s += "".join("%d:%s" % (len(x.encode()), x) for x in g["vertex_labels"])
                es = sorted(("%d-%d:%d:%s;" % (min(a, b), max(a, b), len(x.encode()), x)).encode()
                            for a, b, x in g.get("edges", ()))
                got = "SGPO1F." + hashlib.sha256(s.encode() + b"|E:" + b"".join(es)).hexdigest()
            if got != ids[i]:
                raise StandInError("provenance mismatch: graph %d" % i)
    pats = [{"extent": list(p["extent"]), "support": len(p["extent"]), "delta": p["delta"]} for p in sci["patterns"]]
    arcs = [(a[0], a[1]) for a in sci["arcs"]]
    gps = []
    for g in sci["graph_patterns"]:
        d = {"id": _c(g["id"]), "canonical": g["canonical"], "vertex_labels": list(g["vertex_labels"]),
             "edges": [(a, b, x) for a, b, x in g["edges"]], "extent": list(g["extent"]),
             "occurrences": [(o["graph"], list(o["host_vertex"])) for o in g["occurrences"]]}
        if any(o["host_source"] for o in g["occurrences"]):
            d["occurrence_sources"] = [list(o["host_source"]) for o in g["occurrences"]]
        gps.append(d)
    bykey = lambda m: dict(sorted(m.items(), key=lambda kv: kv[0].encode("utf-8")))     # std::map order
    ns = j["non_scientific"]
    config = {"objects": mp["objects"], "object_universe": list(mp["object_universe"]),
              "min_support": mp["min_support"], "delta_threshold": mp["delta_threshold"],
              "max_pattern_number": mp["max_pattern_number"], "adjust_threshold": mp["adjust_threshold"],
              "max_graph_size": "%d" % int(mp["max_graph_size"]), "include_single_vertex": mp["include_single_vertex"],
              "support_universe": "all-transactions" if mp["support_universe"] == "all-transactions" else "scientific",
              "tie_rule": "evict-all-tied" if mp["tie_rule"] == "evict-all-tied" else "fail-closed",
              "backend": "track_a", "measure": "delta_stability", "collect_occurrences": mp["collect_occurrences"],
              "object_id_scheme": mp["object_id_scheme"],
              "label_scheme": {"name": ls["name"], "vertex_attributes": list(ls["vertex_attributes"]),
                               "edge_attributes": list(ls["edge_attributes"]), "token": token,
                               "definition": definition}}
    record = {"engine_version": _c(j["engine_version"]), "input_graphs": igc, "objects": u["objects"],
              "object_universe": list(u["object_universe"]), "final_threshold": sci["final_threshold"],
              "label_scheme_token": _c(token), "label_scheme_definition": _c(definition),
              "wall_seconds": float(ns["wall_seconds"]),
              "diagnostics": bykey({_c(k): float(v) for k, v in ns["diagnostics"].items()}),
              "provenance": bykey({_c(k): v for k, v in j["provenance"].items()}), "effective_config": config}
    return {"patterns": pats, "arcs": arcs, "graph_patterns": gps, "record": record,
            "object_id_method": _c(u["object_id_method"]), "object_stable_ids": [_c(s) for s in ids]}


def v15_load_result(path, graphs=None):
    """v1.5's load_result (text-path branch) with the stand-in engine."""
    E = StandInError
    if graphs is not None:
        graphs = V15G["_load_graphs"](graphs)             # v1.5's own graph reader of this route (fail = Error)
    if not isinstance(path, str):
        raise TypeError("load_result() argument 1 must be str")
    try:
        raw = FCA._read_limited(path, FCA._max_input_bytes())
    except FCA._Limit as e:
        raise E(e.args[0]) from None
    except (OSError, ValueError):
        raise E(V15["_RESULT_OPEN_MSG"]) from None
    gz = str.__len__(path) > 3 and str.endswith(path, ".gz")
    try:
        V15["_check_result_bytes"](raw, gz)
    except FCA._Limit as e:
        raise E(e.args[0]) from None
    except (FCA._Refuse, ValueError, UnicodeDecodeError, RecursionError, FCA._zlib_error()):
        raise E(V15["_RESULT_MSG"]) from None
    loaded = compiled_oracle(raw, gz, graphs)
    if graphs is not None:
        V15["_check_saved_result"](graphs, loaded, E, True)
    return loaded


def rc25_load_result(path, graphs=None):
    return LOAD.load_result(path, graphs, engine=ENGINE)


def same(a, b):
    """Equal in value, exact type and key order at every level (NaN equals NaN with the same sign)."""
    if type(a) is not type(b):
        return False
    if type(a) is dict:
        return list(a) == list(b) and all(same(a[k], b[k]) for k in a)
    if type(a) in (list, tuple):
        return len(a) == len(b) and all(map(same, a, b))
    if type(a) is float:
        return (a == b or (a != a and b != b)) and math.copysign(1, a) == math.copysign(1, b)
    return a == b


def outcome(f, path, graphs=None):
    try:
        return "accepted", f(path, graphs)
    except (StandInError, TypeError) as e:
        return "refused", type(e)


# ---- Pass N: the registered differences E-rc25-37/-38, decided independently of the code under test ----
def _doc_at(path):
    with open(path, "rb") as f:
        raw = f.read()
    try:
        return json.loads(gzip.decompress(raw) if os.fspath(path).endswith(".gz") else raw)
    except ValueError:
        return None


def _ints(v):
    return type(v) is list and all(type(x) is int for x in v)


def registered_37(path):
    """E-rc25-37: a result document with a pattern whose delta exceeds its extent's size, or an arc from a pattern to
    itself."""
    d = _doc_at(path)
    try:
        sci = d["scientific"]
        return any(type(p["delta"]) is int and _ints(p["extent"]) and p["delta"] > len(p["extent"])
                   for p in sci["patterns"] if type(p) is dict) or \
            any(_ints(a) and len(a) == 2 and a[0] == a[1] for a in sci["arcs"])
    except (KeyError, TypeError, IndexError):
        return False


def registered_38(path):
    """E-rc25-38: a concept-set document with a concept whose delta exceeds its extent's size, whose description is not
    within its intent, or whose extent, description or instance id does not follow from the stated content."""
    d = _doc_at(path)
    try:
        u, sci = d["universe"], d["scientific"]
        ids, token = u["object_stable_ids"], d["mining_parameters"]["label_scheme"]["token"]
        pids = [p["id"] for p in sci["patterns"]]
        h = lambda t: hashlib.sha256(t.encode()).hexdigest()
        for c in sci["concepts"]:
            if not (type(c["delta"]) is int and _ints(c["extent"]) and _ints(c["intent"]) and _ints(c["description"])):
                continue
            if c["delta"] > len(c["extent"]) or not set(c["description"]) <= set(c["intent"]):
                return True
            eid = "SGPE1." + h("".join(s + "\n" for s in sorted(ids[x] for x in c["extent"])))
            if c["extent_id"] != eid:
                return True
            if sci["has_intents"] is True:
                did = "SGPD1." + h("GC1\n" + token + "\n" + "".join(s + "\n" for s in sorted(pids[x] for x in c["description"])))
                iid = "SGPI1." + h("\n".join((did, sci["universe_declaration"], u["object_universe_id"], eid)))
                if c["description_id"] != did or c["instance_id"] != iid:
                    return True
        return False
    except (KeyError, TypeError, IndexError, AttributeError):
        return False


def registered_42(path):
    """E-rc25-42: a result document with an arc (g, s) between two patterns with whole-number extents where the
    specific extent is not strictly inside the general one, or delta(g) exceeds |Ext(g)| - |Ext(s)|."""
    d = _doc_at(path)
    try:
        pats = d["scientific"]["patterns"]
        for a in d["scientific"]["arcs"]:
            if not (_ints(a) and len(a) == 2 and all(0 <= x < len(pats) for x in a)):
                continue
            G, S = pats[a[0]], pats[a[1]]
            if not (type(G) is dict and type(S) is dict and _ints(G.get("extent")) and _ints(S.get("extent"))):
                continue
            g, s = G["extent"], S["extent"]
            if not (len(s) < len(g) and set(s) <= set(g)):
                return True
            if type(G.get("delta")) is int and G["delta"] > len(g) - len(s):
                return True
        return False
    except (KeyError, TypeError, IndexError):
        return False


def registered_43a(path):
    """E-rc25-43(a): a result document whose recorded support universe differs from the universe's, or whose recorded
    selection (a non-empty object_universe list, else objects other than 0) is not the universe; objects 0 with an
    empty list records no selection."""
    d = _doc_at(path)
    try:
        mp, u = d["mining_parameters"], d["universe"]
        U = u["object_universe"]
        if not _ints(U):
            return False
        if mp["support_universe"] != u["support_universe"]:
            return True
        listed, objects = mp["object_universe"], mp["objects"]
        if type(listed) is list and listed:
            return sorted(listed) != sorted(U)
        if type(objects) is int and objects:
            return len(U) != objects or sorted(U) != list(range(objects))
        return False
    except (KeyError, TypeError, IndexError):
        return False


def registered_w(path):
    """Results: a result document in which a pattern's delta is below the final threshold."""
    d = _doc_at(path)
    try:
        sci = d["scientific"]
        t = sci["final_threshold"]
        return type(t) is int and any(type(p["delta"]) is int and p["delta"] < t for p in sci["patterns"]
                                      if type(p) is dict)
    except (KeyError, TypeError, IndexError):
        return False


def registered_w_cs(path):
    """Concept sets: a concept-set document whose universe support universe differs from the recorded one;
    with intents, a concept with an empty description and a non-empty intent (or the reverse), or an intent member whose
    stored extent does not contain the concept's extent; or an arc of sgp_arcs (between two concepts with whole-number
    extents) that is not a strict cover, or with delta(g) above |Ext(g)| - |Ext(s)|. Decided from the file, independently
    of the code under test."""
    d = _doc_at(path)
    try:
        u, mp, sci = d["universe"], d["mining_parameters"], d["scientific"]
        if u.get("support_universe") != mp.get("support_universe"):
            return True
        C, P = sci["concepts"], sci["patterns"]
        if sci["has_intents"] is True:
            for c in C:
                if not (_ints(c.get("extent")) and _ints(c.get("intent")) and type(c.get("description")) is list):
                    continue
                if bool(c["description"]) != bool(c["intent"]):
                    return True
                for j in c["intent"]:
                    if 0 <= j < len(P) and type(P[j]) is dict and _ints(P[j].get("extent")) \
                            and not set(c["extent"]) <= set(P[j]["extent"]):
                        return True
        for a in sci["sgp_arcs"]:
            if not (_ints(a) and len(a) == 2 and all(0 <= x < len(C) for x in a)):
                continue
            G, S = C[a[0]], C[a[1]]
            if not (type(G) is dict and type(S) is dict and _ints(G.get("extent")) and _ints(S.get("extent"))):
                continue
            g, s = G["extent"], S["extent"]
            if not (len(s) < len(g) and set(s) <= set(g)):
                return True
            if type(G.get("delta")) is int and G["delta"] > len(g) - len(s):
                return True
        return False
    except (KeyError, TypeError, IndexError, AttributeError):
        return False


def universe_id_of(doc):
    """A concept set's object-universe id as fca.cpp FromRun derives it (an independent copy)."""
    u = doc["universe"]
    ids, members = u["object_stable_ids"], u["object_universe"] or range(u["objects"])
    text = "method=" + u["object_id_method"] + "\nU:\n" + "".join(s + "\n" for s in sorted(ids[x] for x in members))
    if doc["mining_parameters"]["support_universe"] == "all-transactions":
        inside = set(members)
        text += "S:\n" + "".join(s + "\n" for s in sorted(ids[i] for i in range(len(ids)) if i not in inside))
    return "SGPU1." + hashlib.sha256(text.encode()).hexdigest()


# ---- writing documents (canonical text with a correct content hash) ----
class Raw:
    """A value written as the given text (to place a non-canonical token in an otherwise canonical document)."""

    def __init__(self, text):
        self.text = text

    def __repr__(self):
        return "Raw(%r)" % self.text


def canon(v):
    if isinstance(v, Raw):
        return v.text
    if type(v) is dict:
        return "{" + ",".join(FCA._cstr(k) + ":" + canon(v[k]) for k in sorted(v, key=lambda k: k.encode("utf-8"))) + "}"
    if type(v) is list:
        return "[" + ",".join(canon(x) for x in v) + "]"
    return FCA._canon(v)


def document_bytes(doc):
    rest = {k: v for k, v in doc.items() if k != "content_sha256"}
    full = dict(rest, content_sha256=hashlib.sha256((canon(rest) + "\n").encode("utf-8")).hexdigest())
    return (canon(full) + "\n").encode("utf-8")


def read_doc(name):
    with open(os.path.join(DATA, name), "rb") as f:
        data = f.read()
    return json.loads(gzip.decompress(data) if name.endswith(".gz") else data)


class Scratch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="rc25load-")

    def tearDown(self):
        for n in os.listdir(self.dir):
            os.unlink(os.path.join(self.dir, n))
        os.rmdir(self.dir)

    def write(self, data, name="r.json"):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f:
            f.write(gzip.compress(data, mtime=0) if name.endswith(".gz") else data)
        return path

    def agree(self, path, graphs=None, note=""):
        a, b = outcome(v15_load_result, path, graphs), outcome(rc25_load_result, path, graphs)
        # Pass N: E-rc25-37; Pass S: E-rc25-42, E-rc25-43(a) -- refused by the loader (v1.5 accepted)
        if a[0] == "accepted" and (registered_37(path) or registered_42(path) or registered_43a(path)
                                   or registered_w(path)):         # the retained delta
            self.assertEqual(b, ("refused", StandInError), "E-rc25-37/42/43a/W not applied %s" % note)
            return "refused"
        self.assertEqual(a[0], b[0], "decision differs %s: v1.5 %s, rc25 %s" % (note, a, b))
        if a[0] == "accepted":
            self.assertTrue(same(a[1], b[1]), "objects differ %s" % note)
        else:
            self.assertIs(a[1], b[1], "class differs %s" % note)
        return a[0]


class Equality(Scratch):
    def test_every_saved_result_loads_to_the_same_objects(self):
        """The 48 interchange 1.x files, without and with their graphs: rc25 equals the v1.5 reference exactly."""
        for name in FILES:
            for graphs in (None, MANIFEST["graphs"]):
                with self.subTest(file=name, graphs=graphs is not None):
                    self.assertEqual(self.agree(os.path.join(DATA, name), graphs, name), "accepted")

    def test_the_objects_match_what_was_recorded_when_the_files_were_written(self):
        """Independent of the reference: the preserved MANIFEST values (checked against v1.5's compiled loader by
        tests/test_interchange_1x.py)."""
        for e in MANIFEST["files"]:
            r = rc25_load_result(os.path.join(DATA, e["file"]))
            self.assertEqual([{k: p[k] for k in ("delta", "extent", "support")} for p in r["patterns"]], e["patterns"])
            self.assertEqual([list(a) for a in r["arcs"]], e["arcs"])
            self.assertEqual(r["record"]["object_universe"], e["object_universe"])
            self.assertEqual(json.dumps(r["record"]["effective_config"], sort_keys=True),
                             json.dumps(e["effective_config"], sort_keys=True))
            self.assertEqual(json.loads(json.dumps([{k: g[k] for k in ("id", "canonical", "vertex_labels", "edges",
                                                                       "extent")} for g in r["graph_patterns"]])),
                             e["graph_patterns"])
            self.assertEqual(r["record"]["final_threshold"], e["final_threshold"])
            self.assertEqual(r["object_stable_ids"], e["object_stable_ids"])
            self.assertEqual(r["object_id_method"], e["object_id_method"])

    def test_the_types_are_the_compiled_loaders(self):
        r = rc25_load_result(os.path.join(DATA, FILES[0]))
        self.assertEqual(list(r), ["patterns", "arcs", "graph_patterns", "record", "object_id_method",
                                   "object_stable_ids"])
        self.assertEqual(list(r["record"]), ["engine_version", "input_graphs", "objects", "object_universe",
                                             "final_threshold", "label_scheme_token", "label_scheme_definition",
                                             "wall_seconds", "diagnostics", "provenance", "effective_config"])
        self.assertIs(type(r["arcs"][0]), tuple)
        self.assertIs(type([e for g in r["graph_patterns"] for e in g["edges"]][0]), tuple)
        self.assertIs(type(r["record"]["wall_seconds"]), float)

    def test_occurrences_sources_provenance_and_diagnostics(self):
        """A file with occurrences (with and without sources), provenance, diagnostics, a NUL in engine_version and
        in an attribute name: the same objects (incl. the binding's C-string cut in v1.5's representation)."""
        doc = read_doc("all_default_engine.json")
        gp = doc["scientific"]["graph_patterns"][0]
        n = len(gp["vertex_labels"])
        gp["occurrences"] = [{"graph": 0, "host_source": [], "host_vertex": list(range(n))},
                             {"graph": 1, "host_source": ["s%d" % i for i in range(n)], "host_vertex": list(range(n))}]
        doc["provenance"] = {"b": "2", "a": "1"}
        doc["non_scientific"] = {"diagnostics": {"x": "1.500000", "nan": "nan", "neg": "-0.000000"},
                                 "wall_seconds": "12.345678"}
        doc["engine_version"] = "1.5\x00tail"
        for name in ("r.json", "r.json.gz"):
            self.assertEqual(self.agree(self.write(document_bytes(doc), name)), "accepted")
        r = rc25_load_result(self.write(document_bytes(doc)))
        self.assertEqual(r["graph_patterns"][0]["occurrence_sources"][1], ["s%d" % i for i in range(n)])
        self.assertEqual(r["record"]["engine_version"], "1.5")
        ls = doc["mining_parameters"]["label_scheme"]
        ls.update(name="nul", vertex_attributes=["a\x00b"], edge_attributes=[])
        ls["definition"] = SI.definition(["a\x00b"], [])
        ls["token"] = SI.token("nul", ["a\x00b"], [], StandInError)
        token = ls["token"]
        for g in doc["scientific"]["graph_patterns"]:
            g["id"] = "SGP1." + token + "." + hashlib.sha256(g["canonical"].encode()).hexdigest()
        self.assertEqual(self.agree(self.write(document_bytes(doc))), "accepted")
        r = rc25_load_result(self.write(document_bytes(doc)))
        self.assertEqual(r["record"]["label_scheme_definition"], "v=[3:a")
        self.assertEqual(r["record"]["effective_config"]["label_scheme"]["definition"], "v=[3:a\x00b];e=[]")


TARGETED = [
    ("format", lambda d: d.update(format="x")),
    ("format_version 1", lambda d: d.update(format_version="1")),
    ("format_version 1.9", lambda d: d.update(format_version="1.9")),
    ("format_version 2.0", lambda d: d.update(format_version="2.0")),
    ("kind concept-set", lambda d: d.update(kind="concept-set")),
    ("engine_version int", lambda d: d.update(engine_version=1)),
    ("semantic pattern_id", lambda d: d["semantic_versions"].update(pattern_id="SGP2")),
    ("semantic extra", lambda d: d["semantic_versions"].update(zz="1")),
    ("semantic extra int", lambda d: d["semantic_versions"].update(zz=1)),
    ("support all", lambda d: d["mining_parameters"].update(support_universe="all")),
    ("tie evict", lambda d: d["mining_parameters"].update(tie_rule="evict")),
    ("backend", lambda d: d["mining_parameters"].update(backend="x")),
    ("max_graph_size 007", lambda d: d["mining_parameters"].update(max_graph_size="007")),
    ("max_graph_size -0", lambda d: d["mining_parameters"].update(max_graph_size="-0")),
    ("max_graph_size 2^63", lambda d: d["mining_parameters"].update(max_graph_size=str(1 << 63))),
    ("max_graph_size -2^63", lambda d: d["mining_parameters"].update(max_graph_size=str(-(1 << 63)))),
    ("max_graph_size int", lambda d: d["mining_parameters"].update(max_graph_size=5)),
    ("min_support bool", lambda d: d["mining_parameters"].update(min_support=True)),
    ("adjust int", lambda d: d["mining_parameters"].update(adjust_threshold=1)),
    ("objects 2^64-1", lambda d: d["mining_parameters"].update(objects=(1 << 64) - 1)),
    ("mp universe str", lambda d: d["mining_parameters"].update(object_universe=["0"])),
    ("scheme name", lambda d: d["mining_parameters"]["label_scheme"].update(name="other")),
    ("scheme token", lambda d: d["mining_parameters"]["label_scheme"].update(token="raw2")),
    ("scheme definition", lambda d: d["mining_parameters"]["label_scheme"].update(definition="v=[]")),
    ("scheme extra key", lambda d: d["mining_parameters"]["label_scheme"].update(zz="1")),
    ("mp extra key", lambda d: d["mining_parameters"].update(zz=[1])),
    ("object_id_scheme int", lambda d: d["mining_parameters"].update(object_id_scheme=0)),
    ("method adapter IC", lambda d: d["universe"].update(object_id_method="adapter:x")),
    ("method adapter ok", lambda d: (d["universe"].update(object_id_method="adapter:x"),
                                     d["mining_parameters"].update(object_id_scheme="x"))),
    ("method other", lambda d: d["universe"].update(object_id_method="other")),
    ("method NUL", lambda d: d["universe"].update(object_id_method="fallback:as-supplied-serialization\x00")),
    ("ids short", lambda d: d["universe"]["object_stable_ids"].pop()),
    ("ids NUL", lambda d: d["universe"]["object_stable_ids"].__setitem__(0, "a\x00")),
    ("igc +1", lambda d: d["universe"].update(input_graph_count=d["universe"]["input_graph_count"] + 1)),
    ("objects +1", lambda d: d["universe"].update(objects=d["universe"]["objects"] + 1)),
    ("universe repeated", lambda d: d["universe"]["object_universe"].append(d["universe"]["object_universe"][0])),
    ("universe beyond", lambda d: (d["universe"]["object_universe"].append(99),
                                   d["universe"].update(objects=d["universe"]["objects"] + 1))),
    ("universe_id int", lambda d: d["universe"].update(object_universe_id=0)),
    ("universe extra", lambda d: d["universe"].update(zz=0)),
    ("provenance NUL name", lambda d: d.update(provenance={"a\x00": "x"})),
    ("provenance int", lambda d: d.update(provenance={"a": 1})),
    ("wall 1.5", lambda d: d["non_scientific"].update(wall_seconds="1.5")),
    ("wall inf", lambda d: d["non_scientific"].update(wall_seconds="inf")),
    ("wall -nan", lambda d: d["non_scientific"].update(wall_seconds="-nan")),
    ("wall long", lambda d: d["non_scientific"].update(wall_seconds="9" * 308 + ".000000")),
    ("wall too long", lambda d: d["non_scientific"].update(wall_seconds="9" * 309 + ".000000")),
    ("diag NUL", lambda d: d["non_scientific"].update(diagnostics={"\x00": "1.000000"})),
    ("final_threshold str", lambda d: d["scientific"].update(final_threshold="1")),
    ("occurrences_collected any", lambda d: d["scientific"].update(occurrences_collected=[[1], "x"])),
    ("scientific extra", lambda d: d["scientific"].update(zz=1)),
    ("patterns dict", lambda d: d["scientific"].update(patterns={})),
    ("patterns missing", lambda d: d["scientific"].pop("patterns")),
    ("arcs missing", lambda d: d["scientific"].pop("arcs")),
    ("gps str", lambda d: d["scientific"].update(graph_patterns="x")),
    ("scientific list", lambda d: d.update(scientific=[])),
    ("universe missing", lambda d: d.pop("universe")),
    ("mining_parameters missing", lambda d: d.pop("mining_parameters")),
    ("extent beyond", lambda d: d["scientific"]["patterns"][0]["extent"].append(77)),
    ("extent repeated", lambda d: d["scientific"]["patterns"][0]["extent"].append(
        d["scientific"]["patterns"][0]["extent"][0])),
    ("extent bool", lambda d: d["scientific"]["patterns"][0]["extent"].append(True)),
    ("extent empty", lambda d: d["scientific"]["patterns"][0].update(extent=[])),
    ("delta str", lambda d: d["scientific"]["patterns"][0].update(delta="1")),
    ("pattern extra", lambda d: d["scientific"]["patterns"][0].update(zz=1)),
    ("arc beyond", lambda d: d["scientific"]["arcs"].append([0, 99])),
    ("arc triple", lambda d: d["scientific"]["arcs"].append([0, 1, 2])),
    ("arc str", lambda d: d["scientific"]["arcs"].append(["0", 1])),
    ("gp id", lambda d: d["scientific"]["graph_patterns"][0].update(id="SGP1.raw." + "0" * 64)),
    ("gp canonical", lambda d: d["scientific"]["graph_patterns"][0].update(canonical="x")),
    ("gp label", lambda d: d["scientific"]["graph_patterns"][0]["vertex_labels"].__setitem__(0, "Q")),
    ("gp edge beyond", lambda d: d["scientific"]["graph_patterns"][0]["edges"].append([0, 9, "e"])),
    ("gp edge 2 items", lambda d: d["scientific"]["graph_patterns"][0]["edges"].append([0, 1])),
    ("gp extent beyond", lambda d: d["scientific"]["graph_patterns"][0]["extent"].append(88)),
    ("gp extra", lambda d: d["scientific"]["graph_patterns"][0].update(zz=1)),
    ("occ graph beyond", lambda d: d["scientific"]["graph_patterns"][0].update(occurrences=[
        {"graph": 99, "host_source": [], "host_vertex": list(range(len(d["scientific"]["graph_patterns"][0]
                                                                         ["vertex_labels"])))}])),
    ("occ too few vertices", lambda d: d["scientific"]["graph_patterns"][0].update(occurrences=[
        {"graph": 0, "host_source": [], "host_vertex": [0]}])),
    ("occ 2^32", lambda d: d["scientific"]["graph_patterns"][0].update(occurrences=[
        {"graph": 0, "host_source": [], "host_vertex": [1 << 32] + list(range(1, len(
            d["scientific"]["graph_patterns"][0]["vertex_labels"])))}])),
    ("occ extra key", lambda d: d["scientific"]["graph_patterns"][0].update(occurrences=[
        {"graph": 0, "host_source": [], "zz": 1, "host_vertex": list(range(len(
            d["scientific"]["graph_patterns"][0]["vertex_labels"])))}])),
    ("float", lambda d: d["scientific"].update(final_threshold=Raw("1.0"))),
    ("negative", lambda d: d["scientific"].update(final_threshold=Raw("-1"))),
    ("null", lambda d: d["scientific"].update(zz=Raw("null"))),
    ("2^64", lambda d: d["scientific"].update(zz=Raw(str(1 << 64)))),
    ("leading zero", lambda d: d["scientific"].update(final_threshold=Raw("01"))),
    ("unicode escape", lambda d: d.update(engine_version=Raw('"\\u0041"'))),
]


class Refusals(Scratch):
    def test_targeted_faults_get_the_same_decision_and_class(self):
        tally = {"accepted": 0, "refused": 0}
        for base in ("all_default_engine.json", "list_three_settings_streaming.json"):
            for note, change in TARGETED:
                for graphs in (None, MANIFEST["graphs"]):
                    doc = read_doc(base)
                    change(doc)
                    with self.subTest(base=base, fault=note, graphs=graphs is not None):
                        tally[self.agree(self.write(document_bytes(doc)), graphs, note)] += 1
        self.assertGreater(tally["accepted"], 20)
        self.assertGreater(tally["refused"], 100)

    def test_seeded_mutations_get_the_same_decision_class_and_objects(self):
        pool = [0, 1, 2, 3, 7, (1 << 32) - 1, 1 << 32, 1 << 63, (1 << 64) - 1, "", "x", "1", "1.000000", "\x00",
                "a\x00b", "inf", "nan", "-0", "007", True, False, [], {}, [0], [1, 0], [0, 0], ["a"], {"a": "b"},
                {"\x00": "x"}, Raw("-1"), Raw("1.5"), Raw("null")]
        rng = random.Random(20261208)
        tally = {"accepted": 0, "refused": 0}
        for i in range(1500):
            doc = read_doc(FILES[rng.randrange(len(FILES))])
            nodes = []

            def walk(v, p):
                if p and p != ("content_sha256",):
                    nodes.append(p)
                if type(v) is dict:
                    for k in v:
                        walk(v[k], p + (k,))
                elif type(v) is list:
                    for k in range(len(v)):
                        walk(v[k], p + (k,))
            walk(doc, ())
            p = nodes[rng.randrange(len(nodes))]
            parent = doc
            for k in p[:-1]:
                parent = parent[k]
            op = rng.randrange(5)
            if op == 0:
                choice = pool[rng.randrange(len(pool))]
                parent[p[-1]] = choice if isinstance(choice, Raw) else json.loads(json.dumps(choice))
            elif op == 1:
                del parent[p[-1]]
            elif op == 2 and type(parent[p[-1]]) is int and type(parent[p[-1]]) is not bool:
                parent[p[-1]] = max(0, parent[p[-1]] + rng.choice((-1, 1)))
            elif op == 3 and type(parent) is list:
                parent.insert(p[-1], json.loads(json.dumps(parent[p[-1]])))
            elif op == 4 and type(parent[p[-1]]) is dict:
                parent[p[-1]]["zz" + str(rng.randrange(3))] = rng.choice((0, "x", [], {}))
            else:
                parent[p[-1]] = "x"
            graphs = MANIFEST["graphs"] if i % 3 == 0 else None
            name = "m.json.gz" if i % 4 == 0 else "m.json"
            with self.subTest(i=i, path=p, op=op):
                tally[self.agree(self.write(document_bytes(doc), name), graphs, "mutation %d %r op %d" % (i, p, op))] += 1
        print("\nseeded mutations:", tally, file=sys.stderr)
        self.assertGreater(tally["accepted"], 100)
        self.assertGreater(tally["refused"], 500)

    def test_graph_faults_get_the_same_decision(self):
        base = read_doc("all_default_engine.json")
        n = len(base["scientific"]["graph_patterns"][0]["vertex_labels"])
        base["scientific"]["graph_patterns"][0]["occurrences"] = [
            {"graph": 0, "host_source": [], "host_vertex": list(range(n))}]
        good = self.write(document_bytes(base))
        G = MANIFEST["graphs"]
        cases = {
            "as saved": G,
            "one graph fewer": G[:-1],
            "a label changed": [dict(G[0], vertex_labels=["Z"] + G[0]["vertex_labels"][1:])] + G[1:],
            "sources added where occurrences saved none": [dict(G[0], vertex_sources=["s"] * len(
                G[0]["vertex_labels"]))] + G[1:],
            "sources added elsewhere": G[:-1] + [dict(G[-1], vertex_sources=["s"] * len(G[-1]["vertex_labels"]))],
            "a parallel edge": [dict(G[0], edges=G[0]["edges"] + [[1, 0, "e"]])] + G[1:],
            "a self-loop": [dict(G[0], edges=G[0]["edges"] + [[0, 0, "e"]])] + G[1:],
            "attributed": [{"vertex_attributes": [{"label": "A"}], "edges": []}] + G[1:],
            "object_id given (fallback ids ignore it)": [dict(G[0], object_id="x")] + G[1:],
        }
        for note, graphs in cases.items():
            with self.subTest(case=note):
                self.agree(good, graphs, note)
        self.assertEqual(self.agree(good, G), "accepted")
        doc = read_doc("all_default_engine.json")
        doc["scientific"]["graph_patterns"][0]["extent"] = doc["scientific"]["graph_patterns"][0]["extent"][:-1]
        self.assertEqual(self.agree(self.write(document_bytes(doc)), G, "an extent the graphs contradict"), "refused")
        self.assertEqual(self.agree(self.write(document_bytes(doc))), "accepted")

    def test_adapter_ids_of_graphs_without_object_id(self):
        """Observation 1: v1.5's compiled VerifyAgainstGraphs hashes a missing object_id ('' of the C++)."""
        doc = read_doc("all_default_engine.json")
        n = doc["universe"]["input_graph_count"]
        G = MANIFEST["graphs"]
        oid = lambda g: g.get("object_id", "")
        doc["mining_parameters"]["object_id_scheme"] = "inchi"
        doc["universe"]["object_id_method"] = "adapter:inchi"
        given = [dict(g, object_id="m%d" % i) if i % 2 else dict(g) for i, g in enumerate(G)]
        doc["universe"]["object_stable_ids"] = ["SGPO1A." + hashlib.sha256(("5:inchi%d:%s" % (len(oid(g)), oid(g)))
                                                                          .encode()).hexdigest() for g in given]
        self.assertEqual(len(given), n)
        path = self.write(document_bytes(doc))
        self.assertEqual(self.agree(path, given, "adapter ids, some object_id missing"), "accepted")
        self.assertEqual(self.agree(path, [dict(g, object_id="m%d" % i) for i, g in enumerate(G)]), "refused")

    def test_a_graph_with_both_labels_and_attributes(self):
        """Observation 2: v1.5's graph reader of load_result(path, graphs) reads such a graph as labelled."""
        G = MANIFEST["graphs"]
        path = os.path.join(DATA, "all_default_engine.json")
        rows = [{"label": x} for x in G[0]["vertex_labels"]]
        self.assertEqual(self.agree(path, [dict(G[0], vertex_attributes=rows)] + G[1:], "both keys"), "accepted")
        self.assertEqual(self.agree(path, [dict(G[0], vertex_attributes=rows[:1])] + G[1:], "fewer rows"), "accepted")
        for note, bad in (("rows not dicts", ["x"]), ("a value not text", [{"label": 1}])):
            with self.subTest(case=note):
                self.assertEqual(self.agree(path, [dict(G[0], vertex_attributes=bad)] + G[1:], note), "refused")

    def test_file_level_faults(self):
        data = document_bytes(read_doc("all_default_engine.json"))
        cases = {
            "truncated": data[:-10],
            "no newline": data[:-1],
            "two newlines": data + b"\n",
            "a space": data.replace(b'":', b'": ', 1),
            "invalid utf-8": data.replace(b'"track_a"', b'"track_\xff"', 1),
            "empty": b"",
            "content hash changed": data[:19] + (b"0" if data[19:20] != b"0" else b"1") + data[20:],
        }
        for note, raw in cases.items():
            for name in ("f.json", "f.json.gz"):
                with self.subTest(case=note, name=name):
                    self.assertEqual(self.agree(self.write(raw, name), None, note), "refused")
        gz = gzip.compress(data, mtime=0)
        for note, raw in {"gz trailing bytes": gz + b"x", "gz two members": gz + gz, "gz truncated": gz[:-5],
                          "gz name, plain text": data}.items():
            path = os.path.join(self.dir, "g.json.gz")
            with open(path, "wb") as f:
                f.write(raw)
            with self.subTest(case=note):
                self.assertEqual(self.agree(path, None, note), "refused")
        self.assertEqual(self.agree(os.path.join(self.dir, "absent.json")), "refused")
        self.assertEqual(self.agree(self.dir), "refused")                        # a folder
        self.assertEqual(self.agree(os.path.join(self.dir, "a\x00b.json")), "refused")
        self.assertEqual(self.agree(F1), "refused")                              # a concept set
        self.assertEqual(self.agree(os.fsencode(os.path.join(DATA, FILES[0]))), "refused")       # bytes: TypeError
        self.assertIs(outcome(rc25_load_result, os.fsencode(os.path.join(DATA, FILES[0])))[1], TypeError)

    def test_refusal_messages_keep_their_mapping(self):
        """_refusal: an invalid file gives the loader's own message; a named check or a limit keeps its own text."""
        def message(f, path, graphs=None):
            with self.assertRaises(StandInError) as cm:
                f(path, graphs)
            return str(cm.exception)
        truncated = document_bytes(read_doc("all_default_engine.json"))[:-10]
        self.assertEqual(message(rc25_load_result, self.write(truncated)), LOAD.RESULT_MSG)
        self.assertEqual(message(rc25_fca_load, self.write(truncated, "c.json")), LOAD.CONCEPT_MSG)
        self.assertEqual(message(rc25_load_result, os.path.join(DATA, "all_default_engine.json"),
                                 MANIFEST["graphs"][:-1]), LOAD.COUNT_MSG)
        old = os.environ.get(SPLIT.LIMIT_VARIABLE)
        try:
            os.environ[SPLIT.LIMIT_VARIABLE] = "200"
            path = self.write(b"{" + b" " * 1000, "z.json.gz")               # raw within the limit, text over it
            self.assertLessEqual(os.path.getsize(path), 200)
            for f in (rc25_load_result, rc25_fca_load):
                with self.subTest(loader=f.__name__):
                    self.assertEqual(message(f, path), SPLIT.TOO_LARGE)
        finally:
            if old is None:
                os.environ.pop(SPLIT.LIMIT_VARIABLE, None)
            else:
                os.environ[SPLIT.LIMIT_VARIABLE] = old

    def test_size_limit_and_its_variable(self):
        path = os.path.join(DATA, "all_default_engine.json")
        gzpath = os.path.join(DATA, "all_default_engine.json.gz")
        size = os.path.getsize(path)
        old = os.environ.get(SPLIT.LIMIT_VARIABLE)
        try:
            for value, expect in ((str(size), "accepted"), (str(size - 1), "refused"), ("0", "refused"),
                                  ("x", "refused"), ("", "refused")):
                os.environ[SPLIT.LIMIT_VARIABLE] = value
                for p in (path, gzpath):
                    with self.subTest(limit=value, path=p):
                        self.assertEqual(self.agree(p, None, value), expect)
        finally:
            if old is None:
                os.environ.pop(SPLIT.LIMIT_VARIABLE, None)
            else:
                os.environ[SPLIT.LIMIT_VARIABLE] = old


def v15_fca_load(path, _graphs=None):
    return FCA.load(path)._d                              # v1.5's fca.load, its own code, with the stand-in engine


def rc25_fca_load(path, _graphs=None):
    return LOAD.load_concept_set(path, engine=ENGINE)


def F1_doc():
    with open(F1, "rb") as f:
        return json.loads(gzip.decompress(f.read()))


CONCEPT_TARGETED = [
    ("kind", lambda d: d.update(kind="mining-result")),
    ("format_version 1", lambda d: d.update(format_version="1")),
    ("semantic extra int (not read)", lambda d: d["semantic_versions"].update(zz=1)),
    ("semantic object_ids", lambda d: d["semantic_versions"].update(object_ids="x")),
    ("engine_version int", lambda d: d.update(engine_version=0)),
    ("engine_version NUL", lambda d: d.update(engine_version="a\x00b")),
    ("support all", lambda d: d["mining_parameters"].update(support_universe="all")),
    ("max_graph_size 2^63", lambda d: d["mining_parameters"].update(max_graph_size=str(1 << 63))),
    ("scheme token", lambda d: d["mining_parameters"]["label_scheme"].update(token="x~000000000000")),
    ("method NUL", lambda d: d["universe"].update(object_id_method="fallback:as-supplied-serialization\x00")),
    ("method adapter IC", lambda d: d["universe"].update(object_id_method="adapter:x")),
    ("universe_id NUL", lambda d: d["universe"].update(object_universe_id="SGPU1.\x00")),
    ("igc 3", lambda d: d["universe"].update(input_graph_count=3)),
    ("igc 9 (more than ids)", lambda d: d["universe"].update(input_graph_count=9)),
    ("igc 5", lambda d: d["universe"].update(input_graph_count=5)),
    ("objects 6", lambda d: d["universe"].update(objects=6)),
    ("objects 4", lambda d: d["universe"].update(objects=4)),
    ("universe not first", lambda d: d["universe"].update(object_universe=[0, 1, 2, 3, 5], input_graph_count=6,
                                                          object_stable_ids=d["universe"]["object_stable_ids"] * 2)),
    ("universe permuted", lambda d: d["universe"].update(object_universe=[4, 3, 2, 1, 0])),
    ("universe empty", lambda d: d["universe"].update(object_universe=[])),
    ("universe empty, objects 3", lambda d: d["universe"].update(object_universe=[], objects=3)),
    ("ids NUL (not checked)", lambda d: d["universe"]["object_stable_ids"].__setitem__(0, "a\x00")),
    ("ids short", lambda d: d["universe"]["object_stable_ids"].pop()),
    ("provenance NUL name (not checked)", lambda d: d.update(provenance={"a\x00": "x"})),
    ("provenance int", lambda d: d.update(provenance={"a": 1})),
    ("diagnostic NUL name (not checked)", lambda d: d["non_scientific"].update(diagnostics={"\x00": "1.000000"})),
    ("diagnostic text", lambda d: d["non_scientific"].update(diagnostics={"a": "x"})),
    ("wall 1.5", lambda d: d["non_scientific"].update(wall_seconds="1.5")),
    ("has_intents int", lambda d: d["scientific"].update(has_intents=1)),
    ("declaration NUL", lambda d: d["scientific"].update(universe_declaration="x\x00")),
    ("declaration other", lambda d: d["scientific"].update(universe_declaration="x")),
    ("concepts dict", lambda d: d["scientific"].update(concepts={})),
    ("patterns missing", lambda d: d["scientific"].pop("patterns")),
    ("scientific extra", lambda d: d["scientific"].update(zz=[1])),
    ("concept delta str", lambda d: d["scientific"]["concepts"][0].update(delta="1")),
    ("concept id NUL", lambda d: d["scientific"]["concepts"][0].update(instance_id="\x00")),
    ("concept extent beyond", lambda d: d["scientific"]["concepts"][0]["extent"].append(5)),
    ("concept extent repeated", lambda d: d["scientific"]["concepts"][1]["extent"].append(
        d["scientific"]["concepts"][1]["extent"][0])),
    ("concept extent beyond objects 4", lambda d: d["universe"].update(objects=4, object_universe=[0, 1, 2, 3])),
    ("intent in range", lambda d: d["scientific"]["concepts"][0].update(intent=[0, 3], description=[1])),
    ("intent beyond", lambda d: d["scientific"]["concepts"][0].update(intent=[4])),
    ("description beyond", lambda d: d["scientific"]["concepts"][3].update(description=[0, 9])),
    ("intent str", lambda d: d["scientific"]["concepts"][0].update(intent=["0"])),
    ("concept extra", lambda d: d["scientific"]["concepts"][0].update(zz=0)),
    ("pattern id", lambda d: d["scientific"]["patterns"][0].update(id="SGP1.raw." + "0" * 64)),
    ("pattern id NUL", lambda d: d["scientific"]["patterns"][0].update(id="SGP1.\x00")),
    ("pattern canonical", lambda d: d["scientific"]["patterns"][0].update(canonical="x")),
    ("pattern edge beyond", lambda d: d["scientific"]["patterns"][0]["edges"].append([0, 5, "e"])),
    ("pattern extent beyond", lambda d: d["scientific"]["patterns"][0]["extent"].append(7)),
    ("pattern occurrence", lambda d: d["scientific"]["patterns"][0].update(occurrences=[
        {"graph": 99, "host_source": ["s"], "host_vertex": [3]}])),
    ("pattern occurrence 2^32", lambda d: d["scientific"]["patterns"][0].update(occurrences=[
        {"graph": 0, "host_source": [], "host_vertex": [1 << 32]}])),
    ("pattern occurrence sources", lambda d: d["scientific"]["patterns"][0].update(occurrences=[
        {"graph": 0, "host_source": ["a", "b"], "host_vertex": [0]}])),
    ("arc beyond", lambda d: d["scientific"]["sgp_arcs"].append([0, 4])),
    ("arc triple", lambda d: d["scientific"]["sgp_arcs"].append([0, 1, 2])),
    ("float", lambda d: d["scientific"].update(zz=Raw("1.0"))),
    ("null", lambda d: d.update(zz=Raw("null"))),
]


class ConceptSets(Scratch):
    """fca.load: the pre-check pass that writes the private copy, against v1.5's own fca.load (stand-in engine)."""

    def agree_cs(self, path, note=""):
        a, b = outcome_os(v15_fca_load, path), outcome_os(rc25_fca_load, path)
        if a[0] == "accepted" and (registered_38(path) or registered_w_cs(path)):   # E-rc25-38; the concept-set checks
            self.assertEqual(b, ("refused", StandInError), "E-rc25-38/W not applied %s" % note)
            return "refused"
        self.assertEqual(a[0], b[0], "decision differs %s: v1.5 %s, rc25 %s" % (note, a, b))
        if a[0] == "accepted":
            self.assertTrue(same(a[1], b[1]), "loaded data differ %s: %s / %s" % (note, a[1], b[1]))
            with open(path, "rb") as f:
                self.assertEqual(b[1]["read_sha256"], hashlib.sha256(f.read()).hexdigest())     # the bytes checked
        else:
            self.assertIs(a[1], b[1], "class differs %s" % note)
        self.assertEqual([n for n in os.listdir(tempfile.gettempdir()) if n.startswith("sgpminer-load-")], [])
        return a[0]

    def test_valid_concept_sets_load_the_same(self):
        self.assertEqual(self.agree_cs(F1, "F1"), "accepted")
        doc = F1_doc()
        for name in ("c.json", "c.json.gz"):
            self.assertEqual(self.agree_cs(self.write(document_bytes(doc), name), name), "accepted")
        # Pass N (E-rc25-38): the crafted description stays within its intent and its ids follow from it
        # on concept 1 (extent [0, 1, 3, 4]), whose intent members' extents contain it (concept 0's did not)
        doc["scientific"]["concepts"][1].update(intent=[0, 1], description=[1])
        from test_fca_load_checks import derive_ids
        derive_ids(doc)
        doc["scientific"]["patterns"][0]["occurrences"] = [{"graph": 0, "host_source": ["s"], "host_vertex": [3]}]
        doc["provenance"] = {"a\x00": "x", "b": "y"}
        self.assertEqual(self.agree_cs(self.write(document_bytes(doc)), "crafted"), "accepted")

    def test_targeted_faults(self):
        tally = {"accepted": 0, "refused": 0}
        for note, change in CONCEPT_TARGETED:
            doc = F1_doc()
            change(doc)
            with self.subTest(fault=note):
                tally[self.agree_cs(self.write(document_bytes(doc)), note)] += 1
        self.assertGreater(tally["accepted"], 5)
        self.assertGreater(tally["refused"], 35)

    def test_seeded_mutations(self):
        pool = [0, 1, 3, 4, 5, 9, (1 << 32), (1 << 63), (1 << 64) - 1, "", "x", "\x00", "1.000000", "nan", True, False,
                [], {}, [0], [0, 0], [5], ["a"], {"a": "b"}, Raw("-1"), Raw("null")]
        rng = random.Random(20261209)
        tally = {"accepted": 0, "refused": 0}
        for i in range(1000):
            doc = F1_doc()
            nodes = []

            def walk(v, p):
                if p and p != ("content_sha256",):
                    nodes.append(p)
                if type(v) is dict:
                    for k in v:
                        walk(v[k], p + (k,))
                elif type(v) is list:
                    for k in range(len(v)):
                        walk(v[k], p + (k,))
            walk(doc, ())
            p = nodes[rng.randrange(len(nodes))]
            parent = doc
            for k in p[:-1]:
                parent = parent[k]
            op = rng.randrange(4)
            if op == 0:
                choice = pool[rng.randrange(len(pool))]
                parent[p[-1]] = choice if isinstance(choice, Raw) else json.loads(json.dumps(choice))
            elif op == 1:
                del parent[p[-1]]
            elif op == 2 and type(parent[p[-1]]) is int:
                parent[p[-1]] = max(0, parent[p[-1]] + rng.choice((-1, 1)))
            elif op == 3 and type(parent[p[-1]]) is dict:
                parent[p[-1]]["zz"] = rng.choice((0, "x", []))
            else:
                parent[p[-1]] = "x"
            with self.subTest(i=i, path=p, op=op):
                name = "m.json.gz" if i % 4 == 0 else "m.json"
                tally[self.agree_cs(self.write(document_bytes(doc), name), "mutation %d %r" % (i, p))] += 1
        print("\nconcept-set seeded mutations:", tally, file=sys.stderr)
        self.assertGreater(tally["accepted"], 50)
        self.assertGreater(tally["refused"], 400)

    def test_file_faults_paths_and_the_temporary_folder(self):
        data = document_bytes(F1_doc())
        gz = gzip.compress(data, mtime=0)
        for note, raw, name in (("truncated", data[:-3], "f.json"), ("gz trailing", gz + b"x", "f.json.gz"),
                                ("gz two members", gz + gz, "f.json.gz"), ("plain text named .gz", data, "f.json.gz")):
            path = os.path.join(self.dir, name)
            with open(path, "wb") as f:
                f.write(raw)
            with self.subTest(case=note):
                self.assertEqual(self.agree_cs(path, note), "refused")
        self.assertEqual(self.agree_cs(os.path.join(self.dir, "absent.json")), "refused")
        self.assertEqual(self.agree_cs(os.fsencode(F1)), "refused")              # v1.5 reads str(path)
        import pathlib
        self.assertEqual(self.agree_cs(pathlib.Path(F1)), "accepted")
        self.assertEqual(self.agree_cs(os.path.join(DATA, FILES[0])), "refused")   # a mining result
        bad = self.write(data[:-3], "bad.json")
        old = tempfile.tempdir
        tempfile.tempdir = os.path.join(self.dir, "no-such-folder")
        try:                                       # no private copy can be made: a valid file gives OSError (as v1.5),
            a, b = outcome_os(v15_fca_load, F1), outcome_os(rc25_fca_load, F1)     # a refused file sgpminer.Error
            self.assertEqual((a[0], a[1]), (b[0], b[1]))
            self.assertTrue(issubclass(a[1], OSError))
            self.assertEqual(outcome_os(v15_fca_load, bad), outcome_os(rc25_fca_load, bad))
            self.assertIs(outcome_os(rc25_fca_load, bad)[1], StandInError)
        finally:
            tempfile.tempdir = old

    def test_the_pre_check_pass_has_bounded_memory(self):
        """No objects are kept by the pre-check; its working memory (with the copy written) does not grow with the file."""
        peaks = []
        noop = types.SimpleNamespace(Error=StandInError, fca_load_concept_set=lambda p: None)
        for concepts in (1000, 4000):
            doc = F1_doc()
            doc["universe"].update(objects=1000, object_universe=list(range(1000)),
                                   object_stable_ids=["SGPO1F.%064x" % i for i in range(1000)])
            doc["universe"]["object_universe_id"] = universe_id_of(doc)     # E-rc25-43(b): for this universe
            c0 = doc["scientific"]["concepts"][0]
            rng = random.Random(concepts)
            doc["scientific"]["concepts"] = [dict(c0, extent=rng.sample(range(1000), 200)) for _ in range(concepts)]
            doc["scientific"]["sgp_arcs"] = []
            doc["scientific"]["patterns"] = []
            for x in doc["scientific"]["concepts"]:
                x.update(intent=[], description=[])
            rest = {k: v for k, v in doc.items() if k != "content_sha256"}
            dump = lambda v: json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            rest["content_sha256"] = hashlib.sha256((dump(rest) + "\n").encode()).hexdigest()
            path = self.write((dump(rest) + "\n").encode(), "big.json")
            tracemalloc.start()
            LOAD.load_concept_set(path, engine=noop)
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            peaks.append(peak)
            print("\nconcept-set pre-check, %d members, file %d B: traced peak %d B"
                  % (concepts * 200, os.path.getsize(path), peak), file=sys.stderr)
        self.assertLess(peaks[1], peaks[0] + (1 << 20))
        self.assertLess(peaks[1], 8 << 20)


def outcome_os(f, path):
    try:
        return "accepted", f(path)
    except (StandInError, OSError) as e:
        return "refused", type(e)


def synthetic(patterns, per, graphs=1000):
    """A valid result over the first `graphs` graphs (no graph patterns): pattern 0 is the whole universe, the others
    have `per` extent members each, and an arc goes from pattern 0 to each other one (a strict cover, E-rc25-42);
    written with json.dumps, which gives the canonical text for this content. Returns (bytes, extent members)."""
    rng = random.Random(patterns)
    doc = read_doc("all_default_engine.json")
    doc["universe"].update(input_graph_count=graphs, objects=graphs, object_universe=list(range(graphs)),
                           object_stable_ids=["SGPO1F.%064x" % i for i in range(graphs)])
    doc["mining_parameters"].update(objects=graphs, object_universe=[])
    # deltas from 0 are retained only under final threshold 0
    doc["scientific"].update(graph_patterns=[], arcs=[[0, i] for i in range(1, patterns)], final_threshold=0,
                             patterns=[{"delta": 0, "extent": list(range(graphs))}] +
                             [{"delta": i % 7, "extent": rng.sample(range(graphs), per)} for i in range(1, patterns)])
    rest = {k: v for k, v in doc.items() if k != "content_sha256"}
    dump = lambda v: json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    rest["content_sha256"] = hashlib.sha256((dump(rest) + "\n").encode()).hexdigest()
    return (dump(rest) + "\n").encode(), graphs + (patterns - 1) * per


class Memory(Scratch):
    def test_small_per_member_cost_and_bounded_working_memory(self):
        """tracemalloc: the kept result costs a few bytes per extent member (one list slot; the ints are shared);
        the working memory above the kept result does not grow with the file."""
        rows = []
        for patterns in (1000, 4000):
            data, members = synthetic(patterns, 200)
            path = self.write(data, "big.json")
            tracemalloc.start()
            base = tracemalloc.get_traced_memory()[0]
            r = rc25_load_result(path)
            kept, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            kept -= base
            peak -= base
            rows.append((members, os.path.getsize(path), kept, peak, kept / members, peak - kept))
            self.assertEqual(sum(len(p["extent"]) for p in r["patterns"]), members)
            del r
        for members, size, kept, peak, per, work in rows:
            print("\nmembers %d file %d B: kept %d B (%.2f B/member), peak %d B, working memory %d B"
                  % (members, size, kept, per, peak, work), file=sys.stderr)
            self.assertLess(per, 16)
        self.assertLess(rows[1][5], rows[0][5] + (1 << 20))     # working memory: no growth beyond one piece
        self.assertLess(rows[1][5], 8 << 20)


if __name__ == "__main__":
    unittest.main()
