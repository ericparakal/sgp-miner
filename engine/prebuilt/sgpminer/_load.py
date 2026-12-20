# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""LOADER L4-L6 of L-A (rc25).

`load_result(path[, graphs])` returns v1.5's public result representation, built element by element from one pass of
the splitter (_loadsplit). The loader rules (R63-R69) are v1.5's Python pre-check and the compiled loader's checks,
each made once; members after 'scientific' (the universe) are checked against the built objects at the end. With
`graphs` (R49) each occurrence row is checked by R31, then VerifyAgainstGraphs and the containment recheck.
`load_concept_set(path)` is fca.load's pre-check, made while the checked bytes are written to its private copy.
Every refusal is sgpminer.Error; the objects are returned only after every check has passed."""
import os
import re
import tempfile
import warnings

from . import _loadsplit as _split
from . import _publish
from . import _rules as _r

CONCEPT_MSG = "the concept-set file is not a valid SGP-Miner concept set; nothing was loaded"
CLEANUP_NOTE = "a temporary private copy could not be removed"
RESULT_MSG = "the result file is not a valid SGP-Miner mining result; nothing was loaded"
OPEN_MSG = "cannot open or read the result file"
TOKEN_MSG = "the stored label-scheme token or definition does not match its attributes"
CANONICAL_MSG = "a stored canonical serialization does not match its graph"
COUNT_MSG = "provenance mismatch: the number of graphs differs from the saved run"
IDS_MSG = "provenance mismatch: a graph differs from the saved object identity"
ATTRIBUTED_MSG = ("load_result(path, graphs) checks a saved result against labelled graphs only (graphs with "
                  "'vertex_labels'); a graph with 'vertex_attributes' and no 'vertex_labels' cannot be given")
SEMANTIC = (("graph_contract", "GC1"), ("pattern_id", "SGP1"), ("concept_ids", "SGPD1/SGPI1/SGPE1/SGPU1"),
            ("object_ids", "SGPO1A/SGPO1F"), ("backend", "track_a"), ("measure", "delta_stability"))
COUNTS = ("objects", "min_support", "delta_threshold", "max_pattern_number")
TRUTHS = ("adjust_threshold", "include_single_vertex", "collect_occurrences")
_NUM = re.compile(r"-?(?:[0-9]{1,308}\.[0-9]{6}|inf|nan)")      # the writer's "%.6f" form (std::stod cannot fail)
_MGS = re.compile(r"-?[0-9]{1,19}")
_INT = {int}
FINAL_THRESHOLD = "sgpminer.final_threshold"   # the reserved provenance name: the run's final threshold (fca.build, fca.save)
_THRESHOLD_TEXT = re.compile(r"0|[1-9][0-9]{0,19}")
THRESHOLD_MSG = ("the concept-set file's recorded final threshold (provenance 'sgpminer.final_threshold') is not a "
                 "whole number in canonical form or does not agree with its concepts' deltas; nothing was loaded")


def final_threshold_value(text):
    """The whole number recorded under FINAL_THRESHOLD: canonical unsigned decimal text (no sign, no leading zero except
    "0") from 0 below 2^64; None for any other value."""
    if type(text) is not str or _THRESHOLD_TEXT.fullmatch(text) is None or int(text) >= _r.U64:
        return None
    return int(text)


class _Bad(Exception):
    """A refused file; the argument is the message."""


def _need(ok, message=RESULT_MSG):
    if not ok:
        raise _Bad(message)


def _obj(v):
    _need(type(v) is dict)
    return v


def _text(v, nul=False):
    _need(type(v) is str and not (nul and "\x00" in v))
    return v


def _strs(v):
    _need(type(v) is list and all(type(x) is str for x in v))
    return v


def _ints(v):
    _need(type(v) is list and (not v or set(map(type, v)) == _INT))
    return v


def _names(d, values):
    """Provenance or diagnostics: names without NUL (C strings in the binding); values checked by `values`."""
    out = {}
    for k, v in _obj(d).items():
        _need("\x00" not in k)
        out[k] = values(v)
    return out


def _number(v):
    _need(type(v) is str and _NUM.fullmatch(v) is not None)
    return float(v)                                   # as std::stod: both are correctly rounded


def _c(s):
    """v1.5's representation of a value returned through a C string: cut at NUL."""
    return s.split("\x00", 1)[0]


