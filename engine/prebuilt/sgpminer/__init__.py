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
import numbers
import operator

from ._sgpminer import (Error, TieUnresolvedError, ResourceError, ENGINE_VERSION)
from ._sgpminer import label_scheme_token as _label_scheme_token
from ._sgpminer import read_graph_file as _read_graph_file
from ._sgpminer import pattern_id as _pattern_id, canonical_serialization as _canonical_serialization
from ._sgpminer import contains_pattern as _contains_pattern, find_occurrences as _find_occurrences
from ._sgpminer import maximal_elements as _maximal_elements
from ._sgpminer import enumerate_frequent as _enumerate_frequent
from ._sgpminer import compute_intents as _compute_intents
from . import _sgpminer
from . import _publish  # noqa: E402,F401  (PUB: the one publication mechanism, also used by lib/)
from . import _rules as _r  # RULES: every input rule, once
from ._sgpminer import mine as _mine

__all__ = ["Miner", "mine", "compute_intents", "contains_pattern", "find_occurrences", "maximal_elements", "enumerate_frequent",
           "save_result", "load_result", "read_graph_file", "pattern_id", "canonical_serialization", "label_scheme_token",
           "Error", "TieUnresolvedError", "ResourceError", "fca", "orchestration", "ENGINE_VERSION", "RAW_LABEL_SCHEME"]

RAW_LABEL_SCHEME = {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}
_DEFAULTS = _r.DEFAULTS                               # the one table of setting defaults (read by lib/ too)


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
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except (OSError, ValueError):
        raise Error("cannot open " + path) from None
    return _read_tve_bytes(data)


def _read_tve_bytes(data):
    """The native reader on a private copy of exactly these bytes. The record counts are compared inside the private-copy
    call, so a short read is the error on which a cleanup problem is noted."""
    from ._load import _private_copy
    counts = _tve_counts(data)

    def read(copy):
        result = _read_graph_file(copy)
        if len(counts) != len(result) or any(
                c[0] != len(g["vertex_labels"]) or c[1] != len(g["edges"]) for c, g in zip(counts, result)):
            raise Error("the graph file could not be read completely")
        return result
    return _private_copy("input.tve", lambda out: out.write(data), read, "sgp_tve_")


read_graph_file.__signature__ = inspect.Signature([inspect.Parameter("path", inspect.Parameter.POSITIONAL_ONLY)])

def _refuse_inexact_names(names, error=TypeError):
    """R21, the one keyword-name rule (E-rc25-13): a name that is not exactly a str is refused (`error`: the route's
    class), before any name is looked up or anything is read."""
    for name in names:
        if type(name) is not str:
            raise error("a setting or argument name is not an ordinary text string")


def _exact_names(f):
    """Refuses a name given in the call that is not exactly a str (R21), before any name is looked up or anything is read."""
    @functools.wraps(f)
    def outer(*args, **kwargs):
        _refuse_inexact_names(kwargs)
        return f(*args, **kwargs)
    outer.__signature__ = inspect.signature(f)
    return outer


_OPTIONAL = ("label_scheme", "provenance", "object_id_scheme", "object_universe")


def _refuse_unknown_names(names, known, refusal):
    """R06, the one unknown-setting-name rule: the names that are not exact text in `known` are refused with
    `refusal(list of them)` (the route's class and text), before any value is read."""
    unknown = [name for name in names if type(name) is not str or name not in known]
    if unknown:
        raise refusal(unknown)


def _unknown_name(unknown):
    """The compiled routes' refusal of an unknown setting name: v1.5's TypeError naming the first one."""
    first = unknown[0]
    return TypeError(_UNKNOWN_NAME.format(str.__str__(first) if issubclass(type(first), str) else first))


def _refuse_unknown_settings(config):
    """R06 on the mine family: a setting name mine() does not take is refused (TypeError), before any value is read."""
    _refuse_unknown_names(config, _DEFAULTS, lambda unknown: TypeError(f"unknown configuration keys: {sorted(unknown)}"))


def _sequence(value):
    return type(value) is list or type(value) is tuple


_CAP_NOT_BOOL = "'max_pattern_number' must be a whole number, not True or False"


def _refuse_bool_cap(config):
    """True and False are not pattern caps (the engine would read them as 1 and 0), so they are refused, with fixed
    text, on every route that takes the settings."""
    if type(config) is dict and type(config.get("max_pattern_number")) is bool:
        raise TypeError(_CAP_NOT_BOOL)


def _refuse_empty_selection(config):
    """Refuses an explicitly empty object_universe in the settings `config` (an exact dict) by RULES' one rule (R20),
    sgpminer.Error. Left out, None, the defaults and objects=0 keep their meaning: all graphs."""
    if type(config) is dict:
        _mine_rule(_r.not_empty, dict.get(config, "object_universe"), classes={})


_CAP_RANGE = "'max_pattern_number' must be from 0 to 18446744073709551615"      # the save FOLD GATE's text (F8.1.47)


def _check_ranges(config):
    """The four counts the binding reads as unsigned 64-bit values without an overflow check: a whole number outside
    RULES' range (R04; min_support 0 too) is refused with ValueError. Values that are not whole numbers are left to the
    binding, which refuses them as before."""
    if type(config) is dict:
        for name in ("objects", "min_support", "delta_threshold", "max_pattern_number"):
            w = _r.stored_whole(config[name]) if name in config else None
            if w is not None:
                _mine_rule(_r.count, w, name)


def _integer_setting(value, name):
    """max_graph_size (enumerate_frequent) and max_pattern_number (mine, Miner, mine_by_group): the value converted ONCE
    to the plain int the binding would read (operator.index: an int or int subclass by its stored value; a
    numbers.Integral, such as a NumPy integer, by one call of it), checked by RULES' count rule (R03, R04; max_graph_size
    also by its mining rule) and returned: exactly that int reaches the binding. True, False and a NumPy bool are
    refused as R03's True/False; any other value (a float or text subclass with __index__ included) is left to the
    binding as before (None)."""
    kind = type(value)
    if issubclass(kind, bool) or kind.__module__ == "numpy" and kind.__name__ in ("bool", "bool_"):
        _r.count(bool(value), name)                   # always refused: R03's True/False text
    if not (issubclass(kind, int) or isinstance(value, numbers.Integral)):
        return None
    return _r.count(operator.index(value), name)


_NOT_TEXT = "'{}' must be text"


def _check_spellings(config):
    """support_universe and tie_rule must be text (str or a subclass, whose stored text the engine reads). Anything else
    is refused here, before the binding would display it."""
    if type(config) is not dict:
        return
    for name in ("support_universe", "tie_rule"):
        if name in config and not issubclass(type(config[name]), str):
            raise TypeError(_NOT_TEXT.format(name))


def _position(value, what="an object universe or extent member"):
    """E-rc25-02: True and False are not positions on any route (sgpminer.Error); otherwise RULES' stored_whole."""
    return _mine_rule(_r.stored_whole, value, what, classes={})


def _engine_universe(listed, config):
    """The object universe as the engine derives it: the record's list `listed` if it is a list, tuple or range that is
    not empty, else the settings' object_universe if it is one; else None."""
    for universe in (listed, config.get("object_universe") if isinstance(config, dict) else None):
        if type(universe) in (list, tuple, range) and len(universe):
            return universe
    return None


def _check_positions(graphs, result, config):
    """RULES' extent rule (R27, E50) on the pattern extents, in the skip mode: members of the given graphs, in the object
    universe derived as the engine derives it, each once; values that are not whole numbers are left to the binding (the
    universe's own members were checked when it was snapshotted). Containers that are not exactly lists, tuples or
    ranges are not read and not protected."""
    if not _sequence(graphs) or not isinstance(result, dict):
        return
    n = len(graphs)
    record = dict.get(result, "record")
    universe = None
    if isinstance(record, dict):
        universe = _engine_universe(dict.get(record, "object_universe"), config)
        objects = _r.stored_whole(dict.get(record, "objects"))
        if universe is None and objects is not None and objects >= 0:
            universe = range(objects)
    members = universe
    if universe is not None and type(universe) is not range:
        members = [_r.stored_whole(item) for item in universe]
        members = None if None in members else set(members)           # a value left to the engine: not restricted
    patterns = dict.get(result, "patterns")
    if not _sequence(patterns):
        return
    at = _r.Positions(n, members)
    for pattern in patterns:
        if not isinstance(pattern, dict):
            continue
        extent = dict.get(pattern, "extent")
        if _sequence(extent):
            _mine_rule(_r.extent, extent, at, "pattern's extent", skip=True, classes={})


# ---- The snapshots of the routes that are not saves (the save routes read through _read_save). Python only. ----


def _snap_list(value, message):
    """A plain list of the items the binding would read from `value`, read once. A list or tuple, or a subclass of one,
    is read by its stored items, as the binding reads it, so none of the caller's methods runs. Anything else is read
    once by iteration, as the binding would read it."""
    items = _stored(value)
    if items is not None:
        return items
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
    w = _r.stored_whole(value)
    return w if w is not None and 0 <= w < _r.U64 else None


def _snap_graph(graph, at, rules=False):
    """A checked snapshot of one graph, as the binding's ToLabeledGraph reads it. Endpoints must be vertices, never True
    or False (E-rc25-02).
    ToLabeledGraph does not read 'vertex_attributes', so it is passed on unread. `rules` (a graph given to an intent/FCA
    route, enumerate_frequent or a pattern function): RULES' graph keys (R16, E-rc25-01(c)) and UTF-8 text (R18,
    E-rc25-01(b)); "text" (a population member, which carries its own keys): the UTF-8 rule only."""
    g = _snap_dict(graph, "graph must be a dict")
    if rules is True:
        _mine_rule(_r.graph_keys, g, at)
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
                _mine_rule(_r.edge, edge, n, at, skip=True, classes={})
            edges.append(edge)
        g["edges"] = edges
    if rules:
        _mine_rule(_r.graph_text, g, at)
    return g


_NO_VERTICES = "a graph has no vertices; every graph needs at least one vertex \u2014 graph at position {}"
_EMPTY_TARGET = "a target extent is empty; give at least one object in each target extent \u2014 target at position {}"
_OUTSIDE_TARGET = "a target extent names an object outside the selected objects \u2014 target at position {}"


def _snap_graphs(graphs, what, message="graphs must be a sequence of dicts", rules=False):
    out = [_snap_graph(graph, f"{what} {at}", rules) for at, graph in enumerate(_snap_list(graphs, message))]
    if what == "graph":                               # the graph population: every graph needs at least one vertex
        for at, g in enumerate(out):
            if "vertex_labels" in g and len(g["vertex_labels"]) == 0:
                raise Error(_NO_VERTICES.format(at))
    return out


