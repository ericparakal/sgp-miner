# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""RULES: what a caller may pass to SGP-Miner, each rule implemented once (rc25; rules R01-R13, R15-R22,
R25-R35, R42-R49), the shared helpers `whole`, `text`, `seq` and `mapping`, and the derived values (graph digest,
object ids, universe id, label-scheme token).

Pure functions over plain values; standard library only (no import of the engine), so every adapter and the loader can
call them. Each refusal is a `Refusal` with the rule's id and one of four kinds:
  'type'  a value of the wrong type            'value' a count outside its range, or a container of the wrong length
  'key'   a required member missing            'rule'  any other content rule
The adapter raises its route's documented class for the kind. Exact text and the order among several faults
are not part of the contract. Rules that belong to one route stay in that route (R14, R23, R24,
R36-R41, R50, R53, R55, R56); the path rules (R51, R52) are in the publication module; the loader rules (R58-R69) in the
loader.

Item at a time: the per-item functions (`read_graph`, `extent`, `arc`, `graph_pattern`, `check_row`, ...) return a plain
private copy of the one item they check, so a reader can build the private request (ARCH 2.6) or a writer can stream,
without a second pass. Whole-extent rules keep only bounded summaries (a seen-set per extent, an edge map per host graph).
Hostile objects (whose own methods lie) are out of scope: values are read by their ordinary methods."""
import hashlib
import json
import math
import numbers
from array import array
from collections.abc import Mapping

U32 = 1 << 32
U64 = 1 << 64
I63 = 1 << 63


class Refusal(Exception):
    """An input refused by a rule. `rule`: the rule-list id (e.g. 'R08'); `kind`: 'type', 'value', 'key' or 'rule'."""

    def __init__(self, rule, kind, message):
        super().__init__(message)
        self.rule, self.kind = rule, kind


def refuse(rule, kind, message):
    raise Refusal(rule, kind, message)


def require(ok, rule, message):
    """Tri-state check: True passes; False (mismatch) and None (cannot be established) refuse (fail closed)."""
    if ok is not True:
        refuse(rule, "rule", message)


# ---- the shared helpers (R03, R15, R18) ----
def whole(v, field, rule="R03", exact=False):
    """A whole number: an int, or an int subclass by its value; True and False refused (D-2, D-4(a)). `exact` (the mine
    family, v1.5's leaf rule): an int only."""
    if v is True or v is False:
        refuse(rule, "type", f"'{field}' is True or False, not a whole number")
    if not (type(v) is int if exact else isinstance(v, int)):
        refuse(rule, "type", f"'{field}' is not a whole number")
    return int(v)


def stored_whole(v, field=None):
    """The whole number the binding reads from `v` (an int, a bool or an int subclass, by its stored value), or None for
    any other value, whose outcome the binding decides. With `field`, True and False are refused
    (E-rc25-02: they are not positions)."""
    if field is not None and (v is True or v is False):
        refuse("R04", "type", f"{field} is True or False, not a whole number")
    return int.__int__(v) if issubclass(type(v), int) else None      # the type itself; the stored value


def object_count(v, n, skip=False):
    """R32: the record's object count, 0 to the graph count n (v1.5's two texts). `skip` (the snapshot routes): read by
    stored_whole; a value that is not a whole number is left to the binding (None)."""
    w = stored_whole(v) if skip else whole(v, "objects", "R32")
    if w is not None and not 0 <= w <= n:
        refuse("R32", "rule", "the record's object count is not a whole number from 0 up" if w < 0 else
               "the record has more objects than there are graphs")
    return w


def first_graphs(u):
    """Version 1.0's first-graphs rule (intents, enumeration, concept sets): True if the object universe `u` (a list,
    tuple or range) holds exactly the positions 0 to len-1, each once, in any order; False if not; None if a member is not
    a whole number (left to the binding). A range is not expanded."""
    if type(u) is range:
        return u in (range(len(u)), range(len(u) - 1, -1, -1))
    ws = [stored_whole(x) for x in u]
    return None if None in ws else sorted(ws) == list(range(len(ws)))


def u64(v, field, rule="R28"):
    w = whole(v, field, rule)
    if not 0 <= w < U64:
        refuse(rule, "value", f"'{field}' must be from 0 to {U64 - 1}")
    return w


def text(v, field, rule="R18", nul=False, exact=False):
    """Text: a str, or a subclass by its text, that can be written as UTF-8 (D-1(b)); with `nul`, without a NUL;
    `exact` (the mine family): a str only."""
    if not (type(v) is str if exact else isinstance(v, str)):
        refuse(rule, "type", f"'{field}' must be text")
    s = utf8(str(v), field, rule)
    if nul and "\x00" in s:
        refuse(rule, "rule", f"'{field}' contains a NUL character")
    return s


def utf8(s, field, rule="R18"):
    """R18 (D-1(b), D-5): text that can be written as UTF-8 (refused in Python, never left to the engine)."""
    if not _encodes(s):
        refuse(rule, "rule", f"'{field}' must be text that can be written as UTF-8")
    return s


def int_of(v):
    """int(v) as int() converts it (int() refuses what it refuses), or None for a number that int() would cut: a float or
    any other number that is not whole (fca.full_lattice's objects, mine_by_group's group members)."""
    if type(v) is float and not v.is_integer():
        return None
    w = int(v)
    return None if isinstance(v, numbers.Number) and w != v else w


def seq(v, field, rule="R15", ranges=False):
    """A list or tuple (a subclass by its stored items) as a new list; with `ranges`, a range is returned as it is."""
    if isinstance(v, (list, tuple)):
        return list(v)
    if ranges and type(v) is range:
        return v
    refuse(rule, "type", f"'{field}' must be a list or tuple" + (", or a range" if ranges else ""))


def mapping(v, field, rule="R15", mappings=False):
    """A dict (a subclass by its stored items) as a new dict; with `mappings` (the sgp_miner_api routes) also a
    registered Mapping, read by one items() call."""
    if isinstance(v, dict):
        return dict(v)
    if mappings and isinstance(v, Mapping):
        return dict(v.items())
    refuse(rule, "type", f"'{field}' must be a dict" + (" or a mapping" if mappings else ""))


def _text_map(v, field, mappings=False, rule="R15", exact=False):
    """A dict of text to text (attributes), copied."""
    return {text(k, field, exact=exact): text(x, field, exact=exact) for k, x in mapping(v, field, rule, mappings).items()}


# ---- settings (R01-R12) ----
DEFAULTS = dict(objects=0, min_support=20, delta_threshold=5, max_pattern_number=10000, adjust_threshold=True,
                max_graph_size=-1, include_single_vertex=True, support_universe="scientific", tie_rule="fail",
                label_scheme=None, occurrences=False, provenance=None, object_id_scheme=None, object_universe=None)
SETTING_NAMES = frozenset(DEFAULTS) | {"collect_occurrences"}
COUNTS = {"objects": (0, U64), "min_support": (1, U64), "delta_threshold": (0, U64), "max_pattern_number": (0, U64),
          "max_graph_size": (-I63, I63)}
TRUE_FALSE = ("adjust_threshold", "include_single_vertex", "occurrences", "collect_occurrences")
SUPPORT_SPELLINGS = {"scientific": "scientific", "all": "all-transactions", "all-transactions": "all-transactions",
                     "all_transactions": "all-transactions"}
TIE_SPELLINGS = {"fail": "fail-closed", "fail-closed": "fail-closed", "evict": "evict-all-tied",
                 "evict-all": "evict-all-tied", "evict-all-tied": "evict-all-tied"}
SPELLINGS = {"support_universe": SUPPORT_SPELLINGS, "tie_rule": TIE_SPELLINGS}
SCHEME_KEYS = frozenset(("name", "vertex_attributes", "edge_attributes", "token", "definition"))
RAW_SCHEME = {"name": "raw", "vertex_attributes": ("label",), "edge_attributes": ("label",)}


def count(v, name):
    """R03 and R04: a count setting, whole and in its range (negatives refused on every route, E34); max_graph_size
    also by the mining rule (graph_size_limit)."""
    w = whole(v, name, "R03")
    low, high = COUNTS[name]
    if not low <= w < high:
        refuse("R04", "value", f"'{name}' must be from {low} to {high - 1}")
    if name == "max_graph_size":
        graph_size_limit(w)
    return w


GRAPH_SIZE_LIMIT = "'max_graph_size' must be -1 (no limit) or from 1 to " + str(I63 - 1)


def graph_size_limit(w):
    """R04 (E-rc25-51), the ONE rule of a NEW mining request's max_graph_size (the mine family and enumerate_frequent):
    -1 (no limit) or 1 ... 2^63-1. 0 and values below -1 are refused (the engine would grow no vertex, as with 1). Stored
    files and the routes that reuse a run do not apply it: a recorded value is read and compared as before."""
    if w == 0 or w < -1:
        refuse("R04", "value", GRAPH_SIZE_LIMIT)
    return w


def true_false(v, name):
    """R05 (D-4(b)): exactly True or False."""
    if type(v) is not bool:
        refuse("R05", "type", f"'{name}' must be True or False")
    return v


EMPTY_SELECTION = "the object selection is empty; give at least one object, or leave it out to use all graphs"


def not_empty(u, rule="R08"):
    """R08's (R20's) one empty-selection rule: an explicitly empty list, tuple or range (a subclass of a list or tuple
    by its stored items; a range's length is not computed) is refused. None and any other type are not decided here."""
    kind = type(u)
    if kind is range:
        empty = not u
    elif issubclass(kind, list):
        empty = not list.__len__(u)
    elif issubclass(kind, tuple):
        empty = not tuple.__len__(u)
    else:
        return
    if empty:
        refuse(rule, "rule", EMPTY_SELECTION)


def members(u, n=None, field="object_universe", rule="R08", exact=False, skip=False):
    """R08 (D-3): an object universe: a list, tuple or range; not empty; whole members (D-2), below n, each once.
    Returned as a tuple (a range as it is; it is not expanded). With n None the range rule is not applied.
    `skip` (the snapshot routes): True and False are refused (E-rc25-02) and the whole members
    (stored_whole) range-checked; an empty universe, and one with a member that is not a whole number (its other rules
    with it), are left to the route and the binding."""
    if exact and type(u) not in (list, tuple, range):              # the mine family: the container itself exact
        refuse(rule, "type", f"'{field}' must be an ordinary list, tuple or range")
    u = seq(u, field, rule, ranges=True)
    if skip and type(u) is not range:
        ws = [stored_whole(x, "an object universe or extent member") for x in u]
        if n is not None and any(w is not None and not 0 <= w < n for w in ws):
            refuse(rule, "rule", f"'{field}' has a position that is not a graph")
        if None in ws:
            return tuple(u)
        u = ws
    if skip and not u:
        return u
    not_empty(u, rule)
    if type(u) is range:
        if n is not None and not (0 <= u[0] < n and 0 <= u[-1] < n):
            refuse(rule, "rule", f"'{field}' has a position that is not a graph")
        return u
    out, seen = [], set()
    for x in u:
        w = whole(x, field, rule)                                   # an int subclass by its value (D-3)
        if n is not None and not 0 <= w < n:
            refuse(rule, "rule", f"'{field}' has a position that is not a graph")
        if w in seen:
            refuse(rule, "rule", "the object selection names the same object more than once")
        seen.add(w)
        out.append(w)
    return tuple(out)


def _scheme_name_ok(name):
    return bool(name) and all(c.isascii() and (c.isalnum() or c in "_-") for c in name)


def _attribute_names(v, key):
    if type(v) not in (list, tuple) or any(type(x) is not str for x in v):
        refuse("R09", "type", f"'label_scheme': '{key}' must be an ordinary list or tuple of ordinary text")
    return tuple(v)


def scheme(s):
    """R09 (D-5): the label scheme as {'name', 'vertex_attributes' (tuple), 'edge_attributes' (tuple)}. None is the
    private raw scheme; no edge_attributes means (); 'token' and 'definition' are not read."""
    if s is None:
        return dict(RAW_SCHEME)
    if type(s) is not dict:
        refuse("R09", "type", "'label_scheme' must be an ordinary dict")
    for key in s:
        if type(key) is not str or key not in SCHEME_KEYS:
            refuse("R09", "type", "'label_scheme' has a key that is not a label scheme key")
    if "name" not in s or "vertex_attributes" not in s:
        refuse("R09", "key", "'label_scheme' needs 'name' and 'vertex_attributes'")
    name = s["name"]
    if type(name) is not str:
        refuse("R09", "type", "'label_scheme': 'name' must be ordinary text")
    vertex = _attribute_names(s["vertex_attributes"], "vertex_attributes")
    edge = _attribute_names(s.get("edge_attributes", ()), "edge_attributes")
    for key, values in (("name", (name,)), ("vertex_attributes", vertex), ("edge_attributes", edge)):
        for value in values:
            text(value, f"label_scheme {key}", "R09")
    if not _scheme_name_ok(name):
        refuse("R09", "rule", "'label_scheme': 'name' must be letters, digits, '_' or '-'")
    if not vertex:
        refuse("R09", "rule", "'label_scheme': 'vertex_attributes' must not be empty")
    if name == "raw" and (vertex, edge) != (("label",), ("label",)):
        refuse("R09", "rule", "label scheme: the name 'raw' is reserved for the built-in raw scheme")
    return {"name": name, "vertex_attributes": vertex, "edge_attributes": edge}


def _byte_len(s):
    return str(len(s.encode("utf-8")))


def scheme_definition(vertex, edge):
    """R10 (E6): LabelScheme::definition over the full attribute names (a NUL included); UTF-8 byte-length prefixes."""
    def part(values):
        return "[" + ",".join(_byte_len(a) + ":" + a for a in values) + "]"
    return "v=" + part(vertex) + ";e=" + part(edge)


def scheme_token(sch, definition=None):
    """R10: LabelScheme::token of a scheme checked by `scheme`; `definition`: its scheme_definition, when the caller
    has already computed it (a request: once)."""
    if sch["name"] == "raw":
        return "raw"
    if definition is None:
        definition = scheme_definition(sch["vertex_attributes"], sch["edge_attributes"])
    digest = hashlib.sha256(definition.encode("utf-8"))
    return sch["name"] + "~" + digest.hexdigest()[:12]


def provenance(p, field="provenance", exact=True, rule="R11", nul=True):
    """R11 (the setting, exact text) and R33 (the record, text by its text): a dict of text to text; no NUL in a name
    (`nul` False: fca.save, whose record rules do not refuse one, as v1.5)."""
    if p is None:
        return None
    if (type(p) is not dict) if exact else not isinstance(p, dict):
        refuse(rule, "type", f"'{field}' must be an ordinary dict of text to text")
    out = {}
    for k, v in p.items():
        if exact and (type(k) is not str or type(v) is not str):
            refuse(rule, "type", f"'{field}' must be an ordinary dict of text to text")
        k, v = text(k, field, rule), text(v, field, rule)
        if nul and "\x00" in k:
            refuse(rule, "rule", f"'{field}' has a name that contains a NUL character")
        out[k] = v
    return out


def object_id_scheme(v):
    """R12: text or None."""
    if v is not None and type(v) is not str:
        refuse("R12", "type", "'object_id_scheme' must be ordinary text")
    return v


# ---- graphs (R13, R15-R22) ----
GRAPH_KEYS = frozenset(("vertex_labels", "vertex_attributes", "vertex_sources", "edges", "object_id", "id", "metadata"))


def read_graph(g, at=0, mappings=False, edge_text=False, both_labelled=False, empty_attributed=False, exact=False):
    """R15-R21 for one graph: a plain copy {'vertex_labels' or 'vertex_attributes', 'edges' as (a, b, label) tuples, and
    'vertex_sources', 'object_id', 'id', 'metadata' as given}. `edge_text` (build_document): an attributed graph's edge
    may carry text. `both_labelled` (load_result(path, graphs), as v1.5): a graph with both 'vertex_labels' and
    'vertex_attributes' is read as labelled; its attribute rows must be dicts of text and are not copied.
    `empty_attributed` (the memory-saving routes, as v1.5's save reader): an attributed graph may have no vertices.
    `exact` (the mine family, v1.5's leaf rule): keys, text and endpoints of exact types (containers by stored items)."""
    where = f"graph {at}"
    g = mapping(g, where, "R15", mappings)
    graph_keys(g, where, exact)
    attributed = "vertex_attributes" in g
    if attributed and "vertex_labels" in g:
        if not both_labelled:
            refuse("R17", "type", f"{where}: give 'vertex_labels' or 'vertex_attributes', not both")
        for x in seq(g["vertex_attributes"], f"{where} vertex_attributes"):
            _text_map(x, f"{where} vertex_attributes", mappings)
        g = {k: v for k, v in g.items() if k != "vertex_attributes"}
        attributed = False
    if not attributed and "vertex_labels" not in g:
        refuse("R17", "key", f"{where}: the key 'vertex_labels' is missing")
    out = dict(g)
    if attributed:
        vertices = out["vertex_attributes"] = [_text_map(x, f"{where} vertex_attributes", mappings, exact=exact)
                                               for x in seq(g["vertex_attributes"], f"{where} vertex_attributes")]
    else:
        vertices = out["vertex_labels"] = [text(x, f"{where} vertex label", exact=exact) for x in seq(g["vertex_labels"],
                                                                                         f"{where} vertex_labels")]
    n = len(vertices)
    if not n and not (attributed and empty_attributed):
        refuse("R19", "rule", f"a graph has no vertices; every graph needs at least one vertex \u2014 graph at position {at}")
    if "vertex_sources" in g:
        sources = out["vertex_sources"] = [text(x, f"{where} vertex source", exact=exact)
                                           for x in seq(g["vertex_sources"], f"{where} vertex_sources")]
        if sources and len(sources) != n:
            refuse("R20", "rule", f"{where}: 'vertex_sources' must be empty or have one entry per vertex")
    if "object_id" in g:
        out["object_id"] = text(g["object_id"], f"{where} object_id", exact=exact)
    if "edges" in g:
        out["edges"] = [edge(e, n, where, attributed, mappings, edge_text, exact) for e in seq(g["edges"], f"{where} edges")]
    return out


def graph_keys(g, where="graph", exact=False):
    """R16 (D-1(c)): every key of a graph is one of the graph keys."""
    for key in g:
        if key not in GRAPH_KEYS or exact and type(key) is not str:
            refuse("R16", "type", f"{where}: a key is not one of the graph keys")


def graph_text(g, where="graph"):
    """R18 (D-1(b)) on a graph snapshot of the routes that leave the other leaf rules to the engine's reader (the
    intent/FCA routes, enumerate_frequent, the pattern functions): every text the graph rule reads (vertex labels and
    sources, object_id, edge labels, attribute names and values) can be written as UTF-8. Other leaves are not read."""
    def each(v, field):
        if isinstance(v, str):
            utf8(str(v), field)
        elif isinstance(v, dict):
            for k, x in v.items():
                each(k, field)
                each(x, field)
    for key, field in (("vertex_labels", "vertex label"), ("vertex_sources", "vertex source"),
                       ("vertex_attributes", "vertex_attributes")):
        for v in g.get(key, ()) if isinstance(g.get(key), list) else ():
            each(v, f"{where} {field}")
    each(g.get("object_id"), f"{where} object_id")
    for e in g.get("edges", ()) if isinstance(g.get("edges"), list) else ():
        if isinstance(e, list) and len(e) == 3:
            each(e[2], f"{where} edge label")


def edge(e, n, where="graph", attributed=False, mappings=False, edge_text=False, exact=False, skip=False):
    """R21 (D-2): one edge: 3 items; endpoints whole, vertices of the graph (below n and 2^32); the label text
    (labelled) or a dict of text to text (attributed). `skip` (the snapshot routes): the endpoints only, by stored_whole
    (True and False refused, E-rc25-02; other values left to the binding); `n` None: not range-checked."""
    e = seq(e, f"{where} edge", "R21")
    if len(e) != 3:
        refuse("R21", "value", f"{where}: each edge must have 3 items")
    a, b = (stored_whole(x, f"{where}: an edge endpoint") if skip else whole(x, "edge endpoint", "R21", exact)
            for x in e[:2])
    if n is not None and not all(w is None or 0 <= w < n and w < U32 for w in (a, b)):
        refuse("R21", "rule", f"{where}: an edge endpoint is not a vertex of the graph")
    if skip:
        return e
    if attributed and not (edge_text and isinstance(e[2], str)):
        return a, b, _text_map(e[2], f"{where} edge attributes", mappings, "R21", exact)
    return a, b, text(e[2], f"{where} edge label", exact=exact)


def is_attributed(g):
    return "vertex_attributes" in g


def read_graphs(graphs, mappings=False, labelled_only=None, both_labelled=False, exact=False, check=False):
    """R15-R21 over the population (the one private copy, ARCH 2.6): labelled or attributed, not mixed (R17);
    `labelled_only`: the route's text when only labelled graphs are taken (load_result(path, graphs)).
    `check` (the mine family's checks, with `exact`): the same rules and refusals without the copy: a graph that is
    plainly valid (_exact_valid) is taken as it is; any other graph is read by read_graph, which refuses it as before."""
    out, kind = [], None
    for at, g in enumerate(seq(graphs, "graphs")):
        if not (check and exact and _exact_valid(g)):
            g = read_graph(g, at, mappings, both_labelled=both_labelled, exact=exact)
        if kind is None:
            kind = is_attributed(g)
        elif is_attributed(g) is not kind:
            refuse("R17", "value", f"graph {at}: graphs with 'vertex_labels' and with 'vertex_attributes' can't be mixed")
        if labelled_only and is_attributed(g):
            refuse("R17", "rule", labelled_only)
        out.append(g)
    return out


def _exact_valid(g):
    """True only for a graph that read_graph(g, exact=True) accepts unchanged in value: an exact dict of the graph keys
    (exact text), exact lists or tuples, exact text (UTF-8) and exact int endpoints of the graph's vertices. False for
    anything else, which read_graph then reads (and refuses, or copies)."""
    if type(g) is not dict or any(type(key) is not str or key not in GRAPH_KEYS for key in g):
        return False
    if "vertex_attributes" in g:
        vertices = g["vertex_attributes"]
        if "vertex_labels" in g or type(vertices) not in (list, tuple) or not all(map(_exact_map, vertices)):
            return False
    else:
        vertices = g.get("vertex_labels")
        if type(vertices) not in (list, tuple) or not _exact_texts(vertices):
            return False
    n = len(vertices)
    sources = g.get("vertex_sources", ())
    if not n or type(sources) not in (list, tuple) or sources and len(sources) != n or not _exact_texts(sources) or \
            "object_id" in g and not _exact_texts((g["object_id"],)):
        return False
    edges = g.get("edges", ())
    if type(edges) not in (list, tuple):
        return False
    labels = []
    for e in edges:
        if type(e) not in (list, tuple) or len(e) != 3 or type(e[0]) is not int or type(e[1]) is not int or \
                not (0 <= e[0] < n and 0 <= e[1] < n and e[0] < U32 and e[1] < U32):
            return False
        labels.append(e[2])
    return all(map(_exact_map, labels)) if "vertex_attributes" in g else _exact_texts(labels)


def _exact_texts(values):
    """Every value is exactly a str that can be written as UTF-8."""
    return all(type(v) is str for v in values) and _encodes("".join(values))


def _exact_map(v):
    """An exact dict of exact text to exact text (UTF-8)."""
    return type(v) is dict and _exact_texts(v) and _exact_texts(v.values())


def repeated_pair(edges):
    """THE pair rule (R22, R49): the first (min, max) pair of two edges between the same two different vertices (any
    labels, either direction), or None. An edge from a vertex to itself is not counted here (loop_free)."""
    seen = set()
    for a, b, _label in edges:
        if a == b:
            continue
        pair = (min(a, b), max(a, b))
        if pair in seen:
            return pair
        seen.add(pair)
    return None


def loop_free(edges):
    """THE loop rule (R49): no edge from a vertex to itself."""
    return all(a != b for a, b, _label in edges)


def simple(edges):
    """R49 (v1.5's saved-graph rule): loop-free, and no two edges between the same two vertices."""
    return loop_free(edges) and repeated_pair(edges) is None


def check_simple(g, where="graph"):
    """R22: no two edges between the same pair of vertices (any labels, either direction); an edge from a vertex to
    itself is left to the reader or the engine, as in v1.5."""
    pair = repeated_pair(g.get("edges", ()))
    if pair is not None:
        refuse("R22", "rule", f"duplicate edge between {pair[0]} and {pair[1]}: the contract is a SIMPLE graph. "
                              f"Encode bond order or multiplicity in the edge LABEL, never as a second edge \u2014 {where}")


# ---- labels of a graph under a scheme (A+: E23, E25, E26) ----
def label_from(attributes, names):
    """The engine's LabelFrom: one name gives the value; several give '<UTF-8 length>:<value>' each, in order. None
    when an attribute is missing."""
    if any(name not in attributes for name in names):
        return None
    if len(names) == 1:
        return attributes[names[0]]
    return "".join(_byte_len(attributes[x]) + ":" + attributes[x] for x in names)


def labelled(g, sch=None):
    """(labels, edges as sorted (min, max, label), sources, object_id) of a read graph; an attributed graph is resolved
    under `sch` (the engine's ApplyLabelScheme); None if it cannot be (no scheme given, or an attribute missing)."""
    if is_attributed(g):
        if sch is None:
            return None
        labels = [label_from(x, sch["vertex_attributes"]) for x in g["vertex_attributes"]]
        edges = [(a, b, label_from(x, sch["edge_attributes"]) if sch["edge_attributes"] else "")
                 for a, b, x in g.get("edges", ())]
        if None in labels or any(e[2] is None for e in edges):
            return None
    else:
        labels, edges = g["vertex_labels"], g.get("edges", ())
    edges = sorted(((min(a, b), max(a, b), label) for a, b, label in edges),
                   key=lambda e: (e[0], e[1], e[2].encode("utf-8")))
    return labels, edges, g.get("vertex_sources", []), g.get("object_id", "")


def graphs_digest(graphs, sch=None):
    """The run digest ('sgpminer-run-graphs-1') of read graphs; attributed graphs resolved under `sch` (A+ E25/E26;
    None: not established, as on the intent routes, E29); None if any graph cannot be resolved."""
    if len({is_attributed(g) for g in graphs}) > 1:
        return None                                 # a mixed population: not established
    h = hashlib.sha256(b"sgpminer-run-graphs-1\n")
    for g in graphs:
        read = labelled(g, sch)
        if read is None:
            return None
        labels, edges, sources, oid = read
        h.update(json.dumps([labels, [list(e) for e in edges], sources, oid], ensure_ascii=True,
                            separators=(",", ":")).encode("ascii") + b"\n")
    return h.hexdigest()


FALLBACK_METHOD = "fallback:as-supplied-serialization"
ADAPTER_METHOD = "adapter:"


def object_id_method(graphs, oid_scheme):
    """The object-id method of a save: adapter ids when every graph has an object_id (the scheme must not be empty),
    the fallback when none has (labelled graphs only)."""
    with_id = sum(1 for g in graphs if g.get("object_id"))
    if with_id and with_id != len(graphs):
        refuse("R46", "rule", "SaveResult: either every graph supplies an object_id or none does")
    if with_id and not oid_scheme:
        refuse("R46", "rule", "SaveResult: adapter object IDs require Config::object_id_scheme")
    if not with_id and any(is_attributed(g) for g in graphs):
        refuse("R46", "rule", "SaveResult: graphs without 'vertex_labels' need adapter object IDs (an object_id on every graph)")
    return ADAPTER_METHOD + oid_scheme if with_id else FALLBACK_METHOD


NUL_METHOD = ("SaveResult: object_id_scheme must not contain a NUL character (U+0000) with adapter object IDs; a saved "
              "file could not be loaded")


def loadable_method(method):
    """A save's object-id method must be one its loaders accept: both loaders refuse a NUL character in it (the engine
    receives it as a C string), so a save refuses it (R46) before anything is staged or written."""
    if "\x00" in method:
        refuse("R46", "rule", NUL_METHOD)


def object_ids(graphs, method, token, contract="GC1", hash_missing=False):
    """The object identities (fca.cpp ObjectStableIdFallback / ObjectStableIdAdapter) as a tuple; None where the
    fallback has no labels. A missing adapter object_id gives '' (v1.5's Python _object_ids, the save and rebind
    routes), or with `hash_missing` the id of the empty object_id (v1.5's compiled VerifyAgainstGraphs, load_result)."""
    out = []
    if method == FALLBACK_METHOD:
        prefix = "SGPOF1|contract=" + contract + "|scheme=" + _byte_len(token) + ":" + token + "|n="
        for g in graphs:
            read = labelled(g)
            if read is None:
                return None
            labels, edges = read[0], read[1]
            parts = [prefix, str(len(labels)), "|V:"] + [_byte_len(x) + ":" + x for x in labels] + ["|E:"]
            parts += sorted(("%d-%d:%s:%s;" % (a, b, _byte_len(x), x) for a, b, x in edges),
                            key=lambda s: s.encode("utf-8"))
            out.append("SGPO1F." + hashlib.sha256("".join(parts).encode("utf-8")).hexdigest())
        return tuple(out)
    pre = _byte_len(method[len(ADAPTER_METHOD):]) + ":" + method[len(ADAPTER_METHOD):]
    for g in graphs:
        oid = g.get("object_id", "")
        out.append("SGPO1A." + hashlib.sha256((pre + _byte_len(oid) + ":" + oid).encode("utf-8")).hexdigest()
                   if oid or hash_missing else "")
    return tuple(out)


def universe_id(ids, universe, n, support, method=None):
    """The object universe id; `method` (concept sets, fca.cpp FromRun) prefixes 'method=' + method."""
    parts = [] if method is None else ["method=", method, "\n"]
    parts.append("U:\n")
    parts += [s + "\n" for s in sorted(ids[x] for x in universe)]
    if SUPPORT_SPELLINGS.get(support) == "all-transactions":
        inside = set(universe)
        parts.append("S:\n")
        parts += [s + "\n" for s in sorted(ids[i] for i in range(n) if i not in inside)]
    return "SGPU1." + hashlib.sha256("".join(parts).encode("utf-8")).hexdigest()


# ---- results (R25-R35) ----
REQUIRED = {        # R26 (E47): the members each route kind's writer reads unconditionally
    "result": {"result": ("patterns", "arcs", "graph_patterns", "record"), "pattern": ("extent", "delta"),
               "graph_pattern": ("vertex_labels", "extent"), "record": ("objects", "final_threshold", "engine_version")},
    "concept": {"result": ("patterns", "arcs", "record"), "pattern": ("extent", "delta"),
                "graph_pattern": ("vertex_labels",), "record": ("objects", "final_threshold", "engine_version")},
    "streaming": {"result": ("patterns", "arcs", "graph_patterns", "record"), "pattern": ("extent", "delta"),
                  "graph_pattern": ("vertex_labels", "edges", "extent"),
                  "record": ("objects", "final_threshold", "engine_version", "input_graphs", "provenance",
                             "wall_seconds", "diagnostics")},
}


def need(holder, kind, part):
    """R26 (T-NEED): every member the route kind's writer reads is present (kind None: not checked)."""
    if kind is not None:
        for name in REQUIRED[kind][part]:
            if name not in holder:
                refuse("R26", "rule", "a result part is missing: '{}'".format(name if part == "result" else
                                                                             part + "." + name))


def result_dict(v, field="result", mappings=False):
    """R25: the result or its record: a dict (a mapping on the sgp_miner_api routes), copied (one level)."""
    return mapping(v, field, "R25", mappings)


class Universe:
    """R32 (D-8): the record's object universe against n graphs: `objects`; `members` (a set, or a range when the record
    lists none); `written` (the record's list in stored order, else the first `objects` graphs, as a tuple)."""

    def __init__(self, record, n):
        self.n = n
        self.objects = object_count(record["objects"], n) if "objects" in record else None
        listed = seq(record["object_universe"], "object_universe", "R32", ranges=True) \
            if record.get("object_universe") is not None else ()
        if not len(listed):                         # no list (or an empty one): the first `objects` graphs; 0 means none
            self.members = None if self.objects is None else range(self.objects)     # no count: not restricted
            self.written = None if self.objects is None else tuple(self.members)
        else:
            self.written = tuple(members(listed, n, "object_universe", "R32"))
            self.members = listed if type(listed) is range else set(self.written)
            if self.objects is not None and len(self.written) != self.objects:
                refuse("R32", "rule", "the record's object count does not match its object universe")


def read_record(record, n, mappings=False, names=True):
    """R32-R34 on a result's record: counts and text, the universe (R32), provenance (R33), measurements (R34); `names`
    False (fca.save, v1.5): a NUL in a provenance or diagnostics name is not refused. Returns (copy, Universe)."""
    record = result_dict(record, "record", mappings)
    for name in ("input_graphs", "final_threshold"):
        if name in record:
            record[name] = u64(record[name], name, "R32")
    if "engine_version" in record:
        record["engine_version"] = text(record["engine_version"], "engine_version", "R32")
    if "provenance" in record:
        record["provenance"] = provenance(mapping(record["provenance"], "provenance", "R33", mappings), exact=False,
                                          rule="R33", nul=names)
    if "wall_seconds" in record:
        record["wall_seconds"] = number(record["wall_seconds"], "wall_seconds")
    if "diagnostics" in record:
        record["diagnostics"] = {text(k, "diagnostics", "R34", nul=names): number(v, "diagnostics")
                                 for k, v in mapping(record["diagnostics"], "diagnostics", "R34", mappings).items()}
    u = Universe(record, n)
    if record.get("object_universe") is not None and u.written:
        record["object_universe"] = u.written
    return record, u


def number(v, field):
    """R34 (E19, D-12): a measurement, read as the binding's float conversion reads it (v1.5's rule): a float by its
    value; anything else only if its type has __float__ or __index__ (plain text and bytes have neither), converted
    once; a failure of the conversion is refused. Finite, and its '%.6f' text at most 63 bytes."""
    kind = type(v)
    x = float.__float__(v) if isinstance(v, float) else None     # a float subclass by its stored value
    if x is None and (hasattr(kind, "__float__") or hasattr(kind, "__index__")):
        try:
            x = float(v)
        except BaseException:                  # any failure, as v1.5's _as_double
            x = None
    if x is None:
        refuse("R34", "rule", "a measurement in the record (wall_seconds or a diagnostic) is not a number")
    if not math.isfinite(x) or len("%.6f" % x) > 63:
        refuse("R34", "rule", f"'{field}' must be a finite number that can be written in the file")
    return x


_INT = {int}


class Positions:
    """What an extent is checked against (extent's `u`, as a Universe gives it): `n` graphs; `members` None (any position)
    or a set or range."""
    __slots__ = ("n", "members")

    def __init__(self, n, members=None):
        self.n, self.members = n, members


def extent(xs, u, field="extent", skip=False, repeats=False):
    """R27 (E50, D-2): an extent: a list or tuple; whole members, positions of a graph, in the universe, each once.
    `skip` (the snapshot routes): True and False are refused (E-rc25-02), and a member that is not a
    whole number (stored_whole) is left to the binding; the rules apply to the others. `repeats` (the snapshot routes'
    graph-pattern extents, as v1.5): a repeated member is not refused."""
    items = seq(xs, field, "R27")
    if set(map(type, items)) <= _INT and (not items or 0 <= min(items) and max(items) < u.n) and \
            (u.members is None or all(map(u.members.__contains__, items))) and (repeats or len(set(items)) == len(items)):
        return items                                  # every rule holds (checked whole); a fault is named below
    out, seen = [], set()
    for x in items:
        w = stored_whole(x, "an object universe or extent member") if skip else whole(x, field, "R27")
        if w is None:
            continue
        if not 0 <= w < u.n:
            refuse("R27", "rule", f"a {field} has a member that is not a graph")
        if u.members is not None and w not in u.members:
            refuse("R27", "rule", f"a {field} has a member that is not in the object universe")
        if w in seen and not repeats:
            refuse("R27", "rule", f"a {field} names the same object more than once")
        seen.add(w)
        out.append(w)
    return out


IMPOSSIBLE_DELTA = "a pattern's delta is larger than the number of objects in its extent"
SELF_ARC = "an arc goes from a pattern to itself (a cover is between two different patterns)"


def possible_delta(delta, size):
    """THE delta rule (E-rc25-37, -38): Delta(c) = |Ext(c) minus Ext(d)| minimised over the direct descendants d, so it
    is at most |Ext(c)| (docs/ATTRIBUTION.md); True if `delta` does not exceed the extent's size `size`."""
    return delta <= size


BELOW_FINAL = "a pattern's delta is below the run's final threshold (a retained pattern's delta is at or above it)"


def retained_delta(delta, final_threshold):
    """THE retention rule: the engine keeps a pattern only if its delta is at or above the threshold in force
    (HardThresholdPruner::Accepts: delta >= threshold), and the final threshold is the one in force at the end, so every
    retained pattern has delta >= final_threshold (docs/MANUAL.md: "whose delta is at or above the final threshold").
    True if `delta` is retained under `final_threshold`."""
    return delta >= final_threshold


def cover(a, b):
    """THE cover rule (E-rc25-37): an arc (a strict cover) joins two different patterns; refused (R29) otherwise."""
    if a == b:
        refuse("R29", "rule", SELF_ARC)


NOT_A_COVER = "an arc does not go from a pattern to one whose extent is strictly inside its extent"
DELTA_ABOVE_COVER = "a pattern's delta is larger than the number of objects its extent has beyond a pattern it covers"


def cover_fault(general_size, specific_size, delta, contained):
    """THE arc predicate (E-rc25-42), the one decision of both branches of strict_covers: None if the arc (g, s) is a
    strict cover with Delta(g) within it, else the reason. Ext(s) strictly inside Ext(g) (docs/OUTPUTS.md): smaller, and
    `contained()` (asked only then) True when every member of Ext(s) is in Ext(g); and Delta(g) <= |Ext(g)| - |Ext(s)|
    (docs/ATTRIBUTION.md: a direct descendant d of g has Ext(s) within Ext(d), so |Ext(g) minus Ext(d)| <=
    |Ext(g)| - |Ext(s)|); `delta` None: not compared."""
    if specific_size >= general_size or not contained():
        return NOT_A_COVER
    if delta is not None and delta > general_size - specific_size:
        return DELTA_ABOVE_COVER
    return None


def strict_cover(general, specific, delta=None, inside=None):
    """THE arc rule on one arc: cover_fault on the two extents (whole members, each once); `delta`: Delta(g), or None
    (not compared); `inside`: set(specific) when the caller already has it. Refused (R29)."""
    def contained():
        s = set(specific) if inside is None else inside
        return len(s.intersection(general)) == len(s)
    why = cover_fault(len(general), len(specific), delta, contained)
    if why is not None:
        refuse("R29", "rule", why)


def strict_covers(extents, deltas, arcs):
    """strict_cover on every arc (g, s) whose two extents are known: `extents[i]` a sequence of whole members or None
    (not known: the arc is not judged), `deltas[i]` an int or None, `arcs` a sequence of pairs of positions (a position
    that is not a whole number in range is left to the rules that check it). The same predicate and the same refusal
    as strict_cover on each arc in the given order: the refusal is that of the FIRST arc, in that order, that fails.
    Few arcs (fewer than n/8) are judged one by one in that order. Otherwise the arcs are
    visited grouped by their general pattern g: one set of Ext(g) per distinct g, each Ext(s) looked up in it (cost: the
    sum of |Ext(g)| over the distinct g plus the sum of |Ext(s)| over the arcs, not |Ext(g)| per arc); the grouping
    keeps one array of n + 1 group bounds, one of the arc positions and one byte per arc."""
    n, m = len(extents), len(arcs)

    def known(a):
        g, s = a[0], a[1]
        return type(g) is int and type(s) is int and 0 <= g < n and 0 <= s < n \
            and extents[g] is not None and extents[s] is not None
    if 8 * m < n:
        for a in arcs:
            if known(a):
                strict_cover(extents[a[0]], extents[a[1]], deltas[a[0]])
        return
    bound, judged = array("q", bytes(8 * (n + 1))), bytearray(m)
    for i, a in enumerate(arcs):
        if known(a):
            judged[i] = 1
            bound[a[0]] += 1
    total = 0
    for g in range(n):                            # bound[g]: the end of g's group
        total += bound[g]
        bound[g] = total
    bound[n] = total
    order = array("q", bytes(8 * total))
    for i in range(m - 1, -1, -1):                # filled from the end: bound[g] becomes the start of g's group, and
        if judged[i]:                             # each group holds its arcs' positions in the given order
            g = arcs[i][0]
            bound[g] -= 1
            order[bound[g]] = i
    first = why = G = S = outer = None

    def contained():                              # one set of Ext(g) per group, made when first asked
        nonlocal outer
        if outer is None:
            outer = set(G)
        return outer.issuperset(S)
    for g in range(n):
        if bound[g] == bound[g + 1]:
            continue
        G, delta, outer = extents[g], deltas[g], None
        for k in range(bound[g], bound[g + 1]):
            i = order[k]
            if first is not None and i > first:  # a failing arc earlier in the given order decides
                break
            S = extents[arcs[i][1]]
            reason = cover_fault(len(G), len(S), delta, contained)
            if reason is None:
                continue
            first, why = i, reason
            break
    if why is not None:
        refuse("R29", "rule", why)


def intents_hold(extents, intents, pattern_extents):
    """THE intent rule of a concept set: every member j of a concept's intent is a pattern contained in every object of
    the concept's extent, so the stored extent of pattern j contains the concept's extent (the intent is the set of
    patterns common to the extent's objects; docs/MANUAL.md, intents). `extents[i]` and `intents[i]`: concept i's extent
    and intent (pattern positions below len(pattern_extents)). True if every pair holds. Visited grouped by the pattern:
    one set of a pattern's extent at a time (cost: the sum of |Ext(j)| over the distinct j plus the sum of |Ext(i)| over
    the pairs); the grouping keeps one array of p + 1 group bounds and one of the concept positions per pair."""
    p = len(pattern_extents)
    bound = array("q", bytes(8 * (p + 1)))
    for intent in intents:
        for j in intent:
            bound[j] += 1
    total = 0
    for j in range(p):                            # bound[j]: the end of j's group
        total += bound[j]
        bound[j] = total
    bound[p] = total
    order = array("q", bytes(8 * total))
    for i in range(len(intents) - 1, -1, -1):
        for j in intents[i]:
            bound[j] -= 1
            order[bound[j]] = i
    for j in range(p):
        if bound[j] == bound[j + 1]:
            continue
        inside = set(pattern_extents[j])
        for k in range(bound[j], bound[j + 1]):
            if not inside.issuperset(extents[order[k]]):
                return False
    return True


def recorded_selection_agrees(objects, listed, support, universe, universe_support):
    """THE result-file universe rule (E-rc25-43(a)), R48's predicate on a saved file: the recorded support universe is
    the universe's; a recorded selection (a non-empty object_universe list, else objects other than 0) equals the
    universe (sorted); objects 0 with an empty list records no selection (the compiled writers record the save call's
    own settings) and is not compared. True if it agrees."""
    if support != universe_support:
        return False
    if listed:
        return sorted(listed) == sorted(universe)
    if objects:
        return len(universe) == objects and sorted(universe) == list(range(objects))
    return True


def pattern(p, u, kind=None, mappings=False):
    """R26-R28 for one pattern: its extent and its delta (below 2^64, and at most the extent's size: possible_delta)."""
    p = mapping(p, "pattern", "R25", mappings)
    need(p, kind, "pattern")
    if "extent" in p:
        p["extent"] = extent(p["extent"], u, "pattern's extent")
    if "delta" in p:
        p["delta"] = u64(p["delta"], "delta", "R28")
        if "extent" in p and not possible_delta(p["delta"], len(p["extent"])):
            refuse("R28", "rule", IMPOSSIBLE_DELTA)
    return p


def arc(a, count=None, skip=False):
    """R29: an arc: a pair of pattern positions (below the pattern count when it is known). `skip` (the snapshot routes):
    the positions by stored_whole (True and False refused, E-rc25-02; other values left to the binding), and only when
    the pattern count is known."""
    a = seq(a, "arc", "R29")
    if len(a) != 2:
        refuse("R29", "rule", "an arc must have exactly 2 items")
    if skip and count is None:
        return a
    pair = tuple(stored_whole(x, "an arc member") if skip else whole(x, "arc", "R29") for x in a)
    if not all(w is None or 0 <= w < (U64 if count is None else count) for w in pair):
        refuse("R29", "rule", "an arc refers to a pattern that is not in the result")
    if not skip:                                       # the saves and build_document (E-rc25-37); the snapshot routes
        cover(*pair)                                   # (skip) are not registered for it
    return pair


class Hosts:
    """The given graphs as R31 reads them: per host graph its labels (resolved under `sch` for attributed graphs, A+
    E23; None when they cannot be), its sources and its edge map, each built once, on first use."""

    def __init__(self, graphs, sch=None):
        self.graphs, self.sch, self._edges, self._labels = graphs, sch, {}, {}

    def labels(self, w):
        if w not in self._labels:
            read = labelled(self.graphs[w], self.sch)
            self._labels[w] = read[0] if read is not None else None
        return self._labels[w]

    def edges(self, w):
        if w not in self._edges:
            g = self.graphs[w]
            read = labelled(g, self.sch) if is_attributed(g) else None
            pairs = read[1] if read is not None else g.get("edges", ())
            self._edges[w] = {(min(a, b), max(a, b)): x for a, b, x in pairs}
        return self._edges[w]


_NO_EDGE = object()
OCCURRENCE_PAIR = "an occurrence must have exactly 2 items"


def check_row(row, hosts, pat=None, mappings=False, skip=False):
    """R31 (D-10): one occurrence row: a pair (graph, host vertices) or a dict with exactly 'graph', 'host_vertex',
    'host_source'; the graph below n; host vertices whole, below its vertex count, its source count and 2^32; a dict
    row's host sources equal the graph's at those vertices. With `pat` = (labels, edges) of the pattern: one-to-one and
    an embedding (labels where the host's are known, and edges). Returns the pair (graph, tuple of host vertices).
    `skip` (the snapshot routes; a pair): the positions by stored_whole (True and False refused, E-rc25-02; other values
    left to the binding, and a graph so left is not read), the vertex count as the binding reads it (vertex_labels)."""
    G = hosts.graphs
    if isinstance(row, dict) or (mappings and isinstance(row, Mapping)):
        row = dict(row)
        if set(row) != {"graph", "host_vertex", "host_source"}:
            refuse("R31", "rule", "an occurrence row must be a pair or a dict with exactly the keys 'graph', "
                                  "'host_vertex' and 'host_source'")
        w, hv = row["graph"], row["host_vertex"]
    elif isinstance(row, (list, tuple)):
        if len(row) != 2:
            refuse("R31", "rule", OCCURRENCE_PAIR)
        w, hv = row
    else:
        refuse("R31", "rule", "an occurrence row must be a pair or a dict")
    def read(x, field):
        return stored_whole(x, "an occurrence position") if skip else whole(x, field, "R31")
    w = read(w, "occurrence graph")
    if w is None:
        return None
    hv = tuple(read(v, "occurrence host vertex") for v in seq(hv, "host_vertex", "R31"))
    if not 0 <= w < len(G):
        refuse("R31", "rule", "an occurrence refers to a graph that is not given")
    g = G[w]
    size = len(g.get("vertex_labels", ()) if skip else g["vertex_attributes"] if is_attributed(g) else g["vertex_labels"])
    sources = g.get("vertex_sources") or []
    if any(v is not None and not (0 <= v < size and v < U32 and (not sources or v < len(sources))) for v in hv):
        refuse("R31", "rule", "an occurrence maps to a vertex that is not in its graph")
    if skip:
        return w, hv
    if type(row) is dict:
        given = [text(x, "host_source", "R31") for x in seq(row["host_source"], "host_source", "R31")]
        if given != ([sources[v] for v in hv] if sources else []):
            refuse("R31", "rule", "an occurrence's host sources are not its graph's vertex sources at its host vertices")
    if pat is not None:
        p_labels, p_edges = pat
        if len(hv) != len(p_labels) or len(set(hv)) != len(hv):
            refuse("R31", "rule", "an occurrence does not map each pattern vertex to its own vertex of the graph")
        labels = hosts.labels(w)
        if labels is not None and any(labels[v] != p_labels[x] for x, v in enumerate(hv)):
            refuse("R31", "rule", "an occurrence does not map the pattern's labels and edges onto its graph")
        pairs = hosts.edges(w)
        for a, b, x in p_edges:
            found = pairs.get((min(hv[a], hv[b]), max(hv[a], hv[b])), _NO_EDGE) if max(a, b) < len(hv) else _NO_EDGE
            if found is _NO_EDGE or (labels is not None and found != x):
                refuse("R31", "rule", "an occurrence does not map the pattern's labels and edges onto its graph")
    return w, hv


def graph_pattern(d, u, hosts=None, kind=None, mappings=False, save=True):
    """R26, R27, R30 and (with `hosts`) R31 for one graph pattern: id and canonical text; labels text; edges in range
    (below the label count and 2^32), labels text; sources text (save routes); extent (R27); occurrence rows (R31,
    replaced by their pairs). `hosts` None (D-10, E-rc25-10: fca.save, whose rows only a loaded result's R49 recheck
    reads, without the embedding): rows are not read."""
    d = mapping(d, "graph pattern", "R25", mappings)
    need(d, kind, "graph_pattern")
    for key in ("id", "canonical"):
        if key in d:
            d[key] = text(d[key], f"graph pattern {key}", "R30")
    labels = None
    if "vertex_labels" in d:
        labels = d["vertex_labels"] = [text(x, "graph pattern vertex label", "R30")
                                       for x in seq(d["vertex_labels"], "graph pattern vertex_labels", "R30")]
    if "edges" in d:
        n = len(labels) if labels is not None else U32
        d["edges"] = [edge(e, n, "graph pattern") for e in seq(d["edges"], "graph pattern edges", "R30")]
    if save and "vertex_sources" in d:
        d["vertex_sources"] = [text(x, "graph pattern vertex source", "R30")
                               for x in seq(d["vertex_sources"], "graph pattern vertex_sources", "R30")]
    if "extent" in d:
        d["extent"] = extent(d["extent"], u, "graph pattern's extent")
    if "occurrences" in d and hosts is not None:
        pat = (labels, d.get("edges", ())) if labels is not None else None
        d["occurrences"] = [check_row(r, hosts, pat, mappings) for r in seq(d["occurrences"], "occurrences", "R31")]
    return d


# ---- identities and run reuse (R42-R48) ----
HEX = frozenset("0123456789abcdef")
BAD_ID = "the result's graph identity is not valid"
NOT_RUN = "the graphs given are not the run's graphs: they do not match the result's graph identity"
NOT_RUN_COUNT = "the graphs given are not the run's graphs: their number differs from the result's input graph count"
NOT_RUN_SETTING = "a setting differs from the run's setting: '{}'"
ATT_NOID = ("a result of attributed (or mixed) graphs without record['input_graphs_sha256'] cannot be tied to the "
            "run's graphs; nothing was written")


def _encodes(s):
    try:
        s.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def _hex(s, length):
    return len(s) == length and set(s) <= HEX


def token_ok(t):
    """R42: 'raw', or a valid scheme name other than 'raw', '~' and 12 lowercase hexadecimal digits."""
    if type(t) is not str:
        return False
    name, sep, digest = t.rpartition("~")
    return t == "raw" or (sep == "~" and name != "raw" and _scheme_name_ok(name) and _hex(digest, 12))


def pattern_id(token, canonical):
    """R45 (D16): THE pattern-id derivation, 'SGP1.' + token + '.' + SHA-256 of the canonical text."""
    return "SGP1." + token + "." + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def extent_id(ids, extent):
    """THE extent id (SGPE1) of the objects `extent` (positions into the object ids `ids`)."""
    return "SGPE1." + hashlib.sha256("".join(s + "\n" for s in sorted(ids[x] for x in extent)).encode("utf-8")).hexdigest()


def description_id(token, pids):
    """THE description id (SGPD1, contract GC1) of a description given by its pattern ids `pids`."""
    h = hashlib.sha256(("GC1\n" + token + "\n").encode("utf-8"))
    for pid in sorted(pids):
        h.update((pid + "\n").encode("utf-8"))
    return "SGPD1." + h.hexdigest()


def instance_id(description, declaration, universe_id, extent):
    """THE instance id (SGPI1) from the description id, the universe declaration, the object-universe id and the extent
    id."""
    return "SGPI1." + hashlib.sha256((description + "\n" + declaration + "\n" + universe_id + "\n" + extent).encode(
        "utf-8")).hexdigest()


def pattern_id_token(pid):
    """R42: the token of a well-formed pattern id ('SGP1.' + token + '.' + 64 hexadecimal digits), else None."""
    if type(pid) is not str or not pid.startswith("SGP1."):
        return None
    token, sep, digest = pid[5:].rpartition(".")
    return token if sep == "." and _hex(digest, 64) and token_ok(token) else None


def stable_id_ok(s, prefix):
    return type(s) is str and s.startswith(prefix) and _hex(s[len(prefix):], 64)


def adapter_method_ok(m):
    return (type(m) is str and _encodes(m) and m.startswith(ADAPTER_METHOD) and len(m) > len(ADAPTER_METHOD)
            and "\x00" not in m)


def ic_ok(method, oid_scheme):
    """R44 (E17): an 'adapter:' method's suffix is the stored object_id_scheme."""
    return not adapter_method_ok(method) or type(oid_scheme) is not str or method[len(ADAPTER_METHOD):] == oid_scheme


def _run_scheme_parts(v):
    """(name, V, E) of a stored or given scheme, text by its text (E absent counts as ()), or None if it cannot be read."""
    if not isinstance(v, dict) or not isinstance(v.get("name"), str):
        return None
    parts = [str(v["name"])]
    for key in ("vertex_attributes", "edge_attributes"):
        item = v.get(key, () if key == "edge_attributes" else None)
        if type(item) not in (list, tuple) or not all(isinstance(x, str) for x in item):
            return None
        parts.append(tuple(map(str, item)))
    return tuple(parts)


class Identity:
    """R42 (rule V): the stored identities of a result, each checked for form when present (T-BAD-ID); absent means not
    verified. Attributes: digest, record_token, ids, method, run_token, pattern_tokens (absent: None)."""

    def __init__(self, result, n):
        record = result.get("record") if isinstance(result.get("record"), dict) else {}
        effective = record.get("effective_config") if isinstance(record.get("effective_config"), dict) else {}
        self.digest = record.get("input_graphs_sha256")
        self.record_token = record.get("label_scheme_token")
        self.ids, self.method = result.get("object_stable_ids"), result.get("object_id_method")
        self.run_token, self.pattern_tokens = None, []
        ok = self.digest is None or (type(self.digest) is str and _hex(self.digest, 64))
        ok = ok and (self.record_token is None or (token_ok(self.record_token) and _encodes(self.record_token)))
        if (self.ids is None) != (self.method is None):
            ok = False
        elif self.method is not None:
            prefix = None
            if self.method == FALLBACK_METHOD and self.record_token is not None:
                prefix = "SGPO1F."
            elif adapter_method_ok(self.method) and ic_ok(self.method, effective.get("object_id_scheme")):
                prefix = "SGPO1A."
            ok = ok and prefix is not None and isinstance(self.ids, (list, tuple)) and len(self.ids) == n and \
                all(stable_id_ok(x, prefix) for x in self.ids)
            if ok:
                self.ids = tuple(self.ids)
        run = effective.get("label_scheme")
        if isinstance(run, dict) and "token" in run:
            parts, self.run_token = _run_scheme_parts(run), run["token"]
            ok = ok and parts is not None and token_ok(self.run_token) and _encodes(self.run_token) and \
                self.run_token == scheme_token({"name": parts[0], "vertex_attributes": parts[1],
                                                "edge_attributes": parts[2]})
        table = result.get("graph_patterns", ())
        for d in table if isinstance(table, (list, tuple)) else ():
            if isinstance(d, dict) and "id" in d:
                t = pattern_id_token(d["id"])
                ok = ok and t is not None
                self.pattern_tokens.append(t)
        if not ok:
            refuse("R42", "rule", BAD_ID)


_NO_IDS = object()


def check_tokens(ident, token):
    """R43 (rule T, E1): every stored label-scheme token equals the request's token."""
    for stored in [ident.record_token, ident.run_token] + ident.pattern_tokens:
        if stored is not None:
            require(stored == token, "R43", NOT_RUN_SETTING.format("label_scheme"))


def check_run(graphs, result, sch=None, ms=False, method=None, ids=_NO_IDS, ident=None):
    """R46: the graphs given are the run's: their number, then the stored digest (attributed graphs resolved under
    `sch` on the memory-saving routes, A+ E26), then the stored object ids. `ms` (the memory-saving routes, E28 and its
    extension, T-ATT-NOID): an attributed or mixed population needs the digest. `method` (the saves): the request's
    object-id method, which must be the stored one. `ids` (the saves): the request's object ids, already computed with
    `method`, the request's token (= the stored token, R43) and GC1, compared instead of computed again. `ident` (the
    saves): the request's Identity of this result (R42, made once per request). Returns the checked Identity, or None
    without a record."""
    record = result.get("record")
    if record is None:
        return None
    if not isinstance(record, dict):
        refuse("R46", "rule", NOT_RUN_SETTING.format("record"))
    n = len(graphs)
    if "input_graphs" in record:
        require(whole(record["input_graphs"], "input_graphs", "R46") == n, "R46", NOT_RUN_COUNT)
    ident = Identity(result, n) if ident is None else ident
    if ident.digest is not None:
        require(graphs_digest(graphs, sch if ms else None) == ident.digest, "R46", NOT_RUN)
    elif ms and any(is_attributed(g) for g in graphs):
        refuse("R46", "rule", ATT_NOID)
    if ident.method is not None and (ident.digest is None or method is not None):
        if method is not None:
            require(ident.method == method, "R46", NOT_RUN)
        computed = object_ids(graphs, ident.method, ident.record_token or "") if ids is _NO_IDS else ids
        require(None if computed is None else computed == ident.ids, "R46", NOT_RUN)
    return ident


def given_value(settings, name, n=None):
    """R47: the value a route uses for a compared setting, normalised as a run's record shows it (D-6: spellings by
    meaning). label_scheme: (name, V, E). A value of a type RULES does not read (left to the engine by the routes that
    reuse a run) is None, which never equals the run's."""
    v = settings.get(name, DEFAULTS[name])
    if name == "label_scheme":
        return ("raw", ("label",), ("label",)) if v is None else _run_scheme_parts(v)
    if name in SPELLINGS:
        return SPELLINGS[name].get(v) if isinstance(v, str) else None
    if name in COUNTS:
        return v if isinstance(v, int) else None
    if name == "object_id_scheme":
        return v or ""
    return v


def run_value(effective, name):
    """R47 (E15): the run's value from record['effective_config'], normalised; None if absent or unreadable."""
    v = effective.get(name)
    if name in ("min_support", "delta_threshold", "max_pattern_number"):
        return v if type(v) is int else None
    if name == "max_graph_size":               # stored as text; a scalar is never iterated
        s = v[1:] if type(v) is str and v.startswith("-") else v
        return int(v) if type(s) is str and s.isascii() and s.isdigit() and len(s) <= 19 else None
    if name in ("adjust_threshold", "include_single_vertex"):
        return v if type(v) is bool else None
    if name in SPELLINGS:
        return SPELLINGS[name].get(v) if type(v) is str else None
    if name == "object_id_scheme":
        return v if type(v) is str else None
    if name == "label_scheme":
        return _run_scheme_parts(v)
    return None


def check_settings(settings, record, names):
    """R47 (E15, E16, O4, D-6): the compared settings equal the run's. effective_config absent: not compared; present
    but not a dict, or a compared setting missing or unreadable: refused (UNKNOWN); different: refused."""
    effective = record.get("effective_config")
    if effective is None:
        return
    if not isinstance(effective, dict):
        refuse("R47", "rule", NOT_RUN_SETTING.format("effective_config"))
    for name in names:
        run = run_value(effective, name)
        require(None if run is None else run == given_value(settings, name), "R47", NOT_RUN_SETTING.format(name))


UNREADABLE = ("unreadable",)        # a given selection RULES does not read: never equal to the run's (a sorted list)


def selection_used(settings, n, rebind):
    """R48 (E35, E8, D-7): the selection a route compares: rebind, the selection the engine will use (given, or all
    graphs); a save, only a given one (None when neither objects nor object_universe is given)."""
    u = settings.get("object_universe")
    if u is not None:
        return sorted(u) if type(u) is range or all(isinstance(x, int) for x in u) else UNREADABLE
    if "objects" not in settings and not rebind:
        return None
    objects = settings.get("objects", 0)
    return list(range(objects or n)) if isinstance(objects, int) else UNREADABLE


def check_selection(settings, universe, n, rebind):
    """R48: the selection used equals the run's (`universe`: the record's Universe, R32)."""
    given = selection_used(settings, n, rebind)
    if given is not None:
        run = sorted(universe.written) if universe.written is not None else None
        require(None if run is None else given == run, "R48", NOT_RUN_SETTING.format("objects' or 'object_universe"))


# ---- R49: saved patterns rechecked against the given graphs ----
NOT_SAVED = "the supplied graphs do not match the saved result"


def recheck(graphs, patterns, universe, containment, record=False, source=None):
    """R49 (CAP-RECHK): each saved graph pattern (as read by `graph_pattern` with `hosts`, so its rows are checked by
    R31) must still occur in exactly its saved extent among the universe's graphs. `containment(patterns, hosts)` is the
    one compiled containment pass (fca_concept_incidence): a row per host, a 0/1 cell per pattern.
    `record` (load_result): returns the exact key of these inputs (_exact_key) once the check has passed.
    `source` (a save): the caller's result object; the containment pass and its comparison are skipped ONLY if a load
    recorded, for that very object (and its graph_patterns list), the passed check of exactly these inputs with this
    same containment function (_skip); the reads above it always run."""
    if not patterns:
        return None
    reads = [labelled(g) for g in graphs]
    if None in reads:
        refuse("R49", "rule", NOT_SAVED)
    for g in graphs:
        check_simple(g)
    hosts = [{"vertex_labels": reads[i][0], "edges": [list(e) for e in reads[i][1]]} for i in universe]
    pats = [[{"vertex_labels": d["vertex_labels"], "edges": [list(e) for e in d.get("edges", ())]}] for d in patterns]
    if source is not None and _skip(source, containment, hosts, pats, universe, patterns):
        return None
    key = _exact_key(containment, hosts, pats, universe, patterns) if record else None
    rows = containment(pats, hosts)
    require(type(rows) is list and len(rows) == len(hosts) and
            all(type(r) is list and len(r) == len(pats) and all(c in (0, 1) and type(c) is int for c in r)
                for r in rows), "R49", NOT_SAVED)
    for k, d in enumerate(patterns):
        require(sorted(universe[h] for h in range(len(hosts)) if rows[h][k]) == sorted(d.get("extent", ())), "R49",
                NOT_SAVED)
    return key


# R49 at the save of a loaded result: the load's passed check, remembered for the loaded object only. The key is a
# SHA-256 over everything the check reads (the universe, each host's labels and edges, each pattern's labels, edges
# and extent, by type-exact repr) with the containment function itself, so any change to what the check would read
# (in place, by replacement, other graphs, another containment function) makes the save run the check as before.
_VERIFIED = []                                        # (id(result), id(result["graph_patterns"]), key), newest last
_VERIFIED_MAX = 8


def _exact_key(containment, hosts, pats, universe, patterns):
    """(containment, counts, SHA-256) of the check's inputs; None if it cannot be made (the check then runs)."""
    try:
        h = hashlib.sha256(repr(tuple(universe)).encode("utf-8", "backslashreplace") + b"\nH\n")
        for x in hosts:
            h.update(repr((tuple(x["vertex_labels"]), tuple(map(tuple, x["edges"])))).encode(
                "utf-8", "backslashreplace") + b"\n")
        h.update(b"P\n")
        for p, d in zip(pats, patterns):
            h.update(repr((tuple(p[0]["vertex_labels"]), tuple(map(tuple, p[0]["edges"])),
                           tuple(d.get("extent", ())))).encode("utf-8", "backslashreplace") + b"\n")
        return containment, len(universe), len(hosts), len(pats), h.digest()
    except Exception:
        return None


def remember(result, key):
    """load_result: records the passed check's key for the returned result object (at most _VERIFIED_MAX loads)."""
    if key is None or type(result) is not dict:
        return
    entry = (id(result), id(result.get("graph_patterns")), key)
    _VERIFIED[:] = [e for e in _VERIFIED if e[0] != entry[0]][-(_VERIFIED_MAX - 1):] + [entry]


def _skip(source, containment, hosts, pats, universe, patterns):
    """True only if a load recorded, for this very result object and its graph_patterns list, the key that these
    inputs and this containment function give now."""
    if type(source) is not dict:
        return False
    ids = (id(source), id(source.get("graph_patterns")))
    found = [e[2] for e in _VERIFIED if (e[0], e[1]) == ids]
    if not found:
        return False
    now = _exact_key(containment, hosts, pats, universe, patterns)
    return now is not None and any(k[0] is now[0] and k[1:] == now[1:] for k in found)