def _params(mp):
    """R64 and ConfigFromJson: the stored mining parameters; returns the label scheme's (token, definition)."""
    _obj(mp)
    _need(all(type(mp.get(k)) is int for k in COUNTS) and all(type(mp.get(k)) is bool for k in TRUTHS))
    _ints(mp.get("object_universe"))
    mgs = mp.get("max_graph_size")
    _need(type(mgs) is str and _MGS.fullmatch(mgs) is not None and -_r.I63 <= int(mgs) < _r.I63)
    for k in ("support_universe", "tie_rule", "backend", "measure", "object_id_scheme"):
        _text(mp.get(k))
    _need(mp["support_universe"] in ("all-transactions", "scientific") and mp["tie_rule"] in ("evict-all-tied",
          "fail-closed") and mp["backend"] == "track_a" and mp["measure"] == "delta_stability")
    ls = _obj(mp.get("label_scheme"))
    token, definition = _text(ls.get("token")), _text(ls.get("definition"))
    va, ea = _strs(ls.get("vertex_attributes")), _strs(ls.get("edge_attributes"))
    try:                                              # LabelScheme::token() validity: name, vertex attributes, raw
        sch = _r.scheme({"name": _text(ls.get("name")), "vertex_attributes": va, "edge_attributes": ea})
    except _r.Refusal as e:
        raise _Bad(str(e)) from None
    _need(_r.scheme_token(sch) == token and _r.scheme_definition(va, ea) == definition, TOKEN_MSG)
    return token, definition


def _envelope(t, kind, scheme, all_text=True):
    """R63 (CheckEnvelope): the top-level members; returns (mining_parameters, universe, method). `all_text`
    (results): every semantic_versions value is text."""
    for k in ("engine_version", "format", "format_version", "kind"):
        _text(t.get(k))
    _need(t["format"] == "sgpminer-interchange" and t["format_version"].split(".", 1)[0] == "1" and t["kind"] == kind)
    sem = _obj(t.get("semantic_versions"))
    _need((not all_text or all(type(v) is str for v in sem.values())) and all(sem.get(k) == v for k, v in SEMANTIC))
    mp, u = _obj(t.get("mining_parameters")), _obj(t.get("universe"))
    _need(scheme is not None)                         # _params passed (the mining parameters precede 'scientific')
    method = _text(u.get("object_id_method"), nul=True)
    _need(method == _r.FALLBACK_METHOD or (method.startswith(_r.ADAPTER_METHOD)
                                           and method[len(_r.ADAPTER_METHOD):] == mp["object_id_scheme"]))
    return mp, u, method