def _selected_objects(n, config):
    """The selected objects as the engine reads them: the first `objects` graphs, or all graphs when `objects` is 0
    (read with the binding's 64-bit mask); None when the engine refuses the settings first."""
    objects = _r.stored_whole(config.get("objects", 0))
    if objects is not None:
        objects &= _r.U64 - 1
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
        w = _position(item, "a target member")
        if w is not None and w not in selected:
            raise Error(_OUTSIDE_TARGET.format(at))


def _snap_universe(value, n, message):
    """A snapshot of an object universe, checked by RULES' R08 in the skip mode (E-rc25-02/-03): True and False refused,
    the whole members below n, and a universe of whole numbers each once (sgpminer.Error); the values the binding decides
    are left to it, and an empty one keeps its route's own meaning."""
    members = value if type(value) is range else _snap_list(value, message)
    _mine_rule(_r.members, members, n, skip=True, classes={})
    return members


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
        for text in (value,) if key == "name" else value:          # E-rc25-05: R09's UTF-8 rule, in Python
            if isinstance(text, str):
                _mine_rule(_r.utf8, str(text), f"label_scheme {key}", "R09")
        out[key] = value
    return out


def _snap_settings(config):
    """The settings' checks and snapshots shared by _snap_config and enumerate_frequent: the spellings, the bool cap,
    the count ranges and the true/false settings checked; then a new plain dict with the provenance and the label scheme
    snapshotted (the copy that is checked is the copy that reaches the engine)."""
    _check_spellings(config)
    _refuse_bool_cap(config)
    _check_ranges(config)
    _check_flags(config)
    if type(config) is not dict:
        return config
    config = dict(config)
    if issubclass(type(config.get("provenance")), dict):
        config["provenance"] = _snap_dict(config["provenance"], "provenance must be a dict")
    if config.get("label_scheme") is not None:
        config["label_scheme"] = _snap_scheme(config["label_scheme"])
    return config


def _snap_config(config, n):
    """_snap_settings, and the object universe snapshotted and checked (the binding reads it in the save, intent and FCA
    routes). A true/false setting is read once, by its truth (as the binding reads it), so the value compared with the
    run is the value the engine receives."""
    config = _snap_settings(config)
    if type(config) is dict and config.get("object_universe") is not None:
        config["object_universe"] = _snap_universe(config["object_universe"], n,
                                                   "object_universe must be a sequence of input indices")
        _refuse_empty_selection(config)                                 # an explicitly empty selection
    return config


def _check_flags(config):
    """E-rc25-04(b): the true/false settings exactly True or False (RULES' R05), sgpminer.Error."""
    if type(config) is dict:
        for name in _r.TRUE_FALSE:
            if name in config:
                _mine_rule(_r.true_false, config[name], name, classes={})


def label_scheme_token(scheme, /):
    """label_scheme_token(scheme) -> (token, definition) of a label scheme dict ('name', 'vertex_attributes' and
    optionally 'edge_attributes'). The scheme is read once, as a plain snapshot, before the engine converts it."""
    return _label_scheme_token(_snap_scheme(scheme))


def _snap_result(result, graphs):
    """A checked snapshot of a mine() result, with everything the binding reads from it (universe, extents and the binding's
    unchecked arc indexing), for the routes that rebuild a result in the engine without saving it (the save routes use
    _read_save). A position that is True or False is refused where its range is checked (E-rc25-02; a pattern-extent
    member in _check_positions). The occurrence rows are not read here (E-rc25-10): only the R49 recheck of a loaded
    result reads them (_loaded_rows, in _rebind_rules), and they are not passed to the engine (_without_rows)."""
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
            _mine_rule(_r.arc, arc, len(r["patterns"]) if "patterns" in r else None, skip=True, classes={})
            arcs.append(arc)
        r["arcs"] = arcs
    if "graph_patterns" in r:
        gps = []
        for at, d in enumerate(_snap_list(r["graph_patterns"], "graph_patterns")):
            if isinstance(d, dict):
                d = _snap_graph(d, f"graph pattern {at}")
                if "extent" in d:
                    d["extent"] = _snap_list(d["extent"], "extent")
                    _mine_rule(_r.extent, d["extent"], _r.Positions(n), "graph pattern's extent", skip=True, repeats=True,
                               classes={})
            gps.append(d)
        r["graph_patterns"] = gps
    if "record" in r and isinstance(r["record"], dict):
        rec = _snap_dict(r["record"], "graph must be a dict")
        _mine_rule(_r.object_count, rec.get("objects"), n, skip=True, classes={})
        for key in ("provenance", "diagnostics"):
            if isinstance(rec.get(key), dict):
                rec[key] = _snap_dict(rec[key], f"{key} must be a dict")
        if "object_universe" in rec:
            ou = rec["object_universe"]
            if type(ou) is not range and (isinstance(ou, dict) or not hasattr(type(ou), "__getitem__")):
                raise TypeError("the record's object_universe must be a sequence")
            rec["object_universe"] = _snap_universe(ou, n, "object_universe must be a sequence")
            if not rec["object_universe"]:              # an empty list counts as no list: the first `objects` graphs
                del rec["object_universe"]
        r["record"] = rec
    return r


def _loaded_rows(d, hosts):
    """One snapshot graph pattern with its occurrence rows as the R49 recheck of a loaded result reads them (E-rc25-10:
    read for that recheck only; unchanged from the snapshot's former reading): each row read once as a pair, its
    positions range-checked (the skip mode), before the recheck's own rules (R31)."""
    if type(d) is not dict or "occurrences" not in d:
        return d
    occs = []
    for one in _snap_list(d["occurrences"], "occurrences"):
        one = _snap_list(one, "occurrence")
        if len(one) != 2:
            raise Error(_r.OCCURRENCE_PAIR)
        mapping = _snap_list(one[1], "occurrence mapping")
        _mine_rule(_r.check_row, [one[0], mapping], hosts, skip=True, classes={})
        occs.append([one[0], mapping])
    return dict(d, occurrences=occs)


def _without_rows(result):
    """E-rc25-10: the checked snapshot as compute_intents, Miner.intents and fca.build pass it to the engine, its graph
    patterns without their occurrence rows and sources (test T-OCC-IGN: the engine's output does not depend on them).
    Called after _check_rebind, so the R49 recheck of a loaded result has read them."""
    gps = result.get("graph_patterns")
    if type(gps) is list:
        for d in gps:
            if type(d) is dict:
                d.pop("occurrences", None)
                d.pop("occurrence_sources", None)
    return result


def _graphs_and_result(graphs, result, config, attributed=None):
    """The checked snapshots used by every route that rebuilds a result in the engine without saving it (intents, concept
    sets); the save routes use _read_save. With `attributed` (a fixed text), graphs given with 'vertex_attributes' and
    without 'vertex_labels' are refused first."""
    graphs = _snap_graphs(graphs, "graph", rules=True)
    if attributed is not None and any("vertex_labels" not in g and "vertex_attributes" in g for g in graphs):
        raise Error(attributed)
    result = _snap_result(result, graphs)
    config = _snap_config(config, len(graphs))
    _check_positions(graphs, result, config)
    _check_covers(result)
    return graphs, result, config


def _check_covers(result):
    """RULES' arc rule (E-rc25-42) on the snapshot: the arcs whose positions and both extents are whole numbers (the
    skip mode: a value left to the binding is not judged); delta compared where it is a whole number."""
    patterns, arcs = result.get("patterns"), result.get("arcs")
    if type(patterns) is not list:
        return
    extents, deltas = [], []
    for p in patterns:
        ext = p.get("extent") if type(p) is dict else None
        if type(ext) is list:
            ext = [_r.stored_whole(x) for x in ext]
            ext = None if None in ext else ext
        else:
            ext = None
        extents.append(ext)
        deltas.append(_r.stored_whole(p.get("delta")) if type(p) is dict else None)
        if ext is not None and deltas[-1] is not None and not _r.possible_delta(deltas[-1], len(ext)):
            raise Error(_r.IMPOSSIBLE_DELTA)          # RULES' delta rule on every pattern, with or without an arc
    if type(arcs) is not list:
        return
    pairs = [[_r.stored_whole(x) for x in a] for a in arcs if type(a) is list and len(a) == 2]
    _mine_rule(_r.strict_covers, extents, deltas, pairs, classes={})


def _plain(value, depth=0, subclasses=False):
    """A plain copy of exact lists and tuples, and of exact dicts whose keys are all exact text, to a fixed depth; with
    `subclasses` (the graphs, E-rc25-01(a)) also of their subclasses, by their stored items. Anything else is kept as it
    is, so the checks that follow see it and refuse it."""
    if depth > 5:
        return value
    kind = type(value)
    if kind is tuple:
        return tuple(_plain(item, depth + 1, subclasses) for item in value)
    if kind is list:
        return [_plain(item, depth + 1, subclasses) for item in value]
    if subclasses and issubclass(kind, (list, tuple)):                 # a subclass: its stored items, as a list
        return [_plain(item, depth + 1, subclasses) for item in _stored(value)]
    if kind is dict or subclasses and issubclass(kind, dict):
        items = list(dict.items(value))
        if any(type(key) is not str for key, _ in items):
            return value
        return {key: _plain(item, depth + 1, subclasses) for key, item in items}
    return value


def _as_class(e, classes, default):
    """THE mapping of a RULES refusal to a route's documented class: by (rule, kind), else by kind, else `default`."""
    return classes.get((e.rule, e.kind), classes.get(e.kind, default))(str(e))


_MINE_CLASS = {"type": TypeError, "key": KeyError, "value": ValueError}       # 'rule': sgpminer.Error


def _mine_rule(check, *args, classes=_MINE_CLASS, **kwargs):
    """A RULES check on the mine family (`classes`: v1.5's class for each kind; otherwise sgpminer.Error); a refusal is
    raised without a chained context."""
    try:
        return check(*args, **kwargs)
    except _r.Refusal as e:
        refusal = e
    raise _as_class(refusal, classes, Error)


def _checked_mine_inputs(graphs, config):
    """(graphs, settings): plain copies of the caller's graphs and settings, checked by _check_mine. Only these copies
    reach the engine, so nothing the caller changes after the check can reach it."""
    if type(config) is not dict or any(type(key) is not str for key in config):   # checked before it is read
        raise TypeError(_SETTINGS_NOT_DICT)
    graphs = _plain(graphs, subclasses=True)
    config = {key: _plain(value) for key, value in config.items()}
    _mine_rule(_check_mine, graphs, config)
    return graphs, config


