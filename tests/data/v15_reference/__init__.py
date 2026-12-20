# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""SGP-Miner — Python interface to the SGP-Miner C++ engine.

Thin layer only: all mining runs in the compiled C++ engine.
Scientific basis: Delta-stable closed graph patterns (Buzmakov, Kuznetsov, Napoli).

Graphs are plain dicts:
  labelled:   {"vertex_labels": ["C", "N", ...], "edges": [(0, 1, "1"), ...]}
  attributed: {"vertex_attributes": [{"element": "C", ...}, ...], "edges": [(0, 1, {"order": "1"}), ...]}
Attributed graphs are turned into labels by a label scheme:
  {"name": "element-aromatic", "vertex_attributes": ["element", "aromatic"], "edge_attributes": ["order"]}
"""
import functools
import inspect

from ._sgpminer import (Error, TieUnresolvedError, ResourceError, ENGINE_VERSION)
from ._sgpminer import label_scheme_token as _label_scheme_token
from ._sgpminer import read_graph_file as _read_graph_file
from ._sgpminer import pattern_id as _pattern_id, canonical_serialization as _canonical_serialization
from ._sgpminer import contains_pattern as _contains_pattern, find_occurrences as _find_occurrences
from ._sgpminer import load_result as _load_result, maximal_elements as _maximal_elements
from ._sgpminer import enumerate_frequent as _enumerate_frequent
from ._sgpminer import compute_intents as _compute_intents
from . import _sgpminer
from ._sgpminer import mine as _mine

__all__ = ["Miner", "mine", "compute_intents", "contains_pattern", "find_occurrences", "maximal_elements", "enumerate_frequent",
           "save_result", "load_result", "read_graph_file", "pattern_id", "canonical_serialization", "label_scheme_token",
           "Error", "TieUnresolvedError", "ResourceError", "fca", "orchestration", "ENGINE_VERSION", "RAW_LABEL_SCHEME"]

RAW_LABEL_SCHEME = {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}


def _tve_counts(data):
    """Counts graphs, and each graph's vertex and edge records, as the native .tve reader reads them."""
    graphs = []
    lines = data.split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    for line in lines:
        if line.endswith(b"\r"):
            line = line[:-1]
        parts = line.split()
        kind = parts[0] if parts else b""
        if kind == b"t":
            graphs.append([0, 0])
        elif kind == b"v" and graphs:
            graphs[-1][0] += 1
        elif kind == b"e" and graphs:
            graphs[-1][1] += 1
    return graphs


def read_graph_file(*args, **kwargs):
    """read_graph_file(path) -> list of {'vertex_labels', 'edges'}

    The file is read once. The native reader gets a private copy of exactly those bytes, and its result is compared
    with the record counts in the bytes, so a read that stops early is refused instead of giving a shorter
    population."""
    if kwargs or len(args) != 1 or not isinstance(args[0], str) or "\x00" in args[0]:
        return _read_graph_file(*args, **kwargs)        # the binding gives its own error, unchanged
    path = args[0]
    import os
    import tempfile
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except (OSError, ValueError):
        raise Error("cannot open " + path) from None
    return _read_tve_bytes(data)


def _read_tve_bytes(data):
    """The native reader on a private copy of exactly these bytes. The record counts are compared inside the private-copy
    call, so a short read is the error on which a cleanup problem is noted."""
    from .fca import _with_private_copy
    counts = _tve_counts(data)

    def read(copy):
        result = _read_graph_file(copy)
        if len(counts) != len(result) or any(
                c[0] != len(g["vertex_labels"]) or c[1] != len(g["edges"]) for c, g in zip(counts, result)):
            raise Error("the graph file could not be read completely")
        return result
    return _with_private_copy(data, "sgp_tve_", "input.tve", read)


read_graph_file.__signature__ = inspect.Signature([inspect.Parameter("path", inspect.Parameter.POSITIONAL_ONLY)])

_DEFAULTS = dict(objects=0, min_support=20, delta_threshold=5, max_pattern_number=10000, adjust_threshold=True,
                 max_graph_size=-1, include_single_vertex=True, support_universe="scientific", tie_rule="fail",
                 label_scheme=None, occurrences=False, provenance=None, object_id_scheme=None,
                 object_universe=None)


def _exact_names(f):
    """Refuses a name given in the call that is not exactly a str, before any name is looked up or anything is read."""
    @functools.wraps(f)
    def outer(*args, **kwargs):
        for name in kwargs:
            if type(name) is not str:
                raise TypeError("a setting or argument name is not an ordinary text string")
        return f(*args, **kwargs)
    outer.__signature__ = inspect.signature(f)
    return outer


_GRAPH_KEYS = frozenset(("vertex_labels", "edges", "vertex_attributes", "vertex_sources", "object_id", "id", "metadata"))
_SCHEME_KEYS = frozenset(("name", "vertex_attributes", "edge_attributes", "token", "definition"))
_OPTIONAL = ("label_scheme", "provenance", "object_id_scheme", "object_universe")


def _sequence(value):
    return type(value) is list or type(value) is tuple


def _text_list(value):
    if not _sequence(value):
        return False
    for item in value:
        if type(item) is not str:
            return False
    return True


def _text_keys(value):
    if type(value) is not dict:
        return False
    for key in value:
        if type(key) is not str:
            return False
    return True


def _text_map(value):
    if not _text_keys(value):
        return False
    for item in value.values():
        if type(item) is not str:
            return False
    return True


_CAP_NOT_BOOL = "'max_pattern_number' must be a whole number, not True or False"


def _refuse_bool_cap(config):
    """True and False are not pattern caps (the engine would read them as 1 and 0), so they are refused, with fixed
    text, on every route that takes the settings."""
    if type(config) is dict and type(config.get("max_pattern_number")) is bool:
        raise TypeError(_CAP_NOT_BOOL)


_EMPTY_SELECTION = "the object selection is empty; give at least one object, or leave it out to use all graphs"
_REPEATED_SELECTION = "the object selection names the same object more than once"


def _empty_selection(value):
    """True if `value` is an explicitly empty object selection: an empty list, tuple or range, or an empty subclass of a
    list or tuple (by its stored items). None (left out) and anything else are not; other types are refused elsewhere."""
    kind = type(value)
    if kind is range:
        return not value                                                # no length computed: a range may be very long
    if issubclass(kind, list):
        return not list.__len__(value)
    if issubclass(kind, tuple):
        return not tuple.__len__(value)
    return False


def _refuse_empty_selection(config, fail=None):
    """Refuses an explicitly empty object_universe in the settings `config` (an exact dict). Left out, None, the defaults
    and objects=0 keep their meaning: all graphs."""
    if type(config) is dict and _empty_selection(dict.get(config, "object_universe")):
        raise (fail or Error)(_EMPTY_SELECTION)


def _check_min_support(value):
    if type(value) is not int:
        raise TypeError("'min_support' must be an ordinary whole number")
    if not 1 <= value < 2 ** 64:
        raise ValueError("'min_support' must be from 1 to 18446744073709551615")


# The four counts the binding reads as unsigned 64-bit values without an overflow check (a negative value would wrap).
# Outside mining they are checked here, with the limits mining uses; values that are not whole numbers are left to the
# binding, which refuses them as before.
_RANGE_TEXT = (("objects", 0, "'objects' must be from 0 to 18446744073709551615"),
               ("min_support", 1, "'min_support' must be from 1 to 18446744073709551615"),
               ("delta_threshold", 0, "'delta_threshold' must be from 0 to 18446744073709551615"),
               ("max_pattern_number", 0, "'max_pattern_number' must be from 0 to 18446744073709551615"))


def _check_ranges(config, negatives=True):
    """Refuses a whole-number count outside the engine's range, and min_support 0. With negatives=False, a negative value
    is left to the caller's own later refusal (the memory-saving writer refuses it when it writes)."""
    if type(config) is not dict:
        return
    for name, low, message in _RANGE_TEXT:
        if name not in config:
            continue
        w = _whole(config[name])
        if w is None or (w < 0 and not negatives):
            continue
        if not low <= w < 2 ** 64:
            raise ValueError(message)