class _Walk:
    """The splitter's events for either loader: top-level and 'scientific' members are kept; each element of a split
    array goes to the method named after the array, and `n` counts the elements."""

    def __init__(self):
        self.top, self.sci, self.n = {}, {}, {}
        self.scheme = self.token = None
        self.entered = False
        self.ext_max = self.occ_max = self.arc_max = -1

    def extent(self, ext):
        _ints(ext)
        if ext:
            _need(len(set(ext)) == len(ext))          # E50: each member once
            self.ext_max = max(self.ext_max, max(ext))
        return ext

    def event(self, kind, path, value):
        if kind == "item":
            getattr(self, path[1])(value)
            self.n[path[1]] += 1
        elif kind == "open" and len(path) == 2:
            self.n[path[1]] = 0
        elif kind == "member":
            if len(path) == 1:
                self.top[path[0]] = value
                if path[0] == "mining_parameters":
                    self.scheme = _params(value)
                    self.token = self.scheme[0]
            else:
                self.sci[path[1]] = value
        elif kind == "open" and path == ("scientific",):
            self.entered = True

    def _arc(self, a):
        _need(type(a) is list and len(a) == 2 and type(a[0]) is int and type(a[1]) is int)
        self.arc_max = max(self.arc_max, a[0], a[1])
        return a[0], a[1]

    def _graph(self, g):
        """R45 and the stored graph of a (graph) pattern; each occurrence row goes to self._row after its own check.
        Returns (id, canonical, labels, edges, extent)."""
        _obj(g)
        _need(self.token is not None)                 # the mining parameters come first in canonical order
        pid, canonical = _text(g.get("id"), nul=True), _text(g.get("canonical"))
        _need(pid == _r.pattern_id(self.token, canonical))                                                # R45
        labels, edges = _strs(g.get("vertex_labels")), g.get("edges")
        n = len(labels)
        _need(type(edges) is list)
        for i, e in enumerate(edges):
            _need(type(e) is list and len(e) == 3 and type(e[0]) is int and type(e[1]) is int and type(e[2]) is str
                  and e[0] < n and e[1] < n and e[0] < _r.U32 and e[1] < _r.U32)
            edges[i] = (e[0], e[1], e[2])
        ext, occ = self.extent(g.get("extent")), g.get("occurrences")
        _need(type(occ) is list)
        for o in occ:
            _obj(o)
            w, hv, hs = o.get("graph"), _ints(o.get("host_vertex")), _strs(o.get("host_source"))
            _need(type(w) is int and len(hv) == n and len(set(hv)) == n and (not hv or max(hv) < _r.U32)
                  and len(hs) in (0, n))
            self.occ_max = max(self.occ_max, w)
            self._row(w, hv, hs, labels, edges)
        return pid, canonical, labels, edges, ext

    def _row(self, w, hv, hs, labels, edges):
        pass

    def _lists_read(self, names):
        for k in names:
            _need(k not in self.sci and k in self.n)  # each a list, read element by element


