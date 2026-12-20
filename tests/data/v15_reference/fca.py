# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""SGP-Miner FCA layer: generic formal-concept structure on top of SGP-Miner results.

Semantics: formal concepts over the retained SGP-Miner patterns. Domain-neutral; contains no selection policy.
The retained concepts form the *stable-concept poset* (not a lattice); a complete concept lattice exists only when
full_lattice() is explicitly requested over a declared population.
"""
import numbers as _numbers

from . import _exact_names, _sgpminer, _snap_graph, _snap_graphs, _snap_list, _u64_value, _whole, _graphs_and_result

_JSON_VIEW_CONTROL = ("the concept set has text with a control character that its JSON view (to_json) cannot show; "
                      "the concept set and its saved file keep the text")


class ConceptSet:
    """Concept instances of one SGP-Miner run, with identities, order relations and (optionally) complete intents."""

    def __init__(self, data):
        self._d = data
        # The JSON view's line-break count, taken once from the data that came with the engine's text (to_json; the
        # public `concepts` list may be edited in place after construction and is not read for this).
        self._view_breaks = len(data["concepts"]) + 3
        self.concepts = data["concepts"]            # extent, support, delta, extent_id, description_id, instance_id, intent, description
        self.patterns = data["patterns"]            # pattern table referenced by intent/description indices
        self.sgp_arcs = data["sgp_arcs"]            # SGP-Miner arcs: covers within the retained population (general, specific)
        self.stable_poset_covers = data["stable_poset_covers"]
        self.object_ids = data["object_ids"]
        self.object_id_method = data["object_id_method"]
        self.object_universe_id = data["object_universe_id"]
        self.universe_declaration = data["universe_declaration"]
        self.has_intents = data["has_intents"]

    def descriptions(self):
        """max(B) of every concept as lists of pattern graphs."""
        if not self.has_intents:
            raise _sgpminer.Error("descriptions require complete intents (build(..., intents=True))")
        return [[{"vertex_labels": self.patterns[j]["vertex_labels"], "edges": self.patterns[j]["edges"]} for j in c["description"]]
                for c in self.concepts]

    @_exact_names
    def incidence(self, graphs):
        """objects x concepts (0/1): a graph satisfies a concept iff it contains every maximal member."""
        graphs = _snap_graphs(graphs, "graph")                       # the caller's input is checked first
        from . import _check_simple_list
        _check_simple_list(graphs, "graph")
        descriptions = [_snap_graphs(members, "pattern") for members in self.descriptions()]
        for members in descriptions:
            _check_simple_list(members, "concept-set pattern")
        return _sgpminer.fca_concept_incidence(descriptions, graphs)

    transform = incidence   # the same definition applies to unseen graphs

    @_exact_names
    def concept_occurrences(self, index, graph):
        """Occurrences per maximal member of concept `index` in `graph` (no scalar aggregate)."""
        members = _snap_graphs(self.descriptions()[index], "pattern")
        graph = _snap_graph(graph, "host")
        from . import _check_simple, _check_simple_list
        _check_simple_list(members, "concept-set pattern")
        _check_simple(graph, "host")
        return [_sgpminer.find_occurrences(m, graph) for m in members]

    def to_json(self):
        """The engine's JSON view of the concept set. Its text fields (provenance names and values, the engine version,
        the object-ID method) are written as given, so a control character in one (U+0000 to U+001F, a line break or
        tab included) would make the view invalid JSON: such a view is refused (sgpminer.Error), never returned. The
        concept set itself and its saved file are not affected (E51)."""
        import re
        text = self._d["json"]
        # The view has exactly one line break before each concept and three more (after the concepts, after the arcs
        # and at the end); any other line break, or any other control character, is inside a text field.
        if text.count("\n") != self._view_breaks or re.search("[\x00-\x09\x0b-\x1f]", text) is not None:
            raise _sgpminer.Error(_JSON_VIEW_CONTROL)
        return text

    def to_poset_networkx(self):
        """The stable-concept poset (sgp_arcs) as a networkx DiGraph (general -> specific). Requires networkx."""
        import networkx as nx
        g = nx.DiGraph()
        for i, c in enumerate(self.concepts):
            g.add_node(i, support=c["support"], delta=c["delta"], instance_id=c["instance_id"], description_id=c["description_id"])
        g.add_edges_from(self.sgp_arcs)
        return g


def _snap_population(population):
    """A checked snapshot of a pattern population, as the binding's ToPatterns reads it."""
    out = []
    for at, p in enumerate(_snap_list(population, "patterns must be a sequence of pattern dicts")):
        p = _snap_graph(p, f"pattern {at}")
        if "extent" in p:
            p["extent"] = _snap_list(p["extent"], "extent must be a sequence")
        out.append(p)
    return out