def _check_mine(graphs, config):
    """mine family: the inputs by RULES with exact leaves (text, numbers; v1.5's mine contract), containers by their
    stored items (E-rc25-01(a)), a count of an int subclass by its value (E-rc25-04(a); `config` gets the value), before
    the engine reads them. max_pattern_number is converted once and checked (_integer_setting; `config` gets that int);
    its other types, and
    the values of support_universe and tie_rule, are left to the engine as before. Attributed graphs: every attribute the
    label scheme (raw if none) names must be there (A+ E24/E25: the labels can be resolved)."""
    given = {k: v for k, v in config.items() if not (k in _OPTIONAL and v is None)}
    scheme = _r.scheme(given.get("label_scheme"))
    _r.provenance(given.get("provenance"))
    _r.object_id_scheme(given.get("object_id_scheme"))
    for name in _r.TRUE_FALSE:
        if name in given:
            _r.true_false(given[name], name)
    _check_spellings(given)
    for name in ("min_support", "delta_threshold", "max_graph_size"):
        if name in given:
            config[name] = _r.count(given[name], name)
    if "max_pattern_number" in given:                                  # converted once; that int reaches the engine
        w = _integer_setting(given["max_pattern_number"], "max_pattern_number")
        if w is not None:
            config["max_pattern_number"] = w
    read = _r.read_graphs(graphs, exact=True, check=True)            # the checks only: no second copy
    n = len(read)
    if "object_universe" in given:
        _r.members(given["object_universe"], n, exact=True)              # an int-subclass member by its value (E-rc25-03)
        if type(given["object_universe"]) is not range:
            config["object_universe"] = type(given["object_universe"])(int(x) for x in given["object_universe"])
    if "objects" in given:
        if _r.whole(given["objects"], "objects") > n:
            raise Error("'objects' is more than the number of graphs")
        config["objects"] = _r.count(given["objects"], "objects")
        if config["objects"] and "object_universe" in given:          # the engine refuses it too
            raise Error("give 'objects' or 'object_universe', not both")
    if read and _r.is_attributed(read[0]) and any(_r.labelled(g, scheme) is None for g in read):
        raise Error("a vertex or an edge has no value for an attribute of the label scheme")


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
    result["record"]["input_graphs_sha256"] is a digest of the labelled graphs the engine was given (attributed graphs:
    their labels resolved under the run's label scheme); those routes compare the graphs they are given with it. Saved
    files do not contain it.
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
    _refuse_unknown_settings(config)
    graphs, config = _checked_mine_inputs(graphs, config)
    return _with_identity(_mine(list(graphs), **{k: v for k, v in config.items() if v is not None or k not in
                                                 ("label_scheme", "provenance", "object_id_scheme", "object_universe")}),
                          graphs, config.get("label_scheme"))


class Miner:
    """Holds a configuration and mines graph collections with it.

    Miner(min_support=20, delta_threshold=5, ...).mine(graphs) -> result dict
    The settings, with their names, values and defaults, are those of mine().
    """

    @_exact_names
    def __init__(self, **config):
        _refuse_unknown_settings(config)
        self.config = {**_DEFAULTS, **config}

    def _cfg(self):
        """The settings, read once: a dict by its stored items (none of its methods runs), anything else by one call of
        its items(), each pair unpacked once into a plain copy that is both checked and used. A setting name that is not
        exactly text is refused, as in a call, in both cases."""
        stored = self.config
        is_dict = issubclass(type(stored), dict)
        pairs = _dict_items(stored) if is_dict else [(key, value) for key, value in list(stored.items())]   # read once
        _refuse_inexact_names(key for key, _ in pairs)   # the key check and the settings use these same items
        items = _snap_dict(stored, "", items=pairs).items() if is_dict else pairs
        return {k: v for k, v in items if not (k in _OPTIONAL and v is None)}

    @_exact_names
    def mine(self, graphs):
        graphs, config = _checked_mine_inputs(graphs, self.config)
        optional = _OPTIONAL
        return _with_identity(_mine(list(graphs), **{k: v for k, v in config.items() if not (k in optional and v is None)}),
                              graphs, config.get("label_scheme"))

    @_exact_names
    def intents(self, graphs, result):
        """Exact intents of result's retained patterns (same configuration as the mining run).
        The graphs and the settings the intents depend on are compared with the run's (see docs/MANUAL.md).
        Version 1.0 refuses an object universe that is not the first graphs (see docs/MANUAL.md)."""
        graphs, result, config = _graphs_and_result(graphs, result, self._cfg())
        _check_intent_universe(result, config)
        _check_rebind(graphs, result, config, _INTENT_SETTINGS)
        return _compute_intents(graphs, _without_rows(result), **_intent_selection(config))


_INTENT_PREFIX = "compute_intents and Miner.intents refuse an object universe that is not the first graphs (version 1.0)"
_FREQUENT_PREFIX = "enumerate_frequent refuses an object universe that is not the first graphs (version 1.0)"


def _not_first_graphs(universe):
    """True if `universe` (an exact list, tuple or range, not empty) is not the first graphs by RULES' first_graphs; an
    empty one, or one with a value that is not a whole number (left to the engine), is not refused."""
    return type(universe) in (list, tuple, range) and len(universe) > 0 and _r.first_graphs(universe) is False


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
    if type(universe) is not range and any(type(x) is not int for x in universe) or not _r.first_graphs(universe):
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
    return _compute_intents(graphs, _without_rows(result), **_intent_selection(config))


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
    graphs = _snap_graphs(graphs, "graph", rules=True)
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
    for given in (expand, output):
        for key in ("max_vertices", "min_vertices"):
            w = _u64_value(given.get(key))
            if w is not None and not w < _r.U32:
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
    config = _snap_settings(config)                   # the object universe is not snapshotted here: it reaches the binding
    if type(config) is dict and "max_graph_size" in config:          # E-rc25-51: a new mining request's one rule,
        w = _mine_rule(_integer_setting, config["max_graph_size"], "max_graph_size")   # on the int converted once
        if w is not None:                                             # (mine's classes; other types: the binding)
            config["max_graph_size"] = w
    if type(config.get("object_universe")) in (list, tuple, range):     # E-rc25-02/-03: RULES' R08 (skip mode), before
        _mine_rule(_r.members, config["object_universe"], len(graphs), skip=True, classes={})   # the version-1.0 check
    if _not_first_graphs(config.get("object_universe")):              # the first graphs only (version 1.0)
        raise Error(_FREQUENT_PREFIX)
    return _enumerate_frequent(graphs, expand, output, **config)


# The engine's .gz writer passes sizes to zlib as 32-bit values, so a text of 2^32 bytes or more would be saved damaged.
_GZ_SAVE_LIMIT = 1 << 32                              # uncompressed text, in bytes; a .gz save of this size or more is refused
_GZ_TOO_LARGE = "the result is too large to save as a compressed (.gz) file; save it without .gz"


# ---- The run's graphs and settings on the routes that reuse a run (Python only; the engine and saved format are unchanged) ----
# mine() records a digest of the labelled graphs the engine mined in record["input_graphs_sha256"]. A route that reuses
# the run compares it with the graphs it is given; a loaded result is compared through its stored object identities. A
# result with neither is not verified: it is handled as before, and nothing says that it was verified.
_RUN_GRAPHS = "input_graphs_sha256"

# The settings each route compares with the run (docs/MANUAL.md): those its output depends on. "selection" is the set of
# objects that `objects` and `object_universe` select.
_SAVE_SETTINGS = ("min_support", "delta_threshold", "max_pattern_number", "adjust_threshold", "max_graph_size",
                  "include_single_vertex", "support_universe", "tie_rule", "label_scheme", "selection")
_INTENT_SETTINGS = ("min_support", "max_graph_size", "include_single_vertex", "support_universe", "label_scheme",
                    "selection")
_BUILD_SETTINGS = ("min_support", "max_graph_size", "include_single_vertex", "support_universe", "label_scheme")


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
    return text if _r._encodes(text) else None


_ABSENT = object()


def _with_identity(result, graphs, scheme=None):
    """Adds the run's graph digest (RULES' one derivation; attributed graphs, checked by mine(), resolved under the run's
    label scheme, raw if none: E-rc25-18, A+ E25), beside the run's input graph count, to a mine() result."""
    if type(result) is dict and type(result.get("record")) is dict and "input_graphs" in result["record"]:
        digest = _r.graphs_digest(graphs, _r.scheme(scheme))
        if digest is not None:
            result["record"][_RUN_GRAPHS] = digest
    _return_freed_memory()
    return result


_TRIM = None


def _return_freed_memory():
    """After a mining run: gives the C library's freed heap memory (the run's released working memory) back to the
    operating system (glibc malloc_trim(0)). Memory only; no value is read or changed. Without glibc: nothing."""
    global _TRIM
    if _TRIM is None:
        try:
            import ctypes
            _TRIM = ctypes.CDLL(None).malloc_trim
            _TRIM.argtypes, _TRIM.restype = [ctypes.c_size_t], ctypes.c_int
        except Exception:  # any lookup failure means "not available": no ctypes (ImportError), CDLL(None) refused
            _TRIM = False  # (TypeError on Windows, OSError), no malloc_trim (AttributeError: musl, macOS); mine() never fails here
    if _TRIM:
        _TRIM(0)


def _binding_reads(graphs):
    """The graphs read by RULES (R15-R21; the request form of the save routes), a graph RULES cannot read standing as
    an unlabelled one (no digest or object id follows from it); None if `graphs` is not a list or tuple."""
    items = _stored(graphs)
    if items is None:
        return None
    out = []
    for at, g in enumerate(items):
        try:                                          # what the binding reads of a labelled graph (v1.5's rebind):
            g = _r.mapping(g, "graph")                # not 'vertex_attributes'; sources of any length
            read = _r.read_graph({k: g[k] for k in ("vertex_labels", "edges", "object_id") if k in g}, at)
            if "vertex_sources" in g:
                read["vertex_sources"] = [_r.text(x, "vertex source") for x in _r.seq(g["vertex_sources"], "sources")]
            out.append(_request_graph(read, g))
        except _r.Refusal:
            out.append(_UNREAD_GRAPH)
    return out


_UNREAD_GRAPH = {"vertex_attributes": (), "edges": ()}


def _object_ids(graphs, method, token):
    """The object identities the engine would compute for these graphs with the stored method (RULES' derivation), or
    None if a graph cannot be read (left to the engine)."""
    reads = _binding_reads(graphs)
    return None if reads is None else list(_r.object_ids(reads, method, token))


_NOT_SAVED_GRAPHS = "the supplied graphs do not match the saved result"


def _check_simple(graph, where):
    """Refuses a graph with two edges between the same pair of vertices, whatever their labels and in either direction,
    with the graph reader's text (mining refuses such a graph too). The containment search keeps one edge per pair, so it
    would answer as if there were one edge there. Only what the engine reads is read: a dict graph whose 'edges' and edges
    are lists or tuples. An endpoint that is not a whole number, and an edge from a vertex to itself, are left to the
    checks that already handle them."""
    edges = _stored(dict.get(graph, "edges")) if issubclass(type(graph), dict) else None
    pairs = []
    for edge in edges or ():
        edge = _stored(edge)
        if edge is not None and len(edge) == 3 and _r.stored_whole(edge[0]) is not None and _r.stored_whole(edge[1]) is not None:
            pairs.append((_r.stored_whole(edge[0]), _r.stored_whole(edge[1]), None))
    _mine_rule(_r.check_simple, {"edges": pairs}, where, classes={})      # R22, RULES' rule


def _check_simple_list(graphs, what):
    items = _stored(graphs)
    if items is not None:
        for at, graph in enumerate(items):
            _check_simple(graph, f"{what} at position {at}")


def _check_rebind(graphs, result, config, names):
    """A route that reuses a run without saving it (fca.build, Miner.intents, compute_intents), on its checked snapshots,
    by RULES' one implementation of the save routes' rechecks: the graphs are the run's (R46: number, then the stored
    digest, else the stored object ids with the saved patterns rechecked against the graphs, R31/R49), and the settings
    named are the run's (R47, R48). Only an absent record, identity or effective_config is not verified; what cannot be
    established refuses (sgpminer.Error). A setting name that is not a setting is refused with the binding's own text."""
    record = result.get("record", _ABSENT) if isinstance(result, dict) else _ABSENT
    if record is _ABSENT:
        return                                        # absent: nothing of the run to compare
    _refuse_unknown_names(config, _r.SETTING_NAMES, _unknown_name)
    _mine_rule(_rebind_rules, graphs, result, record, config, names, classes={})


def _rebind_rules(graphs, result, record, config, names):
    _r.require(isinstance(record, dict), "R46", _r.NOT_RUN_SETTING.format("record"))
    G = _binding_reads(graphs)
    # the identities this route uses (v1.5): the digest, else the object ids (a list) with the token of their method
    used = ("input_graphs", _RUN_GRAPHS) if _RUN_GRAPHS in record else ("input_graphs", "label_scheme_token")
    view = {"record": {k: record[k] for k in used if k in record}}
    _stored_identity(view, result)
    _r.require(type(result.get("object_stable_ids", [])) is list, "R42", _r.BAD_ID)
    ident = _r.check_run(G, view)                     # R42, R46
    listed = record.get("object_universe")            # the run's selection: its listed universe, else `objects` (R32)
    run = {"object_universe": listed} if listed else {"objects": record.get("objects")}
    if ident.digest is None and ident.ids is not None:            # identified by the stored object ids: R49
        for at, g in enumerate(G):
            _r.check_simple(g, f"graph at position {at}")
        U = _r.Universe(run, len(G))
        hosts, snapped = _r.Hosts(G), _r.Hosts(graphs)     # the rows are read here only (E-rc25-10)
        given = [_loaded_rows(d, snapped) for d in _r.seq(result.get("graph_patterns", ()), "graph_patterns", "R25")]
        gps = tuple(_request_gp(_r.graph_pattern(d, U, hosts), d) for d in given)
        if gps:
            _saved_python(G, gps)
            _r.require(U.written is not None, "R49", _NOT_SAVED_GRAPHS)
            _r.recheck(G, gps, list(U.written), _sgpminer.fca_concept_incidence)
    if "effective_config" in record:
        _r.require(isinstance(record["effective_config"], dict), "R47", _r.NOT_RUN_SETTING.format("effective_config"))
        _r.check_settings(config, record, [x for x in names if x != "selection"])
        if "selection" in names:
            _r.check_selection(config, _r.Universe(run, len(G)), len(G), True)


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
        return _native_save(_read_save(_R7, result, graphs, config, path=path, hold=hold))
    finally:
        _publish.release_parent(hold)


# ---- The save routes' supported-input contract (docs/MANUAL.md, "Supported input types"): rc25, every save route reads
# it through the one RULES reader (_read_save, below). Shared texts and helpers. ----
_T_WHOLE = "'{}' is not a whole number"


def _is_mapping(value):
    import collections.abc
    return issubclass(type(value), collections.abc.Mapping)


_GRAPH_READ = ("vertex_labels", "vertex_attributes", "vertex_sources", "edges", "object_id")


_ALIAS_DIFFER = "'occurrences' and 'collect_occurrences' are both given with different values"
_UNKNOWN_NAME = "'{}' is an invalid keyword argument for this function"
_EFFECTIVE_READ = frozenset(("min_support", "delta_threshold", "max_pattern_number", "adjust_threshold", "max_graph_size",
                             "include_single_vertex", "support_universe", "tie_rule", "label_scheme", "object_id_scheme"))
_ATTRIBUTED_RESULT = ("sgpminer.save_result saves results of labelled graphs only (graphs with 'vertex_labels'); a result "
                      "mined from attributed graphs can be saved by the memory-saving writer (the default serializer of "
                      "sgp_miner_api.save_result) when the run used adapter object IDs")
_ATTRIBUTED_CONCEPTS = ("fca.save saves concept sets of labelled graphs only (graphs with 'vertex_labels'); a concept set of "
                        "attributed graphs cannot be saved")


# ---- THE save request: one private request (Python only; the engine and the saved format are unchanged). ----
# Every save route and build_document build theirs with the RULES reader, _read_save, below (load_result is LOADER's).
# Nothing after it reads an object the caller gave: the checks, the rechecks, both serializers and the compiled writer
# read the request. Its containers are EXACT dicts and tuples (K11): the compiled functions receive plain data only. They
# are protected by privacy, not by their type: each is new, built by the reader for this one save, referenced by no
# caller object and by no module global, never handed to caller code (build_document returns its own copies of the
# dicts it shows), and changed only while the reader builds it; the request cannot be reassigned, and it is dropped
# when the save ends.


class _SaveRequest:
    """The private request of one save: every value the checks, the rechecks and the writers use, read once from the
    caller's objects and derived once (see _read_save). It holds new exact tuples and dicts and exact str, int,
    float, bool and None values only (and exact tuples of exact int or str that the caller gave, which cannot change),
    except parent_fd: on a library save, the descriptor of the path's parent held from step 0 (owned and closed by the
    save's entry point), or the OSError of opening it (raised at the writer's open point); None otherwise.
    Its containers are private to it (see above)."""
    __slots__ = ("save", "n", "graphs", "result", "settings", "engine_settings", "scheme", "token", "definition",
                 "graph_contract", "object_id_scheme", "object_id_method", "object_ids", "universe", "universe_id",
                 "occurrences", "document_settings", "path", "parent", "target", "gz", "intents", "concept",
                 "declaration", "input_limit", "parent_fd")

    def __init__(self, **values):
        for name in self.__slots__:
            setattr(self, name, values.get(name))


class _Route:
    """How one route builds its request: its error class and texts, and which of the save rules apply to it. `rows`
    False (fca.save, E-rc25-10): the result's occurrence rows are not read by the route and not carried in the request;
    only the R49 recheck of a loaded result reads them."""
    __slots__ = ("fail", "mappings", "top", "unknown", "cap_error", "rows", "attributed", "engine", "save", "compared",
                 "checks", "streaming", "record_rules", "concept")

    def __init__(self, fail=Error, mappings=False, top=None, unknown=None, cap_error=TypeError, rows=True,
                 attributed=None, engine=True, save=True, compared=None, checks=None, streaming=False,
                 record_rules=True, concept=False):
        self.fail, self.mappings, self.top, self.unknown, self.cap_error = fail, mappings, top, unknown, cap_error
        self.rows, self.attributed, self.engine, self.save, self.compared = rows, attributed, engine, save, compared
        self.checks, self.streaming, self.record_rules, self.concept = checks, streaming, record_rules, concept


_SETTINGS_NOT_DICT = "the settings must be an ordinary dict whose names are ordinary text"
_INPUT_COUNT = "SaveResult: the graphs do not match the run (input graph count)"
_UNREADABLE = object()            # in a request: an identity or run-setting value given in a form that cannot be read




def _spelling(name, value, table, route):
    """support_universe or tie_rule: its stored text, which must be one of the accepted spellings."""
    is_text = issubclass(type(value), str)
    text = _engine_text(value) if is_text else None
    if text is not None and text in table:
        return text
    if not is_text and not route.streaming:
        raise TypeError(_NOT_TEXT.format(name))
    shown = repr(text if text is not None else str.__str__(value)) if is_text else \
        "".join(("<", str.__str__(type.__dict__["__name__"].__get__(type(value))), " object>"))
    raise route.fail("".join((name, ": unknown value ", shown, "; accepted values: ",
                              ", ".join(repr(k) for k in table))))


def _document_settings(settings, n):
    """THE one resolution of a request's settings (step 10): the engine package's defaults for every setting not given,
    read once. Returns (resolved, document): `resolved` keeps each value as given (the compiled writer's keywords, D14,
    are its projection); `document` is what a saved file records (the spellings in full, the object count resolved),
    which the run-setting rechecks compare and the writers write."""
    resolved = dict(_DEFAULTS)
    resolved.update(settings)
    out = dict(resolved)
    out.pop("label_scheme", None)
    out["support_universe"] = _r.SUPPORT_SPELLINGS[out["support_universe"]]
    out["tie_rule"] = _r.TIE_SPELLINGS[out["tie_rule"]]
    if not out.get("objects"):
        out["objects"] = n
    return resolved, out


_TOKEN_DIFFERS = "the engine's label-scheme token differs from the checked request's; nothing was written"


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
        if type(canonical) is not str or not _r._encodes(canonical):
            raise fail(_GP_ID)                                  # UNKNOWN: refused
        if "canonical" in d and d["canonical"] != canonical:
            raise fail(_GP_ID)
        derived = _r.pattern_id(token, canonical)
        if type(d["id"]) is not str or d["id"] != derived:      # type-exact on request values
            raise fail(_GP_ID)
        dict.__setitem__(d, "canonical", canonical)             # the request's own graph pattern (step 10)
        dict.__setitem__(d, "id", derived)                      # D16: the value of the one derivation is written


# ---- step 0 of every save: the path (P0-P2) and the held folder (E41) ----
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


# ---- rc25: THE composed save reader, on sgpminer/_rules.py (ARCH 2.1, 2.6) ----
# SRS, R1-R8, W0s, W0e, both command exports and build_document read their inputs here, in three steps
# (settings, inputs, rechecks), into one private _SaveRequest (the shape the streaming writer reads is v1.5's). Each
# rule is RULES' own; the adapter keeps only what belongs to the routes: their class per refusal (_refused: v1.5's
# class for every single fault, checked by tests/test_save_contract_matrix.py), the representations the sgp_miner_api
# routes read (_as_map), fca.save's own rules (route.checks, its row and record rules: v1.5's),
# and the fold-gate retentions: the spellings (F8.1.22) and the pattern cap (F8.1.47) keep v1.5's
# code unchanged.

_RESULT_KEEP = ("patterns", "arcs", "graph_patterns", "record", "object_stable_ids", "object_id_method")
_RECORD_KEEP = ("objects", "input_graphs", "final_threshold", "object_universe", "provenance", "diagnostics",
                "effective_config", "wall_seconds", "engine_version", "label_scheme_token", _RUN_GRAPHS)
_GP_ROWS = ("occurrences", "occurrence_sources")
_GP_KEEP = ("id", "canonical", "vertex_labels", "vertex_sources", "edges", "extent") + _GP_ROWS


# The save routes' documented class for a RULES refusal (v1.5's class per single fault): the settings container,
# provenance setting, object_id_scheme and label-scheme types TypeError, a missing scheme member KeyError, a repeated
# host edge in the recheck sgpminer.Error, on the compiled routes v1.5's range ValueError; everything else the route's.
_SAVE_CLASS = {("R02", "type"): TypeError, ("R11", "type"): TypeError, ("R12", "type"): TypeError,
               ("R09", "type"): TypeError, ("R09", "key"): KeyError, ("R22", "rule"): Error}
_ENGINE_SAVE_CLASS = {**_SAVE_CLASS, ("R04", "value"): ValueError}


def _refused(route, e):
    return _as_class(e, _ENGINE_SAVE_CLASS if route.engine else _SAVE_CLASS, route.fail)


def _pairs(given, route):
    """What items() of a result or record that is not a dict gave, read once, as (name, value) pairs; anything else is
    refused with the route's text for a result or record that is not read as a mapping (v1.5)."""
    try:
        given = iter(given)
    except TypeError:
        raise route.fail(route.top) from None
    out = []
    for item in given:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise route.fail(route.top)
        out.append(tuple(item))
    return out


def _as_map(value, field, route, protocol=False, items_only=False):
    """A dict field as a new dict, read once (a dict by its stored items, R15/R25); on the sgp_miner_api routes
    (route.mappings) also v1.5's other representations: a registered Mapping; for the result and the record (`protocol`)
    an object whose type has __getitem__ and items() (or keys()); for provenance and diagnostics (`items_only`) any
    object with a callable items(). Anything else is refused unread (RULES' type refusal)."""
    if isinstance(value, dict):
        return dict(_dict_items(value))
    if route.mappings:
        kind = type(value)
        if _is_mapping(value):
            return dict(_pairs(value.items(), route) if protocol else value.items())
        if protocol and getattr(kind, "__getitem__", None) is not None:
            if callable(getattr(kind, "items", None)):
                return dict(_pairs(kind.items(value), route))
            if callable(getattr(kind, "keys", None)):
                keys = kind.keys(value)
                try:
                    keys = list(keys)
                except TypeError:
                    raise route.fail(route.top) from None
                wanted = _RECORD_KEEP if field == "record" else _RESULT_KEEP
                return {k: value[k] for k in keys if isinstance(k, str) and str.__str__(k) in wanted}
        items = getattr(value, "items", None) if items_only else None     # looked up once (v1.5)
        if callable(items):
            return dict(items())
    return _r.mapping(value, field, "R25", False)


def _kept(d, names):
    """The fields a writer or a recheck reads, as a new dict with exact text names (other names are not copied)."""
    return {str.__str__(k): v for k, v in d.items() if isinstance(k, str) and str.__str__(k) in names}


def _rs_plain(v, depth=0, mappings=False):
    """A compared (never written) stored value as plain data (with `mappings`, a registered Mapping read as a dict);
    anything else stands as _UNREADABLE (refused when compared)."""
    if v is None or type(v) in (bool, float):
        return v
    if isinstance(v, int):
        return int(v)
    if isinstance(v, str):
        return str.__str__(v)
    if depth < 2 and isinstance(v, (list, tuple)):
        return tuple(_rs_plain(x, depth + 1) for x in v)
    if depth < 1 and (isinstance(v, dict) or mappings and _is_mapping(v)):
        return {str.__str__(k): _rs_plain(x, depth + 1) for k, x in v.items() if isinstance(k, str)}
    return _UNREADABLE


def _stored_text(v):
    return str.__str__(v) if isinstance(v, str) else _UNREADABLE


def _stored_identity(r, given):
    """The stored identities R42 reads (the record's digest and token, the result's object ids and method), as text or
    _UNREADABLE, from the result `given` into `r` and r['record']."""
    rec = r["record"]
    for name in ("label_scheme_token", _RUN_GRAPHS):
        if name in rec:
            rec[name] = _stored_text(rec[name])
    for name in ("object_stable_ids", "object_id_method"):
        if name in given:
            v = given[name]
            r[name] = _stored_text(v) if name == "object_id_method" else \
                (tuple(_stored_text(x) for x in v) if isinstance(v, (list, tuple)) else _UNREADABLE)
            if r[name] is not _UNREADABLE and name == "object_stable_ids" and _UNREADABLE in r[name]:
                r[name] = _UNREADABLE


class _Lazy:
    """build_document only (not a save): an arcs iterable that is not a list or tuple, checked arc by arc (R29) as the
    document is built."""
    __slots__ = ("given", "count", "fail", "extents", "deltas")

    def __init__(self, given, count, fail, patterns=()):
        self.given, self.count, self.fail = given, count, fail
        self.extents = [p.get("extent") for p in patterns]
        self.deltas = [p.get("delta") for p in patterns]

    def __iter__(self):
        for a in self.given:
            try:
                pair = _r.arc(a, self.count)
                _r.strict_covers(self.extents, self.deltas, (pair,))         # RULES' arc rule (E-rc25-42)
                yield list(pair)
            except _r.Refusal as e:
                raise self.fail(str(e)) from None


def _read_save(route, result, graphs, config, scheme=_ABSENT, graph_contract="GC1", path=_ABSENT, hold=None,
               intents=_ABSENT):
    """The ONE private request of a save (route.save False: build_document), read through RULES: (0) the
    path, converted once (with `hold`, the path's parent opened and held at once, its failure recorded for the writer),
    (1-3) the settings (_rs_settings), (4-8) the graphs and the result, item by item into the request's own copy, the
    occurrence rows against the graphs, the count rule (_rs_inputs), (9-11) the stored identities (R42), the derived
    values and the rechecks (R43, R46, R47, R48, then the compiled ones: the binding token, each graph pattern's
    canonical text, the containment R49) (_rs_rechecks). A refusal at one step means no later step ran; RULES'
    refusals are raised in the route's class (_refused). fca.save (route.concept): the intents truth is read once at
    step 3 and, with intents, the loader's input-size limit (E48) too."""
    fail = route.fail
    where = dict(path=None, parent=None, target=None, gz=None, parent_fd=None, concept=route.concept)
    if path is not _ABSENT:                           # step 0: P0, P1, P2 (the compiled routes' own functions)
        where["path"] = _request_path(path, fail)
        where["parent"], where["target"] = _destination(where["path"])
        where["gz"] = _publish.gz_flag(where["path"])
        if hold is not None:
            _publish.hold_parent(where["parent"], hold)
            where["parent_fd"] = hold[0]
    try:
        settings, graph_contract = _rs_settings(route, config, scheme, graph_contract)
        if route.concept:                             # step 3: C6, read once; E48's limit, read once (R8T)
            where["intents"] = intents if type(intents) is bool else bool(intents)
            if where["intents"]:
                from . import _loadsplit
                try:
                    where["input_limit"] = _loadsplit.max_input_bytes()
                except _loadsplit.LoadRefusal as e:
                    raise Error(e.args[0]) from None
        G, r, U, rows = _rs_inputs(route, result, graphs, settings)
        return _rs_rechecks(r, route, G, U, settings, graph_contract, where, rows, result)
    except _r.Refusal as e:
        raise _refused(route, e) from None


def _rs_settings(route, config, scheme, graph_contract):
    """Steps 1-3: the settings (R01-R12), the label scheme (the argument, else the settings' label_scheme), GC1."""
    fail = route.fail
    if type(config) is not dict:
        raise TypeError(_SETTINGS_NOT_DICT)
    given = dict(config)
    _refuse_unknown_names(given, _r.SETTING_NAMES, route.unknown or _unknown_name)
    settings = {}
    if "object_universe" in given:                    # its members are read at step 5, against the graph count
        settings["object_universe"] = None if given["object_universe"] is None else \
            _r.seq(given["object_universe"], "object_universe", "R08", ranges=True)
        if settings["object_universe"] is not None:
            _r.not_empty(settings["object_universe"])
    settings["label_scheme"] = _r.scheme(scheme if scheme is not _ABSENT else given.get("label_scheme"))
    if "provenance" in given:
        settings["provenance"] = _r.provenance(given["provenance"])
    settings["object_id_scheme"] = _r.object_id_scheme(given.get("object_id_scheme")) or ""
    for name in _r.TRUE_FALSE:
        if name in given:
            settings[name] = _r.true_false(given[name], name)
    if "collect_occurrences" in settings:
        alias = settings.pop("collect_occurrences")
        if "occurrences" in settings and settings["occurrences"] is not alias:
            _r.refuse("R01", "rule", _ALIAS_DIFFER)
        settings["occurrences"] = alias
    for name in ("objects", "min_support", "delta_threshold", "max_graph_size"):
        if name in given:
            w = _r.whole(given[name], name)
            if name != "max_graph_size" and (route.save or w >= 0):   # build_document: only values from 0 up
                w = _r.count(w, name)
            settings[name] = w
    if "max_pattern_number" in given:                 # FOLD GATE (F8.1.47, documented gap): v1.5's cap rule, unchanged
        value = given["max_pattern_number"]
        if value is True or value is False:
            raise route.cap_error(_CAP_NOT_BOOL)
        if not issubclass(type(value), int):
            raise fail(_T_WHOLE.format("max_pattern_number"))
        value = int.__int__(value)
        if not 0 <= value < 2 ** 64 and (route.save or value >= 0):
            raise (ValueError if route.engine else fail)(_CAP_RANGE)
        settings["max_pattern_number"] = value
    for name, table in (("support_universe", _r.SUPPORT_SPELLINGS), ("tie_rule", _r.TIE_SPELLINGS)):
        if name in given:                             # FOLD GATE (F8.1.22 PENDING): v1.5's spelling rule, unchanged
            settings[name] = _spelling(name, given[name], table, route)
    if route.save:                                    # D4: GC1 on every save (a str subclass by its stored text)
        if not (isinstance(graph_contract, str) and str.__str__(graph_contract) == "GC1"):
            raise fail(_T_GC)
        graph_contract = "GC1"
    elif type(graph_contract) is not str:             # build_document keeps the caller's text
        raise fail("graph_contract must be text")
    return settings, graph_contract


def _rs_inputs(route, result, graphs, settings):
    """Steps 4-8: the graphs (R15-R21; a graph with both vertex_labels and vertex_attributes is read as labelled and an
    attributed graph may have no vertices, as v1.5's save reader), the selection against the graph count (R08), the
    result item by item (R25-R34) with the occurrence rows against the graphs (R31), and the count rule. `route.rows`
    False (fca.save, E-rc25-10): the rows are not read; returned unread (the 4th value) for a loaded result's R49."""
    fail = route.fail
    given = _r.seq(graphs, "graphs")
    kind = "streaming" if route.streaming else "concept" if route.concept else "result"      # E47's table row
    G = tuple(_request_graph(_r.read_graph(x, at, route.mappings, not route.save, True, True), x)
              for at, x in enumerate(given))
    if route.attributed is not None and any("vertex_labels" not in g and "vertex_attributes" in g for g in G):
        raise Error(route.attributed)                 # the compiled routes refuse a result of attributed graphs
    n = len(G)
    if settings.get("object_universe") is not None:   # step 5: R08 against the graph count
        settings["object_universe"] = tuple(_r.members(settings["object_universe"], n))
    r = _kept(_as_map(result, "result", route, protocol=True), _RESULT_KEEP)
    _r.need(r, kind, "result")
    rec = _kept(_as_map(r["record"], "record", route, protocol=True), _RECORD_KEEP)
    _r.need(rec, kind, "record")
    if "object_universe" in rec:                      # present: a list, tuple or range (None refused, as v1.5)
        listed = _r.seq(rec["object_universe"], "object_universe", "R32", ranges=True)
        rec["object_universe"] = listed if type(listed) is range else tuple(listed)
    for name in ("provenance", "diagnostics"):
        if route.mappings and name in rec:
            rec[name] = _as_map(rec[name], name, route, items_only=True)
    if "effective_config" in rec:
        rec["effective_config"] = {k: _rs_plain(v, 0, route.mappings) for k, v in
                                   _kept(_as_map(rec["effective_config"], "effective_config", route),
                                         _EFFECTIVE_READ).items()}
    empty = "object_universe" in rec and not len(rec["object_universe"])
    rec, U = _r.read_record(rec, n, route.mappings, route.record_rules)
    if empty:                                         # an empty list counts as no list (the compiled writer's
        rec["object_universe"] = ()                   # request has none, as v1.5's)
        if not route.streaming:
            del rec["object_universe"]
    r["record"] = rec
    r["patterns"] = tuple(_request_pattern(_r.pattern(p, U, kind, route.mappings), p)
                          for p in _r.seq(r["patterns"], "patterns", "R25"))
    final = rec.get("final_threshold")
    if route.save and final is not None and not all(_r.retained_delta(p["delta"], final)
                                                    for p in r["patterns"] if "delta" in p):
        _r.refuse("R28", "rule", _r.BELOW_FINAL)      # RULES' retention rule: saves and loads agree
    count = len(r["patterns"])
    if not route.save and not isinstance(r["arcs"], (list, tuple)):
        r["arcs"] = _Lazy(r["arcs"], count, fail, r["patterns"])
    else:
        r["arcs"] = tuple(_r.arc(a, count) for a in _r.seq(r["arcs"], "arcs", "R25"))
        _r.strict_covers([p.get("extent") for p in r["patterns"]], [p.get("delta") for p in r["patterns"]],
                         r["arcs"])                   # RULES' arc rule (E-rc25-42)
    hosts, rows = _r.Hosts(G), None
    if "graph_patterns" in r:                         # required except on fca.save (E47)
        given = _r.seq(r["graph_patterns"], "graph_patterns", "R25")
        read = [_r.graph_pattern(d, U, hosts if route.rows else None, kind, route.mappings, route.save) for d in given]
        if not route.rows:                            # E-rc25-10: not read here, not carried; kept for R49 only
            rows = tuple({k: x[k] for k in _GP_ROWS if k in x} for x in read)
        r["graph_patterns"] = tuple(_request_gp(x, d, route.rows) for x, d in zip(read, given))
    _stored_identity(r, r)
    if route.checks is not None:                      # fca.save's own rules (simple graphs, the version-1.0 prefix)
        route.checks(G, r, settings, U.written)
    if route.save and "input_graphs" in rec and rec["input_graphs"] != n:      # step 8: the one count rule
        raise fail(_INPUT_COUNT)
    return G, r, U, rows


def _rs_rechecks(r, route, G, U, settings, graph_contract, where, rows=None, source=None):
    """Steps 9-11 on the request's own copies: the stored identities (R42), the derived values, the rechecks without a
    compiled call (R43, R46, R47, R48, the saved patterns' Python part), then the compiled ones."""
    fail, n, sch = route.fail, len(G), settings["label_scheme"]
    record, written = r["record"], U.written
    method = _r.object_id_method(G, settings["object_id_scheme"])
    if route.save:                                    # a saved file its loaders refuse is never written (R46)
        _r.loadable_method(method)
    ident = _r.Identity(r, n) if route.save else None                   # step 9 (R42)
    definition = _r.scheme_definition(sch["vertex_attributes"], sch["edge_attributes"])   # step 10
    token = _r.scheme_token(sch, definition)
    ids = _r.object_ids(G, method, token, graph_contract)
    if type(settings["object_id_scheme"]) is not str:   # K13: normalized once by the reader; never mapped here
        raise AssertionError("the request's object_id_scheme was not normalized")
    resolved, document = _document_settings(settings, n)
    if not route.save and ("object_stable_ids" in r or "object_id_method" in r):
        _r.require(r.get("object_id_method") == method and ids is not None and r.get("object_stable_ids") == ids,
                   "R46", _r.NOT_RUN)            # build_document (E46): the stored ids are the ones it writes
    saved = None
    if route.save:                                    # step 11, no compiled call
        _r.check_tokens(ident, token)
        if isinstance(record.get("effective_config"), dict):
            _r.check_settings(settings, record, ("object_id_scheme",))
        _r.check_run(G, r, sch, ms=route.streaming, method=method, ids=ids, ident=ident)
        if ident.ids is not None:                     # R49 reads the rows; fca.save's only here (E-rc25-10)
            gps = r.get("graph_patterns", ())
            saved = _saved_python(G, gps if rows is None else _loaded_gps(G, gps, rows, route.mappings))
        _r.check_settings(settings, record, [x for x in route.compared if x != "selection"])
        if "selection" in route.compared:
            _r.check_selection(settings, U, n, False)
    _binding_token_check(sch, token, fail)            # the compiled cross-checks (R10, R45, R49)
    if route.save:
        _pattern_identities(r, token, fail, False)
    if saved:
        _r.require(written is not None, "R49", _NOT_SAVED_GRAPHS)
        _r.recheck(G, saved, list(written), _sgpminer.fca_concept_incidence, source=source)   # skipped only for
    universe_id = None                                                  # the loaded object, unchanged (RULES' _skip)
    if ids is not None and written is not None:
        universe_id = _r.universe_id(ids, written, n, document["support_universe"], method if route.concept else None)
    if route.concept:                                 # D14 for a concept set; D18, once
        where["declaration"] = _universe_declaration(token, document)
    return _SaveRequest(save=route.save, n=n, graphs=G, result=r, settings=settings,
                        engine_settings=_engine_settings(resolved, U.objects if route.concept else _ABSENT),
                        scheme=sch, token=token, definition=definition,
                        graph_contract=graph_contract, object_id_scheme=settings["object_id_scheme"],
                        object_id_method=method, object_ids=ids, universe=written, universe_id=universe_id,
                        occurrences=bool(resolved["occurrences"]), document_settings=document, **where)


def _share(given, checked):
    """K12 (v1.5): a caller's exact tuple of exact int or str, checked item by item, is kept as it is (it cannot change;
    shared tuples stay shared), else the checked copy as a tuple."""
    if type(given) is tuple and len(given) == len(checked) and all(type(x) in (int, str) for x in given):
        return given
    return tuple(checked)


def _field(holder, key):
    return holder.get(key) if isinstance(holder, dict) else None


def _request_graph(g, given):
    """A read graph in the request's form (v1.5's): the fields the writers read, sequences as tuples, 'edges' always."""
    out = {k: (_share(_field(given, k), g[k]) if k != "object_id" else g[k]) for k in _GRAPH_READ if k in g}
    out["edges"] = tuple(g.get("edges", ()))
    return out


def _request_pattern(p, given):
    out = _kept(p, ("extent", "delta"))
    out["extent"] = _share(_field(given, "extent"), out["extent"])
    return out


def _request_gp(d, given, rows=True):
    out = _kept(d, _GP_KEEP if rows else _GP_KEEP[:-len(_GP_ROWS)])
    for k in ("vertex_labels", "vertex_sources", "edges", "extent", "occurrences"):
        if k in out and isinstance(out[k], list):
            out[k] = _share(_field(given, k), out[k]) if k in ("vertex_labels", "vertex_sources", "extent") else \
                tuple(out[k])
    if "occurrence_sources" in out:
        out["occurrence_sources"] = _rs_plain(out["occurrence_sources"])
    return out


def _loaded_gps(G, gps, rows, mappings):
    """fca.save (E-rc25-10): its request's graph patterns with the occurrence rows of a loaded result, read for the R49
    recheck only and as before: R31 without the embedding (shape, whole positions, ranges, a dict row's sources)."""
    hosts, out = _r.Hosts(G), []
    for d, kept in zip(gps, rows):
        d = dict(d)
        if "occurrences" in kept:
            d["occurrences"] = tuple(_r.check_row(x, hosts, None, mappings)
                                     for x in _r.seq(kept["occurrences"], "occurrences", "R31"))
        if "occurrence_sources" in kept:
            d["occurrence_sources"] = _rs_plain(kept["occurrence_sources"])
        out.append(d)
    return tuple(out)


def _saved_python(G, gps):
    """The Python part of R49 on a result with stored identities (v1.5's _saved_patterns and _saved_hosts, after R31
    has checked every row): each saved pattern and each host graph simple without loops, each host graph labelled, its
    sources one per vertex, and each row's saved sources the graph's sources at its host vertices. Returns the saved
    patterns for the containment (an empty tuple: nothing to recheck)."""
    for g in G:
        _r.require("vertex_labels" in g and _r.loop_free(g["edges"]) and
                   (not g.get("vertex_sources") or len(g["vertex_sources"]) == len(g["vertex_labels"])),
                   "R49", _NOT_SAVED_GRAPHS)
    for d in gps:
        edges, labels = d.get("edges", ()), d.get("vertex_labels")
        _r.require(labels is not None and "extent" in d and _r.simple(edges), "R49", _NOT_SAVED_GRAPHS)
        rows = d.get("occurrences", ())
        sources = d.get("occurrence_sources", tuple(() for _ in rows))
        _r.require(type(sources) is tuple and len(sources) == len(rows) and
                   all(type(s) is tuple and all(type(t) is str for t in s) for s in sources), "R49", _NOT_SAVED_GRAPHS)
        for (w, hv), s in zip(rows, sources):
            host = G[w].get("vertex_sources") or ()
            _r.require(list(s) == ([host[v] for v in hv] if host else []), "R49", _NOT_SAVED_GRAPHS)
    return gps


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


class DurabilityUnconfirmed(_publish.DurabilityUnconfirmed, Error):
    """A compiled save was published, but its folder could not be synchronised: the file is kept (E-rc25-23).
    Attributes: path, published (True)."""


class ReplaceInterfered(_publish.ReplaceInterfered, Error):
    """An ordinary (replacing) compiled save found its name changed by another process during its one rename
    (E-rc25-41). The rename is never undone and nothing is moved back; the message states what is at the name and at
    the temporary name (_publish.ReplaceInterfered). Attributes: path, published (True if the name refers to the
    verified file; None: not observed), restored (True only where the rename did not take place and the name is as
    before; None: not observed), left (a temporary name now holding the entry found, or None)."""


def _self_check(text):
    """SELF (ARCH 2.8, E-rc25-24): the stored text's own content_sha256 equals its hash over the loaders' domain
    (LOADER L1-L2; a save is not a load, so no input-size limit; no grammar scan, E-rc25-25)."""
    from . import _loadsplit
    return _loadsplit.content_check(text)


def _native_save(req, exclusive=False, dir_fd=None, unavailable=_publish.STAGE_UNAVAILABLE):
    """THE compiled save of R4-R8, W0e and the command's engine export, on a request from _read_save, through PUB (ARCH
    2.4, 2.5, 2.7, 2.8): the compiled writer writes into a private 0700 folder made in the held folder (req.parent_fd,
    else req.parent opened now; or the command's `dir_fd`) and reached through /proc/self/fd (else OSError(`unavailable`));
    the staged file is synced and read ONCE, in bounded pieces, and must pass the loader's content check (SELF; R8T, the
    same pass also compares the request, _concept_check; T-READBACK class sgpminer.Error otherwise, also for a failed open
    or fsync of the staged file); then it is published (replace; exclusive: a hard link, else an O_EXCL copy read once
    more) and the folder synced (DurabilityUnconfirmed, the file kept). After any failure the staged file and the private
    folder are removed, each only while its name is still this save's (an entry that is not confirmed as this save's is
    left, with the private folder, and reported in a note). There is no per-save prediction and no per-save check-load (E-rc25-25). A .gz save whose text
    would be _GZ_SAVE_LIMIT bytes or more is refused before the target is touched (v1.5's rule): from the text's length
    by the writer's emitter over the request (_predict_content), or, for R8T (no emitter), from an uncompressed measuring
    copy in the private folder. R8T, E48: a text larger than the loader's input-size limit is refused (the measuring
    copy's size; the staged file's size before the pass; the pass itself)."""
    import os
    loaded = req.concept and req.intents                           # R8T
    if req.gz and not loaded:
        length = _predict_content(req)
        if length is None or length >= _GZ_SAVE_LIMIT:
            raise Error(_GZ_TOO_LARGE if length is not None else _READBACK.format("content"))
    if req.concept:
        staged, check = "concept_set.json", _concept_check(req) if loaded else _self_check

        def write(p):
            return _sgpminer.fca_save_concept_set(req.graphs, req.result, req.intents, p, **req.engine_settings)
    else:
        staged, check = "result.json", _self_check

        def write(p):
            return _sgpminer.save_result(req.result, req.graphs, p, **req.engine_settings)
    pfd, opened = _publish.take_parent(req) if dir_fd is None else (dir_fd, False)
    try:                                              # the staged name follows req.gz (v1.5's rule on the whole path)
        with _publish.Publication(pfd, req.target, writer=_publish.COMPILED, exclusive=exclusive, fail=Error,
                                  unconfirmed=DurabilityUnconfirmed, interfered=ReplaceInterfered,
                                  display=req.path, unavailable=unavailable,
                                  prefix=".sgp-export-" if exclusive else None,
                                  staged=staged + ".gz" if req.gz and not _publish.gz_flag(req.target) else
                                  staged) as pub:
            if loaded and req.gz:                     # the measuring copy, removed at once
                try:
                    write("/proc/self/fd/%d/%s" % (pub.sfd, staged))
                    size = os.lstat(staged, dir_fd=pub.sfd).st_size
                finally:
                    try:
                        os.unlink(staged, dir_fd=pub.sfd)
                    except OSError:
                        pass
                if size >= _GZ_SAVE_LIMIT:
                    raise Error(_GZ_TOO_LARGE)
                if size > req.input_limit:
                    raise Error(_READBACK.format("content"))
            try:
                out = write(pub.path)
            finally:
                pub.written()                         # the file the writer left (named fallback): its identity
            if loaded:                                # E48 by the staged file's size (unreadable: commit refuses it)
                try:
                    size = os.stat(pub.path).st_size
                except OSError:
                    size = 0
                if size > req.input_limit:
                    raise Error(_READBACK.format("content"))
            pub.commit(check)
        return out
    finally:
        if opened:
            os.close(pfd)


def _engine_doc(raw):
    def wrap(f):
        f.__doc__ = raw.__doc__
        return f
    return wrap


@_exact_names
@_engine_doc(_pattern_id)
def pattern_id(graph, label_scheme_token="raw"):
    return _pattern_id(_snap_graph(graph, "graph", True), label_scheme_token)


@_exact_names
@_engine_doc(_canonical_serialization)
def canonical_serialization(graph, /):
    return _canonical_serialization(_snap_graph(graph, "graph", True))


@_exact_names
@_engine_doc(_contains_pattern)
def contains_pattern(pattern, host, /):
    pattern, host = _snap_graph(pattern, "pattern", True), _snap_graph(host, "host", True)
    _check_simple(pattern, "pattern")
    _check_simple(host, "host")
    return _contains_pattern(pattern, host)


@_exact_names
@_engine_doc(_find_occurrences)
def find_occurrences(pattern, host, limit=0):
    pattern, host = _snap_graph(pattern, "pattern", True), _snap_graph(host, "host", True)
    _check_simple(pattern, "pattern")
    _check_simple(host, "host")
    return _find_occurrences(pattern, host, limit)


@_exact_names
@_engine_doc(_maximal_elements)
def maximal_elements(patterns, /):
    patterns = _snap_graphs(patterns, "pattern", "patterns must be a sequence", rules=True)
    _check_simple_list(patterns, "pattern")
    return _maximal_elements(patterns)


# ---- D19 and H_FCA: THE canonical text writer and THE mining-result document, over the request: the streaming writer's
# text (lib/streaming_interchange.py), the .gz length rule of the compiled saves R4-R7, R8F, W0e and the engine export
# (_native_save) and R8T's member comparison (_ctext) ----
# Derived from the engine's C++ source (interchange.cpp Envelope, SaveResult, SaveConceptSet, GraphPatternToJson,
# ConfigToJson; fca.cpp FromRun, UniverseDeclaration::Text; canonical_json.hpp WriteString/WriteJson/ToCanonicalText;
# the binding's save_result and fca_save_concept_set readers), over the request's values only.
_J_ESCAPES = {0x22: b'\\"', 0x5C: b"\\\\", 0x0A: b"\\n", 0x09: b"\\t", 0x0D: b"\\r"}
_J_SPECIAL = frozenset(range(0x20)) | frozenset((0x22, 0x5C))


def _jstr(text):
    """canonical_json.hpp WriteString: byte-wise over the UTF-8 text (or over bytes as given)."""
    raw = text.encode("utf-8") if isinstance(text, str) else text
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


_J_INT, _J_RUN = {int}, 1 << 16


class _JLazy:
    """An array produced on demand (`make` is called on every pass; nothing is kept between passes)."""
    __slots__ = ("make",)

    def __init__(self, make):
        self.make = make


def _jemit(value, fail=ValueError, lazy=(_JLazy,), exact=True):
    """The canonical text of a value (WriteJson), in pieces: objects with keys in byte order, integers from 0 to
    2**64 - 1 (refused, as `fail`, before any digit is yielded), true/false, strings, arrays. The public
    streaming_interchange.emit is this writer with its class, its own lazy class too, and `exact` False (v1.5's emit:
    a subclass of int, str, dict, list or tuple, or of a lazy class, is written as that type)."""
    more = () if exact and fail is ValueError else (fail, lazy, exact)    # the package's own calls: one argument
    if value is True:
        yield b"true"
    elif value is False:
        yield b"false"
    elif type(value) is int if exact else isinstance(value, int):
        if value < 0 or value >= _r.U64:
            raise fail("not an unsigned 64-bit number")
        yield b"%d" % value
    elif type(value) is str if exact else isinstance(value, str):
        yield _jstr(value)
    elif type(value) is dict if exact else isinstance(value, dict):
        yield b"{"
        first = True
        for key in sorted(value, key=lambda k: k.encode("utf-8")):
            if not first:
                yield b","
            first = False
            yield _jstr(key)
            yield b":"
            yield from _jemit(value[key], *more)
        yield b"}"
    elif type(value) in (list, tuple) and value and set(map(type, value)) == _J_INT and 0 <= min(value) and \
            max(value) < _r.U64:                      # whole numbers in range: the same text, a bounded run per piece
        for i in range(0, len(value), _J_RUN):
            yield (b"," if i else b"[") + ",".join(map(str, value[i:i + _J_RUN])).encode("ascii")
        yield b"]"
    elif type(value) in (list, tuple) or not exact and isinstance(value, (list, tuple)) or \
            (type(value) in lazy if exact else isinstance(value, lazy)):
        yield b"["
        first = True
        for item in (value if isinstance(value, (list, tuple)) else value.make()):
            if not first:
                yield b","
            first = False
            yield from _jemit(item, *more)
        yield b"]"
    else:
        raise fail("value of type %s cannot appear in a canonical interchange document" % type(value).__name__)


_EMIT_CHUNK = 1 << 20


def _jchunks(doc):
    """The canonical text of `doc` with its one trailing newline: its pieces are collected in one buffer and passed on,
    joined, when the buffer reaches about 1 MiB (no list of the many small pieces is kept)."""
    buf = bytearray()
    for piece in _jemit(doc):
        buf += piece
        if len(buf) >= _EMIT_CHUNK:
            yield bytes(buf)
            buf.clear()
    buf += b"\n"
    yield bytes(buf)


def _fmt6(x):
    """A measurement's text, snprintf("%.6f") (E-rc25-12: one formatter; R34/E19 keep every value finite and short)."""
    return "%.6f" % x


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
            "semantic_versions": {"graph_contract": req.graph_contract, "pattern_id": "SGP1", "concept_ids": "SGPD1/SGPI1/SGPE1/SGPU1",
                                  "object_ids": "SGPO1A/SGPO1F", "backend": "track_a", "measure": "delta_stability"},
            "universe": universe_block, "provenance": dict(record.get("provenance") or {}),
            "non_scientific": {"wall_seconds": _fmt6(wall),
                               "diagnostics": {k: _fmt6(v) for k, v in diagnostics.items()}}}