class _Builder(_Walk):
    """The objects of one load_result, built element by element."""

    def __init__(self, engine, graphs):
        super().__init__()
        self.engine, self.graphs, self.verified = engine, graphs, None
        self.hosts = None if graphs is None else _r.Hosts(graphs)
        self.lists = {"patterns": [], "arcs": [], "graph_patterns": []}

    def patterns(self, p):
        _obj(p)
        ext, delta = self.extent(p.get("extent")), p.get("delta")
        _need(type(delta) is int and _r.possible_delta(delta, len(ext)))          # RULES' delta rule (E-rc25-37)
        self.lists["patterns"].append({"extent": ext, "support": len(ext), "delta": delta})

    def arcs(self, a):
        pair = self._arc(a)
        try:
            _r.cover(*pair)                           # RULES' cover rule: no arc from a pattern to itself (E-rc25-37)
        except _r.Refusal:
            raise _Bad(RESULT_MSG) from None
        self.lists["arcs"].append(pair)

    def _row(self, w, hv, hs, labels, edges):
        if self.hosts is not None:                    # R31 (D-10: the full row rule on this route)
            _r.check_row({"graph": w, "host_vertex": hv, "host_source": hs}, self.hosts, (labels, edges))
        self._rows.append((w, hv))
        self._sources.append(hs)

    def graph_patterns(self, g):
        self._rows, self._sources = [], []
        pid, canonical, labels, edges, ext = self._graph(g)
        if self.graphs is not None:                   # v1.5 rechecks only simple patterns (_saved_patterns)
            _need(_r.simple(edges), _r.NOT_SAVED)
        d = {"id": pid, "canonical": canonical, "vertex_labels": labels, "edges": edges, "extent": ext,
             "occurrences": self._rows}
        if any(self._sources):
            d["occurrence_sources"] = self._sources
        self.lists["graph_patterns"].append(d)

    def finish(self):
        """R63, R65, R66 and the rest of R67 once the whole file has been checked, then the stored canonicals; returns
        the result dict."""
        t, sci = self.top, self.sci
        mp, u, method = _envelope(t, "mining-result", self.scheme)
        token, definition = self.scheme
        objects, igc, universe = u.get("objects"), u.get("input_graph_count"), _ints(u.get("object_universe"))
        _need(type(objects) is int and type(igc) is int and len(universe) == objects
              and (not universe or max(universe) < igc) and len(set(universe)) == len(universe))
        ids = _strs(u.get("object_stable_ids"))
        _need(len(ids) == igc and all("\x00" not in s for s in ids))
        _text(u.get("object_universe_id"))
        _text(u.get("support_universe"))
        provenance = _names(t.get("provenance"), _text)
        ns = _obj(t.get("non_scientific"))
        wall, diagnostics = _number(ns.get("wall_seconds")), _names(ns.get("diagnostics"), _number)
        _need(self.entered and type(sci.get("final_threshold")) is int)
        self._lists_read(self.lists)
        patterns, gps = self.lists["patterns"], self.lists["graph_patterns"]
        final = sci["final_threshold"]                # RULES' retention rule: every retained delta at or above it
        _need(all(_r.retained_delta(p["delta"], final) for p in patterns))
        _need(self.arc_max < len(patterns) and self.occ_max < igc)
        _need(_r.recorded_selection_agrees(mp["objects"], mp["object_universe"], mp["support_universe"], universe,
                                           u.get("support_universe")))                 # RULES' (E-rc25-43(a))
        try:                                          # RULES' arc rule: strict covers, delta within each (E-rc25-42)
            _r.strict_covers([p["extent"] for p in patterns], [p["delta"] for p in patterns], self.lists["arcs"])
        except _r.Refusal:
            raise _Bad(RESULT_MSG) from None
        # every extent member in the universe (E50); for the first `objects` graphs the maximum decides
        if self.ext_max >= 0 and not (self.ext_max < objects and universe == list(range(objects))):
            inside = set(universe)
            _need(all(inside.issuperset(p["extent"]) for p in patterns)
                  and all(inside.issuperset(g["extent"]) for g in gps))
        for g in gps:           # the stored canonicals, compiled: only after every Python check of the file (v1.5, t28)
            _need(self.engine.canonical_serialization({"vertex_labels": g["vertex_labels"], "edges": g["edges"]})
                  == g["canonical"], CANONICAL_MSG)
        if self.graphs is not None:
            self.against_graphs(method, token, ids, universe, gps)
        config = {k: mp[k] for k in ("objects", "object_universe", "min_support", "delta_threshold",
                                     "max_pattern_number", "adjust_threshold")}
        config["max_graph_size"] = str(int(mp["max_graph_size"]))
        config.update((k, mp[k]) for k in ("include_single_vertex", "support_universe", "tie_rule", "backend",
                                            "measure", "collect_occurrences", "object_id_scheme"))
        ls = mp["label_scheme"]
        config["label_scheme"] = {"name": ls["name"], "vertex_attributes": ls["vertex_attributes"],
                                  "edge_attributes": ls["edge_attributes"], "token": token, "definition": definition}
        record = {"engine_version": _c(t["engine_version"]), "input_graphs": igc, "objects": objects,
                  "object_universe": universe, "final_threshold": sci["final_threshold"], "label_scheme_token": token,
                  "label_scheme_definition": _c(definition), "wall_seconds": wall, "diagnostics": diagnostics,
                  "provenance": provenance, "effective_config": config}
        return {"patterns": patterns, "arcs": self.lists["arcs"], "graph_patterns": gps, "record": record,
                "object_id_method": method, "object_stable_ids": ids}

    def against_graphs(self, method, token, ids, universe, gps):
        """VerifyAgainstGraphs (count, object identities) and v1.5's _check_saved_result (strict)."""
        G = self.graphs
        if len(G) != len(ids):
            raise _Bad(COUNT_MSG)
        if _r.object_ids(G, method, token, hash_missing=True) != tuple(ids):
            raise _Bad(IDS_MSG)
        if not gps:
            return
        for g in G:                                   # v1.5: host graphs read with a < b (no loop) when rechecked
            _need(_r.loop_free(g.get("edges", ())), _r.NOT_SAVED)
        # objects = len(universe); 0: none (E-rc25-08); the passed check's key is kept for a save of the result (R49)
        self.verified = _r.recheck(G, gps, universe, self.engine.fca_concept_incidence, record=True)