_NOT_PREFIX = ("fca.build and fca.save refuse this result: its object universe is not the first 'objects' graphs "
               "(version 1.0)")


def _check_prefix_result(result, config, written=None):
    """Version 1.0 refuses a result whose object universe, as the engine derives it for the concept covers, is not
    exactly the first `objects` graphs: the record's non-empty object_universe, else the settings' object_universe,
    else the first `objects` graphs. The covers index a bit set sized for `objects` by input position. Called on the
    checked snapshots; values that are not whole numbers are left to the engine, which refuses them. `written` (fca.save):
    the save request's one written object universe (D8), used when the record lists one (a save's request keeps a
    record's object_universe only when it is not empty)."""
    record = result.get("record") if isinstance(result, dict) else None
    if not isinstance(record, dict):
        return
    objects = _whole(record.get("objects"))
    universe = None
    listed = (written if "object_universe" in record else None) if written is not None else \
        record.get("object_universe")
    if (type(listed) in (list, tuple, range)) and len(listed):
        universe = listed
    else:
        given = config.get("object_universe") if isinstance(config, dict) else None
        if (type(given) in (list, tuple, range)) and len(given):
            universe = given
    if universe is None or objects is None:
        return
    members = []
    for x in universe:
        w = _whole(x)
        if w is None:
            return
        members.append(w)
    if objects != len(members) or sorted(members) != list(range(objects)):
        raise _sgpminer.Error(_NOT_PREFIX)


@_exact_names
def build(graphs, result, intents=True, **config):
    """Concept instances of `result` (mine() output with the same configuration). intents=True runs the exact intent pass.
    The graphs and the settings the concepts depend on are compared with the run's (see docs/MANUAL.md).
    Version 1.0 refuses a result whose object universe is not the first graphs (see docs/MANUAL.md)."""
    graphs, result, config = _graphs_and_result(graphs, result, config, delta=True)
    from . import _check_simple_list
    _check_simple_list(graphs, "graph")
    _check_prefix_result(result, config)
    from . import _check_rebind, _BUILD_SETTINGS
    _check_rebind(graphs, result, config, _BUILD_SETTINGS + (() if intents is False else ("selection",)))
    return ConceptSet(_sgpminer.fca_build(graphs, result, bool(intents), **config))


def _reads_population_member(p):
    """Whether the engine's population reader (ToPatterns: the graph's vertex_labels, then id as text, then extent; all
    required) reads this snapshotted member's fields before its extent members without refusing it (E50 precedence)."""
    return isinstance(p, dict) and "vertex_labels" in p and isinstance(p.get("id"), str) and "extent" in p


@_exact_names
def equivalence_classes(population):
    """Extent-equivalence classes and support-closed members over a declared population (enumerate_frequent patterns).
    An extent is a set of objects: two members whose extents name the same objects in any order are in one class, whose
    extent is given in ascending order."""
    population = _snap_population(population)
    from . import _check_simple_list, _refuse_repeated_member, _GP_REPEATED
    _check_simple_list(population, "pattern")
    # The engine groups by the exact extent it is given. Each extent is given in its one order-independent form, its
    # members in ascending order, so that grouping compares sets. A member named twice is refused (E50), never removed.
    # Members the engine would refuse (not whole numbers from 0 below 2**64) are left to it, and that extent unchanged.
    # The repeat check stops at the first item the engine's reader would refuse, so that the engine's refusal stays
    # first: a member without vertex_labels, id (text) or extent, or an extent member that is not a whole number.
    unique = True
    for p in population:
        unique = unique and _reads_population_member(p)
        extent = p.get("extent")
        if type(extent) is not list:
            continue
        seen, whole = set(), True
        for x in extent:
            w = _whole(x)
            if w is None or not 0 <= w < _U64:
                whole = unique = False
                continue
            if unique:
                _refuse_repeated_member(seen, w, _sgpminer.Error, _GP_REPEATED)
        if whole:
            p["extent"] = sorted(extent, key=_whole)
    return _sgpminer.fca_equivalence_classes(population)