def _graph_pattern(d, G):
    """GraphPatternToJson of one request graph pattern: each occurrence is a pair (graph, host vertices); host_source is
    the host graph's vertex_sources at those vertices, or empty when that graph has none."""
    occurrences = []
    for graph, vertices in d.get("occurrences", ()):
        sources = G[graph].get("vertex_sources") or ()
        occurrences.append({"graph": graph, "host_vertex": vertices,
                            "host_source": [sources[v] for v in vertices] if len(sources) else []})
    return {"id": d["id"], "canonical": d["canonical"], "vertex_labels": d["vertex_labels"], "edges": d.get("edges", ()),
            "extent": d["extent"], "occurrences": occurrences}


def _result_document(req):
    """D19's document, the one mining-result document of both writers: what the binding's save_result reads from the
    request and SaveResult writes (the streaming writer adds content_sha256). The pattern extents and the arcs are
    produced on demand; the graph patterns are built as one list."""
    r, G = req.result, req.graphs
    record = r["record"]
    universe = req.universe
    first = all(x == i for i, x in enumerate(universe))                         # IsPrefix
    doc = _envelope(req, "mining-result",
                    {"object_universe": universe, "objects": record["objects"], "input_graph_count": len(G),
                     "support_universe": req.document_settings["support_universe"], "object_stable_ids": req.object_ids,
                     "object_id_method": req.object_id_method, "object_universe_id": req.universe_id},
                    record, record.get("wall_seconds", 0.0), record.get("diagnostics") or {})
    doc["mining_parameters"] = _config_document(req, record["objects"] if first else 0, () if first else universe)
    doc["scientific"] = {"final_threshold": record["final_threshold"],
                         "patterns": _JLazy(lambda: ({"extent": p["extent"], "delta": p["delta"]} for p in r["patterns"])),
                         "arcs": _JLazy(lambda: ([a[0], a[1]] for a in r["arcs"])),
                         "graph_patterns": [_graph_pattern(d, G) for d in r["graph_patterns"]],
                         "occurrences_collected": req.occurrences}
    return doc