def _open(name, error, message):
    """L1 for either loader: (open file, limit); a limit refusal keeps its text, other open failures give `message`."""
    try:
        limit = _split.max_input_bytes()
        return _split.open_limited(name, limit), limit
    except _split.LimitRefusal as e:
        raise error(e.args[0]) from None
    except (OSError, ValueError):
        raise error(message) from None


def _refusal(error, e, invalid):
    """The Error for a refusal: a limit or a named check keeps its text; any other invalid file gives `invalid`."""
    text = RESULT_MSG if isinstance(e, _split.InvalidFile) else str(e)
    return error(invalid if text == RESULT_MSG else text)


def load_result(path, graphs=None, /, engine=None):
    """The rc25 body of sgpminer.load_result(path[, graphs]). `engine`: the compiled module (the package's own when
    not given)."""
    if engine is None:
        from . import _sgpminer as engine
    error = engine.Error
    G = None
    if graphs is not None:
        try:
            G = _r.read_graphs(graphs, labelled_only=ATTRIBUTED_MSG, both_labelled=True)
            for at, g in enumerate(G):
                _r.check_simple(g, f"graph at position {at}")
        except _r.Refusal as e:
            raise error(str(e)) from None
    if not isinstance(path, str):
        raise TypeError("load_result() argument 1 must be str, not " + type(path).__name__)
    f, limit = _open(path, error, OPEN_MSG)
    build = _Builder(engine, G)
    try:
        with f:
            for kind, p, value in _split.split_stream(f, _publish.gz_flag(path), limit):
                build.event(kind, p, value)
        result = build.finish()
        _r.remember(result, build.verified)   # R49 passed here: a save of THIS object may skip it
        return result
    except (_split.LoadRefusal, _Bad, _r.Refusal) as e:
        raise _refusal(error, e, RESULT_MSG) from None
    except OSError:
        raise error(OPEN_MSG) from None