_OBJECTS = "'objects' must be a whole number from 0 up, and not too large"
_PREFIX = "fca.full_lattice refuses this population: its object universe does not start at the first graph (version 1.0)"


@_exact_names
def full_lattice(population, objects, limit=0, object_universe=None):
    """Complete concept lattice of the context over `population` (explicit request only); limit bounds the extent count.

    The engine takes the objects to be graphs 0 to objects-1. `object_universe` (optional) declares the population's
    object universe as input positions: it must be exactly 0 to objects-1, in any order, or the call is refused; an empty
    one is refused. Without it, objects 0 to objects-1 are used, as before; a population whose extents leave them is
    refused."""
    population = _snap_population(population)
    if type(objects) is float and not objects.is_integer():           # int() would cut it silently
        raise _sgpminer.Error(_OBJECTS)
    given, objects = objects, int(objects)
    if isinstance(given, _numbers.Number) and objects != given:        # nor any other number that is not whole
        raise _sgpminer.Error(_OBJECTS)
    if not 0 <= objects < (1 << 63):
        raise _sgpminer.Error(_OBJECTS)
    if object_universe is not None:
        if type(object_universe) not in (list, tuple, range) or (
                type(object_universe) is not range and any(type(x) is not int for x in object_universe)):
            raise TypeError("'object_universe' must be an ordinary list, tuple or range of ordinary whole numbers")
        if not object_universe:                                        # an explicitly empty declaration
            from . import _EMPTY_SELECTION
            raise _sgpminer.Error(_EMPTY_SELECTION)
        if len(object_universe) != objects:
            raise _sgpminer.Error("the declared object universe does not have 'objects' positions")
        if type(object_universe) is range:
            # Its members, in any order: a range with `objects` members that are exactly 0 to objects-1 is one of these two.
            if object_universe not in (range(objects), range(objects - 1, -1, -1)):
                raise _sgpminer.Error(_PREFIX)
        elif set(object_universe) != set(range(objects)):
            raise _sgpminer.Error(_PREFIX)
    # The engine takes the object universe to be the first `objects` graphs. Version 1.0
    # refuses a population that is not over them, before any engine call. Only extents are seen, so a population from
    # another universe is recognised when an extent leaves the first `objects` graphs. A member named twice in an extent
    # is refused after that member's own check (E50).
    # The repeat check stops at the first item the engine's reader would refuse (a member without vertex_labels, id
    # (text) or extent, or an extent member that is not a whole number), so that the engine's refusal stays first.
    from . import _refuse_repeated_member, _GP_REPEATED
    unique = True
    for p in population:
        if isinstance(p, dict):
            unique = unique and _reads_population_member(p)
            seen = set()
            for x in p.get("extent", ()):
                w = _whole(x)
                if w is not None and not 0 <= w < objects:
                    raise _sgpminer.Error(_PREFIX)
                if w is None:
                    unique = False
                elif unique:
                    _refuse_repeated_member(seen, w, _sgpminer.Error, _GP_REPEATED)
    return _sgpminer.fca_full_lattice(population, objects, int(limit))


