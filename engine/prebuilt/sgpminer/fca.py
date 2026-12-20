# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""SGP-Miner FCA layer: generic formal-concept structure on top of SGP-Miner results.

Semantics: formal concepts over the retained SGP-Miner patterns. Domain-neutral; contains no selection policy.
The retained concepts form the *stable-concept poset* (not a lattice); a complete concept lattice exists only when
full_lattice() is explicitly requested over a declared population.
"""

from . import _exact_names, _mine_rule, _r, _sgpminer, _snap_graph, _snap_graphs, _snap_list, \
    _graphs_and_result, _engine_universe, _position, _check_simple, _check_simple_list, _check_rebind, _BUILD_SETTINGS, \
    _without_rows, \
    _ATTRIBUTED_CONCEPTS, _SAVE_SETTINGS, _Route, _native_save, _publish, _read_save

_JSON_VIEW_CONTROL = ("the concept set has text with a control character that its JSON view (to_json) cannot show; "
                      "the concept set and its saved file keep the text")
_JSON_VIEW_QUOTE = ("the concept set has an identifier with a quotation mark or a backslash that its JSON view (to_json) "
                    "cannot show; the concept set and its saved file keep the text")
_JSON_VIEW_THRESHOLD = ("the concept set's JSON view (to_json) is not in the engine's form, so its recorded final "
                        "threshold cannot be shown; nothing was returned")
_RESERVED_THRESHOLD = ("the provenance name 'sgpminer.final_threshold' is reserved for the result's final threshold; "
                       "the entry given is not that value")
_VIEW_KEYS = ["FcaLayer", "UniverseDeclaration", "ObjectIdMethod", "ObjectUniverseId", "EngineVersion", "Objects",
              "FinalThreshold", "Provenance"]


def _esc(text):
    """The engine's Esc (fca.cpp): a backslash before each quotation mark and backslash, nothing else."""
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _view_threshold(text, concepts):
    """The engine's view `text` (`concepts` concepts) with FinalThreshold set to the recorded final threshold: the
    reserved provenance entry's value, or null (not recorded) without one. The view's first line (its header, up to the
    concepts) must be exactly what the engine writes for the values it states (rebuilt here with the engine's escaping
    and its sorted provenance); only the number after "FinalThreshold": is replaced, the header is parsed again and must
    equal the original with only that member changed, and the rest of the text is unchanged. sgpminer.Error otherwise."""
    import json
    from . import _load
    first = text[:text.find("\n")]
    end = ',"Concepts":[' + ("" if concepts else "],")
    try:
        if not first.endswith(end):
            raise ValueError(first)
        head = json.loads(first[:len(first) - len(end)] + "}")
        prov = head["Provenance"]
        if list(head) != _VIEW_KEYS or type(head["Objects"]) is not int or type(head["FinalThreshold"]) is not int \
                or type(prov) is not dict or not all(type(x) is str for x in [*prov.values(), *(head[k] for k in
                                                                                             _VIEW_KEYS[:5])]):
            raise ValueError(first)
        prefix = ('{"FcaLayer":"%s","UniverseDeclaration":"%s","ObjectIdMethod":"%s","ObjectUniverseId":"%s",'
                  '"EngineVersion":"%s","Objects":%d,"FinalThreshold":' %
                  (_esc(head["FcaLayer"]), _esc(head["UniverseDeclaration"]), _esc(head["ObjectIdMethod"]),
                   head["ObjectUniverseId"], _esc(head["EngineVersion"]), head["Objects"]))
        tail = ',"Provenance":{' + ",".join('"%s":"%s"' % (_esc(k), _esc(prov[k])) for k in sorted(prov)) + "}" + end
        number = str(head["FinalThreshold"])
        if head["Objects"] < 0 or head["FinalThreshold"] < 0 or first != prefix + number + tail:
            raise ValueError(first)
        recorded = _load.final_threshold_value(prov[_load.FINAL_THRESHOLD]) if _load.FINAL_THRESHOLD in prov else None
        if _load.FINAL_THRESHOLD in prov and recorded is None:
            raise ValueError(first)
        shown = "null" if recorded is None else str(recorded)
        if shown == number:
            return text
        changed = prefix + shown + tail
        if json.loads(changed[:len(changed) - len(end)] + "}") != dict(head, FinalThreshold=recorded):
            raise ValueError(first)
        return changed + text[len(first):]
    except (ValueError, KeyError, TypeError):
        raise _sgpminer.Error(_JSON_VIEW_THRESHOLD) from None