# ---- fca.load: the pre-check (P-2, R65 concept tail, R68) while the checked bytes are written to the private copy ----
class _Concepts(_Walk):
    """The concept-set rules, element by element. No objects are kept: the compiled loader builds the concept set."""

    def __init__(self):
        super().__init__()
        self.index_max = -1
        self.delta_min = None                         # the least concept delta (the recorded final threshold's check)

    def concepts(self, c):
        """Each concept's own rules, element by element (nothing is kept): its delta within its extent's size and its
        description within its intent (E-rc25-38); the identities are checked on the loaded set (_identities)."""
        _obj(c)
        _need(type(c.get("delta")) is int)
        for k in ("extent_id", "description_id", "instance_id"):
            _text(c.get(k), nul=True)
        ext = self.extent(c.get("extent"))
        for k in ("intent", "description"):
            self.index_max = max(self.index_max, max(_ints(c.get(k)), default=-1))
        _need(_r.possible_delta(c["delta"], len(ext)) and set(c["description"]) <= set(c["intent"]))
        self.delta_min = c["delta"] if self.delta_min is None else min(self.delta_min, c["delta"])

    patterns = _Walk._graph
    sgp_arcs = _Walk._arc

    def finish(self):
        """R63, the concept-set universe (R65) and the rest of R68, once the whole file has been checked."""
        t, sci = self.top, self.sci
        _, u, _ = _envelope(t, "concept-set", self.scheme, all_text=False)
        _need(u.get("support_universe") == t["mining_parameters"]["support_universe"])     # one support universe
        objects, igc = u.get("objects"), u.get("input_graph_count")
        _need(type(objects) is int and type(igc) is int)
        _text(u.get("object_universe_id"), nul=True)
        U = igc if igc != 0 else objects
        universe = _ints(u.get("object_universe"))
        _need(U < _r.I63 and sorted(universe) == list(range(len(universe)))      # the first graphs, any order (1.0)
              and (not universe or len(universe) == objects) and objects <= U
              and U <= len(_strs(u.get("object_stable_ids"))))
        for v in _obj(t.get("provenance")).values():
            _text(v)
        if FINAL_THRESHOLD in t["provenance"]:        # the recorded final threshold: well formed, and every concept
            w = final_threshold_value(t["provenance"][FINAL_THRESHOLD])          # retained under it (the retention rule)
            _need(w is not None and (self.delta_min is None or _r.retained_delta(self.delta_min, w)), THRESHOLD_MSG)
        ns = _obj(t.get("non_scientific"))
        _number(ns.get("wall_seconds"))
        for v in _obj(ns.get("diagnostics")).values():
            _number(v)
        _need(self.entered and type(sci.get("has_intents")) is bool)
        _text(sci.get("universe_declaration"), nul=True)
        self._lists_read(("patterns", "concepts", "sgp_arcs"))
        # every extent member is in the universe: the first len(universe) graphs, or the first `objects` (<= U)
        _need(self.ext_max < (len(universe) if universe else objects) and self.index_max < self.n["patterns"]
              and self.arc_max < self.n["concepts"])
        ids, mp = u["object_stable_ids"], t["mining_parameters"]      # RULES' derivation (E-rc25-43(b), fca.cpp FromRun)
        _need(u["object_universe_id"] == _r.universe_id(ids, universe or range(objects), len(ids),
                                                        mp["support_universe"], u["object_id_method"]))


def _identities(data, token):
    """E-rc25-38: the identities of the loaded concept set follow from its stated content (RULES' one derivation of
    each, as R8T's check): each extent id from its extent's object ids; with intents, each description id from its
    patterns' ids (under the file's label-scheme token) and each instance id from it, the universe declaration, the
    object-universe id and the extent id. Checked on the objects the compiled loader built from the checked copy (no
    second read and nothing kept by the pre-check); _Bad otherwise.
    Also on the loaded objects: with intents, a description is empty exactly when the intent is, and every intent
    member's stored extent contains the concept's extent (RULES' intent rule); and every arc of sgp_arcs is a strict
    cover with the general concept's delta within it (RULES' arc rule, E-rc25-42's predicate; not the covering
    minimality, and not compared with stable_poset_covers)."""
    try:
        ids, pids = data["object_ids"], [p["id"] for p in data["patterns"]]
        declaration, universe_id, intents = data["universe_declaration"], data["object_universe_id"], data["has_intents"]
        concepts = data["concepts"]
        for c in concepts:
            eid, did = c["extent_id"], c["description_id"]
            _need(eid == _r.extent_id(ids, c["extent"]), CONCEPT_MSG)
            if intents:
                _need(did == _r.description_id(token, [pids[x] for x in c["description"]])
                      and c["instance_id"] == _r.instance_id(did, declaration, universe_id, eid)
                      and bool(c["description"]) == bool(c["intent"]), CONCEPT_MSG)
        if intents:
            _need(_r.intents_hold([c["extent"] for c in concepts], [c["intent"] for c in concepts],
                                  [p["extent"] for p in data["patterns"]]), CONCEPT_MSG)
        _r.strict_covers([c["extent"] for c in concepts], [c["delta"] for c in concepts], data["sgp_arcs"])
    except (KeyError, IndexError, TypeError, _r.Refusal):
        raise _Bad(CONCEPT_MSG) from None