@_exact_names
def save(graphs, result, path, intents=True, **config):
    """Save a concept set built from a mining result (no re-mining) as a versioned interchange file.
    A .gz save whose text would be 4 GiB (2^32 bytes) or more is refused before the file is touched (see docs/MANUAL.md).
    The graphs and the settings that are saved are compared with the run's (see docs/MANUAL.md).
    Version 1.0 refuses a result whose object universe is not the first graphs (see docs/MANUAL.md).
    The result, the graphs and the settings must follow the save routes' supported-input contract (docs/MANUAL.md,
    "Supported input types"): each is read once into private copies, and a representation outside the contract is refused
    by its type without being read. A result of attributed graphs is refused. The occurrence rows (pairs, or dicts with
    graph, host_vertex and host_source) are checked for their shape, whole-number positions, ranges and, for a dict row,
    its host sources only (not for one-to-one or embedding): the concept set is built from the graphs and the result's
    patterns, and the result's occurrence rows are not written to it. A loaded result is compared with the graphs through
    its stored object identities, and its saved patterns are rechecked against them, as on the other save routes; an
    identity that cannot be established from the graphs given is refused.
    With intents (the default) the staged file is compared with the checked request and, before it is published, given
    to load()'s own checks and engine load (the private entry _load_checked, on the exact bytes the comparison read);
    its patterns must have empty occurrence lists (the engine's writer writes none), and such a save
    refuses an output larger than load()'s input-size limit (2 GiB, or SGP_MINER_MAX_INPUT_BYTES; see docs/MANUAL.md)."""
    from . import _ATTRIBUTED_CONCEPTS, _CONCEPT_SAVE_SETTINGS, _Route, _build_save_request, _check_simple_list, \
        _compiled_save

    def checks(G, r, settings, written):          # fca.save's own rules, on the request, before any compiled call (the
        _check_simple_list(G, "graph")            # input graph count follows them: the request's one count rule)
        _check_prefix_result(r, settings, written)
    route = _Route(fail=_sgpminer.Error, rows=False, attributed=_ATTRIBUTED_CONCEPTS, compared=_CONCEPT_SAVE_SETTINGS,
                   checks=checks, record_rules=False, concept=True)
    # The path (step 0) and the intents truth (step 3) are read once, inside the boundary; the selection written is the
    # record's (a given objects or object_universe is compared with it); the binding receives request values only.
    from . import _release_parent
    hold = []
    try:
        req = _build_save_request(route, result, graphs, config, path=path, intents=intents, hold=hold)
        _compiled_save(req, lambda p: _sgpminer.fca_save_concept_set(req.graphs, req.result, req.intents, p,
                                                                  **req.engine_settings), staged="concept_set.json")
    finally:
        _release_parent(hold)


# ---- Checked loading of saved concept sets (Python side; the engine and saved format are unchanged) ----
_MSG = "the concept-set file is not a valid SGP-Miner concept set; nothing was loaded"
_U64 = 1 << 64


class _Refuse(Exception):
    pass


# ---- Input limits for fca.load and load_result: size of the file and of the decompressed text, and nesting depth ----
_MAX_INPUT_BYTES = 1 << 31                            # 2 GiB, the default; SGP_MINER_MAX_INPUT_BYTES can change it
_MAX_DEPTH = 64                                       # lists and objects counted together
_LIMIT_VARIABLE = "SGP_MINER_MAX_INPUT_BYTES"
_TOO_LARGE = "the input file is larger than the allowed size"
_TOO_DEEP = "the input file is nested too deeply"
_BAD_LIMIT = "SGP_MINER_MAX_INPUT_BYTES must be a positive whole number"
_PIECE = 1 << 20


class _Limit(Exception):
    """A limit refusal. Its only argument is one of the fixed messages above (no values, no paths)."""


def _max_input_bytes():
    """The size limit in bytes: 2 GiB, or SGP_MINER_MAX_INPUT_BYTES if it is set (ASCII digits only, above 0)."""
    import os
    text = os.environ.get(_LIMIT_VARIABLE)
    if text is None:
        return _MAX_INPUT_BYTES
    if not text or any(not ("0" <= ch <= "9") for ch in text):
        raise _Limit(_BAD_LIMIT)
    try:
        value = int(text)
    except ValueError:                                # too many digits to read
        raise _Limit(_BAD_LIMIT) from None
    if value <= 0:
        raise _Limit(_BAD_LIMIT)
    return value