def _universe_declaration(token, cfg):
    """D18: UniverseDeclaration::Text over the request's token and settings (derived once, at step 12; req.declaration)."""
    return ("contract=GC1;scheme=" + _r._byte_len(token) + ":" + token + ";min_support=" + str(cfg["min_support"])
            + ";single_vertex=" + ("1" if cfg["include_single_vertex"] else "0") + ";max_graph_size="
            + str(cfg["max_graph_size"]) + ";support_universe=" + cfg["support_universe"])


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
                                                      "extent_id": _r.extent_id(ids, p["extent"]), "description_id": "",
                                                      "instance_id": "", "intent": (), "description": ()}
                                                     for p in r["patterns"])),
                         "patterns": (), "sgp_arcs": _JLazy(lambda: ([a[0], a[1]] for a in r["arcs"]))}
    return doc


def _predicted_document(req):
    if req.concept:
        return _concept_document(req) if req.intents is False else None
    return _result_document(req)


def _predict_content(req):
    """Step 12, D19: the length of the text the compiled writer writes, for the .gz size rule (v1.5's; nothing is
    compared with it, E-rc25-25): the prefix '{"content_sha256":"<64 hex digits>",', then the predicted document's
    canonical text after its '{', then one newline. It is counted while the writer's own emitter (_jemit) produces the
    text; nothing is joined or kept and no hash is computed. None for a concept set with intents (no whole-body emitter:
    the measuring copy) and where the request does not give the document (refused before the compiled writer)."""
    if req.concept and req.intents is not False:
        return None
    try:
        size = sum(map(len, _jemit(_predicted_document(req))))
    except Exception:
        return None
    return len(b'{"content_sha256":"",') + 64 + size          # + the newline - the document's own '{'