def _check_concepts(f, gz, limit, out):
    """One pass over the open file `f`: every raw piece read is written to `out` (None: not copied) as it is checked.
    Returns the file's label-scheme token."""
    def read(size):
        try:
            piece = f.read(size)
        except OSError:
            raise _Bad(CONCEPT_MSG) from None
        if out is not None:
            out.write(piece)
        return piece
    check = _Concepts()
    tee = type("Tee", (), {"read": staticmethod(read)})
    for kind, path, value in _split.split_stream(tee, gz, limit, split=_split.CONCEPT_SPLIT, intern=()):
        check.event(kind, path, value)
    check.finish()
    return check.token


def _remove(folder, held, name, made):
    """Removes what _private_copy made; True if all is gone. The folder is removed only while its path is still it."""
    ok = True
    if made:
        try:
            os.unlink(name, dir_fd=held)
        except FileNotFoundError:
            pass
        except OSError:
            ok = False
    try:
        try:
            same = os.path.samestat(os.lstat(folder), os.fstat(held))
        except FileNotFoundError:
            return ok and os.fstat(held).st_nlink == 0
        except OSError:
            return False
    finally:
        os.close(held)
    if not same:
        return False
    try:
        os.rmdir(folder)
    except OSError:
        ok = False
    return ok


def _private_copy(name, fill, call, prefix="sgpminer-load-"):
    """THE private copy (fca.load's, and the native .tve reader's, prefix "sgp_tve_"): a new 0700 folder, the file made in it relative to the held folder (0600, O_EXCL,
    O_NOFOLLOW), written by fill(file); call(path) reads it through /proc/self/fd/<folder> where that leads to the
    held folder. Everything made is removed; a failed removal is a note on the error, or a RuntimeWarning."""
    folder = tempfile.mkdtemp(prefix=prefix)
    try:
        held = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except BaseException:
        os.rmdir(folder)
        raise
    made = False
    try:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=held)
        made = True
        try:
            out = os.fdopen(fd, "wb")
        except BaseException:
            try:
                os.close(fd)
            except OSError:                           # the first error is the one reported
                pass
            raise
        with out:
            fill(out)
        through = "/proc/self/fd/%d" % held
        try:
            ok = os.path.samestat(os.stat(through), os.fstat(held))
        except OSError:
            ok = False
        result = call(through + "/" + name if ok else os.path.join(folder, name))
    except BaseException as e:
        if not _remove(folder, held, name, made):
            e.add_note(CLEANUP_NOTE)
        raise
    if not _remove(folder, held, name, made):
        try:
            warnings.warn(CLEANUP_NOTE, RuntimeWarning, stacklevel=3)
        except Exception:                             # a warning turned into an error must not replace the result
            pass
    return result


def load_concept_set(path, engine=None):
    """The rc25 body of sgpminer.fca.load(path) up to the ConceptSet: the file is read once and its pieces checked as
    they are written to the private copy; only a copy that passed reaches the compiled fca_load_concept_set."""
    if engine is None:
        from . import _sgpminer as engine
    error, name = engine.Error, str(path)             # v1.5 reads any path by its str()
    gz = _publish.gz_flag(name)
    f, limit = _open(name, error, CONCEPT_MSG)
    with f:
        try:
            try:
                token = []
                data = _private_copy("concept_set.json" + (".gz" if gz else ""),
                                     lambda out: token.append(_check_concepts(f, gz, limit, out)),
                                     engine.fca_load_concept_set)
                if type(data) is dict:                # the binding's concept set (E-rc25-38: its identities)
                    _identities(data, token[0])
                return data
            except OSError as failure:                # no private copy could be made or written: as in v1.5, a
                try:                                  # file that fails a check is refused first (checked again,
                    f.seek(0)                         # without a copy, where the file can be read again)
                except OSError:
                    raise failure from None
                _check_concepts(f, gz, limit, None)
                raise
        except (_split.LoadRefusal, _Bad) as e:
            raise _refusal(error, e, CONCEPT_MSG) from None