def _read_limited(path, limit):
    """Read the whole file once, in pieces, and refuse as soon as it is larger than limit. OSError passes through.
    The file is opened without waiting (O_NONBLOCK: a named pipe with no writer does not block the open), its type and
    size are taken from that descriptor (fstat; a regular file over the limit is refused before reading), and only then
    is the descriptor switched back to blocking reads, so a pipe with a live writer is read as before and a pipe with no
    writer reads as empty (refused as not a valid file)."""
    import os
    import stat
    pieces = []
    total = 0
    with open(path, "rb", opener=lambda name, flags: os.open(name, flags | os.O_NONBLOCK)) as f:
        st = os.fstat(f.fileno())
        if stat.S_ISREG(st.st_mode) and st.st_size > limit:
            raise _Limit(_TOO_LARGE)
        os.set_blocking(f.fileno(), True)
        while True:
            piece = f.read(min(_PIECE, limit + 1 - total))
            if not piece:
                break
            total += len(piece)
            if total > limit:
                raise _Limit(_TOO_LARGE)
            pieces.append(piece)
    return b"".join(pieces)


def _gunzip_limited(raw, limit):
    """Decompress exactly one gzip member, in pieces, and stop as soon as the text is larger than limit."""
    import zlib
    d = zlib.decompressobj(wbits=31)
    pieces = []
    total = 0
    data = raw
    while True:
        out = d.decompress(data, min(_PIECE, limit + 1 - total))     # never more than one byte past the limit
        total += len(out)
        if total > limit:
            raise _Limit(_TOO_LARGE)
        pieces.append(out)
        data = d.unconsumed_tail
        if d.eof or (not out and not data):
            break
    _need(d.eof and not d.unused_data and not d.unconsumed_tail)
    return b"".join(pieces)


_STRUCTURE = None


def _check_depth(text, limit=_MAX_DEPTH):
    """Refuse JSON text nested deeper than limit, before it is parsed. A loop, not recursion; text in strings is skipped."""
    global _STRUCTURE
    import re
    if _STRUCTURE is None:
        _STRUCTURE = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"|[\[\]{}]', re.S)
    depth = 0
    for m in _STRUCTURE.finditer(text):
        ch = text[m.start()]
        if ch == "[" or ch == "{":
            depth += 1
            if depth > limit:
                raise _Limit(_TOO_DEEP)
        elif ch == "]" or ch == "}":
            depth -= 1


def _cstr(s):
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"' or ch == '\\':
            out.append('\\' + ch)
        elif ch == '\n':
            out.append('\\n')
        elif ch == '\t':
            out.append('\\t')
        elif ch == '\r':
            out.append('\\r')
        elif o < 0x20:
            out.append('\\u%04x' % o)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _canon(v):
    t = type(v)
    if t is dict:
        return "{" + ",".join(_cstr(k) + ":" + _canon(v[k]) for k in sorted(v, key=lambda k: k.encode("utf-8"))) + "}"
    if t is list:
        return "[" + ",".join(_canon(x) for x in v) + "]"
    if t is str:
        return _cstr(v)
    if t is bool:
        return "true" if v else "false"
    if t is int and 0 <= v < _U64:
        return str(v)
    raise _Refuse


def _pairs(items):
    d = {}
    for k, val in items:
        if k in d:
            raise _Refuse
        d[k] = val
    return d


def _no_value(_):
    raise _Refuse


def _need(ok):
    if not ok:
        raise _Refuse


def _is_uint(x):
    return type(x) is int and 0 <= x < _U64


def _uints(v, below=_U64):
    _need(type(v) is list)
    for x in v:
        _need(_is_uint(x) and x < below)
    return v


def _strs(v):
    _need(type(v) is list and all(type(x) is str for x in v))


def _obj(v):
    _need(type(v) is dict)
    return v


_GRAPH_CONTRACT = "GC1"
_SEMANTIC_VERSIONS = (("graph_contract", _GRAPH_CONTRACT), ("pattern_id", "SGP1"), ("concept_ids", "SGPD1/SGPI1/SGPE1/SGPU1"),
                      ("object_ids", "SGPO1A/SGPO1F"), ("backend", "track_a"), ("measure", "delta_stability"))