def _scheme_name_ok(name):
    """The engine's rule for a label scheme name, on exact text: not empty; ASCII letters, digits, '_' or '-' only."""
    if not len(name):
        return False
    for ch in name:
        if not (("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("0" <= ch <= "9") or ch == "_" or ch == "-"):
            return False
    return True


def _check_spellings(config):
    """support_universe and tie_rule must be text (str or a subclass, whose stored text the engine reads). Anything else
    is refused here, before the binding would display it."""
    if type(config) is not dict:
        return
    for name in ("support_universe", "tie_rule"):
        if name in config and not issubclass(type(config[name]), str):
            raise TypeError(f"'{name}' must be text")


def _check_graph(graph, at, attributed):
    """Checks one graph, whose keys are already known to be ordinary text."""
    for key in graph:
        if key not in _GRAPH_KEYS:
            raise TypeError(f"graph {at}: a key is not one of the graph keys")
    if attributed:
        if "vertex_labels" in graph:
            raise TypeError(f"graph {at}: give 'vertex_labels' or 'vertex_attributes', not both")
        vertices = graph["vertex_attributes"]
        if not _sequence(vertices):
            raise TypeError(f"graph {at}: 'vertex_attributes' must be an ordinary list or tuple")
        for item in vertices:
            if not _text_map(item):
                raise TypeError(f"graph {at}: 'vertex_attributes' must hold ordinary dicts of text to text")
    else:
        if "vertex_labels" not in graph:
            raise KeyError(f"graph {at}: the key 'vertex_labels' is missing")
        vertices = graph["vertex_labels"]
        if not _text_list(vertices):
            raise TypeError(f"graph {at}: 'vertex_labels' must be an ordinary list or tuple of ordinary text")
    if "vertex_sources" in graph and not _text_list(graph["vertex_sources"]):
        raise TypeError(f"graph {at}: 'vertex_sources' must be an ordinary list or tuple of ordinary text")
    if "object_id" in graph and type(graph["object_id"]) is not str:
        raise TypeError(f"graph {at}: 'object_id' must be ordinary text")
    if "edges" not in graph:
        return
    edges = graph["edges"]
    if not _sequence(edges):
        raise TypeError(f"graph {at}: 'edges' must be an ordinary list or tuple")
    n = len(vertices)
    for edge in edges:
        if not _sequence(edge):
            raise TypeError(f"graph {at}: each edge must be an ordinary list or tuple")
        if len(edge) != 3:
            raise ValueError(f"graph {at}: each edge must have 3 items")
        a, b, label = edge
        if type(a) is not int or type(b) is not int:
            raise TypeError(f"graph {at}: edge endpoints must be ordinary whole numbers")
        if attributed:
            if not _text_map(label):
                raise TypeError(f"graph {at}: edge attributes must be an ordinary dict of text to text")
        elif type(label) is not str:
            raise TypeError(f"graph {at}: edge labels must be ordinary text")
        if not (0 <= a < n and 0 <= b < n):
            raise Error(f"graph {at}: an edge endpoint is not a vertex of the graph")


def _whole(value):
    """The whole number the engine would read from `value` (an int, a bool or an int subclass), or None for anything else."""
    if issubclass(type(value), int):                                # the type itself: no __class__ of the value is read
        return int.__int__(value)                                   # the stored value, as the engine reads it
    return None


def _check_endpoints(graph, at):
    """Refuses a whole-number edge endpoint that is not a vertex of the graph, before the engine converts it.

    Only what the engine reads is read: a dict graph (with dict.get, as the engine reads it) whose 'vertex_labels', 'edges'
    and edges are exactly lists or tuples. Other containers are not read and not protected. Non-whole-number endpoints are
    left to the engine as before."""
    if not isinstance(graph, dict):
        return
    labels, edges = dict.get(graph, "vertex_labels"), dict.get(graph, "edges")
    if not _sequence(labels) or not _sequence(edges):
        return
    n = len(labels)
    for edge in edges:
        if not _sequence(edge) or len(edge) != 3:
            continue
        for end in (edge[0], edge[1]):
            w = _whole(end)
            if w is not None and not 0 <= w < n:
                raise Error(f"{at}: an edge endpoint is not a vertex of the graph")


def _check_graph_list(graphs, what):
    if _sequence(graphs):
        for at, graph in enumerate(graphs):
            _check_endpoints(graph, f"{what} {at}")


def _check_positions(graphs, result, config, true_false=False, delta=False):
    """Refuses universe and extent members that are not positions of the given graphs, and extent members
    that are not in the object universe, and a pattern extent that names a member twice (E50), before the engine indexes
    with them. The universe is derived as the engine
    derives it. Containers that are not exactly lists, tuples or ranges are not read and not protected.
    E50 stops at the first item the engine's reader would refuse, in its reading order, so that refusal stays first: a
    pattern that is not a dict or has no 'extent', an extent member that is not a whole number, and with `delta`
    (fca.build, whose reader reads each pattern's delta after its extent) a delta that is absent or not a whole number
    from 0 below 2**64."""
    if not _sequence(graphs) or not isinstance(result, dict):
        return
    n = len(graphs)
    record = dict.get(result, "record")
    universe = None
    if isinstance(record, dict):
        listed = dict.get(record, "object_universe")
        if (_sequence(listed) or type(listed) is range) and len(listed):
            universe = listed
        elif listed is None or _sequence(listed) or type(listed) is range:
            given = config.get("object_universe") if type(config) is dict else None
            if (_sequence(given) or type(given) is range) and len(given):
                universe = given
            elif given is None or _sequence(given) or type(given) is range:
                objects = _whole(dict.get(record, "objects"))
                if objects is not None and objects >= 0:
                    universe = range(objects)
    members = None
    if universe is not None:
        if type(universe) is range:
            if universe and not (0 <= universe[0] and universe[-1] < n):
                raise Error("the object universe has a position that is not a graph")
            members = universe
        else:
            members = set()
            for item in universe:
                w = _whole(item)
                if w is None:
                    members = None                                   # left to the engine, which refuses it
                    break
                if not 0 <= w < n:
                    raise Error("the object universe has a position that is not a graph")
                members.add(w)
    patterns = dict.get(result, "patterns")
    if not _sequence(patterns):
        return
    unique = True       # E50 stops at the first member the engine would refuse, which keeps its earlier refusal first
    for pattern in patterns:
        unique = unique and isinstance(pattern, dict) and "extent" in pattern    # refused by the engine's reader first
        if not isinstance(pattern, dict):
            continue
        extent = dict.get(pattern, "extent")
        if not _sequence(extent):
            continue
        seen = set()
        for item in extent:
            if true_false and (item is True or item is False):    # the save route: named at this member's range check
                raise Error(_TRUE_OR_FALSE)
            w = _whole(item)
            unique = unique and w is not None                     # a member left to the engine, which refuses it first
            if w is None:
                continue
            if not 0 <= w < n:
                raise Error("a pattern's extent has a member that is not a graph")
            if members is not None and w not in members:
                raise Error("a pattern's extent has a member that is not in the object universe")
            if unique:
                _refuse_repeated_member(seen, w, Error, _PATTERN_REPEATED)    # E50, after the member's own checks
        if delta:                                         # fca.build's reader reads the delta after the extent
            d = _whole(dict.get(pattern, "delta"))
            unique = unique and d is not None and 0 <= d < _U64


# ---- One input contract before the engine. Python only; the engine is unchanged. ----
# The engine's binding reads any iterable (PySequence_Fast) and any dict, and narrows some numbers to 32 bits. Every route
# below first takes ONE plain snapshot of everything the binding will read, read the way the binding reads it, checks the
# snapshot, and passes only the snapshot to the engine. Leaf values (text, numbers) are passed on unchanged.
_U32 = 1 << 32
_U64 = 1 << 64


def _snap_list(value, message):
    """A plain list of the items the binding would read from `value`, read once. A list or tuple, or a subclass of one,
    is read by its stored items, as the binding reads it, so none of the caller's methods runs. Anything else is read
    once by iteration, as the binding would read it."""
    kind = type(value)
    if issubclass(kind, list):
        return list(list.__iter__(value))
    if issubclass(kind, tuple):
        return list(tuple.__iter__(value))
    try:
        return list(value)
    except TypeError:
        raise TypeError(message) from None


class _OtherKey:
    """Stands for a dict key that is not text in a snapshot. No name matches it, and the binding refuses it wherever it
    reads names (as it refused the original key)."""
    __slots__ = ()


def _dict_items(value):
    """The dict's own stored items, read once with the base dict method (none of the caller's methods runs)."""
    return list(dict.items(value))


def _snap_dict(value, message, text_subclass_keys=True, items=None):
    """A plain dict with the dict's own stored items, as the binding reads them (PyDict_GetItemString and PyDict_Next).
    The items are read with the base dict methods, so none of the caller's methods runs, not even a key's hashing or
    comparison. An exact text key is kept; a key of a text subclass becomes exact text with the same characters (what the
    binding reads); any other key becomes an _OtherKey. With text_subclass_keys=False, a key of a text subclass becomes an
    _OtherKey too, so a check that wants exact text refuses it as before.
    An exact text key wins over a text-subclass key with the same characters (the binding's lookup by exact text finds
    it); two text-subclass keys with the same characters and no exact key are refused, as nothing shows which one the
    binding would read."""
    if not issubclass(type(value), dict):
        raise TypeError(message)
    items = _dict_items(value) if items is None else items      # items: the stored items, already read once
    exact = {key for key, _ in items if type(key) is str}
    out, converted = {}, set()
    for key, item in items:
        if type(key) is not str:
            if text_subclass_keys and issubclass(type(key), str):
                key = str.__str__(key)
                if key in exact:
                    continue
                if key in converted:
                    raise TypeError(_SAME_TEXT_KEYS)
                converted.add(key)
            else:
                key = _OtherKey()
        out[key] = item
    return out


_SAME_TEXT_KEYS = "a dict has two keys with the same text"


def _u64_value(value):
    """The unsigned 64-bit value the binding would read, or None if the binding refuses it itself."""
    w = _whole(value)
    return w if w is not None and 0 <= w < _U64 else None


def _snap_graph(graph, at):
    """A checked snapshot of one graph, as the binding's ToLabeledGraph reads it. Endpoints must be vertices.
    ToLabeledGraph does not read 'vertex_attributes', so it is passed on unread."""
    g = _snap_dict(graph, "graph must be a dict")
    if "vertex_sources" in g:
        g["vertex_sources"] = _snap_list(g["vertex_sources"], "vertex_sources")
    n = None
    if "vertex_labels" in g:
        g["vertex_labels"] = _snap_list(g["vertex_labels"], "vertex_labels must be a sequence")
        n = len(g["vertex_labels"])
    if "edges" in g:
        edges = []
        for edge in _snap_list(g["edges"], "edges must be a sequence"):
            edge = _snap_list(edge, "edge must be a sequence (a, b, label)")
            if len(edge) == 3:
                if isinstance(edge[2], dict):
                    edge[2] = _snap_dict(edge[2], "edge attributes must be a dict of str -> str")
                if n is not None:
                    for end in (edge[0], edge[1]):
                        w = _whole(end)
                        if w is not None and not (0 <= w < n and w < _U32):
                            raise Error(f"{at}: an edge endpoint is not a vertex of the graph")
            edges.append(edge)
        g["edges"] = edges
    return g


_NO_VERTICES = "a graph has no vertices; every graph needs at least one vertex \u2014 graph at position {}"
_EMPTY_TARGET = "a target extent is empty; give at least one object in each target extent \u2014 target at position {}"
_OUTSIDE_TARGET = "a target extent names an object outside the selected objects \u2014 target at position {}"


def _snap_graphs(graphs, what, message="graphs must be a sequence of dicts"):
    out = [_snap_graph(graph, f"{what} {at}") for at, graph in enumerate(_snap_list(graphs, message))]
    if what == "graph":                               # the graph population: every graph needs at least one vertex
        for at, g in enumerate(out):
            if "vertex_labels" in g and len(g["vertex_labels"]) == 0:
                raise Error(_NO_VERTICES.format(at))
    return out


def _check_targets(targets, n, config):
    """Refuses an empty target extent, and a target member that is not one of the selected objects, before the engine
    is called. The selected objects are those the engine uses: the first `objects` graphs, or all graphs when `objects`
    is 0 (read with the binding's 64-bit mask). If `objects` is not a whole number or is more than n, the engine refuses
    the settings before it reads any target, so only empty extents are checked here. Members that are not whole
    numbers are left to the binding, which refuses them."""
    selected = None
    objects = _whole(config.get("objects", 0))
    if objects is not None:
        objects &= _U64 - 1
        if objects == 0:
            selected = range(n)
        elif objects <= n:
            selected = range(objects)
    for at, extent in enumerate(targets):
        _check_target(at, extent, selected)


def _selected_objects(n, config):
    """The selected objects as _check_targets reads them, or None when the engine refuses the settings first."""
    objects = _whole(config.get("objects", 0))
    if objects is not None:
        objects &= _U64 - 1
        if objects == 0:
            return range(n)
        if objects <= n:
            return range(objects)
    return None


def _check_target(at, extent, selected):
    if len(extent) == 0:
        raise Error(_EMPTY_TARGET.format(at))
    if selected is None:
        return
    for item in extent:
        w = _whole(item)
        if w is not None and w not in selected:
            raise Error(_OUTSIDE_TARGET.format(at))


def _snap_universe(value, n, message, true_false=False):
    """A snapshot of an object universe; every member the binding would read must be a position of the n graphs. With
    true_false (the save route), a member that is True or False is refused first, where its range is checked."""
    if type(value) is range:
        members = value
    else:
        members = _snap_list(value, message)
    for item in members:
        if true_false and (item is True or item is False):
            raise Error(_TRUE_OR_FALSE)
        w = _whole(item)
        if w is not None and not 0 <= w < n:
            raise Error("the object universe has a position that is not a graph")
    return members if type(members) is range else list(members)


def _snap_scheme(scheme):
    """A plain snapshot of a label scheme with only what the binding's ToScheme reads ('name', 'vertex_attributes',
    'edge_attributes', as PyDict_GetItemString finds them), read once by the scheme's stored items, and each attribute
    list read once here. The binding then
    converts plain lists only, so no caller code runs while it holds its references. Anything that is not a dict is
    passed on unchanged, for the binding's own refusal."""
    if not issubclass(type(scheme), dict):
        return scheme
    stored = _snap_dict(scheme, "label_scheme")
    out = {}
    for key in ("name", "vertex_attributes", "edge_attributes"):
        if key not in stored:
            continue
        value = stored[key]
        if key != "name":
            value = _snap_list(value, key)
        out[key] = value
    return out


_TRUE_FALSE = ("adjust_threshold", "include_single_vertex", "occurrences", "collect_occurrences")


def _truth_once(config):
    """A new plain dict of `config` (an exact dict) in which each true/false setting given is exactly True or False: its
    truth, read once here, as the binding's true/false conversion reads it. A configuration with a name that is not exact
    text or not a setting is returned as a plain copy unchanged, for the binding's own refusal, as before."""
    out = dict(config)
    for name in out:
        if type(name) is not str or (name not in _DEFAULTS and name != "collect_occurrences"):
            return out
    for name in _TRUE_FALSE:
        if name in out and type(out[name]) is not bool:
            out[name] = bool(out[name])
    return out


def _snap_config(config, n):
    """The settings with the object universe snapshotted and checked, and the label scheme snapshotted (the binding reads
    both in the save, intent and FCA routes), and the provenance snapshotted. It is a new plain dict: the copy that is
    checked is the copy that reaches the engine. A true/false setting is read once, by its truth (as the binding reads
    it), so the value compared with the run is the value the engine receives."""
    _check_spellings(config)
    _refuse_bool_cap(config)
    _check_ranges(config)
    if type(config) is dict:
        config = _truth_once(config)
    if type(config) is dict and issubclass(type(config.get("provenance")), dict):
        config["provenance"] = _snap_dict(config["provenance"], "provenance must be a dict")
    if type(config) is dict and config.get("object_universe") is not None:
        config = dict(config)
        config["object_universe"] = _snap_universe(config["object_universe"], n,
                                                   "object_universe must be a sequence of input indices")
        if not config["object_universe"]:                               # an explicitly empty selection
            raise Error(_EMPTY_SELECTION)
    if type(config) is dict and config.get("label_scheme") is not None:
        config = dict(config)
        config["label_scheme"] = _snap_scheme(config["label_scheme"])
    return config


def label_scheme_token(scheme, /):
    """label_scheme_token(scheme) -> (token, definition) of a label scheme dict ('name', 'vertex_attributes' and
    optionally 'edge_attributes'). The scheme is read once, as a plain snapshot, before the engine converts it."""
    return _label_scheme_token(_snap_scheme(scheme))


def _snap_result(result, graphs, true_false=False):
    """A checked snapshot of a mine() result, with everything the binding reads from it (universe, extents and the binding's
    unchecked arc, occurrence and host-vertex indexing), for the routes that rebuild a result in the engine without saving
    it (the save routes use _build_save_request). With true_false, a universe or graph-pattern extent member that is True or
    False is refused in this snapshot where its range is checked; a pattern-extent member is refused at its range check in
    _check_positions. The occurrence rows get the range check below."""
    r = _snap_dict(result, "result must be the dict returned by mine()")
    n = len(graphs)
    if "patterns" in r:
        patterns = []
        for p in _snap_list(r["patterns"], "patterns must be a sequence"):
            if isinstance(p, dict):
                p = _snap_dict(p, "graph must be a dict")
                if "extent" in p:
                    p["extent"] = _snap_list(p["extent"], "extent must be a sequence")
            patterns.append(p)
        r["patterns"] = patterns
    if "arcs" in r:
        arcs = []
        for arc in _snap_list(r["arcs"], "arcs"):
            arc = _snap_list(arc, "arc")
            if len(arc) != 2:
                raise Error("an arc must have exactly 2 items")
            if "patterns" in r:
                for x in arc:
                    w = _whole(x)
                    if w is not None and not 0 <= w < len(r["patterns"]):
                        raise Error("an arc refers to a pattern that is not in the result")
            arcs.append(arc)
        r["arcs"] = arcs
    if "graph_patterns" in r:
        gps = []
        for at, d in enumerate(_snap_list(r["graph_patterns"], "graph_patterns")):
            if isinstance(d, dict):
                d = _snap_graph(d, f"graph pattern {at}")
                if "extent" in d:
                    d["extent"] = _snap_list(d["extent"], "extent")
                    for x in d["extent"]:
                        if true_false and (x is True or x is False):
                            raise Error(_TRUE_OR_FALSE)
                        w = _whole(x)
                        if w is not None and not 0 <= w < n:
                            raise Error("a graph pattern's extent has a member that is not a graph")
                if "occurrences" in d:
                    occs = []
                    for one in _snap_list(d["occurrences"], "occurrences"):
                        one = _snap_list(one, "occurrence")
                        if len(one) != 2:
                            raise Error("an occurrence must have exactly 2 items")
                        mapping = _snap_list(one[1], "occurrence mapping")
                        w = _whole(one[0])
                        if w is not None:
                            if not 0 <= w < n:
                                raise Error("an occurrence refers to a graph that is not given")
                            host = graphs[w] if isinstance(graphs[w], dict) else {}
                            vertices = len(host.get("vertex_labels", ()))
                            sources = len(host.get("vertex_sources", ()))
                            for v in mapping:
                                hv = _whole(v)
                                if hv is not None and not (0 <= hv < _U32 and hv < vertices and (sources == 0 or hv < sources)):
                                    raise Error("an occurrence maps to a vertex that is not in its graph")
                        occs.append([one[0], mapping])
                    d["occurrences"] = occs
            gps.append(d)
        r["graph_patterns"] = gps
    if "record" in r and isinstance(r["record"], dict):
        rec = _snap_dict(r["record"], "graph must be a dict")
        w = _whole(rec.get("objects"))
        if w is not None and w < 0:
            raise Error("the record's object count is not a whole number from 0 up")
        if w is not None and w > n:
            raise Error("the record has more objects than there are graphs")
        for key in ("provenance", "diagnostics"):
            if isinstance(rec.get(key), dict):
                rec[key] = _snap_dict(rec[key], f"{key} must be a dict")
        if "object_universe" in rec:
            ou = rec["object_universe"]
            if type(ou) is not range and (isinstance(ou, dict) or not hasattr(type(ou), "__getitem__")):
                raise TypeError("the record's object_universe must be a sequence")
            rec["object_universe"] = _snap_universe(ou, n, "object_universe must be a sequence", true_false)
            if not rec["object_universe"]:              # an empty list counts as no list: the first `objects` graphs
                del rec["object_universe"]
        r["record"] = rec
    return r


def _graphs_and_result(graphs, result, config, true_false=False, attributed=None, delta=False):
    """The checked snapshots used by every route that rebuilds a result in the engine without saving it (intents, concept
    sets); the save routes use _build_save_request. With `attributed` (a fixed text), graphs given with 'vertex_attributes' and
    without 'vertex_labels' are refused first. `delta`: fca.build (its reader reads each pattern's delta; see
    _check_positions)."""
    graphs = _snap_graphs(graphs, "graph")
    if attributed is not None and any("vertex_labels" not in g and "vertex_attributes" in g for g in graphs):
        raise Error(attributed)
    result = _snap_result(result, graphs, true_false)
    config = _snap_config(config, len(graphs))
    _check_positions(graphs, result, config, true_false, delta)
    return graphs, result, config


def _plain(value, depth=0):
    """A plain copy of exact lists and tuples, and of exact dicts whose keys are all exact text, to a fixed depth.
    Anything else is kept as it is, so the checks that follow see it and refuse it. Making the copy runs no caller code."""
    if depth > 5:
        return value
    kind = type(value)
    if kind is list:
        return [_plain(item, depth + 1) for item in value]
    if kind is tuple:
        return tuple(_plain(item, depth + 1) for item in value)
    if kind is dict:
        for key in value:
            if type(key) is not str:
                return value
        return {key: _plain(item, depth + 1) for key, item in value.items()}
    return value


def _checked_mine_inputs(graphs, config):
    """(graphs, settings): plain copies of the caller's graphs and settings, checked. Only these copies may reach the
    engine, so nothing the caller changes after the check can reach it."""
    if not _text_keys(config):                        # the container itself is checked before it is read
        raise TypeError("the settings must be an ordinary dict whose names are ordinary text")
    graphs = _plain(graphs)
    config = {key: _plain(value) for key, value in config.items()}
    _check_mine(graphs, config)
    return graphs, config


def _check_mine(graphs, config):
    """Checks the inputs of mine() before anything converts them or the engine reads them. It copies nothing.

    Only exact types are accepted, and no message shows a given value. max_pattern_number given as True or False is
    refused; its other types, and those of support_universe and tie_rule, are left to the engine as before; a whole-number
    max_pattern_number must fit the engine's 64-bit value.
    The values of a scheme's 'token' and 'definition' are not read.
    """
    # The settings dict and its names; for mine() they were checked before.
    if not _text_keys(config):
        raise TypeError("the settings must be an ordinary dict whose names are ordinary text")
    given = {k: v for k, v in config.items() if not (k in _OPTIONAL and v is None)}

    # The containers.
    if not _sequence(graphs):
        raise TypeError("'graphs' must be an ordinary list or tuple")
    for name in ("label_scheme", "provenance"):
        if name in given and type(given[name]) is not dict:
            raise TypeError(f"'{name}' must be an ordinary dict")
    positions = given.get("object_universe", ())
    if not _sequence(positions) and type(positions) is not range:
        raise TypeError("'object_universe' must be an ordinary list, tuple or range")
    if "object_universe" in given and not positions:                   # given explicitly, and empty
        raise Error(_EMPTY_SELECTION)

    # The values in them.
    if "label_scheme" in given:
        scheme = given["label_scheme"]
        if not _text_keys(scheme):
            raise TypeError("'label_scheme' must have ordinary text keys")
        for key in scheme:
            if key not in _SCHEME_KEYS:
                raise TypeError("'label_scheme' has a key that is not a label scheme key")
        if "name" not in scheme or "vertex_attributes" not in scheme:      # the engine refuses it too
            raise KeyError("'label_scheme' needs 'name' and 'vertex_attributes'")
        if type(scheme["name"]) is not str:
            raise TypeError("'label_scheme': 'name' must be ordinary text")
        for key in ("vertex_attributes", "edge_attributes"):
            if key in scheme and not _text_list(scheme[key]):
                raise TypeError(f"'label_scheme': '{key}' must be an ordinary list or tuple of ordinary text")
        if not _scheme_name_ok(scheme["name"]):                         # the engine refuses it too, showing the name
            raise Error("'label_scheme': 'name' must be letters, digits, '_' or '-'")
        if not len(scheme["vertex_attributes"]):                         # the engine refuses it too
            raise Error("'label_scheme': 'vertex_attributes' must not be empty")
    if "provenance" in given and not _text_map(given["provenance"]):
        raise TypeError("'provenance' must be an ordinary dict of text to text")
    if "provenance" in given and any("\x00" in name for name in given["provenance"]):   # the binding would cut it
        raise Error(_NUL_PROVENANCE)
    n = len(graphs)
    if type(positions) is range and positions[n:]:                      # a longer range can't be valid; its members are not read
        raise Error("'object_universe' has more positions than there are graphs")
    for at in positions:
        if type(at) is not int:
            raise TypeError("'object_universe' must hold ordinary whole numbers")
        if not 0 <= at < n:
            raise Error("'object_universe' has a position that is not a graph")
    if type(positions) is not range and len(set(positions)) != len(positions):   # the engine refuses it too
        raise Error("'object_universe' has a position more than once")
    kind = None
    for at, graph in enumerate(graphs):
        if not _text_keys(graph):
            raise TypeError(f"graph {at}: each graph must be an ordinary dict with ordinary text keys")
        attributed = "vertex_attributes" in graph
        if kind is None:
            kind = attributed
        elif attributed is not kind:
            raise ValueError(f"graph {at}: graphs with 'vertex_labels' and with 'vertex_attributes' can't be mixed")
        _check_graph(graph, at, attributed)
        if len(graph["vertex_attributes"] if attributed else graph["vertex_labels"]) == 0:
            raise Error(_NO_VERTICES.format(at))
    if kind:                       # attributed graphs: every attribute the scheme names (raw if none is given) must be there
        scheme = given.get("label_scheme", RAW_LABEL_SCHEME)
        vertex_names, edge_names = scheme["vertex_attributes"], scheme.get("edge_attributes", ())
        for at, graph in enumerate(graphs):
            for item in graph["vertex_attributes"]:
                for name in vertex_names:
                    if name not in item:
                        raise Error(f"graph {at}: a vertex has no value for an attribute of the label scheme")
            if len(edge_names):
                for edge in graph.get("edges", ()):
                    for name in edge_names:
                        if name not in edge[2]:
                            raise Error(f"graph {at}: an edge has no value for an attribute of the label scheme")
    for at, graph in enumerate(graphs):                                  # the engine refuses it too
        sources = graph.get("vertex_sources", ())
        if len(sources) and len(sources) != len(graph["vertex_attributes"] if kind else graph["vertex_labels"]):
            raise Error(f"graph {at}: 'vertex_sources' must be empty or have one entry per vertex")

    # The single values: their types, then their limits.
    for name in ("objects", "delta_threshold", "max_graph_size"):
        if name in given and type(given[name]) is not int:
            raise TypeError(f"'{name}' must be an ordinary whole number")
    for name in ("adjust_threshold", "include_single_vertex", "occurrences"):
        if name in given and type(given[name]) is not bool:
            raise TypeError(f"'{name}' must be True or False")
    if "object_id_scheme" in given and type(given["object_id_scheme"]) is not str:
        raise TypeError("'object_id_scheme' must be ordinary text")
    _check_spellings(given)
    if "min_support" in given:
        _check_min_support(given["min_support"])
    if "objects" in given:
        if given["objects"] < 0:
            raise ValueError("'objects' must be 0 or more")
        if given["objects"] > n:
            raise Error("'objects' is more than the number of graphs")
        if given["objects"] != 0 and len(positions):                     # the engine refuses it too
            raise Error("give 'objects' or 'object_universe', not both")
    if "max_pattern_number" in given:                                   # the engine would read it modulo 2^64
        if type(given["max_pattern_number"]) is bool:
            raise TypeError(_CAP_NOT_BOOL)
        cap = _whole(given["max_pattern_number"])
        if cap is not None and not 0 <= cap < 2 ** 64:
            raise ValueError("'max_pattern_number' must be from 0 to 18446744073709551615")
    if "delta_threshold" in given and not 0 <= given["delta_threshold"] < 2 ** 64:
        raise ValueError("'delta_threshold' must be from 0 to 18446744073709551615")
    if "max_graph_size" in given and not -2 ** 63 <= given["max_graph_size"] < 2 ** 63:
        raise ValueError("'max_graph_size' must be from -9223372036854775808 to 9223372036854775807")


@_exact_names
def mine(graphs, **config):
    """Mine Delta-stable graph patterns. Returns a dict with 'patterns', 'arcs', 'graph_patterns' and 'record'.

    include_single_vertex: True (the default) includes graph patterns with one vertex and no edges.
    support_universe: "scientific", or "all" (also "all-transactions", "all_transactions").
    tie_rule: "fail" (also "fail-closed"), or "evict-all" (also "evict", "evict-all-tied").
    max_pattern_number: the pattern cap. Mining refuses 0.

    result["record"]["effective_config"] shows the settings the engine used, with the names and value
    forms of a saved file's mining_parameters. The routes that reuse a run (saving, intents, concept sets) compare the
    settings their output depends on with it, and refuse a difference (see docs/MANUAL.md). Saved files do not contain it.
    result["record"]["input_graphs_sha256"] is a digest of the labelled graphs the engine was given (not for attributed
    graphs); those routes compare the graphs they are given with it. Saved files do not contain it.
    delta_threshold is the requested Delta, as the engine received it; record["final_threshold"] holds the final one.
    An object_universe given as an empty list, tuple or range is refused ("the object selection is empty"); leave it out
    (or give None) to use all graphs.
    Without an object_universe list, objects is the number of objects and object_universe is empty. With a list, it is
    the same if the objects are the first input graphs; otherwise objects is 0 and object_universe is the sorted list.
    It follows the engine's own result writer (sgpminer.save_result). The memory-saving writer
    (sgp_miner_api.save_result uses it by default) can record other values or refuse. See docs/MANUAL.md for the limits,
    including occurrences, number types and label schemes.
    After load_result(), it shows the settings stored in the file, as the loader reads them.
    """
    unknown = set(config) - set(_DEFAULTS)
    if unknown:
        raise TypeError(f"unknown configuration keys: {sorted(unknown)}")
    graphs, config = _checked_mine_inputs(graphs, config)
    return _with_identity(_mine(list(graphs), **{k: v for k, v in config.items() if v is not None or k not in
                                                 ("label_scheme", "provenance", "object_id_scheme", "object_universe")}),
                          graphs)


class Miner:
    """Holds a configuration and mines graph collections with it.

    Miner(min_support=20, delta_threshold=5, ...).mine(graphs) -> result dict
    The settings, with their names, values and defaults, are those of mine().
    """

    @_exact_names
    def __init__(self, **config):
        unknown = set(config) - set(_DEFAULTS)
        if unknown:
            raise TypeError(f"unknown configuration keys: {sorted(unknown)}")
        self.config = {**_DEFAULTS, **config}

    def _cfg(self):
        """The settings, read once: a dict by its stored items (none of its methods runs), anything else by one call of
        its items(), each pair unpacked once into a plain copy that is both checked and used. A setting name that is not
        exactly text is refused, as in a call, in both cases."""
        optional = ("label_scheme", "provenance", "object_id_scheme", "object_universe")
        stored = self.config
        if issubclass(type(stored), dict):
            pairs = _dict_items(stored)               # read once: the key check and the settings use these same items
            for key, _ in pairs:
                if type(key) is not str:
                    raise TypeError("a setting or argument name is not an ordinary text string")
            items = _snap_dict(stored, "", items=pairs).items()
        else:
            items = []
            for pair in list(stored.items()):
                key, value = pair                     # each pair is read once; the check and the settings use this copy
                if type(key) is not str:
                    raise TypeError("a setting or argument name is not an ordinary text string")
                items.append((key, value))
        return {k: v for k, v in items if not (k in optional and v is None)}

    @_exact_names
    def mine(self, graphs):
        graphs, config = _checked_mine_inputs(graphs, self.config)
        optional = ("label_scheme", "provenance", "object_id_scheme", "object_universe")
        return _with_identity(_mine(list(graphs), **{k: v for k, v in config.items() if not (k in optional and v is None)}),
                              graphs)

    @_exact_names
    def intents(self, graphs, result):
        """Exact intents of result's retained patterns (same configuration as the mining run).
        The graphs and the settings the intents depend on are compared with the run's (see docs/MANUAL.md).
        Version 1.0 refuses an object universe that is not the first graphs (see docs/MANUAL.md)."""
        graphs, result, config = _graphs_and_result(graphs, result, self._cfg())
        _check_intent_universe(result, config)
        _check_rebind(graphs, result, config, _INTENT_SETTINGS)
        return _compute_intents(graphs, result, **_intent_selection(config))


_INTENT_PREFIX = "compute_intents and Miner.intents refuse an object universe that is not the first graphs (version 1.0)"
_FREQUENT_PREFIX = "enumerate_frequent refuses an object universe that is not the first graphs (version 1.0)"


def _not_first_graphs(universe):
    """True if `universe` (an exact list, tuple or range) holds whole numbers that are not exactly 0 to len-1, each once, in
    any order. An empty universe, or one with a value that is not a whole number (left to the engine), is not refused."""
    if type(universe) not in (list, tuple, range) or not len(universe):
        return False
    members = []
    for x in universe:
        w = _whole(x)
        if w is None:
            return False
        members.append(w)
    return sorted(members) != list(range(len(members)))


def _check_intent_universe(result, config):
    """Version 1.0: the binding's intent route takes no object_universe setting and enumerates over the first
    `objects` graphs, so a result or setting whose object universe is not the first graphs would get wrong intents. Called
    on the checked snapshots: the record's object_universe and the settings' object_universe."""
    record = result.get("record") if isinstance(result, dict) else None
    listed = record.get("object_universe") if isinstance(record, dict) else None
    given = config.get("object_universe") if type(config) is dict else None
    if _not_first_graphs(listed) or _not_first_graphs(given):
        raise Error(_INTENT_PREFIX)


def _intent_selection(config):
    """The binding's intent route takes `objects` and no object_universe. A first-graphs object_universe (an exact list,
    tuple or range of ordinary whole numbers, exactly 0 to len-1 in any order), with `objects` 0 or not given, selects the
    same objects as `objects=len`, so it is passed that way. An object_universe given as None is left out (all graphs, as
    documented; the binding's intent and enumeration routes take no such name). Anything else is passed unchanged."""
    if type(config) is dict and "object_universe" in config and config["object_universe"] is None:
        config = {k: v for k, v in config.items() if k != "object_universe"}
    objects, universe = config.get("objects", 0), config.get("object_universe")
    if type(universe) not in (list, tuple, range) or not len(universe) or type(objects) is not int or objects != 0:
        return config
    if type(universe) is not range:
        for x in universe:
            if type(x) is not int:
                return config
    if sorted(universe) != list(range(len(universe))):
        return config
    out = {k: v for k, v in config.items() if k != "object_universe"}
    out["objects"] = len(universe)
    return out


@_exact_names
def compute_intents(graphs, result, **config):
    """Exact intents of the retained patterns of `result` (mine() output with the same configuration).
    The graphs and the settings the intents depend on are compared with the run's (see docs/MANUAL.md).
    Version 1.0 refuses an object universe that is not the first graphs (see docs/MANUAL.md)."""
    graphs, result, config = _graphs_and_result(graphs, result, config)
    _check_intent_universe(result, config)
    _check_rebind(graphs, result, config, _INTENT_SETTINGS)
    return _compute_intents(graphs, result, **_intent_selection(config))


_EXPAND_KEYS = ("support_at_least", "max_vertices", "extent_contains_any")
_OUTPUT_KEYS = ("min_support", "max_support", "min_vertices", "max_vertices")


@_exact_names
def enumerate_frequent(graphs, expand=None, output=None, **config):
    """Constrained frequent enumeration.

    expand: built-in expansion predicates (the only ones that may prune; mathematically admissible):
            {"support_at_least": a, "max_vertices": n, "extent_contains_any": [extent, ...]}
    output: output filter, never prunes: {"min_support", "max_support", "min_vertices", "max_vertices"}
    config: the mining parameters (same keywords as mine()); full enumeration is only performed when requested here.
    A key of expand or output other than those listed is refused ("'expand' has a key that is not one of its keys", and
    the same for output).
    Version 1.0 refuses an object_universe that is not the first graphs (see docs/MANUAL.md). The binding's enumeration
    takes `objects` and no object_universe, so a first-graphs object_universe is passed as `objects`, as on the intent route.
    An object_universe given as an empty list, tuple or range is refused before the graphs are read.
    """
    _refuse_empty_selection(config)                                     # before the graphs are read
    for name, given in (("expand", expand), ("output", output)):
        if given is not None and not issubclass(type(given), dict):
            raise TypeError(f"'{name}' must be a dict or None")
    graphs = _snap_graphs(graphs, "graph")
    config = _intent_selection(config)
    stored = {}
    for name, given, keys in (("expand", expand, _EXPAND_KEYS), ("output", output, _OUTPUT_KEYS)):
        if issubclass(type(given), dict):             # read once: the spellings are checked, and the snapshot built,
            stored[name] = _dict_items(given)         # from these same items (before two keys with one spelling are resolved)
            for key, _ in stored[name]:
                if not (issubclass(type(key), str) and str.__str__(key) in keys):
                    raise TypeError(f"'{name}' has a key that is not one of its keys")
    expand = _snap_dict(expand, "", items=stored["expand"]) if "expand" in stored else dict(expand or {})
    output = _snap_dict(output, "", items=stored["output"]) if "output" in stored else dict(output or {})
    for name, given, keys in (("expand", expand, _EXPAND_KEYS), ("output", output, _OUTPUT_KEYS)):
        for key in given:                             # a key the engine does not read would be ignored: refused
            if type(key) is not str or key not in keys:
                raise TypeError(f"'{name}' has a key that is not one of its keys")
    for given in (expand, output):
        for key in ("max_vertices", "min_vertices"):
            w = _u64_value(given.get(key))
            if w is not None and not w < _U32:
                raise Error(f"'{key}' is too large")
    if "extent_contains_any" in expand:
        targets = expand["extent_contains_any"]
        if targets is None:                           # the binding reads the key and refuses None with this text
            raise TypeError("extent_contains_any must be a sequence of extents")
        selected, snapped = _selected_objects(len(graphs), config), []
        for at, extent in enumerate(_snap_list(targets, "extent_contains_any must be a sequence of extents")):
            extent = _snap_list(extent, "extent must be a sequence")
            _check_target(at, extent, selected)
            snapped.append(extent)
        expand["extent_contains_any"] = snapped
    _check_spellings(config)
    _refuse_bool_cap(config)
    _check_ranges(config)
    config = dict(config)
    if issubclass(type(config.get("provenance")), dict):
        config["provenance"] = _snap_dict(config["provenance"], "provenance must be a dict")
    if config.get("label_scheme") is not None:
        config["label_scheme"] = _snap_scheme(config["label_scheme"])
    if _not_first_graphs(config.get("object_universe")):              # the first graphs only (version 1.0)
        raise Error(_FREQUENT_PREFIX)
    return _enumerate_frequent(graphs, expand, output, **config)

from . import fca  # noqa: E402  (FCA layer)
from . import orchestration  # noqa: E402  (platform utility, not FCA semantics)


# The engine's .gz writer passes sizes to zlib as 32-bit values, so a text of 2^32 bytes or more would be saved damaged.
_GZ_SAVE_LIMIT = 1 << 32                              # uncompressed text, in bytes; a .gz save of this size or more is refused
_GZ_TOO_LARGE = "the result is too large to save as a compressed (.gz) file; save it without .gz"


# ---- The run's graphs and settings on the routes that reuse a run (Python only; the engine and saved format are unchanged) ----
# mine() records a digest of the labelled graphs it gave the engine in record["input_graphs_sha256"]. A route that reuses
# the run compares it with the graphs it is given; a loaded result is compared through its stored object identities. A
# result with neither is not verified: it is handled as before, and nothing says that it was verified.
_RUN_GRAPHS = "input_graphs_sha256"
_NOT_RUN_COUNT = "the graphs given are not the run's graphs: their number differs from the result's input graph count"
_NOT_RUN_GRAPHS = "the graphs given are not the run's graphs: they do not match the result's graph identity"
_BAD_RUN_GRAPHS = "the result's graph identity is not valid"
_NOT_RUN_SETTING = "a setting differs from the run's setting: '{}'"
_FALLBACK_METHOD = "fallback:as-supplied-serialization"
_ADAPTER_METHOD = "adapter:"
_SUPPORT_SPELLINGS = {"scientific": "scientific", "all": "all-transactions", "all-transactions": "all-transactions",
                      "all_transactions": "all-transactions"}
_TIE_SPELLINGS = {"fail": "fail-closed", "fail-closed": "fail-closed", "evict": "evict-all-tied",
                  "evict-all": "evict-all-tied", "evict-all-tied": "evict-all-tied"}

# The settings each route compares with the run (docs/MANUAL.md): those its output depends on. "selection" is the set of
# objects that `objects` and `object_universe` select.
_SAVE_SETTINGS = ("min_support", "delta_threshold", "max_pattern_number", "adjust_threshold", "max_graph_size",
                  "include_single_vertex", "support_universe", "tie_rule", "label_scheme", "selection")
_INTENT_SETTINGS = ("min_support", "max_graph_size", "include_single_vertex", "support_universe", "label_scheme",
                    "selection")
_BUILD_SETTINGS = ("min_support", "max_graph_size", "include_single_vertex", "support_universe", "label_scheme")
_CONCEPT_SAVE_SETTINGS = _SAVE_SETTINGS


def _stored(value):
    """The items of a list or tuple (or a subclass), read by their stored items, or None for anything else."""
    kind = type(value)
    if issubclass(kind, list):
        return list(list.__iter__(value))
    if issubclass(kind, tuple):
        return list(tuple.__iter__(value))
    return None


def _engine_text(value):
    """The text the binding reads from `value` (a str or a subclass, as UTF-8), or None if it would refuse it."""
    if not issubclass(type(value), str):
        return None
    text = str.__str__(value)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return None
    return text


_ABSENT = object()


def _labelled_graph(graph):
    """(labels, edges, sources, object_id) of one labelled graph as the binding reads it, edges as sorted (min, max, label);
    None if the binding would not read it as a labelled graph."""
    if not issubclass(type(graph), dict):
        return None
    labels = _stored(dict.get(graph, "vertex_labels"))
    if labels is None:
        return None
    labels = [_engine_text(x) for x in labels]
    sources = dict.get(graph, "vertex_sources", _ABSENT)
    sources = [] if sources is _ABSENT else _stored(sources)
    if sources is None:
        return None
    sources = [_engine_text(x) for x in sources]
    oid = dict.get(graph, "object_id", _ABSENT)
    oid = "" if oid is _ABSENT else _engine_text(oid)
    edges = dict.get(graph, "edges", _ABSENT)
    edges = [] if edges is _ABSENT else _stored(edges)
    if edges is None or oid is None or None in labels or None in sources:
        return None
    out = []
    for edge in edges:
        edge = _stored(edge)
        if edge is None or len(edge) != 3:
            return None
        a, b, label = _whole(edge[0]), _whole(edge[1]), _engine_text(edge[2])
        if a is None or b is None or label is None:
            return None
        out.append((min(a, b), max(a, b), label))
    out.sort(key=lambda e: (e[0], e[1], e[2].encode("utf-8")))
    return labels, out, sources, oid


def _graphs_sha256(graphs):
    """The digest of a labelled graph population as the binding reads it (vertex order kept; edges as an unordered set),
    or None if any graph is not one the binding reads as a labelled graph."""
    import hashlib
    import json
    items = _stored(graphs)
    if items is None:
        return None
    h = hashlib.sha256(b"sgpminer-run-graphs-1\n")
    for graph in items:
        read = _labelled_graph(graph)
        if read is None:
            return None
        labels, edges, sources, oid = read
        h.update(json.dumps([labels, [list(e) for e in edges], sources, oid], ensure_ascii=True,
                            separators=(",", ":")).encode("ascii") + b"\n")
    return h.hexdigest()


def _with_identity(result, graphs):
    """Adds the run's graph digest, beside the run's input graph count, to a mine() result (labelled graphs only)."""
    if type(result) is dict and type(result.get("record")) is dict and "input_graphs" in result["record"]:
        digest = _graphs_sha256(graphs)
        if digest is not None:
            result["record"][_RUN_GRAPHS] = digest
    return result


def _byte_len(text):
    return str(len(text.encode("utf-8")))


def _object_ids(graphs, method, token):
    """The object identities the engine would compute for these graphs with the stored method (fca.cpp
    ObjectStableIdFallback / ObjectStableIdAdapter); None if a graph cannot be read (left to the engine)."""
    import hashlib
    items = _stored(graphs)
    if items is None:
        return None
    out = []
    for graph in items:
        read = _labelled_graph(graph)
        if read is None:
            return None
        labels, edges, _sources, oid = read
        if method == _FALLBACK_METHOD:
            parts = ["SGPOF1|contract=GC1|scheme=", _byte_len(token), ":", token, "|n=", str(len(labels)), "|V:"]
            for label in labels:
                parts += [_byte_len(label), ":", label]
            parts.append("|E:")
            parts += sorted(("%d-%d:%s:%s;" % (a, b, _byte_len(label), label) for a, b, label in edges),
                            key=lambda s: s.encode("utf-8"))
            out.append("SGPO1F." + hashlib.sha256("".join(parts).encode("utf-8")).hexdigest())
        else:
            scheme = method[len(_ADAPTER_METHOD):]
            if not oid:
                out.append("")                                   # no object id: not the run's graph
                continue
            text = _byte_len(scheme) + ":" + scheme + _byte_len(oid) + ":" + oid
            out.append("SGPO1A." + hashlib.sha256(text.encode("utf-8")).hexdigest())
    return out


def _check_identity(graphs, result, record, fail, strict=True):
    """Graphs of the right number must be the run's graphs, when the result carries an identity (tri-state: MATCH,
    MISMATCH or UNKNOWN, and UNKNOWN refuses on every route that calls it). A result with no identity at all is not
    verified (absent). A present identity that is malformed, incomplete or of an unknown method is refused as not
    valid; one that cannot be established from the graphs given is refused, never skipped. `strict` is kept for its
    callers: every route is strict."""
    stored = dict.get(record, _RUN_GRAPHS, _ABSENT)
    if stored is not _ABSENT:
        if type(stored) is not str or len(stored) != 64 or not set(stored) <= _HEX64:
            raise fail(_BAD_RUN_GRAPHS)
        digest = _graphs_sha256(graphs)
        _require(_UNKNOWN if digest is None else (_MATCH if digest == stored else _MISMATCH), fail, _NOT_RUN_GRAPHS)
        return
    ids, method = dict.get(result, "object_stable_ids", _ABSENT), dict.get(result, "object_id_method", _ABSENT)
    token = dict.get(record, "label_scheme_token", _ABSENT)
    if ids is _ABSENT and method is _ABSENT:
        return                                                    # absent: no identity, not verified
    if (type(ids) is not list or type(method) is not str or
            not (method == _FALLBACK_METHOD or _adapter_method_ok(method)) or
            (method == _FALLBACK_METHOD and (type(token) is not str or not _token_ok(token)))):
        raise fail(_BAD_RUN_GRAPHS)
    computed = _object_ids(graphs, method, token if type(token) is str else "")
    _require(_UNKNOWN if computed is None else (_MATCH if computed == ids else _MISMATCH), fail, _NOT_RUN_GRAPHS)
    _check_saved_result(graphs, result, fail, True)


_PARALLEL_EDGE = ("duplicate edge between {} and {}: the contract is a SIMPLE graph. Encode bond order or multiplicity in "
                  "the edge LABEL, never as a second edge — {}")
_NOT_SAVED_GRAPHS = "the supplied graphs do not match the saved result"


def _check_simple(graph, where):
    """Refuses a graph with two edges between the same pair of vertices, whatever their labels and in either direction,
    with the graph reader's text (mining refuses such a graph too). The containment search keeps one edge per pair, so it
    would answer as if there were one edge there. Only what the engine reads is read: a dict graph whose 'edges' and edges
    are lists or tuples. An endpoint that is not a whole number, and an edge from a vertex to itself, are left to the
    checks that already handle them."""
    if not issubclass(type(graph), dict):
        return
    edges = _stored(dict.get(graph, "edges"))
    if edges is None:
        return
    seen = set()
    for edge in edges:
        edge = _stored(edge)
        if edge is None or len(edge) != 3:
            continue
        a, b = _whole(edge[0]), _whole(edge[1])
        if a is None or b is None or a == b:
            continue
        pair = (min(a, b), max(a, b))
        if pair in seen:
            raise Error(_PARALLEL_EDGE.format(pair[0], pair[1], where))
        seen.add(pair)


def _check_simple_list(graphs, what):
    items = _stored(graphs)
    if items is not None:
        for at, graph in enumerate(items):
            _check_simple(graph, f"{what} at position {at}")


def _saved_patterns(result):
    """(labels, edges, extent, occurrences, sources) of each saved frequent pattern, exactly in the form load_result gives
    them; None if the result does not hold them in that form (then nothing is rechecked)."""
    table = dict.get(result, "graph_patterns", _ABSENT)
    if table is _ABSENT:
        return []
    if type(table) not in (list, tuple):
        return None
    out = []
    for item in table:
        if not isinstance(item, dict):
            return None
        read = _labelled_graph(item)
        extent = dict.get(item, "extent")
        occurrences = dict.get(item, "occurrences", [])
        sources = dict.get(item, "occurrence_sources", _ABSENT)
        if read is None or type(extent) not in (list, tuple) or any(type(x) is not int for x in extent):
            return None
        labels, edges = read[0], read[1]
        n = len(labels)
        pairs = {(a, b) for a, b, _label in edges}
        if len(pairs) != len(edges) or any(not (0 <= a < b < n) for a, b in pairs):
            return None
        if type(occurrences) not in (list, tuple):
            return None
        maps = []
        for one in occurrences:
            if (type(one) not in (list, tuple) or len(one) != 2 or type(one[0]) is not int
                    or type(one[1]) not in (list, tuple) or any(type(v) is not int for v in one[1])):
                return None
            maps.append((one[0], list(one[1])))
        if sources is _ABSENT:                        # left out when every saved source list is empty: compared as
            sources = [[] for _ in maps]                  # empty lists (a graph that now has sources is refused)
        elif (type(sources) not in (list, tuple) or len(sources) != len(maps)
              or any(type(s) not in (list, tuple) or any(type(t) is not str for t in s) for s in sources)):
            return None
        else:
            sources = [list(s) for s in sources]
        out.append((labels, edges, extent, maps, sources))
    return out


def _saved_universe(record, n):
    """The input positions the saved extents are over: the record's object universe (a list, or a range read as its own
    members), else the first `objects` graphs (all graphs when it is 0); None if the record does not give it in a form
    read here."""
    listed = dict.get(record, "object_universe")
    if type(listed) is range and len(listed):
        listed = list(listed)
    if type(listed) in (list, tuple) and listed:
        if any(type(x) is not int or not 0 <= x < n for x in listed) or len(set(listed)) != len(listed):
            return None
        return listed
    objects = dict.get(record, "objects")
    if type(objects) is not int or not 0 <= objects <= n:
        return None
    return list(range(objects or n))


def _check_saved_result(graphs, result, fail=Error, strict=True):
    saved = _saved_patterns(result) if issubclass(type(result), dict) else None
    hosts = _saved_hosts(graphs, result, saved, fail)
    if hosts is not None:
        _saved_containment(saved, hosts[0], hosts[1], fail)


def _saved_hosts(graphs, result, saved, fail, universe=None):
    """A saved result reused with supplied graphs (load_result(path, graphs), and the routes that reuse a result compared
    through its stored object identities): the supplied graphs must still give what the result saved. Each saved frequent
    pattern's extent must equal the graphs of the saved object universe that contain it (one containment pass in the
    engine), and each saved occurrence must be a one-to-one, label- and edge-preserving map into its graph, with the saved
    sources equal to the graph's vertex_sources at the mapped vertices. Otherwise the result is refused with fixed text.

    It cannot see a change that leaves every saved pattern's containment and saved occurrences as they were (for example
    in labels or parts no saved pattern covers, or a pattern that would now be frequent), containment in graphs outside the
    saved object universe, or occurrences missing from the saved list. Results without saved patterns, results not in the
    loader's form (built by hand) and graphs that cannot be read as labelled graphs are not rechecked, as before.
    strict (the save routes and load_result(path, graphs)): a result with saved patterns that cannot be rechecked in this
    way (patterns, record, universe or graphs not in a form read here) is refused with the same text, never skipped."""
    """The Python-only part of _check_saved_result (no compiled call): the supplied graphs, the saved patterns `saved`
    (derived once by _saved_patterns) and the saved universe: on a save the request's one D8 (`universe`), otherwise
    the record's universe in the form read here (load_result(path, graphs): objects=0 means all graphs). The saved
    occurrences are checked here too, so a refusal of either comes before any compiled call. Returns (universe, reads)
    for the containment, or None when there are no saved patterns."""
    items = _stored(graphs)
    if items is None or not issubclass(type(result), dict):
        raise fail(_NOT_SAVED_GRAPHS)                 # UNKNOWN: refused
    _check_simple_list(items, "graph")
    record = dict.get(result, "record")
    if saved is None or (saved and not issubclass(type(record), dict)):
        raise fail(_NOT_SAVED_GRAPHS)
    if not saved:                                     # no saved patterns: nothing is rechecked here
        return None
    if universe is None:
        universe = _saved_universe(record, len(items))
        if universe is None:
            raise fail(_NOT_SAVED_GRAPHS)
    reads = []
    for graph in items:
        read = _labelled_graph(graph)
        if read is None:
            raise fail(_NOT_SAVED_GRAPHS)
        labels, edges, sources, _oid = read
        if any(not (0 <= a < b < len(labels)) for a, b, _label in edges) or (sources and len(sources) != len(labels)):
            raise fail(_NOT_SAVED_GRAPHS)
        reads.append(read)
    host_edges = {}
    for labels, edges, _extent, maps, sources in saved:
        for at, (graph, mapping) in enumerate(maps):
            if not 0 <= graph < len(reads) or len(mapping) != len(labels) or len(set(mapping)) != len(mapping):
                raise fail(_NOT_SAVED_GRAPHS)
            host_labels, _host_edges, host_sources, _oid = reads[graph]
            if any(not 0 <= v < len(host_labels) or host_labels[v] != labels[x] for x, v in enumerate(mapping)):
                raise fail(_NOT_SAVED_GRAPHS)
            if graph not in host_edges:
                host_edges[graph] = {(a, b): label for a, b, label in reads[graph][1]}
            pairs = host_edges[graph]
            for a, b, label in edges:
                u, v = mapping[a], mapping[b]
                if pairs.get((min(u, v), max(u, v))) != label:
                    raise fail(_NOT_SAVED_GRAPHS)
            if sources[at] != ([host_sources[v] for v in mapping] if host_sources else []):
                raise fail(_NOT_SAVED_GRAPHS)
    return universe, reads


def _saved_containment(saved, universe, reads, fail):
    """The saved patterns' extents against the graphs read: one containment pass in the engine (the occurrences were
    checked by _saved_hosts, before any compiled call)."""
    hosts = [{"vertex_labels": reads[i][0], "edges": [[a, b, label] for a, b, label in reads[i][1]]} for i in universe]
    patterns = [[{"vertex_labels": labels, "edges": [[a, b, label] for a, b, label in edges]}]
                for labels, edges, _extent, _maps, _sources in saved]
    rows = _sgpminer.fca_concept_incidence(patterns, hosts)
    if type(rows) is not list or len(rows) != len(hosts) or any(type(row) is not list or len(row) != len(saved)
                                                                 for row in rows):
        _require(_UNKNOWN, fail, _NOT_SAVED_GRAPHS)   # an answer of the wrong shape: UNKNOWN, refused
    if any(type(cell) is not int or cell not in (0, 1) for row in rows for cell in row):
        _require(_UNKNOWN, fail, _NOT_SAVED_GRAPHS)   # a cell that is not exactly 0 or 1: UNKNOWN, refused
    for k, (_labels, _edges, extent, _maps, _sources) in enumerate(saved):
        if sorted(universe[h] for h in range(len(hosts)) if rows[h][k]) != sorted(extent):
            raise fail(_NOT_SAVED_GRAPHS)


def _given_setting(config, name):
    """The value the binding reads for a setting given to a route (its default if not given), normalised as the run's
    record shows it; _UNKNOWN if it cannot be established here (then the comparison refuses; tri-state)."""
    value = config.get(name, _DEFAULTS[name]) if type(config) is dict else _DEFAULTS[name]
    if name in ("min_support", "delta_threshold", "max_pattern_number", "max_graph_size"):
        w = _whole(value)
        if w is None or (name != "max_graph_size" and not 0 <= w < 2 ** 64):
            return _UNKNOWN
        return w
    if name in ("adjust_threshold", "include_single_vertex"):
        if type(value) is bool:
            return value
        return value != 0 if type(value) is int else _UNKNOWN
    if name in ("support_universe", "tie_rule"):
        text = _engine_text(value)
        table = _SUPPORT_SPELLINGS if name == "support_universe" else _TIE_SPELLINGS
        if text is None or text not in table:
            return _UNKNOWN
        return table[text]
    return _UNKNOWN


def _run_setting(effective, name):
    """The run's value of a setting from record['effective_config']: _ABSENT if it is not there, _UNKNOWN if it is there
    but not in the expected form."""
    import re
    value = effective.get(name, _ABSENT)
    if value is _ABSENT:
        return _ABSENT
    if name in ("min_support", "delta_threshold", "max_pattern_number"):
        return value if type(value) is int else _UNKNOWN
    if name == "max_graph_size":
        return int(value) if type(value) is str and re.fullmatch(r"-?[0-9]{1,19}", value) else _UNKNOWN
    if name in ("adjust_threshold", "include_single_vertex"):
        return value if type(value) is bool else _UNKNOWN
    return value if type(value) is str else _UNKNOWN


def _scheme_parts(scheme):
    """(name, vertex attributes, edge attributes) as exact text, or None."""
    if not issubclass(type(scheme), dict):
        return None
    stored = _snap_dict(scheme, "label_scheme")
    name = _engine_text(stored.get("name"))
    vertex = _stored(stored.get("vertex_attributes"))
    edge = _stored(stored.get("edge_attributes", []))
    if name is None or vertex is None or edge is None:
        return None
    vertex, edge = [_engine_text(x) for x in vertex], [_engine_text(x) for x in edge]
    if None in vertex or None in edge:
        return None
    return name, vertex, edge


def _same_scheme(config, run):
    """Tri-state: the label scheme given (the private raw scheme if none) against the run's (`run`, present). The run's
    scheme that cannot be read is UNKNOWN; a given scheme that cannot be read, or that differs, is MISMATCH."""
    given = config.get("label_scheme") if type(config) is dict else None
    given = dict(_RAW_SCHEME) if given is None else given
    run_parts = _scheme_parts(run)
    if run_parts is None:
        return _UNKNOWN
    mine_parts = _scheme_parts(given)
    if mine_parts is None or mine_parts != run_parts:
        return _MISMATCH
    return _MATCH


def _whole_members(values):
    members = []
    for x in values:
        w = _whole(x)
        if w is None:
            return None
        members.append(w)
    return sorted(members)


def _given_selection(config, n):
    """The objects selected by the settings given (as the engine's PlanUniverse selects them), or None if that cannot be
    established here."""
    universe = config.get("object_universe") if type(config) is dict else None
    if universe is not None:
        values = universe if type(universe) is range else _stored(universe)
        if values is None:
            return None
        if len(values):
            return _whole_members(values)
    objects = _whole(config.get("objects", 0) if type(config) is dict else 0)
    if objects is None or not 0 <= objects <= n:
        return None
    return list(range(n if objects == 0 else objects))


def _run_selection(record, n):
    """The objects the run selected: its record's object universe, or its first `objects` graphs; None if unreadable."""
    universe = dict.get(record, "object_universe")
    values = universe if type(universe) is range else _stored(universe)
    if values is not None and len(values):
        return _whole_members(values)
    objects = _whole(dict.get(record, "objects"))
    return list(range(objects)) if objects is not None and 0 <= objects <= n else None


def _selection_verdict(given, run):
    """Tri-state: a selection that cannot be established on either side is UNKNOWN."""
    if given is None or run is None:
        return _UNKNOWN
    return _MATCH if given == run else _MISMATCH


def _setting_verdict(given, run):
    """Tri-state: the run's value that cannot be read is UNKNOWN; a given value that cannot be read, or that differs,
    is MISMATCH."""
    if run is _UNKNOWN:
        return _UNKNOWN
    if given is _UNKNOWN:
        return _MISMATCH
    return _MATCH if given == run else _MISMATCH


def _check_settings(config, record, names, n, fail):
    """The settings named must equal the run's (record['effective_config']); not compared without it (absent). Run
    settings that lack a compared setting are refused as unreadable (as on the save routes). Every comparison is
    tri-state and UNKNOWN refuses."""
    effective = dict.get(record, "effective_config", _ABSENT)
    if effective is _ABSENT:
        return                                        # absent: not verified
    if type(effective) is not dict:                   # unreadable run settings: UNKNOWN, through the one dispatcher (C5)
        _require(_UNKNOWN, fail, _NOT_RUN_SETTING.format("effective_config"), _RUN_UNKNOWN.format("effective_config"))
    for name in names:
        run = effective.get(name, _ABSENT) if name == "label_scheme" else (
            _ABSENT if name == "selection" else _run_setting(effective, name))
        if name == "selection":
            _require(_selection_verdict(_given_selection(config, n), _run_selection(record, n)), fail,
                     _NOT_RUN_SETTING.format("objects' or 'object_universe"))
        elif run is _ABSENT:                          # E16/O4: run settings without a compared setting cannot show it
            _require(_UNKNOWN, fail, _NOT_RUN_SETTING.format(name), _RUN_UNKNOWN.format(name))
        elif name == "label_scheme":
            _require(_same_scheme(config, run), fail, _NOT_RUN_SETTING.format(name), _RUN_UNKNOWN.format(name))
        else:
            _require(_setting_verdict(_given_setting(config, name), run), fail, _NOT_RUN_SETTING.format(name),
                     _RUN_UNKNOWN.format(name))


def _check_rebind(graphs, result, config, names, fail=Error):
    """A route that reuses a run without saving it (fca.build, Miner.intents, compute_intents): its graphs must be the
    run's graphs (number, then identity) and the settings named must be the run's. Every comparison is tri-state and
    UNKNOWN refuses; only an absent record, identity or effective_config is not verified. A setting name that is not a setting is
    refused with the binding's own text."""
    record = dict.get(result, "record", _ABSENT) if isinstance(result, dict) else _ABSENT
    if record is _ABSENT:
        return                                        # absent: nothing of the run to compare
    if not isinstance(record, dict):                  # an unreadable record: UNKNOWN, through the one dispatcher (C5)
        _require(_UNKNOWN, fail, _NOT_RUN_SETTING.format("record"), _RUN_UNKNOWN.format("record"))
    if type(config) is dict:
        for key in config:
            if type(key) is not str or (key not in _DEFAULTS and key != "collect_occurrences"):
                raise TypeError(_UNKNOWN_NAME.format(str.__str__(key) if issubclass(type(key), str) else key))
    items = _stored(graphs)
    if items is None:
        raise fail(_NOT_RUN_GRAPHS)
    given = dict.get(record, "input_graphs", _ABSENT)
    if given is not _ABSENT:
        w = _whole(given)
        _require(_UNKNOWN if w is None else (_MATCH if w == len(items) else _MISMATCH), fail, _NOT_RUN_COUNT)
    _check_identity(items, result, record, fail)
    _check_settings(config, record, names, len(items), fail)


@_exact_names
def save_result(result, graphs, path, **config):
    """Saves a mining result as a versioned interchange file. `config` must be the run's own configuration, and
    `graphs` the run's own graphs (their number must equal the result's input graph count).
    The result, the graphs and the settings must follow the supported-input contract of the save routes (docs/MANUAL.md,
    "Supported input types"): a representation outside it is refused by its type, without being read, before any file
    or compiled call. The result, the graphs and the settings are each read once, by their fields' rules, into private
    copies; the checks and the writer use only those copies.
    The graphs are compared with the run's graph identity, and the settings that are saved with the run's settings
    (record["effective_config"]); a result without them is not verified (see docs/MANUAL.md).
    A .gz save whose text would be 4 GiB (2^32 bytes) or more is refused before the file is touched (see docs/MANUAL.md).
    Every occurrence row (a pair, or a dict with graph, host_vertex and host_source) must be an embedding of its
    pattern in its graph, with whole-number positions (True and False refused); a dict row's host_source must be its
    graph's vertex sources at its host vertices, and it is written as the same occurrence given as a pair. A result of attributed graphs is
    refused (see docs/MANUAL.md)."""
    hold = []
    try:
        req = _build_save_request(_R7, result, graphs, config, path=path, hold=hold)
        return _write_prepared(req)
    finally:
        _release_parent(hold)


# ---- The save routes' supported-input contract (docs/MANUAL.md, "Supported input types"). ----
# One implementation, used by sgpminer.save_result, fca.save, load_result(path, graphs) and the package's memory-saving
# writer and engine-writer route (lib/). ONE boundary (_build_save_request: _settings_request, _save_graphs, _save_normalize) reads every
# caller-supplied field once, by that field's rule, into the request's tuples and exact dicts of exact values; a representation
# outside a field's list is kept unread and refused BY ITS TYPE by the walk, so no generator, iterator, mapping or other
# iterable given in the wrong place is ever read. True and False are tested first in every whole-number field. The checked
# copies are the copies that are compared, passed to the compiled writer and serialized.
_SEE = " (see docs/MANUAL.md, 'Supported input types')"
_T_SEQ = "a result or graph part is not a supported type: '{}' must be a list or tuple" + _SEE
_T_SEQ_RG = "a result or graph part is not a supported type: '{}' must be a list or tuple, or a range" + _SEE
_T_MAP = "a result or graph part is not a supported type: '{}' must be a dict" + _SEE
_T_MAP_M = "a result or graph part is not a supported type: '{}' must be a dict or a mapping" + _SEE
_T_BOOL_END = "an edge endpoint is True or False, not a whole number"
_T_BOOL_NUM = "'{}' is True or False, not a whole number"
_T_WHOLE = "'{}' is not a whole number"
_T_TEXT = "'{}' must be text"
_T_U64 = "'{}' must be from 0 to 18446744073709551615"
_OCC_GRAPH = "an occurrence refers to a graph that is not given"
_OCC_VERTEX = "an occurrence maps to a vertex that is not in its graph"
_OCC_TWO = "an occurrence must have exactly 2 items"
_OCC_ROW = ("an occurrence row must be a pair (a list or tuple of 2 items) or a dict with exactly the keys 'graph', "
            "'host_vertex' and 'host_source'" + _SEE)
_OCC_SOURCES = "an occurrence's host sources are not its graph's vertex sources at its host vertices"
_ROW_KEYS = frozenset(("graph", "host_vertex", "host_source"))
_ARC_ITEMS = "an arc must have exactly 2 items"
_ARC_OUTSIDE = "an arc refers to a pattern that is not in the result"
_NOT_A_GRAPH = "the object universe has a position that is not a graph"
_COUNT_MISMATCH = "the record's object count does not match its object universe"
_OBJECTS_NEGATIVE = "the record's object count is not a whole number from 0 up"
_OBJECTS_MORE = "the record has more objects than there are graphs"
_PATTERN_NOT_GRAPH = "a pattern's extent has a member that is not a graph"
_GP_NOT_GRAPH = "a graph pattern's extent has a member that is not a graph"
_PATTERN_OUTSIDE = "a pattern's extent has a member that is not in the object universe"
_GP_OUTSIDE = "a graph pattern's extent has a member that is not in the object universe"
# An extent is a set: a member named twice would count twice in its support. Refused, never deduplicated (E50).
_PATTERN_REPEATED = "a pattern's extent names the same object more than once"
_GP_REPEATED = "a graph pattern's extent names the same object more than once"
_W_SETTINGS = ("objects", "min_support", "delta_threshold", "max_graph_size")    # the cap keeps its own text


def _save_seq(value, field, fail, allow_range=False):
    """The items of a list or tuple, or of a subclass of one, read by their stored items (a new list), or a range where the
    field allows one. Anything else is refused by its type with the field's text, WITHOUT being read or iterated."""
    kind = type(value)
    if issubclass(kind, list):
        return list(list.__iter__(value))
    if issubclass(kind, tuple):
        return list(tuple.__iter__(value))
    if allow_range and kind is range:
        return value
    raise fail((_T_SEQ_RG if allow_range else _T_SEQ).format(field))


def _save_whole(value, fail, bool_text, other_text):
    """A whole number: True and False refused first (bool_text), then an int or int subclass read by its stored value (an
    exact int); anything else refused (other_text)."""
    if value is True or value is False:
        raise fail(bool_text)
    if issubclass(type(value), int):
        return int.__int__(value)
    raise fail(other_text)


def _save_text(value, field, fail):
    """Text: a str or str subclass, read by its stored text (an exact str) that can be written as UTF-8; anything else is
    refused with the field's text."""
    text = _engine_text(value)
    if text is None:
        raise fail(_T_TEXT.format(field))
    return text


def _is_mapping(value):
    import collections.abc
    return issubclass(type(value), collections.abc.Mapping)


def _save_items(value, field, fail, mappings, names=False):
    """The stored items of a dict (or subclass); with `mappings` (the package's sgp_miner_api routes), also those of a
    registered mapping, read by one call of its items(), and, for provenance and diagnostics (`names`), of any object whose
    type has items(), read by one call. Anything else is refused by its type, without being read."""
    kind = type(value)
    if issubclass(kind, dict):
        return _dict_items(value)
    if mappings and (_is_mapping(value) or (names and callable(getattr(kind, "items", None)))):
        return list(value.items())
    raise fail((_T_MAP_M if mappings else _T_MAP).format(field))


def _host_shape(g):
    """(vertex count, labels or None for an attributed graph, sources) of a graph of the private snapshot."""
    if "vertex_labels" in g or "vertex_attributes" not in g:
        labels = g.get("vertex_labels", [])
        return len(labels), labels, g.get("vertex_sources", [])
    return len(g["vertex_attributes"]), None, g.get("vertex_sources", [])


_GRAPH_READ = ("vertex_labels", "vertex_attributes", "vertex_sources", "edges", "object_id")


def _save_attributes(value, field, item, fail, mappings):
    """One attribute row or attributed edge label: a dict (with `mappings` also a registered mapping, one call of items())
    whose names and values are text (by stored text, UTF-8); anything else is refused with fixed text."""
    stored = _snap_dict({}, "", items=_save_items(value, field, fail, mappings))
    out = {}
    for key, text in stored.items():
        if type(key) is not str:
            raise fail(_T_TEXT.format(item))
        out[key] = _save_text(text, item, fail)
    return out


def _text_seq(value, field, item, fail, memo=None):
    """A sequence of text by the contract, as a tuple of exact str: a caller's exact tuple of exact str is shared; a list
    or tuple of at least _MEMO_MIN items met again in the same request gives the same tuple (the graph reader's memo)."""
    if type(value) is tuple and all(type(x) is str for x in tuple.__iter__(value)):
        if all(_engine_text(x) is not None for x in tuple.__iter__(value)):
            return value
    key = (id(value), "text")
    if memo is not None and key in memo:
        return memo[key][1]
    out = tuple(_save_text(x, item, fail) for x in _save_seq(value, field, fail))
    if memo is not None and len(out) >= _MEMO_MIN:
        memo[key] = (value, out)                      # the original is kept alive while the request is read
    return out


def _save_graphs(graphs, fail, mappings=False, save=True, memo=None):
    """The request's graphs (step 4), read once: the graph list, each graph (a dict by its stored items; with `mappings`
    a mapping by one call of its items()), its labels, sources and edges, each checked by the contract into a tuple of
    exact dicts of exact values. Canonical: 'edges' is always present (an empty tuple when not given). Keys that are
    not read (metadata, id, others) are not copied. save=False (build_document): an attributed edge label may be text."""
    out = []
    for at, graph in enumerate(_save_seq(graphs, "graphs", fail)):
        stored = _snap_dict({}, "", items=_save_items(graph, "graph", fail, mappings))
        g = {key: stored[key] for key in _GRAPH_READ if key in stored}     # metadata, id and other keys: not copied
        if "vertex_labels" in g:
            g["vertex_labels"] = _text_seq(g["vertex_labels"], "vertex_labels", "vertex label", fail, memo)
        if "vertex_attributes" in g:
            g["vertex_attributes"] = tuple(_save_attributes(x, "vertex_attributes", "vertex attribute", fail, mappings)
                                           for x in _save_seq(g["vertex_attributes"], "vertex_attributes", fail))
        n, labels, _ = _host_shape(g)
        if "vertex_sources" in g:
            g["vertex_sources"] = _text_seq(g["vertex_sources"], "vertex_sources", "vertex source", fail, memo)
            if g["vertex_sources"] and len(g["vertex_sources"]) != n:
                raise fail(f"graph {at}: 'vertex_sources' must be empty or have one entry per vertex")
        given = g.get("edges", ())
        kind = type(given)
        size = list.__len__(given) if issubclass(kind, list) else tuple.__len__(given) if issubclass(kind, tuple) else 0
        key = (id(given), "edges", n, labels is None, save, mappings)     # the rules an edge list is read by
        hit = memo.get(key) if memo is not None and size >= _MEMO_MIN else None
        if hit is not None:                           # the same caller edge list, met again: the same private tuple
            g["edges"] = hit[1]
            if "object_id" in g:
                g["object_id"] = _save_text(g["object_id"], "object_id", fail)
            out.append(g)
            continue
        edges = []
        for edge in _save_seq(given, "edges", fail):
            edge = _save_seq(edge, "edge", fail)
            if len(edge) != 3:
                raise fail(f"graph {at}: each edge must have 3 items")
            for i in (0, 1):
                edge[i] = _save_whole(edge[i], fail, _T_BOOL_END, _T_WHOLE.format("edge endpoint"))
                if not (0 <= edge[i] < n and edge[i] < _U32):
                    raise fail(f"graph {at}: an edge endpoint is not a vertex of the graph")
            if labels is not None:
                edge[2] = _save_text(edge[2], "edge label", fail)
            elif not save and issubclass(type(edge[2]), str):
                edge[2] = _save_text(edge[2], "edge label", fail)      # build_document: not a save
            else:                                 # an attributed graph: a dict of text -> text (plain text refused)
                edge[2] = _save_attributes(edge[2], "edge attributes", "edge attribute", fail, mappings)
            edges.append(tuple(edge))
        g["edges"] = tuple(edges)
        if memo is not None and size >= _MEMO_MIN:
            memo[key] = (given, g["edges"])           # the memo keeps the caller's list alive while the request is read
        if "object_id" in g:
            g["object_id"] = _save_text(g["object_id"], "object_id", fail)
        out.append(g)                                 # a new exact dict, built here
    for at, g in enumerate(out):                      # every labelled graph needs at least one vertex (as before)
        if "vertex_labels" in g and len(g["vertex_labels"]) == 0:
            raise fail(_NO_VERTICES.format(at))
    return tuple(out)


def _walk_seq(value, field, fail, allow_range=False):
    """In a request: a tuple (or a range where allowed); anything else (a caller object kept unread) is refused by its
    type, unread."""
    kind = type(value)
    if kind is tuple or (allow_range and kind is range):
        return value
    raise fail((_T_SEQ_RG if allow_range else _T_SEQ).format(field))


def _walk_whole(seq, i, fail, bool_text, other_text):
    """Item i of a request container read as a whole number (the reader already gave the stored value)."""
    return _save_whole(seq[i], fail, bool_text, other_text)


def _walk_text(seq, i, field, fail):
    return _save_text(seq[i], field, fail)


def _walk_dict(value, field, fail, mappings, top=None):
    if type(value) is not dict:                   # the request's own dicts are exact dicts (K11)
        raise fail(top or (_T_MAP_M if mappings else _T_MAP).format(field))
    return value


def _save_universe(record, n, fail):
    """The record's object universe, checked: a list, tuple or range; members whole numbers (True and False first) that are
    positions of the n graphs, each once, as many as `objects`. Returns (members, D8): the members for the extent checks
    (a set, or a range), and D8, THE written object universe of the save: the record's list in its stored order, or (empty
    or absent) the first `objects` graphs, as a tuple. A range is replaced, once checked, by the tuple of its members.
    Where the record has no object count (it is a required member on every save route, E47) both are None."""
    objects = record.get("objects", _ABSENT)
    if objects is not _ABSENT:
        objects = _walk_whole(record, "objects", fail, _T_BOOL_NUM.format("objects"), _T_WHOLE.format("objects"))
        if objects < 0:
            raise fail(_OBJECTS_NEGATIVE)
        if objects > n:
            raise fail(_OBJECTS_MORE)
    if "object_universe" not in record:
        return (None, None) if objects is _ABSENT else (range(objects), tuple(range(objects)))  # range membership
    universe = _walk_seq(record["object_universe"], "object_universe", fail, allow_range=True)
    if type(universe) is range:
        if universe and not (0 <= universe[0] < n and 0 <= universe[-1] < n):
            raise fail(_NOT_A_GRAPH)
        dict.__setitem__(record, "object_universe", tuple(universe))     # the request's own record (step 7)
        members, size = universe, len(universe)
    else:
        members = set()
        for i in range(len(universe)):
            w = _walk_whole(universe, i, fail, _TRUE_OR_FALSE, _T_WHOLE.format("object_universe"))
            if not 0 <= w < n:
                raise fail(_NOT_A_GRAPH)
            members.add(w)
        size = len(universe)
    if size == 0:                                     # an empty universe counts as no list: the first `objects` graphs
        return (None, None) if objects is _ABSENT else (range(objects), tuple(range(objects)))
    if objects is not _ABSENT and size != objects:
        raise fail(_COUNT_MISMATCH)
    if len(members) != size:
        raise fail(_REPEATED_SELECTION)
    return members, tuple(record["object_universe"])


def _refuse_repeated_member(seen, w, fail, repeated):
    """E50, the one extent-uniqueness check of every route that takes a caller's extent: an extent names each object at
    most once. `seen` holds the extent's members checked so far; a member already in it is refused at its second
    occurrence (with `fail(repeated)`), after that member's own checks. Never deduplicated."""
    if w in seen:
        raise fail(repeated)
    seen.add(w)


def _walk_extent(holder, field, n, members, fail, not_graph, outside, repeated):
    extent = _walk_seq(holder["extent"], field, fail)
    seen = set()
    for i in range(len(extent)):
        w = _walk_whole(extent, i, fail, _TRUE_OR_FALSE, _T_WHOLE.format("extent"))
        if not 0 <= w < n:
            raise fail(not_graph)
        if members is not None and w not in members:
            raise fail(outside)
        _refuse_repeated_member(seen, w, fail, repeated)   # E50: at its second occurrence, after the member's own checks


def _walk_u64(holder, name, fail):
    if name in holder:
        w = _walk_whole(holder, name, fail, _T_BOOL_NUM.format(name), _T_WHOLE.format(name))
        if not 0 <= w < _U64:
            raise fail(_T_U64.format(name))


# E47: the result members each route's writer reads unconditionally (THE required-members table). Taken from the binding
# source (engine/source/python/src/_sgpminer.cpp: the Item(..., true) reads of py_save_result and ToRunFromPy, and
# ToLabeledGraph's 'vertex_labels', which every save's canonical_serialization call reads) and from the memory-saving
# writer's unconditional reads (lib/streaming_interchange.py _document, _graph_pattern_json, _config_json);
# tests/test_required_members.py checks the table against both sources. Not listed: a graph pattern's 'id' (a save
# refuses a missing one with T-GP-ID; build_document reads 'id' and 'canonical' as given) and the save's own derived
# 'canonical'. A missing member is refused at step 7 (T-NEED), in the route's class, before any compiled call or file.
_T_NEED = "a result part is missing: '{}'" + _SEE
_REQUIRED = {
    "result": {"result": ("patterns", "arcs", "graph_patterns", "record"), "pattern": ("extent", "delta"),
               "graph_pattern": ("vertex_labels", "extent"), "record": ("objects", "final_threshold", "engine_version")},
    "concept": {"result": ("patterns", "arcs", "record"), "pattern": ("extent", "delta"),
                "graph_pattern": ("vertex_labels",), "record": ("objects", "final_threshold", "engine_version")},
    "streaming": {"result": ("patterns", "arcs", "graph_patterns", "record"), "pattern": ("extent", "delta"),
                  "graph_pattern": ("vertex_labels", "edges", "extent"),
                  "record": ("objects", "final_threshold", "engine_version", "input_graphs", "provenance",
                             "wall_seconds", "diagnostics")},
}


def _require_members(holder, need, part, fail):
    """E47: every member of `part` the route's writer reads must be in `holder` (in the table's order)."""
    if need is not None:
        for name in need[part]:
            if name not in holder:
                raise fail(_T_NEED.format(name if part == "result" else part + "." + name))


def _check_save_inputs(r, G, fail, rows=True, mappings=False, top=None, save=True, need=None):
    """ONE walk over a request's result (step 7, made by _save_normalize, the same reader on every route), against the
    request's graphs G, applying the contract to every field that is written: containers by type (a caller object kept
    unread is refused unread), whole numbers (True and False first), text, ranges, the object universe, arcs and
    occurrence rows. A dict occurrence row is checked (with its sources rule) and then replaced, in the request's own
    graph pattern, by its pair. rows=False (fca.save): rows are checked for shape, positions, ranges and sources only.
    `top`: the text for a result or record that is not a dict (the sgp_miner_api routes keep their own). save=False
    (build_document): a graph pattern's vertex_sources (not written) is not checked. `need`: the route's row of the
    required-members table (E47; None: not checked). Returns D8 (_save_universe), or None without a record."""
    _walk_dict(r, "result", fail, mappings, top)
    _require_members(r, need, "result", fail)
    n = len(G)
    members = universe = None
    record = r.get("record", _ABSENT)
    if record is not _ABSENT:
        _walk_dict(record, "record", fail, mappings, top)
        _require_members(record, need, "record", fail)
        for name in ("input_graphs", "final_threshold"):
            _walk_u64(record, name, fail)
        if "engine_version" in record:
            _walk_text(record, "engine_version", "engine_version", fail)
        members, universe = _save_universe(record, n, fail)
        for name in ("provenance", "diagnostics", "effective_config"):
            if name in record:
                _walk_dict(record[name], name, fail, mappings)
    patterns = r.get("patterns", _ABSENT)
    count = None
    if patterns is not _ABSENT:
        patterns = _walk_seq(patterns, "patterns", fail)
        count = len(patterns)
        for p in patterns:
            _walk_dict(p, "pattern", fail, mappings)
            _require_members(p, need, "pattern", fail)
            if "extent" in p:
                _walk_extent(p, "extent", n, members, fail, _PATTERN_NOT_GRAPH, _PATTERN_OUTSIDE, _PATTERN_REPEATED)
            _walk_u64(p, "delta", fail)
    if "arcs" in r and type(r["arcs"]) is _LazyArcs:
        r["arcs"].count, r["arcs"].fail = count, fail     # checked arc by arc as the document is built
    elif "arcs" in r:
        arcs = _walk_seq(r["arcs"], "arcs", fail)
        for arc in arcs:
            arc = _walk_seq(arc, "arc", fail)
            if len(arc) != 2:
                raise fail(_ARC_ITEMS)
            for i in (0, 1):
                w = _walk_whole(arc, i, fail, _T_BOOL_NUM.format("arc"), _T_WHOLE.format("arc"))
                if not 0 <= w < (count if count is not None else _U64):
                    raise fail(_ARC_OUTSIDE)
    if "graph_patterns" in r:
        mismatch = _loaded_route_text(r) if rows else None
        for at, d in enumerate(_walk_seq(r["graph_patterns"], "graph_patterns", fail)):
            _require_members(_walk_dict(d, "graph pattern", fail, mappings), need, "graph_pattern", fail)
            _walk_gp(at, d, G, n, members, fail, rows, mismatch, save)
    return universe


def _walk_gp(at, d, G, n, members, fail, rows, mismatch, save=True):
    for key, field in (("id", "graph pattern id"), ("canonical", "graph pattern canonical")):
        if key in d and (key != "id" or not save):    # a save's pattern id is governed by rule V (step 9, T-BAD-ID)
            _walk_text(d, key, field, fail)
    labels = None
    if "vertex_labels" in d:
        labels = _walk_seq(d["vertex_labels"], "graph pattern vertex_labels", fail)
        for i in range(len(labels)):
            _walk_text(labels, i, "graph pattern vertex label", fail)
    edges = ()
    if "edges" in d:
        edges = _walk_seq(d["edges"], "graph pattern edges", fail)
        for edge in edges:
            edge = _walk_seq(edge, "graph pattern edge", fail)
            if len(edge) != 3:
                raise fail(f"graph pattern {at}: each edge must have 3 items")
            for i in (0, 1):
                w = _walk_whole(edge, i, fail, _T_BOOL_END, _T_WHOLE.format("edge endpoint"))
                if not (0 <= w < _U32 and (labels is None or w < len(labels))):
                    raise fail(f"graph pattern {at}: an edge endpoint is not a vertex of the graph")
            _walk_text(edge, 2, "graph pattern edge label", fail)
    if save and "vertex_sources" in d:
        sources = _walk_seq(d["vertex_sources"], "graph pattern vertex_sources", fail)
        for i in range(len(sources)):
            _walk_text(sources, i, "graph pattern vertex source", fail)
    if "extent" in d:
        _walk_extent(d, "graph pattern extent", n, members, fail, _GP_NOT_GRAPH, _GP_OUTSIDE, _GP_REPEATED)
    if "occurrences" in d:
        occs = _walk_seq(d["occurrences"], "occurrences", fail)
        pattern = (labels, edges) if labels is not None else None
        cache = {}
        pairs = None
        for i in range(len(occs)):
            pair = _walk_row(occs, i, G, fail, pattern if rows else None, cache, mismatch, rows)
            if pair is not None and pairs is None:
                pairs = list(occs[:i])
            if pairs is not None:
                pairs.append(pair if pair is not None else occs[i])
        if pairs is not None:                         # a dict row became its pair: the request's own graph pattern
            dict.__setitem__(d, "occurrences", tuple(pairs))


def _walk_row(occs, i, G, fail, pattern, cache, mismatch, rows):
    """One occurrence row, in the order: shape; graph and host positions whole numbers (True and False first); graph
    range; host range (below 2^32, the vertices and, when listed, the sources); a dict row's host_source and the sources
    rule; one-to-one; embedding. Returns the pair that replaces a dict row, else None."""
    one = occs[i]
    kind = type(one)
    if kind is dict:
        if set(one) != _ROW_KEYS:
            raise fail(_OCC_ROW)
        graph, hv = one["graph"], one["host_vertex"]
    elif kind is tuple:
        if len(one) != 2:
            raise fail(_OCC_TWO)
        graph, hv = one[0], one[1]
    else:
        raise fail(_OCC_ROW)
    hv = _walk_seq(hv, "host_vertex", fail)
    w = _save_whole(graph, fail, _OCC_NOT_WHOLE, _OCC_NOT_WHOLE)
    hvs = tuple(_save_whole(v, fail, _OCC_NOT_WHOLE, _OCC_NOT_WHOLE) for v in hv)
    if not 0 <= w < len(G):
        raise fail(_OCC_GRAPH)
    vertices, labels, sources = _host_shape(G[w])
    for v in hvs:
        if not (0 <= v < _U32 and v < vertices and (not sources or v < len(sources))):
            raise fail(_OCC_VERTEX)
    replaced = None
    if kind is not tuple:
        given = _walk_seq(one["host_source"], "host_source", fail)
        given = [_save_text(x, "host_source", fail) for x in given]
        if given != ([sources[v] for v in hvs] if sources else []):
            raise fail(_OCC_SOURCES)
        replaced = (w, hvs)
    if pattern is not None:
        p_labels, p_edges = pattern
        if len(hvs) != len(p_labels) or len(set(hvs)) != len(hvs):
            raise fail(_OCC_NOT_ONE_TO_ONE)
        tier2 = mismatch or _OCC_NOT_EMBEDDING
        if labels is not None and any(labels[v] != p_labels[x] for x, v in enumerate(hvs)):
            raise fail(tier2)
        if w not in cache:
            cache[w] = {(min(e[0], e[1]), max(e[0], e[1])): e[2] for e in G[w].get("edges", ())}
        pairs = cache[w]
        for e in p_edges:
            if not (e[0] < len(hvs) and e[1] < len(hvs)):
                raise fail(_OCC_NOT_EMBEDDING)            # the pattern's own edge list: not a property of the graphs
            u, v = hvs[e[0]], hvs[e[1]]
            found = pairs.get((min(u, v), max(u, v)), _NO_EDGE)
            if found is _NO_EDGE or (labels is not None and found != e[2]):
                raise fail(tier2)
    return replaced


# ---- The ONE reader of a save's result (_save_normalize), used by the boundary _build_save_request. ----
_PROVENANCE_VALUE = "a provenance name or value is not text; such a file could not be loaded"
_ALIAS_DIFFER = "'occurrences' and 'collect_occurrences' are both given with different values"
_UNKNOWN_NAME = "'{}' is an invalid keyword argument for this function"
_ATTRIBUTED_LOAD = ("load_result(path, graphs) checks a saved result against labelled graphs only (graphs with "
                    "'vertex_labels'); a graph with 'vertex_attributes' and no 'vertex_labels' cannot be given")
_WHOLE_SETTINGS = ("objects", "min_support", "delta_threshold", "max_pattern_number", "max_graph_size")


class _LazyArcs:
    """build_document only (not a save): an arcs iterable that is not a list or tuple, kept as given and checked arc by
    arc, with the shared rules, while the document is built."""
    __slots__ = ("given", "count", "fail")

    def __init__(self, given):
        self.given, self.count, self.fail = given, None, Error

    def __iter__(self):
        fail, count = self.fail, self.count
        for arc in self.given:
            arc = _save_seq(arc, "arc", fail)
            if len(arc) != 2:
                raise fail(_ARC_ITEMS)
            for i in (0, 1):
                arc[i] = _save_whole(arc[i], fail, _T_BOOL_NUM.format("arc"), _T_WHOLE.format("arc"))
                if not 0 <= arc[i] < (count if count is not None else _U64):
                    raise fail(_ARC_OUTSIDE)
            yield arc


def _read_pairs(given, fail, top):
    """What items() of a result or record that is not a dict gave, read once, as (name, value) pairs; anything else is
    refused with the route's text for a result or record that is not read as a mapping."""
    try:
        given = iter(given)
    except TypeError:
        raise fail(top) from None
    out = []
    for item in given:
        kind = type(item)
        if issubclass(kind, tuple):
            pair = tuple(tuple.__iter__(item))
        elif issubclass(kind, list):
            pair = tuple(list.__iter__(item))
        else:
            raise fail(top)
        if len(pair) != 2:
            raise fail(top)
        out.append(pair)
    return out


def _name_text(key):
    """A name's exact text (a str subclass by its stored text), or None for a name that is not text."""
    if type(key) is str:
        return key
    if issubclass(type(key), str):
        return str.__str__(key)
    return None


def _read_items(value, mappings, fail, protocol=False, items_only=False, top=None, wanted=None):
    """The items of a dict field, read ONCE, or None when `value` is not a representation the field accepts (it is then
    kept unread, and the walk refuses it by its type). A dict (or subclass): its stored items. With `mappings` (the
    sgp_miner_api routes): a registered mapping by one call of items(); for the result and the record (`protocol`) also
    an object whose type has __getitem__ and items() (that function, looked up once on the type, called once) or keys()
    (looked up once on the type, called once; then one lookup per key of the field's names `wanted` only); for provenance
    and diagnostics (`items_only`) any object whose own `items` (looked up ONCE on the object) is callable: that callable
    is called once."""
    kind = type(value)
    if issubclass(kind, dict):
        return _dict_items(value)
    if not mappings:
        return None
    if _is_mapping(value):
        return _read_pairs(value.items(), fail, top) if protocol else list(value.items())
    if protocol and getattr(kind, "__getitem__", None) is not None:
        items = getattr(kind, "items", None)
        if callable(items):
            return _read_pairs(items(value), fail, top)
        keys = getattr(kind, "keys", None)
        if callable(keys):
            got = keys(value)
            try:
                got = iter(got)
            except TypeError:
                raise fail(top) from None
            return [(key, value[key]) for key in list(got) if wanted is None or _name_text(key) in wanted]
    if items_only:
        items = getattr(value, "items", None)
        if callable(items):
            return list(items())
    return None


def _read_keys(items, name_key=None):
    """{name: value} from items read once: an exact text name is kept; a name of a text subclass becomes its exact text (an
    exact name with the same text wins; two such names with the same text are refused); any other name becomes a stand-in
    that no field name matches (name_key(name) for provenance and diagnostics names, else an _OtherKey)."""
    exact = {key for key, _ in items if type(key) is str}
    out, converted = {}, set()
    for key, item in items:
        if type(key) is not str:
            if issubclass(type(key), str):
                key = str.__str__(key)
                if key in exact:
                    continue
                if key in converted:
                    raise TypeError(_SAME_TEXT_KEYS)
                converted.add(key)
            else:
                key = name_key(key) if name_key is not None else _OtherKey()
        out[key] = item
    return out


def _read_whole(value):
    """A whole-number leaf: an int subclass by its stored value; True, False, an exact int and anything else as given (a
    leaf: never iterated; the walk refuses what is not a whole number)."""
    kind = type(value)
    if kind is not int and kind is not bool and issubclass(kind, int):
        return int.__int__(value)
    return value


def _read_text(value):
    """A text leaf: a str subclass by its stored text when that can be written as UTF-8; anything else as given (the walk
    refuses it)."""
    if type(value) is str:
        return value
    text = _engine_text(value)
    return value if text is None else text


_SHAREABLE = {_read_whole: int, _read_text: str}


_MEMO_MIN = 64        # K12: the shortest caller list or tuple that the reader's memo remembers


def _read_seq(value, item=None, memo=None):
    """A list or tuple (or subclass) by its stored items, as a NEW tuple, each item read by `item`; anything else is kept
    unread (the walk refuses it by its type; a range is kept for the walk to check). A caller's exact tuple whose items
    are all exact values of the item's kind (int for whole numbers, str for text) cannot change and is shared as it is;
    a caller list or tuple of at least _MEMO_MIN items met again under the same rule gives the same tuple (the memo keeps
    the original alive while the result is read). A shorter one is copied each time it is met (as before the request):
    the memo's entry would cost about as much as the copy it saves, so the memo stays small beside the copy (K12)."""
    kind = type(value)
    leaf = _SHAREABLE.get(item)
    if kind is tuple and leaf is not None and all(type(x) is leaf for x in tuple.__iter__(value)):
        if leaf is int or all(_engine_text(x) is not None for x in tuple.__iter__(value)):
            return value
    if issubclass(kind, list):
        stored, size = list.__iter__(value), list.__len__(value)
    elif issubclass(kind, tuple):
        stored, size = tuple.__iter__(value), tuple.__len__(value)
    else:
        return value
    if size < _MEMO_MIN:
        memo = None                                   # a short sequence: copied, not remembered (K12)
    key = (id(value), id(item))
    if memo is not None:
        hit = memo.get(key)
        if hit is not None:
            return hit[1]
    out = tuple(stored) if item is None else tuple(item(x) for x in stored)
    if memo is not None:
        memo[key] = (value, out)
    return out


def _read_plain(value, mappings, depth=0):
    """A compared (never written) value, the run settings: dicts (and, with `mappings`, registered mappings) and lists or
    tuples copied by their stored items into new exact dicts and tuples, text and whole numbers by their stored values;
    anything else stands as _UNREADABLE (a recheck that meets it refuses)."""
    kind = type(value)
    if value is None or kind is bool or kind is float:
        return value
    if issubclass(kind, int):
        return int.__int__(value)
    if issubclass(kind, str):
        return str.__str__(value)
    if depth > 8:
        return _UNREADABLE
    if issubclass(kind, (list, tuple)):
        return tuple(_read_plain(x, mappings, depth + 1) for x in _read_seq(value))
    items = _read_items(value, mappings, Error) if (issubclass(kind, dict) or mappings) else None
    if items is None:
        return _UNREADABLE
    return dict((k, _read_plain(v, mappings, depth + 1)) for k, v in _read_keys(items).items())


_RESULT_FIELDS = frozenset(("patterns", "arcs", "graph_patterns", "record", "object_stable_ids", "object_id_method"))
_RECORD_FIELDS = frozenset(("objects", "input_graphs", "final_threshold", "object_universe", "provenance", "diagnostics",
                            "effective_config", "wall_seconds", "engine_version", "label_scheme_token", "input_graphs_sha256"))
_EFFECTIVE_READ = frozenset(("min_support", "delta_threshold", "max_pattern_number", "adjust_threshold", "max_graph_size",
                             "include_single_vertex", "support_universe", "tie_rule", "label_scheme", "object_id_scheme"))


class _Deferred:
    """In a save's request: a diagnostic value as the caller gave it, not yet converted. Step 8 converts it (once, by
    _as_double) only after its own name and NUL checks, in stored order (name, NUL, then value; E36), so no conversion
    of a record's later value runs once an earlier item has refused the record."""
    __slots__ = ("value",)

    def __init__(self, value):
        self.value = value


def _save_normalize(result, fail, mappings=False, top=None, name_key=None, lazy_arcs=False, memo=None, save=True):
    """THE reader of a save's result (step 6), on every save route: each field of the supported-input contract is read
    ONCE, by its field's rule, into the request's new exact dicts and tuples: its kind is checked BEFORE it is read (a dict
    field is read only if it is a dict or, with `mappings`, a mapping; a sequence field only if it is a list or tuple, by
    stored items); a value of another kind is kept unread for the walk to refuse by its type, so nothing given in the wrong
    place is iterated or looked up. Whole numbers and text are read by their stored values. A dict occurrence row keeps
    its exact set of names (any other name, text or not, is then refused). Provenance values are read by their stored
    text (a value that is not text is refused by _refuse_provenance_values), and wall_seconds made a number (_as_double,
    once), here; a save's diagnostic values are kept unconverted (_Deferred) and made numbers at step 8, after their
    names (build_document, not a save, converts them here). Names that no field has are neither read nor copied; of
    effective_config only the compared settings are read. An identity value that cannot be read is kept as _UNREADABLE (refused by the
    recheck). `name_key`: the route's stand-in for a provenance or diagnostics name that is not text. `lazy_arcs`
    (build_document only): an arcs iterable that is not a list or tuple is checked as it is read. `save`: a diagnostic
    value is kept as _Deferred for step 8 (build_document, not a save, converts it, or refuses it, here)."""

    def mapping(value, build, protocol=False, items_only=False, wanted=None):
        items = _read_items(value, mappings, fail, protocol, items_only, top, wanted)
        return value if items is None else build(_read_keys(items, name_key if items_only else None))

    def fields(spec):
        def build(src):
            return dict((key, rule(src[key])) for key, rule in spec if key in src)
        return build

    def seq(item):
        return lambda value: _read_seq(value, item, memo)

    def edge(value):
        stored = _read_seq(value)
        if type(stored) is tuple and len(stored) == 3:
            stored = (_read_whole(stored[0]), _read_whole(stored[1]), _read_text(stored[2]))
        return stored

    def row(value):
        kind = type(value)
        if issubclass(kind, (list, tuple)):
            stored = _read_seq(value)
            if len(stored) == 2:
                stored = (_read_whole(stored[0]), _read_seq(stored[1], _read_whole, memo))
            return stored

        def build(src):                           # every name kept: any other than the three is refused by the walk
            rules = {"graph": _read_whole, "host_vertex": seq(_read_whole), "host_source": seq(_read_text)}
            return dict((key, (rules[key](item) if type(key) is str and key in rules else None))
                       for key, item in src.items())
        return mapping(value, build)

    def provenance(src):                          # values by stored text; others refused by _refuse_provenance_values
        return dict((key, _read_text(value)) for key, value in src.items())

    def number(value, field="wall_seconds"):
        n = _as_double(value)
        if n is None:
            raise fail(_NOT_A_NUMBER)
        if not _writable_number(n):                   # E19: every route refuses what "%.6f" cannot write exactly
            raise fail(_T_NUM.format(field))
        return n

    def measurement(value):                           # a save: converted at step 8, after its name (E36)
        return _Deferred(value)

    def measurements(src):
        return dict((key, (measurement if save else lambda v: number(v, "diagnostics"))(value))
                    for key, value in src.items())

    def universe(value):
        return value if type(value) is range else _read_seq(value, _read_whole, memo)

    def stored_text(value):
        text = _read_text(value)
        return text if type(text) is str else _UNREADABLE

    def ids(value):
        s = _read_seq(value, _read_text, memo)
        return s if type(s) is tuple and all(type(x) is str for x in s) else _UNREADABLE

    def arcs(value):
        if lazy_arcs and not issubclass(type(value), (list, tuple)):
            return _LazyArcs(value)
        return _read_seq(value, arc_item, memo)

    arc_item = seq(_read_whole)

    def scalar(value):                            # #8: a scalar run setting; a container is never iterated (E15)
        kind = type(value)
        if value is None or kind is bool or kind is float:
            return value
        if issubclass(kind, int):
            return int.__int__(value)
        if issubclass(kind, str):
            return str.__str__(value)
        return _UNREADABLE

    def run_scheme(value):                        # #8: name, vertex_attributes, edge_attributes and token only
        items = _read_items(value, mappings, fail) if (issubclass(type(value), dict) or mappings) else None
        if items is None:
            return _UNREADABLE
        src = _read_keys(items)
        out = {}
        for key in ("name", "token"):
            if key in src:
                out[key] = scalar(src[key])
        for key in ("vertex_attributes", "edge_attributes"):
            if key in src:
                item = src[key]
                out[key] = _read_seq(item, _read_text) if issubclass(type(item), (list, tuple)) else _UNREADABLE
        return out

    def effective(src):
        return dict((k, run_scheme(x) if k == "label_scheme" else scalar(x)) for k, x in src.items()
                    if k in _EFFECTIVE_READ)

    pattern = fields((("extent", seq(_read_whole)), ("delta", _read_whole)))
    graph_pattern = fields((("id", _read_text), ("canonical", _read_text), ("vertex_labels", seq(_read_text)),
                            ("vertex_sources", seq(_read_text)), ("edges", seq(edge)), ("extent", seq(_read_whole)),
                            ("occurrences", seq(row)), ("occurrence_sources", seq(seq(_read_text)))))
    record = fields((("objects", _read_whole), ("input_graphs", _read_whole), ("final_threshold", _read_whole),
                     ("object_universe", universe),
                     ("provenance", lambda v: mapping(v, provenance, items_only=True)),
                     ("diagnostics", lambda v: mapping(v, measurements, items_only=True)),
                     ("effective_config", lambda v: mapping(v, effective)),
                     ("wall_seconds", number), ("engine_version", _read_text), ("label_scheme_token", stored_text),
                     (_RUN_GRAPHS, stored_text)))
    top_fields = fields((("patterns", seq(lambda v: mapping(v, pattern))), ("arcs", arcs),
                         ("graph_patterns", seq(lambda v: mapping(v, graph_pattern))),
                         ("record", lambda v: mapping(v, record, protocol=True, wanted=_RECORD_FIELDS)),
                         ("object_stable_ids", ids), ("object_id_method", stored_text)))
    return mapping(result, top_fields, protocol=True, wanted=_RESULT_FIELDS)


def _refuse_provenance_values(result, fail=Error, nul=False):
    """In the request: the record's provenance, item by item in stored order (the first fault decides): a name that is
    not text, or a value that is not text (the reader keeps text by its stored text), is refused (T-PROV-VAL); with
    `nul` (the routes with the record rules) a name with a NUL character is refused with its own text. On every save
    route, before anything is staged and before any compiled call (load_result refuses such a file)."""
    record = result.get("record") if isinstance(result, dict) else None
    names = record.get("provenance", _ABSENT) if isinstance(record, dict) else _ABSENT
    if names is _ABSENT:
        return                                        # absent: nothing to check (None is refused by the walk before)
    if not isinstance(names, dict):
        raise fail(_PROVENANCE_VALUE)
    for name, value in names.items():
        if type(name) is not str or _engine_text(name) is None:
            raise fail(_PROVENANCE_VALUE)
        if nul and "\x00" in name:
            raise fail(_NUL_NAME)
        if type(value) is not str or _engine_text(value) is None:
            raise fail(_PROVENANCE_VALUE)


_NUL_NAME = "a provenance or diagnostics name contains a NUL character; such a file could not be loaded"


def _refuse_diagnostics(result, fail=Error, nul=False):
    """Step 8, in the request: the record's diagnostics item by item in stored order (the first fault decides): a name
    that is not text (the reader keeps a text subclass by its stored text) is refused with T-NUM('diagnostics'); with
    `nul` a name with a NUL character is refused with its own text; then its value is made a number (_as_double, once;
    only now, after its name) and one that cannot be written is refused with the reader's text (T-NUM or 'is not a
    number'); the number replaces the value in the request's own dict. Before anything is staged and before any
    compiled call."""
    record = result.get("record") if isinstance(result, dict) else None
    names = record.get("diagnostics") if isinstance(record, dict) else None
    if not isinstance(names, dict):
        return
    for name, value in names.items():
        if type(name) is not str:
            raise fail(_T_NUM.format("diagnostics"))
        if nul and "\x00" in name:
            raise fail(_NUL_NAME)
        if type(value) is _Deferred:
            number = _as_double(value.value)
            if number is None:
                raise fail(_NOT_A_NUMBER)
            if not _writable_number(number):          # E19: every route refuses what "%.6f" cannot write exactly
                raise fail(_T_NUM.format("diagnostics"))
            dict.__setitem__(names, name, number)     # the request's own dict: an existing name, a new value


_NUL_PROVENANCE = "'provenance' has a name that contains a NUL character"


_TRUE_OR_FALSE = "an object universe or extent member is True or False, not a whole number"
_NOT_A_NUMBER = "a measurement in the record (wall_seconds or a diagnostic) is not a number"
_T_NUM = "'{}' must be a finite number that can be written in the file"


def _writable_number(x):
    """A measurement the writers' C "%.6f" (64-byte buffer) writes in full: finite, and its text at most 63 bytes."""
    import math
    return math.isfinite(x) and len("%.6f" % x) <= 63
_OCC_NOT_WHOLE = "an occurrence position is not a whole number"
_OCC_NOT_ONE_TO_ONE = "an occurrence does not map each pattern vertex to its own vertex of the graph"
_OCC_NOT_EMBEDDING = "an occurrence does not map the pattern's labels and edges onto its graph"
_ATTRIBUTED_RESULT = ("sgpminer.save_result saves results of labelled graphs only (graphs with 'vertex_labels'); a result "
                      "mined from attributed graphs can be saved by the memory-saving writer (the default serializer of "
                      "sgp_miner_api.save_result) when the run used adapter object IDs")
_ATTRIBUTED_CONCEPTS = ("fca.save saves concept sets of labelled graphs only (graphs with 'vertex_labels'); a concept set of "
                        "attributed graphs cannot be saved")
_NO_EDGE = object()


def _loaded_route_text(result):
    """The Tier 2 text of sgpminer.save_result's row check: on the loaded-result route (a result whose record has no
    input_graphs_sha256 and which carries stored object identities, object_stable_ids and object_id_method, as load_result
    gives it) a row whose labels or edges no longer match the supplied graphs means that the supplied graphs do not match the
    saved result, the text of _check_saved_result; otherwise _OCC_NOT_EMBEDDING. Read with dict methods only. Used on
    every save route (the shared row check _walk_row)."""
    record = dict.get(result, "record") if isinstance(result, dict) else None
    if isinstance(record, dict) and dict.__contains__(record, _RUN_GRAPHS):
        return _OCC_NOT_EMBEDDING
    if type(dict.get(result, "object_stable_ids")) in (list, tuple) and type(dict.get(result, "object_id_method")) is str:
        return _NOT_SAVED_GRAPHS
    return _OCC_NOT_EMBEDDING


def _type_defines(kind, name):
    """Whether a class in kind's own MRO defines `name` in its class dict (what fills the type slot), read through type's
    own descriptors, so no metaclass attribute lookup runs."""
    for klass in type.__dict__["__mro__"].__get__(kind):
        if name in type.__dict__["__dict__"].__get__(klass):
            return True
    return False


def _as_double(value):
    """The number the binding's float conversion reads from `value`, or None where that conversion fails. A float (or a
    subclass of one) is read by its stored value. Anything else is converted only if its type has __float__ or __index__
    (the two conversions the binding's PyFloat_AsDouble uses; a text or bytes subclass with one of them included), once,
    by that conversion; a value without them (plain text and bytes included) is not a number to the binding. Any failure
    of the conversion gives None (the fixed text), never the converter's own error (KeyboardInterrupt and SystemExit
    included). The conversions are looked up in the class dicts of the type's own MRO, as the type slots are, so a
    metaclass can neither hide nor invent one."""
    kind = type(value)
    try:
        if issubclass(kind, float):
            return float.__float__(value)
        if not (_type_defines(kind, "__float__") or _type_defines(kind, "__index__")):
            return None
        number = float(value)                         # once, by the type's own conversion, as the binding converts it
    except BaseException:                             # any failure: the fixed text, never the converter's own
        return None
    return float.__float__(number) if issubclass(type(number), float) else None


# ---- THE save boundary: one private request (Python only; the engine and the saved format are unchanged). ----
# Every save route (sgpminer.save_result, fca.save, the package's two writers and their command helper), load_result(path,
# graphs) (graphs only) and build_document (not a save) first build ONE _SaveRequest with _build_save_request. Nothing after
# it reads an object the caller gave: the checks, the rechecks, both serializers and the compiled writer read the request.
# Its containers are EXACT dicts and tuples (K11): the compiled functions receive plain data only. They are protected by
# privacy, not by their type: each is new, built by the boundary for this one save, referenced by no caller object and
# by no module global, never handed to caller code (build_document returns its own copies of the dicts it shows), and
# changed only while the boundary builds it (each dict as it is made; then _save_universe and _walk_gp put a checked value
# in place and _build_save_request drops an empty record universe); the request cannot be reassigned, and it is dropped
# when the save ends.


class _SaveRequest:
    """The private request of one save: every value the checks, the rechecks and the writers use, read once from the
    caller's objects and derived once (see _build_save_request). It holds new exact tuples and dicts and exact str, int,
    float, bool and None values only (and exact tuples of exact int or str that the caller gave, which cannot change),
    except parent_fd: on a library save, the descriptor of the path's parent held from step 0 (owned and closed by the
    save's entry point), or the OSError of opening it (raised at the writer's open point); None otherwise.
    Its attributes cannot be reassigned; its containers are private to it (see above)."""
    __slots__ = ("save", "n", "graphs", "result", "settings", "engine_settings", "scheme", "token", "definition",
                 "graph_contract", "object_id_scheme", "object_id_method", "object_ids", "universe", "universe_id",
                 "occurrences", "document_settings", "path", "parent", "target", "gz", "intents", "concept", "prediction",
                 "predicted_length", "declaration", "input_limit", "parent_fd")

    def __init__(self, **values):
        for name in self.__slots__:
            object.__setattr__(self, name, values.get(name))

    def __setattr__(self, name, value):
        raise AttributeError("a save request is read-only")

    __delattr__ = __setattr__


class _Route:
    """How one route builds its request: its error class and texts, and which of the save rules apply to it."""
    __slots__ = ("fail", "mappings", "top", "name_key", "unknown", "cap_error", "rows", "attributed", "engine", "save",
                 "compared", "checks", "lazy_arcs", "streaming", "graphs_only", "record_rules", "concept")

    def __init__(self, fail=Error, mappings=False, top=None, name_key=None, unknown=None, cap_error=TypeError, rows=True,
                 attributed=None, engine=True, save=True, compared=None, checks=None, lazy_arcs=False, streaming=False,
                 graphs_only=False, record_rules=True, concept=False):
        for name, value in (("fail", fail), ("mappings", mappings), ("top", top), ("name_key", name_key),
                            ("unknown", unknown), ("cap_error", cap_error), ("rows", rows), ("attributed", attributed),
                            ("engine", engine), ("save", save), ("compared", compared), ("checks", checks),
                            ("lazy_arcs", lazy_arcs), ("streaming", streaming), ("graphs_only", graphs_only),
                            ("record_rules", record_rules), ("concept", concept)):
            object.__setattr__(self, name, value)

    def __setattr__(self, name, value):
        raise AttributeError("a route is read-only")


_SETTINGS_NOT_DICT = "the settings must be an ordinary dict whose names are ordinary text"
_RUN_UNKNOWN = "the run's setting '{}' cannot be read from the result's record"
_OID_SCHEME_TEXT = "'object_id_scheme' must be ordinary text"
_PROVENANCE_SETTING = "'provenance' must be an ordinary dict of text to text"
_OID_ALL = "SaveResult: either every graph supplies an object_id or none does"
_OID_SCHEME = "SaveResult: adapter object IDs require Config::object_id_scheme"
_OID_ATTRIBUTED = "SaveResult: graphs without 'vertex_labels' need adapter object IDs (an object_id on every graph)"
_INPUT_COUNT = "SaveResult: the graphs do not match the run (input graph count)"
_HEX64 = frozenset("0123456789abcdef")
_UNREADABLE = object()            # in a request: an identity or run-setting value given in a form that cannot be read


class _Verdict:
    """One of the three recheck verdicts: unique objects, compared by identity only (no caller value can equal one)."""
    __slots__ = ("name",)

    def __init__(self, name):
        object.__setattr__(self, "name", name)

    def __setattr__(self, name, value):
        raise AttributeError("a verdict is read-only")

    def __repr__(self):
        return self.name


_MATCH, _MISMATCH, _UNKNOWN = _Verdict("MATCH"), _Verdict("MISMATCH"), _Verdict("UNKNOWN")
_RUN_COMPARED = ("min_support", "delta_threshold", "max_pattern_number", "adjust_threshold", "max_graph_size",
                 "include_single_vertex", "support_universe", "tie_rule", "label_scheme", "object_id_scheme")


def _require(outcome, fail, mismatch, unknown=None):
    """The one dispatcher of the save routes' rechecks: MATCH passes; MISMATCH and UNKNOWN refuse (fail closed)."""
    if outcome is _MATCH:
        return
    raise fail(mismatch if outcome is _MISMATCH or unknown is None else unknown)


# ---- settings (steps 1-3 and 5) ----
def _scheme_request(scheme, fail):
    """The label scheme by mine()'s contract exactly (refused with mine()'s texts and classes; sgpminer.Error becomes the
    route's class): a new exact dict of name, vertex_attributes and (if given) edge_attributes, each list as a tuple. No
    element of a list of another kind is iterated."""
    if type(scheme) is not dict:
        raise TypeError("'label_scheme' must be an ordinary dict")
    items = _dict_items(scheme)
    if any(type(key) is not str for key, _ in items):
        raise TypeError("'label_scheme' must have ordinary text keys")
    if any(key not in _SCHEME_KEYS for key, _ in items):
        raise TypeError("'label_scheme' has a key that is not a label scheme key")
    stored = dict(items)
    if "name" not in stored or "vertex_attributes" not in stored:
        raise KeyError("'label_scheme' needs 'name' and 'vertex_attributes'")
    if type(stored["name"]) is not str:
        raise TypeError("'label_scheme': 'name' must be ordinary text")
    out = [("name", stored["name"])]
    for key in ("vertex_attributes", "edge_attributes"):
        if key not in stored:
            continue
        value = stored[key]
        kind = type(value)
        if kind is list:
            value = tuple(list.__iter__(value))
        elif kind is not tuple:
            raise TypeError(f"'label_scheme': '{key}' must be an ordinary list or tuple of ordinary text")
        if any(type(item) is not str for item in value):
            raise TypeError(f"'label_scheme': '{key}' must be an ordinary list or tuple of ordinary text")
        out.append((key, value))
    for key, value in out:                            # T-SCH-UTF8: every name and attribute can be written as UTF-8
        for text in ((value,) if key == "name" else value):
            if _engine_text(text) is None:
                raise fail(_SCHEME_UTF8.format(key))
    if len(out) == 2:
        out.append(("edge_attributes", ()))           # C4: edge_attributes is always held; absent means ()
    if not _scheme_name_ok(stored["name"]):
        raise fail("'label_scheme': 'name' must be letters, digits, '_' or '-'")
    if not len(out[1][1]):
        raise fail("'label_scheme': 'vertex_attributes' must not be empty")
    return dict(out)


# C4: THE one default label scheme of every save route and recheck: a private tuple of pairs (immutable). The exported
# RAW_LABEL_SCHEME stays public and mutable and is never read on a save path.
_RAW_SCHEME = (("name", "raw"), ("vertex_attributes", ("label",)), ("edge_attributes", ("label",)))
_RAW_SCHEME_PAIRS = _RAW_SCHEME
_SCHEME_UTF8 = "'label_scheme': '{}' must be text that can be written as UTF-8"


def _spelling(name, value, table, route):
    """support_universe or tie_rule: its stored text, which must be one of the accepted spellings."""
    is_text = issubclass(type(value), str)
    text = _engine_text(value) if is_text else None
    if text is not None and text in table:
        return text
    if not is_text and not route.streaming:
        raise TypeError(f"'{name}' must be text")
    shown = repr(text if text is not None else str.__str__(value)) if is_text else \
        "".join(("<", str.__str__(type.__dict__["__name__"].__get__(type(value))), " object>"))
    raise route.fail("".join((name, ": unknown value ", shown, "; accepted values: ",
                              ", ".join(repr(k) for k in table))))


def _settings_request(config, route, scheme_given, scheme_arg):
    """Steps 1-3: the names (an unknown name is refused before anything is read), the container (an exact dict), then
    every value once, normalized: returns (settings, scheme, universe, object_id_scheme)."""
    if type(config) is not dict:
        raise TypeError(_SETTINGS_NOT_DICT)
    items = _dict_items(config)
    bad = [name for name, _ in items if type(name) is not str or (name not in _DEFAULTS and name != "collect_occurrences")]
    if bad:
        if route.unknown is not None:
            raise route.unknown(bad)
        raise TypeError(_UNKNOWN_NAME.format(str.__str__(bad[0]) if issubclass(type(bad[0]), str) else bad[0]))
    given = dict(items)
    out = {}
    universe = None
    if "object_universe" in given:
        value = given["object_universe"]
        if value is not None:
            kind = type(value)
            if kind is range:
                if not value:
                    raise route.fail(_EMPTY_SELECTION)
                universe = value                          # its members are checked against the graphs (step 5)
            elif issubclass(kind, list) or issubclass(kind, tuple):
                universe = value if kind is tuple else \
                    tuple(list.__iter__(value) if issubclass(kind, list) else tuple.__iter__(value))
                if not universe:
                    raise route.fail(_EMPTY_SELECTION)
            else:
                raise route.fail(_T_SEQ_RG.format("object_universe"))
        out["object_universe"] = None
    if scheme_given:
        raw = scheme_arg
    else:
        raw = given.get("label_scheme")
    scheme = dict(_RAW_SCHEME) if raw is None else _scheme_request(raw, route.fail)   # a new dict per request (D1)
    out["label_scheme"] = scheme                      # K13: always the one snapshot (None or left out: the raw scheme),
                                                      # so the compiled writer derives its token from the compared scheme
    if "provenance" in given:
        value = given["provenance"]
        if value is not None:
            if type(value) is not dict:
                raise TypeError(_PROVENANCE_SETTING)
            pairs = _dict_items(value)
            if any(type(k) is not str or type(v) is not str for k, v in pairs):
                raise TypeError(_PROVENANCE_SETTING)
            if any("\x00" in k for k, _ in pairs):
                raise route.fail(_NUL_PROVENANCE)
            value = dict(pairs)
        out["provenance"] = value
    oid = ""
    if "object_id_scheme" in given:
        value = given["object_id_scheme"]
        if value is not None and type(value) is not str:
            raise TypeError(_OID_SCHEME_TEXT)
        oid = value if value is not None else ""      # normalized once (contract C7o: None = '')
    out["object_id_scheme"] = oid                     # K13: the request stores exactly the compared value (left out: '')
    for name in _TRUE_FALSE:
        if name in given:
            value = given[name]
            out[name] = value if type(value) is bool else bool(value)      # its truth, read once
    if "collect_occurrences" in out:
        alias = out.pop("collect_occurrences")
        if "occurrences" in out and out["occurrences"] is not alias:
            raise route.fail(_ALIAS_DIFFER)
        out["occurrences"] = alias
    for name in _WHOLE_SETTINGS:
        if name not in given:
            continue
        value = given[name]
        if value is True or value is False:
            if name == "max_pattern_number":
                raise route.cap_error(_CAP_NOT_BOOL)
            raise route.fail(_T_BOOL_NUM.format(name))
        if not issubclass(type(value), int):
            raise route.fail(_T_WHOLE.format(name))
        out[name] = int.__int__(value)
    for name, low, message in _RANGE_TEXT:     # one rule at step 3 on every save (E34); build_document (not a save) refuses
        if name in out and not low <= out[name] < 2 ** 64 and (route.save or out[name] >= 0):   # only values from 0 up
            if route.engine:
                raise ValueError(message)
            raise route.fail(message)
    for name, table in (("support_universe", _SUPPORT_SPELLINGS), ("tie_rule", _TIE_SPELLINGS)):
        if name in given:
            out[name] = _spelling(name, given[name], table, route)
    return out, scheme, universe, oid


def _universe_members(universe, n, fail):
    """Step 5: the object_universe setting's members: whole numbers (True and False first), positions of the n graphs,
    each once; returned as an exact tuple of exact ints (a range too)."""
    if type(universe) is range:
        if not (0 <= universe[0] < n and 0 <= universe[-1] < n):
            raise fail(_NOT_A_GRAPH)
        return tuple(universe)
    members = []
    for x in tuple.__iter__(universe):
        if x is True or x is False:
            raise fail(_TRUE_OR_FALSE)
        if not issubclass(type(x), int):
            raise fail(_T_WHOLE.format("object_universe"))
        w = int.__int__(x)
        if not 0 <= w < n:
            raise fail(_NOT_A_GRAPH)
        members.append(w)
    if len(set(members)) != len(members):
        raise fail(_REPEATED_SELECTION)
    if type(universe) is tuple and all(type(x) is int for x in tuple.__iter__(universe)):
        return universe                               # a caller's exact tuple of exact ints cannot change: kept
    return tuple(members)


def _document_settings(settings, n):
    """THE one resolution of a request's settings (step 10): the engine package's defaults for every setting not given,
    read once. Returns (resolved, document): `resolved` keeps each value as given (the compiled writer's keywords, D14,
    are its projection); `document` is what a saved file records (the spellings in full, the object count resolved),
    which the run-setting rechecks compare and the writers write."""
    resolved = dict(_DEFAULTS)
    resolved.update(settings)
    out = dict(resolved)
    out.pop("label_scheme", None)
    out["support_universe"] = _SUPPORT_SPELLINGS[out["support_universe"]]
    out["tie_rule"] = _TIE_SPELLINGS[out["tie_rule"]]
    if type(out["object_id_scheme"]) is not str:    # K13: normalized once in _settings_request; never mapped here
        raise AssertionError("the request's object_id_scheme was not normalized")
    if not out.get("objects"):
        out["objects"] = n
    return resolved, out


# ---- derived values (steps 8-10) ----
def _object_id_method(graphs, oid_scheme, fail):
    """The object-id method of a save, from the request's graphs and object_id_scheme: adapter ids when every graph has
    an object_id (the scheme must not be empty), the as-supplied fallback when none has; anything else is refused."""
    with_id = sum(1 for g in graphs if g.get("object_id"))
    if with_id and with_id != len(graphs):
        raise fail(_OID_ALL)
    if with_id and not oid_scheme:
        raise fail(_OID_SCHEME)
    if not with_id and any("vertex_labels" not in g for g in graphs):
        raise fail(_OID_ATTRIBUTED)
    return _ADAPTER_METHOD + oid_scheme if with_id else _FALLBACK_METHOD


def _derive_object_ids(graphs, method, token, contract="GC1"):
    """THE object identities (fca.cpp ObjectStableIdFallback / ObjectStableIdAdapter; length prefixes are UTF-8 byte
    counts) of a request's graphs, as a tuple; None where a graph cannot give one (no labels for the fallback)."""
    import hashlib
    out = []
    if method == _FALLBACK_METHOD:
        prefix = "SGPOF1|contract=" + contract + "|scheme=" + _byte_len(token) + ":" + token + "|n="
        for g in graphs:
            labels = g.get("vertex_labels")
            if labels is None:
                return None
            parts = [prefix, str(len(labels)), "|V:"]
            for label in labels:
                parts += [_byte_len(label), ":", label]
            parts.append("|E:")
            parts += sorted("%d-%d:%s:%s;" % (min(e[0], e[1]), max(e[0], e[1]), _byte_len(e[2]), e[2])
                            for e in g["edges"])
            out.append("SGPO1F." + hashlib.sha256("".join(parts).encode("utf-8")).hexdigest())
        return tuple(out)
    scheme = method[len(_ADAPTER_METHOD):]
    pre = _byte_len(scheme) + ":" + scheme
    for g in graphs:
        oid = g.get("object_id")
        if not oid:
            out.append("")                                       # no object id: not the run's graph
            continue
        out.append("SGPO1A." + hashlib.sha256((pre + _byte_len(oid) + ":" + oid).encode("utf-8")).hexdigest())
    return tuple(out)


def _universe_id(ids, universe, n, support):
    import hashlib
    text = ["U:\n"]
    for s in sorted(ids[x] for x in universe):
        text.append(s)
        text.append("\n")
    if support == "all-transactions":
        inside = bytearray(n)
        for x in universe:
            inside[x] = 1
        text.append("S:\n")
        for s in sorted(ids[i] for i in range(n) if not inside[i]):
            text.append(s)
            text.append("\n")
    return "SGPU1." + hashlib.sha256("".join(text).encode("utf-8")).hexdigest()


# ---- rechecks (O4: MATCH / MISMATCH / UNKNOWN; UNKNOWN refuses) ----
# ---- step 9: identity validity (rule V) ----
def _encodable(text):
    """True for exact text that can be written as UTF-8."""
    return type(text) is str and _engine_text(text) is not None


def _token_ok(token):
    """The form of a label-scheme token (LabelScheme::token): 'raw', or a valid scheme name other than 'raw' followed by
    '~' and 12 lowercase hexadecimal digits."""
    if type(token) is not str:
        return False
    if token == "raw":
        return True
    name, sep, digest = token.rpartition("~")
    return sep == "~" and name != "raw" and _scheme_name_ok(name) and len(digest) == 12 and set(digest) <= _HEX64


def _adapter_method_ok(method):
    """'adapter:' followed by non-empty text without a NUL character that can be written as UTF-8."""
    return (_encodable(method) and method.startswith(_ADAPTER_METHOD) and len(method) > len(_ADAPTER_METHOD)
            and "\x00" not in method)


def _stable_id_ok(text, prefix):
    return type(text) is str and len(text) == len(prefix) + 64 and text.startswith(prefix) and \
        set(text[len(prefix):]) <= _HEX64


def _pattern_id_token(pattern_id):
    """The token of a well-formed pattern id ('SGP1.' + token + '.' + 64 hexadecimal digits), or None."""
    if not _encodable(pattern_id) or not pattern_id.startswith("SGP1."):
        return None
    token, sep, digest = pattern_id[5:].rpartition(".")
    if sep != "." or len(digest) != 64 or not set(digest) <= _HEX64 or not _token_ok(token):
        return None
    return token


def _run_scheme(effective):
    """The run's label scheme in the request's effective_config: _ABSENT, _UNREADABLE, or ((name, V, E), token) where
    token is _ABSENT when none is stored. E absent counts as ()."""
    value = effective.get("label_scheme", _ABSENT)
    if value is _ABSENT:
        return _ABSENT
    if type(value) is not dict:
        return _UNREADABLE
    parts = []
    for key, default in (("name", _ABSENT), ("vertex_attributes", _ABSENT), ("edge_attributes", ())):
        item = value.get(key, default)
        if key == "name":
            if not _encodable(item):
                return _UNREADABLE
        elif type(item) is not tuple or not all(_encodable(x) for x in item):
            return _UNREADABLE
        parts.append(item)
    return tuple(parts), value.get("token", _ABSENT)


def _identity_request(r, n, fail):
    """Step 9, rule V: every stored identity of the request's result that is present must be well formed, before any
    comparison or derivation; otherwise T-BAD-ID. Absent means not verified (_ABSENT only). Returns (digest, record
    token, ids, method, run token, pattern-id tokens)."""
    record = r.get("record", _ABSENT)
    rec = record if isinstance(record, dict) else {}
    effective = rec.get("effective_config", _ABSENT)
    effective = effective if isinstance(effective, dict) else {}
    valid = True
    digest = rec.get(_RUN_GRAPHS, _ABSENT)
    if digest is not _ABSENT and not (type(digest) is str and len(digest) == 64 and set(digest) <= _HEX64):
        valid = False
    t_rec = rec.get("label_scheme_token", _ABSENT)
    if t_rec is not _ABSENT and not (_encodable(t_rec) and _token_ok(t_rec)):
        valid = False
    ids, method = r.get("object_stable_ids", _ABSENT), r.get("object_id_method", _ABSENT)
    if (ids is _ABSENT) != (method is _ABSENT):                 # ids without a method, or the reverse
        valid = False
    elif method is not _ABSENT:
        prefix = None
        if type(method) is str and method == _FALLBACK_METHOD:
            prefix = "SGPO1F."
            if t_rec is _ABSENT:                                # fallback ids cannot follow without the record token
                valid = False
        elif _adapter_method_ok(method):
            prefix = "SGPO1A."
            run_oid = effective.get("object_id_scheme", _ABSENT)
            if type(run_oid) is str and run_oid != method[len(_ADAPTER_METHOD):]:
                valid = False                                   # IC: the adapter suffix names another scheme
        if prefix is None or type(ids) is not tuple or len(ids) != n or \
                not all(_stable_id_ok(x, prefix) for x in ids):
            valid = False
    t_eff = _ABSENT
    run_scheme = _run_scheme(effective)
    if run_scheme is _UNREADABLE and type(effective.get("label_scheme")) is dict and \
            "token" in effective["label_scheme"]:
        valid = False                                           # a present token whose parts cannot be read
    if run_scheme is not _ABSENT and run_scheme is not _UNREADABLE:
        parts, t_eff = run_scheme
        if t_eff is not _ABSENT and not (_encodable(t_eff) and _token_ok(t_eff) and _scheme_token(parts) == t_eff):
            valid = False                                       # T_eff does not follow from its parts
    tokens = []
    table = r.get("graph_patterns", ())
    if type(table) is tuple:
        for d in table:
            if type(d) is dict and "id" in d:
                token = _pattern_id_token(d["id"])
                if token is None:
                    valid = False
                else:
                    tokens.append(token)
    if not valid:
        raise fail(_BAD_RUN_GRAPHS)
    return digest, t_rec, ids, method, t_eff, tuple(tokens)


# ---- step 10: derived values (D2, D3, D15, D16) ----
def _scheme_definition(vertex, edge):
    """D2: LabelScheme::definition as a Python str over the full attribute names (NUL characters included); length
    prefixes are UTF-8 byte counts."""
    def part(values):
        return "[" + ",".join(_byte_len(a) + ":" + a for a in values) + "]"
    return "v=" + part(vertex) + ";e=" + part(edge)


def _scheme_token(parts, definition=None):
    """D3: the token of (name, V, E) by LabelScheme::token, or None where the engine refuses the scheme. `definition`:
    D2 of the same parts when the caller holds it (the request), so it is not derived twice."""
    import hashlib
    name, vertex, edge = parts
    if not _encodable(name) or not _scheme_name_ok(name) or not len(vertex):
        return None
    if name == "raw":
        return "raw" if tuple(vertex) == ("label",) and tuple(edge) == ("label",) else None
    try:
        text = (_scheme_definition(vertex, edge) if definition is None else definition).encode("utf-8")
    except UnicodeEncodeError:
        return None
    return name + "~" + hashlib.sha256(text).hexdigest()[:12]


_TOKEN_DIFFERS = "the engine's label-scheme token differs from the checked request's; nothing was written"
_SCH_RAW = "label scheme: the name 'raw' is reserved for the built-in raw scheme"     # the engine's own text


def _binding_token_check(scheme, token, fail):
    """D3's one cross-check with the binding: its token must equal the request's (else T-TOKEN); the binding's definition
    (cut at a NUL character) is discarded. The binding's own refusal of a scheme is raised as before."""
    got = _label_scheme_token(scheme)
    bound = got[0] if type(got) is tuple and len(got) == 2 else None
    if token is None or type(bound) is not str or bound != token:
        raise fail(_TOKEN_DIFFERS)


_GP_ID = "a saved pattern's identity does not follow from its graph"


def _pattern_identities(r, token, fail, engine):
    """D15, D16 and rule R for graph patterns: one compiled canonical_serialization call per graph pattern, on the
    request's pattern graph. An absent pattern id, a stored canonical that differs from it, or a pattern id that is not
    'SGP1.' + token + '.' + sha256(canonical) is refused (T-GP-ID). The request's graph pattern then holds the derived
    canonical, which both writers write. engine=False (the memory-saving routes): a refusal of the compiled call is
    T-GP-ID in the route's class (a resource refusal passes unchanged)."""
    import hashlib
    table = r.get("graph_patterns", ())
    if type(table) is not tuple:
        return
    for d in table:
        if type(d) is not dict or "id" not in d:
            raise fail(_GP_ID)
        graph = {key: d[key] for key in ("vertex_labels", "edges") if key in d}
        try:
            canonical = _canonical_serialization(graph)
        except ResourceError:
            raise
        except Error:
            if engine:
                raise
            raise fail(_GP_ID) from None
        if not _encodable(canonical):
            raise fail(_GP_ID)                                  # UNKNOWN: refused
        if "canonical" in d and d["canonical"] != canonical:
            raise fail(_GP_ID)
        derived = "SGP1." + token + "." + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if type(d["id"]) is not str or d["id"] != derived:      # type-exact on request values
            raise fail(_GP_ID)
        dict.__setitem__(d, "canonical", canonical)             # the request's own graph pattern (step 10)
        dict.__setitem__(d, "id", derived)                      # D16: the value of the one derivation is written


def _concept_universe_id(ids, universe, n, support, method):
    """D11: FromRun's object universe id (fca.cpp), 'method=' + method before the universe text."""
    import hashlib
    text = ["method=", method, "\nU:\n"]
    for s in sorted(ids[x] for x in universe):
        text.append(s)
        text.append("\n")
    if support == "all-transactions":
        inside = bytearray(n)
        for x in universe:
            inside[x] = 1
        text.append("S:\n")
        for s in sorted(ids[i] for i in range(n) if not inside[i]):
            text.append(s)
            text.append("\n")
    return "SGPU1." + hashlib.sha256("".join(text).encode("utf-8")).hexdigest()


# ---- step 11: tri-state rechecks ----
def _run_value(effective, name):
    """The run's value of a compared setting from record['effective_config'] (normalized), or _UNREADABLE."""
    value = effective.get(name, _UNREADABLE)
    if name in ("min_support", "delta_threshold", "max_pattern_number"):
        return value if type(value) is int else _UNREADABLE
    if name == "max_graph_size":
        import re
        return int(value) if type(value) is str and re.fullmatch(r"-?[0-9]{1,19}", value) else _UNREADABLE
    if name in ("adjust_threshold", "include_single_vertex"):
        return value if type(value) is bool else _UNREADABLE
    if name == "support_universe":
        return _SUPPORT_SPELLINGS.get(value, _UNREADABLE) if type(value) is str else _UNREADABLE
    if name == "tie_rule":
        return _TIE_SPELLINGS.get(value, _UNREADABLE) if type(value) is str else _UNREADABLE
    if name == "object_id_scheme":
        return value if type(value) is str else _UNREADABLE
    return _UNREADABLE


def _value_verdict(given, run):
    """Tri-state: a run value that cannot be read is UNKNOWN."""
    if run is _UNREADABLE:
        return _UNKNOWN
    return _MATCH if given == run else _MISMATCH


def _computed_verdict(computed, stored):
    """Tri-state: a value that cannot be computed from the request is UNKNOWN."""
    if computed is None:
        return _UNKNOWN
    return _MATCH if computed == stored else _MISMATCH


def _scheme_verdict(scheme, run_scheme):
    """Tri-state: the request's scheme against the run's: missing or unreadable is UNKNOWN; (name, V, E) compared."""
    if run_scheme is _UNREADABLE or run_scheme is _ABSENT:
        return _UNKNOWN
    parts, _token = run_scheme
    return _MATCH if parts == (scheme["name"], scheme["vertex_attributes"], scheme["edge_attributes"]) else _MISMATCH


def _token_verdict(stored, token):
    """Rule T: a stored token equals the request's token."""
    return _MATCH if stored == token else _MISMATCH


def _selection_given(settings, n):
    """The selection given to the save (C6): _ABSENT when neither objects nor object_universe is given; None (UNKNOWN)
    when it cannot be established (objects larger than the graph count)."""
    if settings.get("object_universe") is None and "objects" not in settings:
        return _ABSENT
    return _request_selection(settings, n)


def _request_selection(settings, n):
    universe = settings.get("object_universe")
    if universe:
        return sorted(universe)
    objects = settings.get("objects", 0)
    return list(range(n if objects == 0 else objects)) if 0 <= objects <= n else None


def _recheck_request(r, G, settings, scheme, token, oid_scheme, method, ident, route, derived_ids, universe=None,
                     document=None):
    """Step 11, the rechecks that need no compiled call, in a fixed order; each tri-state through _require (UNKNOWN
    refuses): rule T (every stored token is the request's token), the object-id scheme and method, the graph digest, the
    stored ids (rule R: the request's one D7, `derived_ids`, the value the writers write), the saved
    patterns' form, the run settings (`document`: the request's one settings resolution) and the selection (against D8,
    `universe`). Returns the saved patterns (D20, derived once) when they are rechecked (step 11b), else None."""
    fail = route.fail
    digest, t_rec, ids, stored_method, t_eff, tokens = ident
    for stored in (t_rec, t_eff) + tokens:                      # rule T
        if stored is not _ABSENT:
            _require(_token_verdict(stored, token), fail, _NOT_RUN_SETTING.format("label_scheme"))
    record = r.get("record", _ABSENT)
    recheck = None
    if isinstance(record, dict):
        effective = record.get("effective_config", _ABSENT)
        if isinstance(effective, dict):
            _require(_value_verdict(oid_scheme, _run_value(effective, "object_id_scheme")), fail,
                     _NOT_RUN_SETTING.format("object_id_scheme"), _RUN_UNKNOWN.format("object_id_scheme"))
        if stored_method is not _ABSENT:              # a stored adapter method names the run's scheme
            if stored_method.startswith(_ADAPTER_METHOD):
                _require(_token_verdict(stored_method[len(_ADAPTER_METHOD):], oid_scheme), fail,
                         _NOT_RUN_SETTING.format("object_id_scheme"))
            _require(_token_verdict(stored_method, method), fail, _NOT_RUN_GRAPHS)   # ids where the run had none
        if digest is not _ABSENT:
            _require(_computed_verdict(_graphs_sha256(G), digest), fail, _NOT_RUN_GRAPHS)
        if ids is not _ABSENT:                        # rule R: D7, the writers' own derivation
            _require(_computed_verdict(derived_ids, ids), fail, _NOT_RUN_GRAPHS)
            saved = _saved_patterns(r)                # D20: once; the same object feeds the containment
            if saved is None:                         # not in the form the recheck reads: UNKNOWN, refused
                _require(_UNKNOWN, fail, _NOT_SAVED_GRAPHS)
            recheck = saved
        if isinstance(effective, dict):
            for name in [x for x in route.compared if x not in ("selection", "object_id_scheme")]:
                if name == "label_scheme":
                    _require(_scheme_verdict(scheme, _run_scheme(effective)), fail, _NOT_RUN_SETTING.format(name),
                             _RUN_UNKNOWN.format(name))       # a missing run scheme is UNKNOWN (C5)
                else:
                    _require(_value_verdict(document[name], _run_value(effective, name)), fail,
                             _NOT_RUN_SETTING.format(name), _RUN_UNKNOWN.format(name))
    if "selection" in (route.compared or ()):
        given = _selection_given(settings, len(G))
        if given is not _ABSENT:                      # C6: compared with the record's selection
            run = sorted(universe) if universe is not None else None
            _require(_selection_verdict(given, run), fail, _NOT_RUN_SETTING.format("objects' or 'object_universe"))
    return recheck


# ---- THE boundary ----
_T_PATH = "the path must be text or a path-like object naming a file"
_T_GC = "graph_contract must be 'GC1', the only graph contract of this engine"


def _request_path(path, fail):
    """P0, step 0: the path converted ONCE (os.fspath; a str subclass by its stored text) to exact text. Bytes, an object
    that is not a path, a NUL character, or a last part that is empty, '.' or '..' is refused (T-PATH)."""
    import os
    try:
        text = os.fspath(path)
    except TypeError:
        raise fail(_T_PATH) from None
    if not issubclass(type(text), str):
        raise fail(_T_PATH)
    if type(text) is not str:
        text = str.__str__(text)
    if "\x00" in text or os.path.basename(text) in ("", ".", ".."):
        raise fail(_T_PATH)
    return text


def _destination(path):
    """P1: (parent, name) of the request's path, with no normalisation: the parent is resolved by the kernel when it is
    opened (a symbolic link in it is followed as the system follows it)."""
    import os
    return os.path.dirname(path) or ".", os.path.basename(path)


def _hold_parent(parent, hold):
    """Step 0 of a library save: the path's own parent, opened once (the kernel resolves it; the flags of the writers'
    open), directly after the path is converted and before any input check or caller code, and kept in the caller's
    `hold` list until the save ends, so every later step writes into that folder. A failure to open it is recorded,
    not raised: it is raised by _take_parent at the writer's established open point, after every input refusal."""
    import os
    try:
        hold.append(os.open(parent, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_CLOEXEC", 0)))
    except OSError as e:
        hold.append(e)


def _take_parent(req):
    """(descriptor, opened here) of the request's parent at the writer's established open point: the folder held from
    step 0 (req.parent_fd; its recorded open failure is raised here, at that step), else, for a request made without a
    hold, req.parent opened now as before (the writer then closes it)."""
    import os
    held = getattr(req, "parent_fd", None)
    if isinstance(held, BaseException):
        raise held
    if held is not None:
        return held, False
    return os.open(req.parent, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_CLOEXEC", 0)), True


def _release_parent(hold):
    """Closes the parent held by _hold_parent (every save entry point calls it in `finally`, on every path)."""
    import os
    while hold:
        x = hold.pop()
        if not isinstance(x, BaseException):
            os.close(x)


def _gz_flag(path):
    """P2: the one gzip rule, on the path's file-system bytes: longer than '.gz' and ending with '.gz'."""
    import os
    raw = os.fsencode(path)
    return len(raw) > len(b".gz") and raw.endswith(b".gz")


def _build_save_request(route, result, graphs, config, scheme=_ABSENT, graph_contract="GC1", path=_ABSENT,
                        intents=_ABSENT, hold=None):
    """Builds the ONE private request of a save (or of build_document when route.save is False; of the graphs
    of load_result(path, graphs) when route.graphs_only), in this order: (0) the path, converted once (with `hold`, a
    library save's list: the path's parent opened and held at once, its failure recorded for the writer), (1) setting names,
    (2) the settings container, (3) every setting value (the label scheme by its contract, held with edge_attributes; the
    FCA intents truth, read once), (4) the graphs, (5) the settings that need the graph count, (6) the result (one
    reader), (7) the contract walk, (8) the record rules, extent positions, NUL names, provenance item by item, and the
    object-id method, (9) identity validity (rule V), (10) the derived values computed by Python (definition D2, token D3,
    object ids D7, universe and its id, document settings), (11) the tri-state rechecks that need no compiled call (rule
    T, the run's object-id scheme and method, digest, stored ids by D7, run settings, selection), then the compiled
    derivations and rechecks: one binding token cross-check, one canonical call per graph pattern (D15, D16, rule R) and
    the saved patterns' containment, (12) on the engine routes, the prediction of the content hash the engine's writer
    must write (D19, or H_FCA for a concept set without intents). A refusal at one step means no later step ran.
    Steps 10-12 use request-owned values only. Nothing the caller gave is referenced by the request, except exact tuples
    of exact int or str (which cannot change). Every derived value has ONE derivation here (P0-P2 at step 0; D2, D3, D7
    at step 10; D16 stored at step 11; D19 at step 12); the rechecks compare stored values with the request's value.
    A concept set with intents also reads the loader's input-size limit once, at step 3 (req.input_limit)."""
    fail = route.fail
    memo = {}
    req_path = parent = target = gz = None
    if path is not _ABSENT:                           # step 0: P0, P1, P2
        req_path = _request_path(path, fail)
        parent, target = _destination(req_path)
        gz = _gz_flag(req_path)
        if hold is not None:                          # a library save: the parent opened and held here (step 0); a
            _hold_parent(parent, hold)                # failure is recorded and raised only at the writer's open point
    if route.graphs_only:
        G = _save_graphs(graphs, fail, route.mappings, memo=memo)
        if route.attributed is not None and any("vertex_labels" not in g and "vertex_attributes" in g for g in G):
            raise Error(route.attributed)
        return _SaveRequest(save=False, n=len(G), graphs=G)
    settings, scheme_req, universe, oid_scheme = _settings_request(config, route, scheme is not _ABSENT, scheme)
    req_intents = None
    if intents is not _ABSENT:                        # C6: the FCA intents truth, read once at step 3
        req_intents = intents if type(intents) is bool else bool(intents)
    input_limit = None
    if route.save and route.concept and req_intents is not False:     # step 3 (R8T): E48, the loader's input-size
        from .fca import _Limit, _max_input_bytes                    # limit, read once, before any compiled call (one
        try:                                                         # that cannot be read is refused with the loader's
            input_limit = _max_input_bytes()                         # own text)
        except _Limit as e:
            raise Error(e.args[0]) from None
    if route.save:                                    # D4: GC1 on every save (a str subclass by its stored text)
        if not (issubclass(type(graph_contract), str) and str.__str__(graph_contract) == "GC1"):
            raise fail(_T_GC)
        graph_contract = "GC1"
    elif type(graph_contract) is not str:             # build_document keeps the caller's text
        raise fail("graph_contract must be text")
    G = _save_graphs(graphs, fail, route.mappings, save=route.save, memo=memo)
    if route.attributed is not None and any("vertex_labels" not in g and "vertex_attributes" in g for g in G):
        raise Error(route.attributed)
    n = len(G)
    if universe is not None:
        settings["object_universe"] = _universe_members(universe, n, fail)
    r = _save_normalize(result, fail, route.mappings, route.top, route.name_key, lazy_arcs=route.lazy_arcs, memo=memo,
                        save=route.save)
    memo.clear()                                      # the originals it held are not kept by the request
    del memo
    need = _REQUIRED["streaming" if route.streaming else "concept" if route.concept else "result"]       # E47
    universe_ids = _check_save_inputs(r, G, fail, route.rows, route.mappings, route.top, save=route.save,
                                      need=need)                                    # step 7; D8, ONCE
    record = r["record"]                              # an exact dict with its required members (step 7)
    if route.save:
        if route.engine and "object_universe" in record and not len(record["object_universe"]):
            dict.__delitem__(record, "object_universe")     # an empty list counts as no list (built here, unshared)
        if route.checks is not None:
            route.checks(G, r, settings, universe_ids)
        if "input_graphs" in record and record["input_graphs"] != n:
            raise fail(_NOT_RUN_COUNT if route.engine else _INPUT_COUNT)     # the one count rule (step 8, every save)
        _refuse_provenance_values(r, fail, route.record_rules)     # item by item (fca.save: no NUL-name refusal)
        _refuse_diagnostics(r, fail, route.record_rules)           # E36: names, NUL, then values, in stored order
    settings_ro = dict(settings)                     # the request's own settings (an exact dict)
    method = _object_id_method(G, oid_scheme, fail)
    ident = _identity_request(r, n, fail) if route.save else None                       # step 9 (rule V)
    # step 10: the derived values Python computes
    definition = _scheme_definition(scheme_req["vertex_attributes"], scheme_req["edge_attributes"])     # D2
    token = _scheme_token((scheme_req["name"], scheme_req["vertex_attributes"], scheme_req["edge_attributes"]),
                          definition)                                                          # D3 (takes D2)
    if token is None and scheme_req["name"] == "raw":  # E21: the engine's rule, in Python, before the run settings,
        raise (fail if route.streaming else Error)(_SCH_RAW)   # same text and step; the route's class (D3(b))
    if token is None:                                 # not derivable otherwise: the engine's own refusal, else T-TOKEN
        _binding_token_check(scheme_req, token, fail)
    ids = _derive_object_ids(G, method, token, graph_contract)                                    # D7, ONCE
    resolved, document = _document_settings(settings_ro, n)                       # the ONE settings resolution
    if route.streaming and not route.save and ("object_stable_ids" in r or "object_id_method" in r):
        # build_document (rule R): stored identities are checked against the ONE D7 it writes, derived under the one
        # graph_contract it was given; never checked under one contract and written under another
        _require(_token_verdict(r.get("object_id_method", _ABSENT), method), fail, _NOT_RUN_GRAPHS)
        _require(_computed_verdict(ids, r.get("object_stable_ids", _ABSENT)), fail, _NOT_RUN_GRAPHS)
    # step 11: the rechecks that need no compiled call
    saved = _recheck_request(r, G, settings_ro, scheme_req, token, oid_scheme, method, ident, route, ids,
                             universe=universe_ids, document=document) if route.save else None
    hosts = _saved_hosts(G, r, saved, fail, universe_ids) if saved is not None else None   # D20: Python only
    # steps 10-11, compiled: the binding token cross-check, D15/D16 (rule R), the saved patterns' containment
    _binding_token_check(scheme_req, token, fail)
    if route.save:
        _pattern_identities(r, token, fail, route.engine and not route.streaming)
    if hosts is not None:
        _saved_containment(saved, hosts[0], hosts[1], fail)
    universe_id = None
    if ids is not None:
        universe_id = (_concept_universe_id(ids, universe_ids, n, document["support_universe"], method)
                       if route.concept else _universe_id(ids, universe_ids, n, document["support_universe"]))
    engine_settings = _engine_settings(resolved, record["objects"] if route.concept else _ABSENT)         # D14
    values = dict(save=route.save, n=n, graphs=G, result=r, settings=settings_ro, engine_settings=engine_settings,
                  scheme=scheme_req, token=token, definition=definition, graph_contract=graph_contract,
                  object_id_scheme=oid_scheme, object_id_method=method, object_ids=ids, universe=universe_ids,
                  universe_id=universe_id, occurrences=bool(resolved["occurrences"]),
                  document_settings=document, path=req_path, parent=parent, target=target, gz=gz, intents=req_intents,
                  concept=route.concept, input_limit=input_limit,                   # E48: read once at step 3
                  declaration=_universe_declaration(token, document) if route.concept else None,          # D18, ONCE
                  parent_fd=hold[0] if hold else None)            # E41: the folder held at step 0 (or its open failure)
    req = _SaveRequest(**values)
    if route.save and route.engine and not route.streaming and input_limit is None:   # step 12: D19, set once, here
        prediction, length = _predict_content(req)
        if prediction is _UNKNOWN:                    # no size bound and no prediction: refused before the writer
            _require(_UNKNOWN, Error, _READBACK.format("content"))
        object.__setattr__(req, "prediction", prediction)
        object.__setattr__(req, "predicted_length", length)
    return req


# ParseConfig's keywords (the binding's save_result and fca_save_concept_set read exactly these).
_ENGINE_KEYS = ("objects", "min_support", "delta_threshold", "max_pattern_number", "adjust_threshold", "max_graph_size",
                "include_single_vertex", "support_universe", "tie_rule", "label_scheme", "occurrences", "provenance",
                "object_id_scheme", "object_universe")


def _engine_settings(resolved, objects=_ABSENT):
    """D14: the compiled writer's keyword arguments, EVERY setting ParseConfig reads given explicitly: a projection of
    the request's one settings resolution (_document_settings; a setting not given: its default, which is ParseConfig's
    own). A concept set (`objects`, the record's object count): those objects and no object_universe."""
    out = {name: resolved[name] for name in _ENGINE_KEYS}
    if objects is not _ABSENT:
        out["object_universe"] = None
        out["objects"] = objects
    return out


_R7 = _Route(attributed=_ATTRIBUTED_RESULT, compared=_SAVE_SETTINGS)
_LOAD_ROUTE = _Route(graphs_only=True, save=False, attributed=_ATTRIBUTED_LOAD)


def _engine_writer(req):
    """The compiled result writer on a request: exactly the request's checked containers and its D14 settings."""
    return lambda p: _sgpminer.save_result(req.result, req.graphs, p, **req.engine_settings)


def _write_prepared(req, publish=None, dir_fd=None, unavailable=None):
    """The compiled result writer on a request (R7, R4, W0e; R5 and R6 with the exclusive `publish`), through the one
    compiled-save function: published only after the read-back of the staged file matches the request."""
    if publish is None:
        return _compiled_save(req, _engine_writer(req))
    return _compiled_save(req, _engine_writer(req), publish, dir_fd, folder=".sgp-export-",
                          unavailable=unavailable or _STAGE_UNAVAILABLE)


def _engine_doc(raw):
    def wrap(f):
        f.__doc__ = raw.__doc__
        return f
    return wrap


@_exact_names
@_engine_doc(_pattern_id)
def pattern_id(graph, label_scheme_token="raw"):
    return _pattern_id(_snap_graph(graph, "graph"), label_scheme_token)


@_exact_names
@_engine_doc(_canonical_serialization)
def canonical_serialization(graph, /):
    return _canonical_serialization(_snap_graph(graph, "graph"))


@_exact_names
@_engine_doc(_contains_pattern)
def contains_pattern(pattern, host, /):
    pattern, host = _snap_graph(pattern, "pattern"), _snap_graph(host, "host")
    _check_simple(pattern, "pattern")
    _check_simple(host, "host")
    return _contains_pattern(pattern, host)


@_exact_names
@_engine_doc(_find_occurrences)
def find_occurrences(pattern, host, limit=0):
    pattern, host = _snap_graph(pattern, "pattern"), _snap_graph(host, "host")
    _check_simple(pattern, "pattern")
    _check_simple(host, "host")
    return _find_occurrences(pattern, host, limit)


@_exact_names
@_engine_doc(_maximal_elements)
def maximal_elements(patterns, /):
    patterns = _snap_graphs(patterns, "pattern", "patterns must be a sequence")
    _check_simple_list(patterns, "pattern")
    return _maximal_elements(patterns)


# ---- D19 and H_FCA: the prediction of what the engine's writer writes (engine routes; step 12) ----
# Derived from the engine's C++ source (interchange.cpp Envelope, SaveResult, SaveConceptSet, GraphPatternToJson,
# ConfigToJson; fca.cpp FromRun, UniverseDeclaration::Text; canonical_json.hpp WriteString/WriteJson/ToCanonicalText;
# the binding's save_result and fca_save_concept_set readers), over the request's values only.
_J_ESCAPES = {0x22: b'\\"', 0x5C: b"\\\\", 0x0A: b"\\n", 0x09: b"\\t", 0x0D: b"\\r"}
_J_SPECIAL = frozenset(range(0x20)) | frozenset((0x22, 0x5C))


def _jstr(text):
    """canonical_json.hpp WriteString: byte-wise over the UTF-8 text."""
    raw = text.encode("utf-8")
    if not any(c in _J_SPECIAL for c in raw):
        return b'"' + raw + b'"'
    out = bytearray(b'"')
    for c in raw:
        if c in _J_SPECIAL:
            out += _J_ESCAPES.get(c) or (b"\\u00%02x" % c)
        else:
            out.append(c)
    out += b'"'
    return bytes(out)


class _JLazy:
    """An array produced on demand (`make` is called on every pass; nothing is kept between passes)."""
    __slots__ = ("make",)

    def __init__(self, make):
        self.make = make


def _jemit(value):
    """The canonical text of a value (WriteJson), in pieces: objects with keys in byte order, non-negative integers,
    true/false, strings, arrays."""
    if value is True:
        yield b"true"
    elif value is False:
        yield b"false"
    elif type(value) is int:
        if value < 0 or value >= 1 << 64:
            raise ValueError("not an unsigned 64-bit number")
        yield b"%d" % value
    elif type(value) is str:
        yield _jstr(value)
    elif type(value) is dict:
        yield b"{"
        first = True
        for key in sorted(value, key=lambda k: k.encode("utf-8")):
            if not first:
                yield b","
            first = False
            yield _jstr(key)
            yield b":"
            yield from _jemit(value[key])
        yield b"}"
    elif type(value) in (list, tuple) or type(value) is _JLazy:
        yield b"["
        first = True
        for item in (value.make() if type(value) is _JLazy else value):
            if not first:
                yield b","
            first = False
            yield from _jemit(item)
        yield b"]"
    else:
        raise ValueError("a value that cannot be written")


_EMIT_CHUNK = 1 << 16


def _jchunks(doc):
    """The canonical text of `doc` with its one trailing newline, in chunks of about 64 KiB, gathered in one bytearray
    (no list of the many small pieces is kept)."""
    buf = bytearray()
    for piece in _jemit(doc):
        buf += piece
        if len(buf) >= _EMIT_CHUNK:
            yield bytes(buf)
            buf.clear()
    buf += b"\n"
    yield bytes(buf)


def _fmt6(x):
    """snprintf("%.6f") into the writer's 64-byte buffer (interchange.cpp Envelope): a NaN keeps its sign ('-nan'), and
    the text is cut to 63 bytes."""
    import math
    if x != x:
        text = "-nan" if math.copysign(1.0, x) < 0 else "nan"
    else:
        text = "%.6f" % x
    return text[:63]


def _config_document(req, objects, universe):
    """ConfigToJson over the request: its settings (D13), its scheme with the token D3 and definition D2."""
    cfg, scheme = req.document_settings, req.scheme
    return {"objects": objects, "object_universe": universe, "min_support": cfg["min_support"],
            "delta_threshold": cfg["delta_threshold"], "max_pattern_number": cfg["max_pattern_number"],
            "adjust_threshold": cfg["adjust_threshold"], "max_graph_size": str(cfg["max_graph_size"]),
            "include_single_vertex": cfg["include_single_vertex"], "support_universe": cfg["support_universe"],
            "tie_rule": cfg["tie_rule"], "backend": "track_a", "measure": "delta_stability",
            "collect_occurrences": req.occurrences, "object_id_scheme": req.object_id_scheme,
            "label_scheme": {"name": scheme["name"], "vertex_attributes": scheme["vertex_attributes"],
                             "edge_attributes": scheme["edge_attributes"], "token": req.token,
                             "definition": req.definition}}


def _envelope(req, kind, universe_block, record, wall, diagnostics):
    return {"format": "sgpminer-interchange", "format_version": "1.0", "kind": kind,
            "engine_version": record["engine_version"],
            "semantic_versions": {"graph_contract": "GC1", "pattern_id": "SGP1", "concept_ids": "SGPD1/SGPI1/SGPE1/SGPU1",
                                  "object_ids": "SGPO1A/SGPO1F", "backend": "track_a", "measure": "delta_stability"},
            "universe": universe_block, "provenance": dict(record.get("provenance") or {}),
            "non_scientific": {"wall_seconds": _fmt6(wall),
                               "diagnostics": {k: _fmt6(v) for k, v in diagnostics.items()}}}


def _result_document(req):
    """D19's document: what the binding's save_result reads from the request and SaveResult writes."""
    r, G = req.result, req.graphs
    record = r["record"]
    universe = tuple(req.universe)
    first = all(x == i for i, x in enumerate(universe))                         # IsPrefix
    doc = _envelope(req, "mining-result",
                    {"object_universe": universe, "objects": record["objects"], "input_graph_count": len(G),
                     "support_universe": req.document_settings["support_universe"], "object_stable_ids": req.object_ids,
                     "object_id_method": req.object_id_method, "object_universe_id": req.universe_id},
                    record, record.get("wall_seconds", 0.0), record.get("diagnostics") or {})
    doc["mining_parameters"] = _config_document(req, record["objects"] if first else 0, () if first else universe)

    def occurrence(graph, vertices):
        sources = G[graph].get("vertex_sources") or ()
        return {"graph": graph, "host_vertex": vertices,
                "host_source": [sources[v] for v in vertices] if len(sources) else []}

    def graph_pattern(d):                             # occurrences emitted one at a time, never held as a list
        rows = d.get("occurrences", ())
        return {"id": d["id"], "canonical": d["canonical"], "vertex_labels": d["vertex_labels"],
                "edges": _JLazy(lambda: ([e[0], e[1], e[2]] for e in d.get("edges", ()))), "extent": d["extent"],
                "occurrences": _JLazy(lambda: (occurrence(graph, vertices) for graph, vertices in rows))}
    doc["scientific"] = {"final_threshold": record["final_threshold"],
                         "patterns": _JLazy(lambda: ({"extent": p["extent"], "delta": p["delta"]} for p in r["patterns"])),
                         "arcs": _JLazy(lambda: ([a[0], a[1]] for a in r["arcs"])),
                         "graph_patterns": _JLazy(lambda: (graph_pattern(d) for d in r["graph_patterns"])),
                         "occurrences_collected": req.occurrences}
    return doc


def _universe_declaration(token, cfg):
    """D18: UniverseDeclaration::Text over the request's token and settings (derived once, at step 12; req.declaration)."""
    return ("contract=GC1;scheme=" + _byte_len(token) + ":" + token + ";min_support=" + str(cfg["min_support"])
            + ";single_vertex=" + ("1" if cfg["include_single_vertex"] else "0") + ";max_graph_size="
            + str(cfg["max_graph_size"]) + ";support_universe=" + cfg["support_universe"])


def _extent_id(ids, extent):
    import hashlib
    return "SGPE1." + hashlib.sha256("".join(s + "\n" for s in sorted(ids[x] for x in extent)).encode("utf-8")).hexdigest()


def _concept_envelope(req):
    """The concept set's envelope (D12 with input_graph_count 0, K9; D13 from the D14 settings; the binding reads neither
    wall_seconds nor diagnostics for a concept set)."""
    record = req.result["record"]
    doc = _envelope(req, "concept-set",
                    {"object_universe": tuple(req.universe), "objects": record["objects"], "input_graph_count": 0,
                     "support_universe": req.document_settings["support_universe"], "object_stable_ids": req.object_ids,
                     "object_id_method": req.object_id_method, "object_universe_id": req.universe_id},
                    record, 0.0, {})
    doc["mining_parameters"] = _config_document(req, record["objects"], ())
    return doc


def _concept_document(req):
    """H_FCA's document (intents=False): FromRun's concepts with empty descriptions, no patterns."""
    r, ids = req.result, req.object_ids
    doc = _concept_envelope(req)
    doc["scientific"] = {"has_intents": False, "universe_declaration": req.declaration,
                         "concepts": _JLazy(lambda: ({"extent": p["extent"], "delta": p["delta"],
                                                      "extent_id": _extent_id(ids, p["extent"]), "description_id": "",
                                                      "instance_id": "", "intent": (), "description": ()}
                                                     for p in r["patterns"])),
                         "patterns": (), "sgp_arcs": _JLazy(lambda: ([a[0], a[1]] for a in r["arcs"]))}
    return doc


def _predicted_document(req):
    if req.concept:
        return _concept_document(req) if req.intents is False else None
    return _result_document(req)


def _predict_content(req):
    """Step 12, D19: (H, length). H is the content hash the compiled writer must write: the SHA-256 of the predicted
    document's canonical text without its content_sha256 member, followed by exactly one newline (_jchunks), which is the
    loaders' hash domain; H_FCA for a concept set without intents. `length`: the length of the text the writer writes
    (the prefix built from H, then the domain after its '{'), for the .gz size rule. (None, None) for a concept set with
    intents (no whole-body prediction; verified through the loader and the request comparison); (_UNKNOWN, None) where
    the request does not give the document, which _build_save_request refuses before the compiled writer (the compiled
    token, canonical and containment calls of steps 10-11 come before it)."""
    import hashlib
    if req.concept and req.intents is not False:
        return None, None
    try:
        h = hashlib.sha256()
        size = 0
        for chunk in _jchunks(_predicted_document(req)):
            h.update(chunk)
            size += len(chunk)
        content = h.hexdigest()
        return content, len(_envelope_prefix(content)) + size - 1
    except Exception:
        return _UNKNOWN, None


# ---- The compiled saves (R4-R8, W0e): one save function, one hash read-back, the R8T loader and request comparison ----
_READBACK = "the engine's writer wrote a different '{}' from the checked request; nothing was written"
_READ_CHUNK = 1 << 20
_STAGE_UNAVAILABLE = "the engine's writer cannot write inside a private staging folder on this system; nothing was written"


class _ReadBackFault(Exception):
    """A read-back verdict other than MATCH: (verdict, field)."""


def _rb_fault(field="content", verdict=None):
    return _ReadBackFault(_MISMATCH if verdict is None else verdict, field)


def _text_chunks(fd, gz):
    """The staged file's text, read from its descriptor in pieces of at most _READ_CHUNK bytes; a .gz file through
    zlib.decompressobj(31) with max_length, required to end its one stream exactly at the end of the file (no bytes after
    it, no unused data, no zlib error). Nothing is accumulated."""
    import os
    import zlib
    d = zlib.decompressobj(31) if gz else None
    while True:
        try:
            raw = os.read(fd, _READ_CHUNK)
        except OSError:
            raise _rb_fault(verdict=_UNKNOWN) from None
        if not raw:
            break
        if d is None:
            yield raw
            continue
        if d.eof:
            raise _rb_fault()                                   # bytes after the end of the gzip stream
        data = raw
        while True:
            try:
                out = d.decompress(data, _READ_CHUNK)
            except zlib.error:
                raise _rb_fault() from None
            if out:
                yield out
            data = d.unconsumed_tail
            if d.eof:
                if data or d.unused_data:
                    raise _rb_fault()                           # unused trailing data
                break
            if not data and len(out) < _READ_CHUNK:
                break
    if d is not None and not d.eof:
        raise _rb_fault()                                       # an incomplete gzip stream


def _envelope_prefix(content):
    """The text that must open a file whose content hash is `content`: '{', the content_sha256 member written with the
    predictor's own string rule, and ','. content_sha256 sorts first among the top-level keys of both document kinds, so
    the loaders' hash domain ('{' + the rest, with its one final newline) is '{' + everything after this prefix."""
    return b"{" + _jstr("content_sha256") + b":" + _jstr(content) + b","


def _hash_read_back(fd, gz, content):
    """The read-back of a predictable output (R4-R7, W0e, R8F): `content` is H, the prediction (D19). The text must start
    with the prefix built from H (its length is taken in code), and the SHA-256 of '{' plus every byte after the prefix
    through the end of the file must equal H. The stored hash is thereby compared with H itself, and equality means the
    whole text equals the prediction byte for byte (up to a SHA-256 collision). Holds one piece at a time."""
    import hashlib
    prefix = _envelope_prefix(content)
    h = hashlib.sha256(b"{")
    got = 0
    for chunk in _text_chunks(fd, gz):
        view = memoryview(chunk)
        if got < len(prefix):
            k = min(len(prefix) - got, len(chunk))
            if view[:k] != prefix[got:got + k]:
                raise _rb_fault()
            got += k
            view = view[k:]
        if len(view):
            h.update(view)
    if got != len(prefix) or h.hexdigest() != content:
        raise _rb_fault()


_CONCEPT_KEYS = frozenset(("delta", "description", "description_id", "extent", "extent_id", "instance_id", "intent"))
_PATTERN_KEYS = frozenset(("canonical", "edges", "extent", "id", "occurrences", "vertex_labels"))


def _ctext(value):
    """The canonical text of a request value (the writer's own rule, _jemit), as bytes."""
    return b"".join(_jemit(value))


def _concept_identity(req, fd, limit):
    """R8T, the request comparison (scientific identity; the format is the loader's): the staged file's bytes, read on
    its one descriptor with the loader's own helpers, against the checked request. The bytes compared must be the
    canonical text of the document they hold, with one final newline, a complete gzip stream with nothing after it and
    the stored content hash over the loaders' domain ('{' + everything after the content-hash member); then, compared
    type-exactly by canonical text: every member other than 'scientific' equals the request's envelope; 'scientific'
    has its five members, has_intents true, the universe declaration (D18) and the arcs of the request, one concept per
    request pattern with its delta, extent and extent id; each description within its intent, every index a pattern of
    the file; the description id (SGPD1) and instance id (SGPI1) recomputed; each pattern has exactly the writer's six
    members, an id that follows from its canonical text under the request's token, and no occurrences (E49: the
    writer never writes any). The patterns' graphs are the engine's computed intents and are not compared (K11).
    The text is checked for the loaders' nesting depth before it is parsed. Returns the staged file's bytes exactly as
    read (compressed for .gz), for the loader's checks. Faults: _ReadBackFault ('content' for the form, the member's
    name for a member missing or different)."""
    import hashlib
    import json
    import os
    from .fca import _canon, _check_depth, _gunzip_limited, _Limit, _no_value, _pairs, _Refuse
    os.lseek(fd, 0, os.SEEK_SET)
    pieces, total = [], 0
    while True:
        piece = os.read(fd, _READ_CHUNK)
        if not piece:
            break
        total += len(piece)
        if total > limit:
            raise _rb_fault(verdict=_UNKNOWN)                    # E48: the loader's input-size limit
        pieces.append(piece)
    raw = data = b"".join(pieces)
    del pieces
    try:
        if req.gz:
            data = _gunzip_limited(raw, limit)
        if len(data) > limit:
            raise _rb_fault(verdict=_UNKNOWN)
        text = data.decode("utf-8")
        try:
            _check_depth(text)                                  # the loaders' depth limit, before any parsing
        except _Limit:
            raise _rb_fault() from None
        j = json.loads(text, object_pairs_hook=_pairs, parse_float=_no_value, parse_constant=_no_value)
        if type(j) is not dict or text != _canon(j) + "\n":
            raise _rb_fault()
    except (_Refuse, ValueError, RecursionError):
        raise _rb_fault() from None
    del text
    stored = j.get("content_sha256")
    prefix = _envelope_prefix(stored) if type(stored) is str else None
    if prefix is None or not data.startswith(prefix) or \
            hashlib.sha256(b"{" + memoryview(data)[len(prefix):]).hexdigest() != stored:
        raise _rb_fault()                                       # the stored hash over the loaders' domain
    del data
    top = _concept_envelope(req)
    keys = set(top) | {"content_sha256", "scientific"}
    if set(j) != keys:
        raise _rb_fault(min(set(j) ^ keys, key=lambda k: k.encode("utf-8")))     # a missing or extra member
    for key in sorted(top, key=lambda k: k.encode("utf-8")):
        if _canon(j[key]).encode("utf-8") != _ctext(top[key]):
            raise _rb_fault(key)
    F = "scientific"
    sc = j["scientific"]
    patterns, concepts = req.result["patterns"], (sc.get("concepts") if type(sc) is dict else None)
    if type(sc) is not dict or set(sc) != {"concepts", "has_intents", "patterns", "sgp_arcs", "universe_declaration"} \
            or sc["has_intents"] is not True or type(sc["universe_declaration"]) is not str \
            or sc["universe_declaration"] != req.declaration or type(concepts) is not list \
            or len(concepts) != len(patterns) or type(sc["patterns"]) is not list \
            or _canon(sc["sgp_arcs"]).encode("utf-8") != _ctext([[a[0], a[1]] for a in req.result["arcs"]]):
        raise _rb_fault(F)
    digests = []
    for q in sc["patterns"]:
        if type(q) is not dict or set(q) != _PATTERN_KEYS or type(q["canonical"]) is not str or \
                type(q["occurrences"]) is not list or q["occurrences"]:
            raise _rb_fault(F)                                  # E49: the staged output's occurrences must be empty
        digest = hashlib.sha256(q["canonical"].encode("utf-8")).hexdigest()
        if type(q["id"]) is not str or q["id"] != "SGP1." + req.token + "." + digest:
            raise _rb_fault(F)
        digests.append(digest)
    count = len(digests)
    for c, p in zip(concepts, patterns):
        if type(c) is not dict or set(c) != _CONCEPT_KEYS:
            raise _rb_fault(F)
        extent_id = _extent_id(req.object_ids, p["extent"])
        if _canon(c["delta"]).encode("utf-8") != _ctext(p["delta"]) or \
                _canon(c["extent"]).encode("utf-8") != _ctext(p["extent"]) or \
                type(c["extent_id"]) is not str or c["extent_id"] != extent_id:
            raise _rb_fault(F)
        description, intent = c["description"], c["intent"]
        if type(description) is not list or type(intent) is not list or \
                not all(type(x) is int and 0 <= x < count for x in description) or \
                not all(type(x) is int and 0 <= x < count for x in intent) or not set(description) <= set(intent):
            raise _rb_fault(F)                                  # description within intent
        h = hashlib.sha256(("GC1\n" + req.token + "\n").encode("utf-8"))
        for d in sorted(digests[x] for x in description):
            h.update(("SGP1." + req.token + "." + d + "\n").encode("utf-8"))
        derived = "SGPD1." + h.hexdigest()
        instance = "SGPI1." + hashlib.sha256((derived + "\n" + req.declaration + "\n" + req.universe_id + "\n" +
                                              extent_id).encode("utf-8")).hexdigest()
        if type(c["description_id"]) is not str or c["description_id"] != derived or \
                type(c["instance_id"]) is not str or c["instance_id"] != instance:
            raise _rb_fault(F)
    return raw


def _concept_read_back(req, fd, sfd, name):
    """R8T (a concept set with intents): E48 first (a staged file larger than the loader's input-size limit, read once
    at step 3 into req.input_limit, is refused, UNKNOWN, before it is read); then the request comparison on the staged
    bytes (_concept_identity, which reads them once on the checked descriptor); then the authoritative loader's checks,
    sgpminer.fca.load's own (fca._load_checked: everything load() checks, in Python and in the engine), on THOSE SAME
    bytes under the same limit req.input_limit. The staged entry is not opened again (sfd and name are not used).
    Nothing is published by either; any refusal is T-READBACK. The loader makes its own private copy of the bytes in
    the temporary folder (TMPDIR) and removes it (see docs/MANUAL.md)."""
    import os
    from . import fca
    if os.fstat(fd).st_size > req.input_limit:
        raise _rb_fault(verdict=_UNKNOWN)
    raw = _concept_identity(req, fd, req.input_limit)
    fca._load_checked(raw, req.gz, req.input_limit)            # the result is not kept: only its acceptance counts


def _read_back(req, fd, sfd=None, name=None):
    """The one verdict of the read-back of a staged file, on its one descriptor: (verdict, field). MATCH only when the
    whole file passes §C.1 (predictable outputs: the hash of the prediction, made at step 12) or, for a concept set with
    intents, the request comparison and the loader (_concept_read_back). Any exception during the read-back is a
    refusal, never a publication."""
    try:
        if req.concept and req.intents is not False:
            _concept_read_back(req, fd, sfd, name)
        else:
            _hash_read_back(fd, req.gz, req.prediction)
        return _MATCH, None
    except _ReadBackFault as fault:
        return fault.args[0], fault.args[1]
    except Exception:
        return _UNKNOWN, "content"


def _open_staged(sfd, name):
    """The staged entry, opened ONCE relative to the private folder: never through a link, without blocking (a FIFO or a
    device cannot hold the open), and it must be a regular file. (descriptor, (st_dev, st_ino))."""
    import os
    import stat
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0), dir_fd=sfd)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise _rb_fault(verdict=_UNKNOWN)
    except BaseException:
        os.close(fd)
        raise
    return fd, (st.st_dev, st.st_ino)


def _verified_entry(req, sfd, name):
    """Read-back gate: the staged file is opened once, synced and read back on that descriptor. Returns its verified
    (st_dev, st_ino) only on MATCH; otherwise T-READBACK (no publication can follow; nothing is raised raw)."""
    import os
    ident = None
    try:
        fd, ident = _open_staged(sfd, name)
        try:
            os.fsync(fd)
            verdict, field = _read_back(req, fd, sfd, name)
        finally:
            os.close(fd)
    except _ReadBackFault as fault:
        verdict, field = fault.args[0], fault.args[1]
    except Exception:
        verdict, field = _UNKNOWN, "content"
    _require(verdict, Error, _READBACK.format(field or "content"))
    return ident


def _entry_identity(sfd, name):
    """Just before publication: the staged entry's (st_dev, st_ino), not following a link; None (UNKNOWN) if it cannot be
    read."""
    import os
    try:
        st = os.stat(name, dir_fd=sfd, follow_symlinks=False)
    except OSError:
        return None
    return st.st_dev, st.st_ino


def _remove_entry(entry, dir_fd):
    """Removes one entry of a private staging folder by the folder's descriptor, never following a link: a file or link
    is unlinked; a folder (an entry replaced by one) is removed with everything in it."""
    import os
    import shutil
    import stat
    try:
        st = os.lstat(entry, dir_fd=dir_fd)
    except FileNotFoundError:
        return
    if stat.S_ISDIR(st.st_mode):
        shutil.rmtree(entry, dir_fd=dir_fd)
    else:
        os.unlink(entry, dir_fd=dir_fd)


def _cleanup_staged(sfd, name, pfd, sub, error):
    """Removes the staged file and its private folder by descriptor, whatever the staged entry has become (a file, a
    link or a folder) and any other entry that appeared in the private folder; a failure is attached to `error` as a
    note and never leads to publication."""
    import os
    steps = []
    if sfd is not None:
        steps.append(lambda: _remove_entry(name, sfd))
        steps.append(lambda: [_remove_entry(entry, sfd) for entry in os.listdir(sfd)])
    if sub is not None:
        steps.append(lambda: os.rmdir(sub, dir_fd=pfd))
    for step in steps:
        try:
            step()
        except FileNotFoundError:
            pass
        except OSError:
            if error is not None:
                error.add_note("a private staging file or folder could not be removed")


def _through_proc(fd):
    """True if the folder held by `fd` can be reached, as that same folder, through its /proc/self/fd path."""
    import os
    try:
        return os.path.samestat(os.stat("/proc/self/fd/%d" % fd), os.fstat(fd))
    except OSError:
        return False


def _private_folder(pfd, prefix):
    """A new private folder `prefix` + 12 hex characters (mode 0o700; mkdir fails if the name exists) made relative to
    the parent's descriptor. Returns its name."""
    import os
    for _ in range(100):
        candidate = prefix + os.urandom(6).hex()
        try:
            os.mkdir(candidate, 0o700, dir_fd=pfd)
            return candidate
        except FileExistsError:
            continue
    raise FileExistsError("no new private folder name could be made")


def _publish_replace(name, target, sfd, pfd):
    """Replace mode (R4, R7, R8, W0e): the verified staged entry replaces the target, relative to the two descriptors (a
    link at the target is replaced, not followed)."""
    import os
    os.replace(name, target, src_dir_fd=sfd, dst_dir_fd=pfd)


def _compiled_save(req, write, publish=_publish_replace, dir_fd=None, staged="result.json", folder=".sgp-stage-",
                   unavailable=_STAGE_UNAVAILABLE):
    """THE compiled save of R4-R8 and W0e. (1) The parent: the folder held from step 0 of the request (req.parent_fd,
    from _hold_parent; its recorded open failure is raised here, _take_parent), else req.parent opened now as a folder
    (the kernel resolves it), or the command's held folder `dir_fd` (R6). (2) A private folder (mode 0o700) made and
    opened relative to it, never through a link;
    everything after is descriptor-relative. (3) The compiled writer `write` writes /proc/self/fd/<folder>/<staged name>;
    the name follows req.gz. (4) The staged file is opened once, synced and read back (§C.1; for a concept set with
    intents, the request comparison and fca.load's checks on the bytes it compared). (5) Just before publication its (st_dev, st_ino) must still be the verified one. (6) `publish(name,
    req.target, folder, parent)`: os.replace (replace mode), or the exclusive link of the memory-saving writer's module
    (R5, R6). (7) The parent is synced and the private folder removed by descriptor. On any failure only the save's own
    staged entry and folder are removed, by descriptor; the target is never opened.
    .gz (_GZ_SAVE_LIMIT): a predictable save is refused before anything is made when its predicted text length reaches
    the limit; a concept set with intents (no prediction) first writes an uncompressed measuring copy in the private
    folder. E48 (a concept set with intents only): with the loader's input-size limit (2 GiB, or
    SGP_MINER_MAX_INPUT_BYTES; req.input_limit, step 3), a measuring copy larger than it is refused before the .gz
    write, and a staged file larger than it before it is read back.
    `folder`: the private folder's name prefix (the command's exports keep their documented `.sgp-export-`);
    `unavailable`: the refusal text where the private folder cannot be reached through /proc/self/fd."""
    import os
    name = staged + (".gz" if req.gz else "")
    loaded = req.concept and req.intents is not False                  # R8T: verified through the loader
    if not loaded and req.gz and req.predicted_length >= _GZ_SAVE_LIMIT:
        raise Error(_GZ_TOO_LARGE)
    pfd, opened = _take_parent(req) if dir_fd is None else (dir_fd, False)
    sub = sfd = None
    try:
        sub = _private_folder(pfd, folder)
        try:
            sfd = os.open(sub, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), dir_fd=pfd)
            if not _through_proc(sfd):
                raise OSError(unavailable)
            through = "/proc/self/fd/%d/" % sfd
            if req.gz and loaded:                     # no predicted length: the measuring copy
                write(through + staged)
                size = os.lstat(staged, dir_fd=sfd).st_size
                _remove_entry(staged, sfd)
                if size >= _GZ_SAVE_LIMIT:
                    raise Error(_GZ_TOO_LARGE)
                if size > req.input_limit:            # E48: the loader could not read the text back
                    _require(_UNKNOWN, Error, _READBACK.format("content"))
            out = write(through + name)
            ident = _verified_entry(req, sfd, name)    # every failure is T-READBACK
            now = _entry_identity(sfd, name)          # the verified inode, and only it, is published
            if now is None:
                _require(_UNKNOWN, Error, _READBACK.format("content"))
            if now != ident:
                _require(_MISMATCH, Error, _READBACK.format("content"))
            publish(name, req.target, sfd, pfd)
            try:
                os.fsync(pfd)
            except OSError:
                pass
        except BaseException as error:
            _cleanup_staged(sfd, name, pfd, sub, error)
            raise
        _cleanup_staged(sfd, name, pfd, sub, None)
        return out
    finally:
        if sfd is not None:
            os.close(sfd)
        if opened:
            os.close(pfd)


_RESULT_MSG = "the result file is not a valid SGP-Miner mining result; nothing was loaded"
_RESULT_OPEN_MSG = "cannot open or read the result file"


def _check_result_bytes(raw, gz):
    """The checks the engine's result loader and this binding rely on, made in Python on the exact bytes it will read,
    except two the engine's loader makes itself (the label-scheme token and definition follow from the stored attributes;
    each canonical text follows from its stored graph), which it refuses with sgpminer.Error and its own message."""
    import hashlib
    import json
    import re
    from .fca import _Refuse, _canon, _pairs, _no_value, _need, _is_uint, _uints, _strs, _obj, _id_follows
    from .fca import _Limit, _TOO_LARGE, _max_input_bytes, _gunzip_limited, _check_depth
    limit = _max_input_bytes()
    data = _gunzip_limited(raw, limit) if gz else raw
    if len(data) > limit:
        raise _Limit(_TOO_LARGE)
    text = data.decode("utf-8")                      # strict
    _check_depth(text)
    j = json.loads(text, object_pairs_hook=_pairs, parse_float=_no_value, parse_constant=_no_value)
    _need(type(j) is dict and text == _canon(j) + "\n")
    stored = j.get("content_sha256")
    _need(type(stored) is str)
    rest = {k: v for k, v in j.items() if k != "content_sha256"}
    _need(hashlib.sha256((_canon(rest) + "\n").encode("utf-8")).hexdigest() == stored)

    def text_ok(v, nul=False):
        _need(type(v) is str and (not nul or "\x00" not in v))

    def num_text(v):                                 # the writer's "%.6f" form, so std::stod can't fail
        _need(type(v) is str and re.fullmatch(r"-?(?:[0-9]{1,308}\.[0-9]{6}|inf|nan)", v) is not None)

    for k in ("format", "format_version", "kind", "engine_version"):
        text_ok(j.get(k))
    for v in _obj(j.get("semantic_versions")).values():
        text_ok(v)
    from .fca import _check_envelope
    _check_envelope(j, "mining-result")
    mp = _obj(j.get("mining_parameters"))
    for k in ("objects", "min_support", "delta_threshold", "max_pattern_number"):
        _need(_is_uint(mp.get(k)))
    _uints(mp.get("object_universe"))
    for k in ("adjust_threshold", "include_single_vertex", "collect_occurrences"):
        _need(type(mp.get(k)) is bool)
    mgs = mp.get("max_graph_size")
    _need(type(mgs) is str and re.fullmatch(r"-?[0-9]{1,19}", mgs) is not None and -(1 << 63) <= int(mgs) < (1 << 63))
    for k in ("support_universe", "tie_rule", "backend", "measure", "object_id_scheme"):
        text_ok(mp.get(k))
    ls = _obj(mp.get("label_scheme"))
    for k in ("name", "token", "definition"):
        text_ok(ls.get(k))
    _strs(ls.get("vertex_attributes"))
    _strs(ls.get("edge_attributes"))
    u = _obj(j.get("universe"))
    objects, igc = u.get("objects"), u.get("input_graph_count")
    _need(_is_uint(objects) and _is_uint(igc))
    universe = _uints(u.get("object_universe"), igc)
    _need(len(universe) == objects)
    inside = set(universe)
    _need(len(inside) == len(universe))              # no object named more than once
    ids = u.get("object_stable_ids")
    _strs(ids)
    _need(len(ids) == igc and all("\x00" not in s for s in ids))
    text_ok(u.get("object_id_method"), nul=True)
    method = u.get("object_id_method")              # IC: an adapter suffix names the stored object_id_scheme
    _need(not method.startswith("adapter:") or method[len("adapter:"):] == mp.get("object_id_scheme"))
    text_ok(u.get("object_universe_id"))
    text_ok(u.get("support_universe"))
    for k, v in _obj(j.get("provenance")).items():
        _need("\x00" not in k)                       # the binding makes the loaded name with a C string: a NUL would cut it
        text_ok(v)
    ns = _obj(j.get("non_scientific"))
    num_text(ns.get("wall_seconds"))
    for k, v in _obj(ns.get("diagnostics")).items():
        _need("\x00" not in k)                       # as for provenance: no name may be cut or merged with another
        num_text(v)
    sci = _obj(j.get("scientific"))
    _need(_is_uint(sci.get("final_threshold")))
    patterns = sci.get("patterns")
    _need(type(patterns) is list)
    for p in patterns:
        _obj(p)
        _need(_is_uint(p.get("delta")))
        extent = _uints(p.get("extent"), igc)
        for x in extent:
            _need(x in inside)
        _need(len(set(extent)) == len(extent))         # E50: each member once
    arcs = sci.get("arcs")
    _need(type(arcs) is list)
    for a in arcs:
        _need(type(a) is list and len(a) == 2)
        _uints(a, len(patterns))
    gps = sci.get("graph_patterns")
    _need(type(gps) is list)
    for g in gps:
        _obj(g)
        text_ok(g.get("id"), nul=True)
        text_ok(g.get("canonical"))
        _need(_id_follows(g.get("id"), g.get("canonical"), ls["token"]))
        labels = g.get("vertex_labels")
        _strs(labels)
        edges = g.get("edges")
        _need(type(edges) is list)
        for e in edges:
            _need(type(e) is list and len(e) == 3 and _is_uint(e[0]) and _is_uint(e[1]) and type(e[2]) is str)
            _need(e[0] < len(labels) and e[1] < len(labels) and e[0] < (1 << 32) and e[1] < (1 << 32))
        extent = _uints(g.get("extent"), igc)
        for x in extent:
            _need(x in inside)
        _need(len(set(extent)) == len(extent))         # E50: each member once
        occ = g.get("occurrences")
        _need(type(occ) is list)
        for o in occ:
            _obj(o)
            gr = o.get("graph")
            _need(_is_uint(gr) and gr < igc)
            hv = _uints(o.get("host_vertex"), 1 << 32)
            _strs(o.get("host_source"))
            _need(len(hv) == len(labels) and len(set(hv)) == len(hv))    # one host vertex per pattern vertex, all different
            _need(len(o["host_source"]) in (0, len(hv)))                  # the writers give none or one per vertex


@_exact_names
def load_result(path, graphs=None, /):
    """load_result(path[, graphs]) -> result dict carrying its own run record, the same shape as mine()'s, plus
    object_stable_ids and object_id_method. record['effective_config'] shows the settings stored in the file.

    A text path is read once and checked in Python first; only those checked bytes reach the engine, through a
    private copy. A file that fails a Python check raises sgpminer.Error with fixed text. Two checks are left to the
    engine's loader (the label-scheme token and definition follow from the stored attributes; each canonical text follows
    from its stored graph); it raises sgpminer.Error with its own message. With `graphs`, they
    must be the saved run's graphs (sgpminer.Error otherwise), and the saved patterns are rechecked against them
    (see docs/MANUAL.md)."""
    if not isinstance(path, str):                     # the engine refuses other path types itself, as before
        return _load_result(path) if graphs is None else _load_result(path, _load_graphs(graphs))
    import os
    import tempfile
    from .fca import _Refuse, _zlib_error, _Limit, _max_input_bytes, _read_limited
    snapped = None if graphs is None else _load_graphs(graphs)           # the save routes' graph contract
    try:
        raw = _read_limited(path, _max_input_bytes())
    except _Limit as e:
        raise Error(e.args[0]) from None
    except (OSError, ValueError):
        raise Error(_RESULT_OPEN_MSG) from None
    gz = str.__len__(path) > 3 and str.endswith(path, ".gz")           # the stored text, read once for both uses
    try:
        _check_result_bytes(raw, gz)
    except _Limit as e:
        raise Error(e.args[0]) from None
    except (_Refuse, ValueError, UnicodeDecodeError, RecursionError, _zlib_error()):
        raise Error(_RESULT_MSG) from None
    from .fca import _with_private_copy
    name = "result.json.gz" if gz else "result.json"
    loaded = _with_private_copy(raw, "sgpminer-result-", name,
                                _load_result if snapped is None else (lambda copy: _load_result(copy, snapped)))
    if snapped is not None:
        _check_saved_result(snapped, loaded, Error, True)
    return loaded


def _load_graphs(graphs):
    """The graphs of load_result(path, graphs): the save routes' private graph snapshot; a graph with 'vertex_attributes'
    and no 'vertex_labels' is refused here, before the engine's loader (it reads labelled graphs only)."""
    return _build_save_request(_LOAD_ROUTE, None, graphs, None).graphs