def _raw_reserved(result, config):
    """fca.build and fca.save, on the caller's objects BEFORE any copy or normalisation: the stored text of each entry
    named _load.FINAL_THRESHOLD (by its stored text, also a str subclass) in the record's and the settings' provenance
    (a dict by its stored items; None for a value that is not text). Two such entries in one provenance are refused
    (sgpminer.Error), so that no copy can collapse them."""
    from . import _load
    record = dict.get(result, "record") if issubclass(type(result), dict) else None
    found = []
    for prov in (dict.get(record, "provenance") if issubclass(type(record), dict) else None, config.get("provenance")):
        if issubclass(type(prov), dict):
            same = [v for k, v in dict.items(prov) if issubclass(type(k), str) and str.__str__(k) == _load.FINAL_THRESHOLD]
            if len(same) > 1:
                raise _sgpminer.Error(_RESERVED_THRESHOLD)
            found += [str.__str__(v) if issubclass(type(v), str) else None for v in same]
    return found


def _record_threshold(record, given):
    """fca.build and fca.save: the result record's final threshold, as canonical decimal text, is put into the record's
    provenance under the reserved name (_load.FINAL_THRESHOLD), which the engine writes into the concept set unchanged.
    An entry of that name given by the caller (`given`, _raw_reserved) is accepted only if it is that text (one entry,
    never two); any other value is refused (sgpminer.Error). A final threshold that is not a whole number from 0 below
    2^64, or a provenance that is not a dict, is left as it is (the engine refuses it)."""
    from . import _load
    if type(record) is not dict:
        return
    w = _r.stored_whole(record.get("final_threshold"))
    if w is None or not 0 <= w < _r.U64:
        return
    value = str(w)
    if any(v != value for v in given):
        raise _sgpminer.Error(_RESERVED_THRESHOLD)
    prov = record.setdefault("provenance", {})
    if type(prov) is dict:
        for k in [k for k in prov if issubclass(type(k), str) and str.__str__(k) == _load.FINAL_THRESHOLD]:
            del prov[k]
        prov[_load.FINAL_THRESHOLD] = value


def _quoted(data):
    """E-rc25-39: True if a text field the engine's JSON view writes WITHOUT escaping (the object-universe id, each
    concept's extent, description and instance ids, each pattern id) has a quotation mark or a backslash."""
    texts = [data["object_universe_id"]] + [p.get("id") for p in data["patterns"]]
    texts += [c.get(k) for c in data["concepts"] for k in ("extent_id", "description_id", "instance_id")]
    return any('"' in t or "\\" in t for t in texts if type(t) is str)


class ConceptSet:
    """Concept instances of one SGP-Miner run, with identities, order relations and (optionally) complete intents."""

    def __init__(self, data):
        self._d = data
        # The JSON view's line-break count, taken once from the data that came with the engine's text (to_json; the
        # public `concepts` list may be edited in place after construction and is not read for this).
        self._view_breaks = len(data["concepts"]) + 3
        self._view_quoted = _quoted(data)           # likewise taken once (E-rc25-39)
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
        graphs = _snap_graphs(graphs, "graph", rules=True)           # the caller's input is checked first (R16, R18)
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
        graph = _snap_graph(graph, "host", True)                     # RULES' graph keys and UTF-8 text (R16, R18)
        _check_simple_list(members, "concept-set pattern")
        _check_simple(graph, "host")
        return [_sgpminer.find_occurrences(m, graph) for m in members]

    def to_json(self):
        """The engine's JSON view of the concept set. Its text fields (provenance names and values, the engine version,
        the object-ID method) are written as given, so a control character in one (U+0000 to U+001F, a line break or
        tab included) would make the view invalid JSON: such a view is refused (sgpminer.Error), never returned. The
        concept set itself and its saved file are not affected (E51). The identifiers (the object-universe id, the
        concepts' extent, description and instance ids and the pattern ids) are written without escaping: a view in
        which one has a quotation mark or a backslash would not be JSON and is refused the same way (E-rc25-39).
        FinalThreshold is the recorded final threshold: the concept set's provenance entry 'sgpminer.final_threshold'
        (written by fca.build and fca.save), or null (not recorded) for a set without one, such as a file saved before
        that entry existed (_view_threshold)."""
        import re
        text = self._d["json"]
        # The view has exactly one line break before each concept and three more (after the concepts, after the arcs
        # and at the end); any other line break, or any other control character, is inside a text field.
        if text.count("\n") != self._view_breaks or re.search("[\x00-\x09\x0b-\x1f]", text) is not None:
            raise _sgpminer.Error(_JSON_VIEW_CONTROL)
        if self._view_quoted:                       # an identifier the view writes unescaped (E-rc25-39)
            raise _sgpminer.Error(_JSON_VIEW_QUOTE)
        return _view_threshold(text, self._view_breaks - 3)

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
        p = _snap_graph(p, f"pattern {at}", "text")                     # E-rc25-01(b)
        if "extent" in p:
            p["extent"] = _snap_list(p["extent"], "extent must be a sequence")
            for x in p["extent"]:
                _position(x)                                             # E-rc25-02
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
    objects = _r.stored_whole(record.get("objects"))
    universe = _engine_universe((written if "object_universe" in record else None) if written is not None else
                                record.get("object_universe"), config)
    if universe is None or objects is None:
        return
    first = _r.first_graphs(universe)
    if first is not None and (not first or objects != len(universe)):
        raise _sgpminer.Error(_NOT_PREFIX)