def _check_envelope(j, kind):
    """The engine loader's envelope and settings checks (CheckEnvelope and ConfigFromJson), made here first."""
    _need(j.get("format") == "sgpminer-interchange")
    version = j.get("format_version")
    _need(type(version) is str and version.split(".", 1)[0] == "1")
    _need(j.get("kind") == kind)
    sem = _obj(j.get("semantic_versions"))
    for key, value in _SEMANTIC_VERSIONS:
        _need(type(sem.get(key)) is str and sem.get(key) == value)
    method = _obj(j.get("universe")).get("object_id_method")
    _need(type(method) is str and (method == "fallback:as-supplied-serialization" or method.startswith("adapter:")))
    mp = _obj(j.get("mining_parameters"))
    _need(not method.startswith("adapter:") or method[len("adapter:"):] == mp.get("object_id_scheme"))   # IC
    _need(type(mp.get("support_universe")) is str and mp.get("support_universe") in ("all-transactions", "scientific"))
    _need(type(mp.get("tie_rule")) is str and mp.get("tie_rule") in ("evict-all-tied", "fail-closed"))
    _need(mp.get("backend") == "track_a" and type(mp.get("backend")) is str)
    _need(mp.get("measure") == "delta_stability" and type(mp.get("measure")) is str)


def _check_mining_parameters(mp):
    """The types the engine's ConfigFromJson reads (as the mining-result precheck has them)."""
    import re
    _obj(mp)
    for k in ("objects", "min_support", "delta_threshold", "max_pattern_number"):
        _need(_is_uint(mp.get(k)))
    _uints(mp.get("object_universe"))
    for k in ("adjust_threshold", "include_single_vertex", "collect_occurrences"):
        _need(type(mp.get(k)) is bool)
    mgs = mp.get("max_graph_size")
    _need(type(mgs) is str and re.fullmatch(r"-?[0-9]{1,19}", mgs) is not None and -(1 << 63) <= int(mgs) < (1 << 63))
    for k in ("support_universe", "tie_rule", "backend", "measure", "object_id_scheme"):
        _need(type(mp.get(k)) is str)
    ls = _obj(mp.get("label_scheme"))
    for k in ("name", "token", "definition"):
        _need(type(ls.get(k)) is str)
    _strs(ls.get("vertex_attributes"))
    _strs(ls.get("edge_attributes"))


def _number_text(v):
    """The writer's "%.6f" form, the rule the result loader uses: the engine reads these texts with std::stod, which
    would accept a number followed by other characters."""
    import re
    _need(type(v) is str and re.fullmatch(r"-?(?:[0-9]{1,308}\.[0-9]{6}|inf|nan)", v) is not None)


def _text(v, nul=True):
    """Text the binding turns into Python text with a C string (it would end at a NUL), so a NUL is refused."""
    _need(type(v) is str and not (nul and "\x00" in v))