def _through_proc(fd):
    """True if the folder held by `fd` can be reached, as that same folder, through its /proc/self/fd path (the
    command's engine export, lib/result_writer.py)."""
    import os
    try:
        return os.path.samestat(os.stat("/proc/self/fd/%d" % fd), os.fstat(fd))
    except OSError:
        return False


# ---- R8T (fca.save with intents): the request comparison inside the ONE bounded stored-file pass (ARCH 2.5) ----
_READBACK = "the engine's writer wrote a different '{}' from the checked request; nothing was written"
_CONCEPT_KEYS = frozenset(("delta", "description", "description_id", "extent", "extent_id", "instance_id", "intent"))
_PATTERN_KEYS = frozenset(("canonical", "edges", "extent", "id", "occurrences", "vertex_labels"))
_SCIENTIFIC_KEYS = frozenset(("concepts", "has_intents", "patterns", "sgp_arcs", "universe_declaration"))


def _ctext(value):
    """The canonical text of a value (the writer's own rule, _jemit), as bytes."""
    return b"".join(_jemit(value))


def _concept_check(req):
    """R8T's SELF check for PUB (ARCH 2.5): the loader's element scanner (LOADER L1-L3: canonical text, depth, one
    gzip member, the stored content_sha256 over the loaders' domain, the text within the loader's input-size limit
    req.input_limit, E48) and, IN THE SAME PASS, the request comparison, compared type-exactly by canonical text: every
    member other than 'scientific' equals the request's envelope; 'scientific' has its five members, has_intents true,
    the universe declaration (D18) and the arcs of the request, one concept per request pattern with its delta, extent
    and extent id; (a) each description within its intent, every index a pattern of the file; (b) the description id
    (SGPD1) and instance id (SGPI1) recomputed from the file's own patterns; each pattern has exactly the writer's six
    members, an id that follows from its canonical text under the request's token, and no occurrences (E49). The
    patterns' graphs are the engine's computed intents and are not compared (K11). One concept's description and ids
    are kept until the patterns (which follow the concepts) are read. True only if everything holds."""
    from . import _loadsplit
    top = {k: _ctext(v) for k, v in _concept_envelope(req).items()}
    patterns, arcs, token = req.result["patterns"], req.result["arcs"], req.token

    def check(text):
        keys, sci, kept, pids, n_arcs, high = set(), set(), [], [], 0, -1
        for kind, path, value in _loadsplit.Splitter(text, req.input_limit, split=_loadsplit.CONCEPT_SPLIT, intern=()):
            if len(path) == 1:
                keys.add(path[0])
                if kind == "member" and path[0] != "content_sha256" and _ctext(value) != top.get(path[0]):
                    return False                                # an envelope member missing, extra or different
            elif len(path) == 2:
                sci.add(path[1])
                if kind == "member" and not (path[1] == "has_intents" and value is True or path[1] ==
                                             "universe_declaration" and type(value) is str and value == req.declaration):
                    return False
                if kind == "item" and path[1] == "concepts":
                    p = patterns[len(kept)] if len(kept) < len(patterns) else None
                    if p is None or type(value) is not dict or set(value) != _CONCEPT_KEYS or \
                            _ctext(value["delta"]) != _ctext(p["delta"]) or \
                            _ctext(value["extent"]) != _ctext(p["extent"]):
                        return False
                    extent_id, d, i = _r.extent_id(req.object_ids, p["extent"]), value["description"], value["intent"]
                    if value["extent_id"] != extent_id or type(d) is not list or type(i) is not list or \
                            not all(type(x) is int for x in d + i) or not set(d) <= set(i):
                        return False                            # (a) the description within the intent
                    high = max([high] + d + i)
                    kept.append((tuple(d), value["description_id"], value["instance_id"], extent_id))
                elif kind == "item" and path[1] == "patterns":
                    q = value
                    if type(q) is not dict or set(q) != _PATTERN_KEYS or type(q["canonical"]) is not str or \
                            q["occurrences"] != []:
                        return False                            # E49: the writer writes no occurrences
                    pid = _r.pattern_id(token, q["canonical"])
                    if q["id"] != pid:
                        return False
                    pids.append(pid)
                elif kind == "item" and path[1] == "sgp_arcs":
                    if n_arcs >= len(arcs) or _ctext(value) != _ctext([arcs[n_arcs][0], arcs[n_arcs][1]]):
                        return False
                    n_arcs += 1
        if keys != set(top) | {"content_sha256", "scientific"} or sci != _SCIENTIFIC_KEYS or \
                len(kept) != len(patterns) or n_arcs != len(arcs) or high >= len(pids):
            return False
        for d, description_id, instance_id, extent_id in kept:   # (b) SGPD1 and SGPI1 from the file's own patterns
            derived = _r.description_id(token, [pids[x] for x in d])
            if description_id != derived or \
                    instance_id != _r.instance_id(derived, req.declaration, req.universe_id, extent_id):
                return False
        return True
    return check


@_exact_names
def load_result(path, graphs=None, /):
    """load_result(path[, graphs]) -> result dict carrying its own run record, the same shape as mine()'s, plus
    object_stable_ids and object_id_method. record['effective_config'] shows the settings stored in the file.

    The file is read once, in bounded pieces, and its objects are built from the very bytes that are checked; there is
    no private copy and no second read. A file that fails a check raises sgpminer.Error. With `graphs`, they must be the
    saved run's graphs (sgpminer.Error otherwise), and the saved patterns are rechecked against them (see
    docs/MANUAL.md)."""
    from . import _load
    return _load.load_result(path, graphs)


from . import fca  # noqa: E402  (FCA layer; imported last, as it imports names of this module)
from . import orchestration  # noqa: E402  (platform utility, not FCA semantics)