@_exact_names
def build(graphs, result, intents=True, **config):
    """Concept instances of `result` (mine() output with the same configuration). intents=True runs the exact intent pass.
    The graphs and the settings the concepts depend on are compared with the run's (see docs/MANUAL.md).
    Version 1.0 refuses a result whose object universe is not the first graphs (see docs/MANUAL.md).
    The concept set's provenance records the result's final threshold ('sgpminer.final_threshold'; _record_threshold)."""
    given = _raw_reserved(result, config)
    graphs, result, config = _graphs_and_result(graphs, result, config)
    _check_simple_list(graphs, "graph")
    _check_prefix_result(result, config)
    _check_rebind(graphs, result, config, _BUILD_SETTINGS + (() if intents is False else ("selection",)))
    _record_threshold(result.get("record"), given)
    return ConceptSet(_sgpminer.fca_build(graphs, _without_rows(result), bool(intents), **config))


@_exact_names
def equivalence_classes(population):
    """Extent-equivalence classes and support-closed members over a declared population (enumerate_frequent patterns).
    An extent is a set of objects: two members whose extents name the same objects in any order are in one class, whose
    extent is given in ascending order."""
    population = _snap_population(population)
    _check_simple_list(population, "pattern")
    # The engine groups by the exact extent it is given. Each extent is given in its one order-independent form, its
    # members in ascending order, so that grouping compares sets. A member named twice is refused (E50), never removed.
    # Members the engine would refuse (not whole numbers from 0 below 2**64) are left to it, and that extent unchanged.
    for p in population:
        extent = p.get("extent")
        if type(extent) is not list:
            continue
        inside = [w for w in map(_r.stored_whole, extent) if w is not None and 0 <= w < _r.U64]
        _mine_rule(_r.extent, inside, _r.Positions(_r.U64), "graph pattern's extent", classes={})    # E50, R27
        if len(inside) == len(extent):
            p["extent"] = sorted(extent, key=_r.stored_whole)
    return _sgpminer.fca_equivalence_classes(population)


_OBJECTS = "'objects' must be a whole number from 0 up, and not too large"
_PREFIX = "fca.full_lattice refuses this population: its object universe does not start at the first graph (version 1.0)"


@_exact_names
def full_lattice(population, objects, limit=0, object_universe=None):
    """Complete concept lattice of the context over `population` (explicit request only); limit bounds the extent count:
    with limit n > 0 at most n extents are returned (when the lattice has more, the first n in the engine's order, with
    complete False and no covers; E-rc25-40).

    The engine takes the objects to be graphs 0 to objects-1. `object_universe` (optional) declares the population's
    object universe as input positions: it must be exactly 0 to objects-1, in any order, or the call is refused; an empty
    one is refused. Without it, objects 0 to objects-1 are used, as before; a population whose extents leave them is
    refused."""
    population = _snap_population(population)
    objects = _r.int_of(objects)                                       # a number int() would cut is refused
    if objects is None or not 0 <= objects < _r.I63:
        raise _sgpminer.Error(_OBJECTS)
    if object_universe is not None:                                    # RULES' R08 (E-rc25-03: an int subclass by value)
        object_universe = _mine_rule(_r.members, object_universe, exact=True, classes={"type": TypeError})
        if len(object_universe) != objects:
            raise _sgpminer.Error("the declared object universe does not have 'objects' positions")
        if not _r.first_graphs(object_universe):
            raise _sgpminer.Error(_PREFIX)
    # The engine takes the object universe to be the first `objects` graphs. Version 1.0
    # refuses a population that is not over them, before any engine call. Only extents are seen, so a population from
    # another universe is recognised when an extent leaves the first `objects` graphs. A member named twice in an extent
    # is refused after that member's own check (E50): RULES' extent rule (R27), the values the binding decides left to it.
    for p in population:
        if isinstance(p, dict):
            _mine_rule(_r.extent, p.get("extent", ()), _r.Positions(objects), "graph pattern's extent", skip=True,
                       classes={})
    limit = int(limit)
    out = _sgpminer.fca_full_lattice(population, objects, limit)
    if limit > 0 and isinstance(out, dict) and len(out["extents"]) > limit:   # E-rc25-40: the engine stops at
                                                                              # limit + 1 (incomplete)
        out["extents"] = out["extents"][:limit]
    return out