def _check_concept_set_bytes(raw, gz, limit):
    """The checks the engine's loader relies on, made in Python on the exact bytes it will read, except three the
    engine's loader makes itself (the label-scheme token and definition follow from the stored attributes; each canonical
    text follows from its stored graph; the universe declaration follows from the stored settings), which it refuses
    with sgpminer.Error and its own message. `limit`: the input-size limit, resolved once by the caller."""
    import hashlib
    import json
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
    _check_envelope(j, "concept-set")
    _check_mining_parameters(j.get("mining_parameters"))
    token = j["mining_parameters"]["label_scheme"]["token"]          # checked as text just above
    _need(type(j.get("engine_version")) is str)
    u = _obj(j.get("universe"))
    objects, igc = u.get("objects"), u.get("input_graph_count")
    _need(_is_uint(objects) and _is_uint(igc))
    _text(u.get("object_id_method"))
    _text(u.get("object_universe_id"))
    U = igc if igc != 0 else objects
    _need(U < (1 << 63))
    universe = _uints(u.get("object_universe"), U)
    _need(sorted(universe) == list(range(len(universe))))      # the first graphs, in any order (version 1.0)
    _need(not universe or len(universe) == objects)            # an explicit list names exactly `objects` graphs
    _need(objects <= U)                                        # the selected objects fit the input graphs
    _strs(u.get("object_stable_ids"))
    # The engine sizes a bit set of U positions for every concept, so U must not exceed the graphs the file lists (one
    # stable object ID per input graph): a larger declared count is not consistent with the file's own content.
    _need(U <= len(u.get("object_stable_ids")))
    allowed = set(universe) if universe else range(objects)    # an empty universe: the first `objects` graphs
    for v in _obj(j.get("provenance")).values():
        _need(type(v) is str)
    ns = _obj(j.get("non_scientific"))
    _number_text(ns.get("wall_seconds"))
    for v in _obj(ns.get("diagnostics")).values():
        _number_text(v)
    sci = _obj(j.get("scientific"))
    _need(type(sci.get("has_intents")) is bool)
    _text(sci.get("universe_declaration"))
    patterns, concepts, arcs = sci.get("patterns"), sci.get("concepts"), sci.get("sgp_arcs")
    _need(type(patterns) is list and type(concepts) is list and type(arcs) is list)
    for p in patterns:
        _obj(p)
        _text(p.get("id"))
        _text(p.get("canonical"), nul=False)
        _need(_id_follows(p.get("id"), p.get("canonical"), token))
        labels = p.get("vertex_labels")
        _strs(labels)
        edges = p.get("edges")
        _need(type(edges) is list)
        for e in edges:
            _need(type(e) is list and len(e) == 3 and _is_uint(e[0]) and _is_uint(e[1]) and type(e[2]) is str)
            _need(e[0] < len(labels) and e[1] < len(labels))
        extent = _uints(p.get("extent"), U)
        for x in extent:                                              # a pattern extent lies in the object universe
            _need(x in allowed)
        _need(len(set(extent)) == len(extent))                        # E50: each member once
        occ = p.get("occurrences")
        _need(type(occ) is list)
        for o in occ:
            _obj(o)
            _need(_is_uint(o.get("graph")))
            hv = _uints(o.get("host_vertex"), 1 << 32)
            _strs(o.get("host_source"))
            _need(len(hv) == len(labels) and len(set(hv)) == len(hv))    # one host vertex per pattern vertex, all different
            _need(len(o["host_source"]) in (0, len(hv)))                  # the writers give none or one per vertex
    for c in concepts:
        _obj(c)
        _need(_is_uint(c.get("delta")))
        for key in ("extent_id", "description_id", "instance_id"):
            _text(c.get(key))
        extent = _uints(c.get("extent"), U)
        for x in extent:
            _need(x in allowed)
        _need(len(set(extent)) == len(extent))                        # E50: each member once
        _uints(c.get("intent"), len(patterns))
        _uints(c.get("description"), len(patterns))
    for a in arcs:
        _need(type(a) is list and len(a) == 2)
        _uints(a, len(concepts))


def _id_follows(pattern_id, canonical, token):
    """True if a stored graph-pattern ID is exactly the engine's ID of its stored canonical text under the file's label
    scheme: 'SGP1.' + the file's stored label-scheme token + '.' + the SHA-256 of that text. The engine's loader checks
    that the canonical text follows from the stored graph and that the stored token follows from the scheme's attributes;
    with this check the whole ID follows from them too."""
    import hashlib
    if type(pattern_id) is not str or type(canonical) is not str or type(token) is not str or not token:
        return False
    try:
        return pattern_id == "SGP1." + token + "." + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    except UnicodeEncodeError:
        return False


@_exact_names
def load(path):
    """Load a concept set saved by save() or by the C++ library. The file is read once and checked in Python; only
    those checked bytes reach the engine (through a private copy). A file that fails a Python check raises
    sgpminer.Error with fixed text. Three checks are left to the engine's loader (the label-scheme token and definition
    follow from the stored attributes; each canonical text follows from its stored graph; the universe declaration
    follows from the stored settings); it raises sgpminer.Error with its own message."""
    name = str(path)
    gz = len(name) > 3 and name.endswith(".gz")
    try:
        limit = _max_input_bytes()                    # resolved once: the read and the checks apply the same limit
        raw = _read_limited(name, limit)
    except _Limit as e:
        raise _sgpminer.Error(e.args[0]) from None
    except (OSError, ValueError):
        raise _sgpminer.Error(_MSG) from None
    return _load_checked(raw, gz, limit)