@_exact_names
def save(graphs, result, path, intents=True, **config):
    """Save a concept set built from a mining result (no re-mining) as a versioned interchange file.
    A .gz save whose text would be 4 GiB (2^32 bytes) or more is refused before the file is touched (see docs/MANUAL.md).
    The graphs and the settings that are saved are compared with the run's (see docs/MANUAL.md).
    Version 1.0 refuses a result whose object universe is not the first graphs (see docs/MANUAL.md).
    The result, the graphs and the settings must follow the save routes' supported-input contract (docs/MANUAL.md,
    "Supported input types"): each is read once into private copies, and a representation outside the contract is refused
    by its type without being read. A result of attributed graphs is refused. The result's occurrence rows are not
    checked by this route and are not passed to the engine (E-rc25-10): the concept set is built from the graphs and the
    result's patterns, and it does not depend on them. A loaded result is compared with the graphs through its stored
    object identities, and its saved patterns are rechecked against them, as on the other save routes; that recheck
    still reads its occurrence rows (shape, whole-number positions, ranges and a dict row's host sources, not one-to-one
    or embedding) and their saved sources. An identity that cannot be established from the graphs given is refused.
    The file is staged in a private folder beside the target, read ONCE (the loader's checks of its form and its own
    content hash, see docs/MANUAL.md) and only then published. Without intents that is the whole check (the stored text's
    own content hash; its grammar is not fully scanned and its content is not compared with the request). With intents (the default) the same pass also compares the
    file with the checked request: everything but the patterns' graphs (the engine's computed intents), each
    description within its intent and the description and instance ids recomputed; its patterns must have empty
    occurrence lists (the engine's writer writes none), and such a save refuses an output larger than load()'s
    input-size limit (2 GiB, or SGP_MINER_MAX_INPUT_BYTES; see docs/MANUAL.md).
    The saved provenance records the result's final threshold ('sgpminer.final_threshold'; _record_threshold)."""

    def checks(G, r, settings, written):          # fca.save's own rules, on the request, before any compiled call (the
        _check_simple_list(G, "graph")            # input graph count follows them: the request's one count rule)
        _check_prefix_result(r, settings, written)
    route = _Route(fail=_sgpminer.Error, rows=False, attributed=_ATTRIBUTED_CONCEPTS, compared=_SAVE_SETTINGS,
                   checks=checks, record_rules=False, concept=True)
    # The path (step 0) and the intents truth (step 3) are read once, inside the reader; the selection written is the
    # record's (a given objects or object_universe is compared with it); the binding receives request values only.
    hold = []
    try:
        given = _raw_reserved(result, config)
        req = _read_save(route, result, graphs, config, path=path, hold=hold, intents=intents)
        _record_threshold(req.result.get("record"), given)   # the request's own copies
        _native_save(req)
    finally:
        _publish.release_parent(hold)


# ---- Loading saved concept sets (sgpminer/_load.py: LOADER's checks, then the engine's loader) ----


@_exact_names
def load(path):
    """Load a concept set saved by save() or by the C++ library. The file is read once and checked in Python while the
    checked bytes are written to one private copy; only that copy reaches the engine's loader. A file that fails a
    Python check raises sgpminer.Error with fixed text; that the label-scheme token and definition follow from the
    stored attributes is checked in Python too ("the stored label-scheme token or definition does not match its
    attributes"). Two checks are left to the engine's loader (each canonical text follows from its stored graph; the
    universe declaration follows from the stored settings); it raises sgpminer.Error with its own message. The
    identity, intent and arc checks run on the engine loader's result. A refused file writes no output of the caller's;
    the private copy (possibly partly written) is removed when the load ends. A provenance entry
    'sgpminer.final_threshold' must be a whole number from 0 below 2^64 in canonical decimal text (no sign, no leading
    zero) that every concept's delta reaches (the retention rule); otherwise the file is refused with fixed text."""
    from . import _load
    return ConceptSet(_load.load_concept_set(path))