def _load_checked(raw, gz, limit):
    """load()'s checks and engine load on bytes already read: the Python checks on `raw` under `limit`, then those
    same bytes, through a private copy, to the engine's loader. The refusals are load()'s (sgpminer.Error, fixed
    text). fca.save's read-back gives it the exact bytes its comparison read and the save's one limit."""
    try:
        _check_concept_set_bytes(raw, gz, limit)
    except _Limit as e:
        raise _sgpminer.Error(e.args[0]) from None
    except (_Refuse, ValueError, UnicodeDecodeError, RecursionError, _zlib_error()):
        raise _sgpminer.Error(_MSG) from None
    return ConceptSet(_with_private_copy(raw, "sgpminer-load-", "concept_set.json.gz" if gz else "concept_set.json",
                                         _sgpminer.fca_load_concept_set))


_CLEANUP_NOTE = "a temporary private copy could not be removed"


def _with_private_copy(raw, prefix, name, call):
    """Write raw to a new private file in a new private folder, give its path to call, and always clean up.

    The real result or the real error always wins. A cleanup problem is never silent: on an error it is added to the
    error as a note; on success it is given as a RuntimeWarning (fixed text, no path). Only the file this call created
    is unlinked (unlink removes the name, never a link target), then the folder is removed with rmdir."""
    import os
    import tempfile
    import warnings
    folder = None
    copy = None
    created = False
    held = None                                       # the private folder's descriptor, where the platform allows it
    try:
        folder = tempfile.mkdtemp(prefix=prefix)
        copy = os.path.join(folder, name)
        if _relative_ok(os):
            held = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=held)
        else:
            fd = os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        created = True
        try:
            out = os.fdopen(fd, "wb")
        except BaseException:
            try:
                os.close(fd)
            except OSError:                           # the first error is the one reported
                pass
            raise
        with out:
            out.write(raw)
        result = call(_held_path(os, held, name) or copy)
    except BaseException as exc:
        if not _cleanup_copy(folder, copy, created, held):
            try:
                if hasattr(exc, "add_note"):
                    exc.add_note(_CLEANUP_NOTE)
                else:                                 # no notes before Python 3.11: the same text as a warning
                    warnings.warn(_CLEANUP_NOTE, RuntimeWarning, stacklevel=3)
            except Exception:
                pass
        raise
    if not _cleanup_copy(folder, copy, created, held):
        try:
            warnings.warn(_CLEANUP_NOTE, RuntimeWarning, stacklevel=3)
        except Exception:                             # a warning turned into an error must not replace a valid result
            pass
    return result


def _held_path(os, held, name):
    """A path to `name` inside the held private folder that goes through its descriptor (Linux /proc/self/fd), so the
    reader or writer opens the copy in the folder this call made even if that folder's name is changed; None where that
    path is not available or does not lead to the held folder."""
    if held is None:
        return None
    through = "/proc/self/fd/%d" % held
    try:
        if not os.path.samestat(os.stat(through), os.fstat(held)):
            return None
    except (OSError, ValueError):
        return None
    return through + "/" + name


def _relative_ok(os):
    """True if files can be made and removed relative to a folder descriptor here (read at call time)."""
    return (os.open in os.supports_dir_fd and os.unlink in os.supports_dir_fd and hasattr(os, "O_DIRECTORY")
            and hasattr(os, "O_NOFOLLOW"))


def _cleanup_copy(folder, copy, created, held=None):
    """Returns True if everything this call made is gone. With the folder's descriptor, the copy is removed relative to
    it (never through a replaced folder path), and the folder is removed only if the path is still that folder."""
    import os
    ok = True
    if created:
        try:
            if held is not None:
                os.unlink(os.path.basename(copy), dir_fd=held)
            else:
                os.unlink(copy)
        except FileNotFoundError:
            pass
        except OSError:
            ok = False
    if held is not None:
        try:
            try:
                same = os.path.samestat(os.lstat(folder), os.fstat(held))
            except FileNotFoundError:                 # nothing at that name: removed only if the folder itself is gone
                try:
                    same = os.fstat(held).st_nlink == 0
                except OSError:
                    same = False
            except OSError:
                same = False
        finally:
            try:
                os.close(held)
            except OSError:
                ok = False
        if not same:
            return False                              # the path is no longer this call's folder: it is not touched
    if folder is not None:
        try:
            os.rmdir(folder)
        except FileNotFoundError:
            pass
        except OSError:
            ok = False
    return ok


def _zlib_error():
    import zlib
    return zlib.error
