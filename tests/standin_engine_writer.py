# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""A faithful stand-in for four functions of the compiled engine module, for the tests that run without it: the label
scheme token (with the binding's definition cut at a NUL character), a canonical text, and the two writers. It is
written from the engine's C++ source (sgpminer.cpp LabelScheme::token and ::definition; interchange.cpp ConfigToJson,
Envelope, GraphPatternToJson, SaveResult, SaveConceptSet, Finish, GzipCompress; fca.cpp ObjectStableIdFallback,
ObjectStableIdAdapter, FromRun, UniverseDeclaration::Text; canonical_json.hpp; the binding's save_result and
fca_save_concept_set readers). It never imports the package under test, so a writer of the package that is read back
against it is compared with a second, separate derivation.

The canonical text here is the engine's serialization of the graph AS GIVEN (no canonical relabelling): enough for the
tests, which only need one deterministic text per graph that both sides use."""
import gzip as _gzip
import hashlib
import io
import math
import zlib


def _h(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _bl(text):
    return str(len(text.encode("utf-8")))


def _name_ok(name):
    return bool(name) and all(("a" <= c <= "z") or ("A" <= c <= "Z") or ("0" <= c <= "9") or c in "_-" for c in name)


def scheme_parts(scheme):
    name = scheme["name"]
    vertex = list(scheme["vertex_attributes"])
    edge = list(scheme["edge_attributes"]) if "edge_attributes" in scheme else []
    for x in [name] + vertex + edge:
        if not isinstance(x, str):
            raise TypeError("label_scheme entries must be text")
        x.encode("utf-8")
    return name, vertex, edge


def definition(vertex, edge):
    def lst(v):
        return "[" + ",".join(_bl(a) + ":" + a for a in v) + "]"
    return "v=" + lst(vertex) + ";e=" + lst(edge)


def token(name, vertex, edge, error):
    if not _name_ok(name):
        raise error("label scheme: invalid name '" + name + "' (use letters, digits, '_' or '-')")
    if not vertex:
        raise error("label scheme: at least one vertex attribute is required")
    if name == "raw":
        if vertex != ["label"] or edge != ["label"]:
            raise error("label scheme: the name 'raw' is reserved for the built-in raw scheme")
        return "raw"
    return name + "~" + _h(definition(vertex, edge))[:12]


def label_scheme_token(scheme, error):
    """(token, definition), the definition cut at its first NUL character as the binding's C string does."""
    name, vertex, edge = scheme_parts(scheme)
    d = definition(vertex, edge)
    return token(name, vertex, edge, error), d.split("\x00", 1)[0]


def canonical_serialization(graph):
    labels = list(graph["vertex_labels"])
    edges = [tuple(e) for e in graph.get("edges", ())]
    s = "SGP1|n=" + str(len(labels)) + "|m=" + str(len(edges)) + "|V:"
    for t in labels:
        s += _bl(t) + ":" + t
    s += "|E:"
    for a, b, label in edges:
        s += str(int(a)) + "-" + str(int(b)) + ":" + _bl(label) + ":" + label + ";"
    return s


# ---- canonical JSON (canonical_json.hpp) ----
def _jstr(text):
    out = ['"']
    for c in text.encode("utf-8"):
        if c in (0x22, 0x5C):
            out.append("\\" + chr(c))
        elif c == 0x0A:
            out.append("\\n")
        elif c == 0x09:
            out.append("\\t")
        elif c == 0x0D:
            out.append("\\r")
        elif c < 0x20:
            out.append("\\u00%02x" % c)
        else:
            out.append(bytes((c,)))
    return b"".join(x if isinstance(x, bytes) else x.encode("ascii") for x in out) + b'"'


def _jtext(v):
    if v is True:
        return b"true"
    if v is False:
        return b"false"
    if isinstance(v, int):
        assert 0 <= v < 1 << 64
        return b"%d" % v
    if isinstance(v, str):
        return _jstr(v)
    if isinstance(v, dict):
        keys = sorted(v, key=lambda k: k.encode("utf-8"))
        return b"{" + b",".join(_jstr(k) + b":" + _jtext(v[k]) for k in keys) + b"}"
    if isinstance(v, (list, tuple)):
        return b"[" + b",".join(_jtext(x) for x in v) + b"]"
    raise TypeError("not a JSON value: %r" % (type(v),))


def _finish(doc):
    body = _jtext(doc) + b"\n"
    doc = dict(doc)
    doc["content_sha256"] = hashlib.sha256(body).hexdigest()
    return _jtext(doc) + b"\n"


def _write(path, text):
    if len(path) > 3 and path.endswith(".gz"):
        co = zlib.compressobj(9, zlib.DEFLATED, 31, 8, zlib.Z_DEFAULT_STRATEGY)
        data = bytearray(co.compress(text) + co.flush())
        data[9] = 0xFF                                   # deflateSetHeader os = 255
        text = bytes(data)
    with open(path, "wb") as fh:
        fh.write(text)


def _fmt6(x):
    if x != x:
        s = "-nan" if math.copysign(1.0, x) < 0 else "nan"
    else:
        s = "%.6f" % x
    return s[:63]


# ---- the binding's configuration (ParseConfig) ----
_SPELL_SU = {"scientific": "scientific", "all": "all-transactions", "all-transactions": "all-transactions",
             "all_transactions": "all-transactions"}
_SPELL_TR = {"fail": "fail-closed", "fail-closed": "fail-closed", "evict": "evict-all-tied", "evict-all": "evict-all-tied",
             "evict-all-tied": "evict-all-tied"}


def _config(kw, error):
    cfg = {"objects": int(kw.get("objects", 0)), "object_universe": [], "min_support": int(kw.get("min_support", 20)),
           "delta_threshold": int(kw.get("delta_threshold", 5)), "max_pattern_number": int(kw.get("max_pattern_number", 10000)),
           "adjust_threshold": bool(kw.get("adjust_threshold", True)), "max_graph_size": int(kw.get("max_graph_size", -1)),
           "include_single_vertex": bool(kw.get("include_single_vertex", True)),
           "support_universe": _SPELL_SU[kw.get("support_universe", "scientific")],
           "tie_rule": _SPELL_TR[kw.get("tie_rule", "fail")], "collect_occurrences": bool(kw.get("occurrences", False)),
           "object_id_scheme": kw.get("object_id_scheme", "")}
    scheme = kw.get("label_scheme")
    if scheme is None:
        scheme = {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}
    name, vertex, edge = scheme_parts(scheme)
    cfg["scheme"] = (name, vertex, edge, token(name, vertex, edge, error), definition(vertex, edge))
    if kw.get("object_universe") is not None:
        cfg["object_universe"] = [int(x) for x in kw["object_universe"]]
        cfg["objects"] = 0
    return cfg


def _config_json(cfg):
    name, vertex, edge, tok, d = cfg["scheme"]
    return {"objects": cfg["objects"], "object_universe": list(cfg["object_universe"]), "min_support": cfg["min_support"],
            "delta_threshold": cfg["delta_threshold"], "max_pattern_number": cfg["max_pattern_number"],
            "adjust_threshold": cfg["adjust_threshold"], "max_graph_size": str(cfg["max_graph_size"]),
            "include_single_vertex": cfg["include_single_vertex"], "support_universe": cfg["support_universe"],
            "tie_rule": cfg["tie_rule"], "backend": "track_a", "measure": "delta_stability",
            "collect_occurrences": cfg["collect_occurrences"], "object_id_scheme": cfg["object_id_scheme"],
            "label_scheme": {"name": name, "vertex_attributes": vertex, "edge_attributes": edge, "token": tok,
                             "definition": d}}


def _ids(graphs, cfg, error):
    tok = cfg["scheme"][3]
    with_id = sum(1 for g in graphs if g.get("object_id"))
    if with_id and with_id != len(graphs):
        raise error("SaveResult: either every graph supplies an object_id or none does")
    if with_id and not cfg["object_id_scheme"]:
        raise error("SaveResult: adapter object IDs require Config::object_id_scheme")
    out = []
    for g in graphs:
        if with_id:
            o, scheme = g["object_id"], cfg["object_id_scheme"]
            out.append("SGPO1A." + _h(_bl(scheme) + ":" + scheme + _bl(o) + ":" + o))
        else:
            labels = list(g["vertex_labels"])
            s = "SGPOF1|contract=GC1|scheme=" + _bl(tok) + ":" + tok + "|n=" + str(len(labels)) + "|V:"
            s += "".join(_bl(t) + ":" + t for t in labels)
            edges = sorted("%d-%d:%s:%s;" % (min(e[0], e[1]), max(e[0], e[1]), _bl(e[2]), e[2])
                           for e in g.get("edges", ()))
            out.append("SGPO1F." + _h(s + "|E:" + "".join(edges)))
    method = ("adapter:" + cfg["object_id_scheme"]) if with_id else "fallback:as-supplied-serialization"
    return out, method


def _envelope(kind, record, cfg, universe_block):
    return {"format": "sgpminer-interchange", "format_version": "1.0", "kind": kind,
            "engine_version": record["engine_version"],
            "semantic_versions": {"graph_contract": "GC1", "pattern_id": "SGP1", "concept_ids": "SGPD1/SGPI1/SGPE1/SGPU1",
                                  "object_ids": "SGPO1A/SGPO1F", "backend": "track_a", "measure": "delta_stability"},
            "mining_parameters": _config_json(cfg), "universe": universe_block,
            "provenance": dict(record.get("provenance") or {}),
            "non_scientific": {"wall_seconds": _fmt6(record.get("wall_seconds", 0.0)),
                               "diagnostics": {k: _fmt6(v) for k, v in (record.get("diagnostics") or {}).items()}}}


def save_result(result, graphs, path, error, **kw):
    """The binding's save_result followed by SaveResult."""
    cfg = _config(kw, error)
    graphs = list(graphs)
    rec = result["record"]
    record = {"objects": int(rec["objects"]), "final_threshold": int(rec["final_threshold"]),
              "engine_version": rec["engine_version"], "provenance": dict(rec.get("provenance") or {}),
              "wall_seconds": float(rec.get("wall_seconds", 0.0)), "diagnostics": dict(rec.get("diagnostics") or {})}
    universe = [int(x) for x in rec["object_universe"]] if "object_universe" in rec else list(range(record["objects"]))
    prefix = all(x == i for i, x in enumerate(universe))
    cfg["objects"], cfg["object_universe"] = (record["objects"], []) if prefix else (0, universe)
    ids, method = _ids(graphs, cfg, error)
    if any(x >= len(graphs) for x in universe):
        raise error("SaveResult: an object universe member is not an input graph")
    text = "U:\n" + "".join(s + "\n" for s in sorted(ids[x] for x in universe))
    if cfg["support_universe"] == "all-transactions":
        inside = set(universe)
        text += "S:\n" + "".join(s + "\n" for s in sorted(ids[i] for i in range(len(graphs)) if i not in inside))
    block = {"object_universe": universe, "objects": record["objects"], "input_graph_count": len(graphs),
             "support_universe": cfg["support_universe"], "object_stable_ids": ids, "object_id_method": method,
             "object_universe_id": "SGPU1." + _h(text)}
    doc = _envelope("mining-result", record, cfg, block)
    gps = []
    for d in result["graph_patterns"]:
        occ = []
        for one in d.get("occurrences", ()):
            g, hv = int(one[0]), [int(v) for v in one[1]]
            sources = list(graphs[g].get("vertex_sources") or ())
            occ.append({"graph": g, "host_vertex": hv, "host_source": [sources[v] for v in hv] if sources else []})
        gps.append({"id": d["id"], "canonical": canonical_serialization(d), "vertex_labels": list(d["vertex_labels"]),
                    "edges": [[int(e[0]), int(e[1]), e[2]] for e in d.get("edges", ())],
                    "extent": [int(x) for x in d["extent"]], "occurrences": occ})
    doc["scientific"] = {"final_threshold": record["final_threshold"],
                         "patterns": [{"extent": [int(x) for x in p["extent"]], "delta": int(p["delta"])}
                                      for p in result["patterns"]],
                         "arcs": [[int(a[0]), int(a[1])] for a in result["arcs"]], "graph_patterns": gps,
                         "occurrences_collected": cfg["collect_occurrences"]}
    _write(path, _finish(doc))


def fca_save_concept_set(graphs, result, intents, path, error, **kw):
    """The binding's fca_save_concept_set: FromRun, then (with intents) a stand-in AddCompleteIntents that finds no
    pattern (empty intents and descriptions, their ids computed as the engine computes them), then SaveConceptSet."""
    cfg = _config(kw, error)
    graphs = list(graphs)
    rec = result["record"]
    record = {"objects": int(rec["objects"]), "engine_version": rec["engine_version"],
              "provenance": dict(rec.get("provenance") or {})}
    universe = [int(x) for x in rec.get("object_universe") or ()]
    if not universe:
        universe = sorted(cfg["object_universe"]) if cfg["object_universe"] else list(range(record["objects"]))
    ids, method = _ids(graphs, cfg, error)
    text = "method=" + method + "\nU:\n" + "".join(s + "\n" for s in sorted(ids[x] for x in universe))
    if cfg["support_universe"] == "all-transactions":
        inside = set(universe)
        text += "S:\n" + "".join(s + "\n" for s in sorted(ids[i] for i in range(len(graphs)) if i not in inside))
    uid = "SGPU1." + _h(text)
    block = {"object_universe": universe, "objects": record["objects"], "input_graph_count": 0,
             "support_universe": cfg["support_universe"], "object_stable_ids": ids, "object_id_method": method,
             "object_universe_id": uid}
    doc = _envelope("concept-set", dict(record, wall_seconds=0.0, diagnostics={}), cfg, block)
    tok = cfg["scheme"][3]
    decl = ("contract=GC1;scheme=" + _bl(tok) + ":" + tok + ";min_support=" + str(cfg["min_support"]) +
            ";single_vertex=" + ("1" if cfg["include_single_vertex"] else "0") + ";max_graph_size=" +
            str(cfg["max_graph_size"]) + ";support_universe=" + cfg["support_universe"])
    concepts = []
    for p in result["patterns"]:
        extent = [int(x) for x in p["extent"]]
        eid = "SGPE1." + _h("".join(s + "\n" for s in sorted(ids[x] for x in extent)))
        c = {"extent": extent, "delta": int(p["delta"]), "extent_id": eid, "description_id": "", "instance_id": "",
             "intent": [], "description": []}
        if intents:
            c["description_id"] = "SGPD1." + _h("GC1\n" + tok + "\n")
            c["instance_id"] = "SGPI1." + _h(c["description_id"] + "\n" + decl + "\n" + uid + "\n" + eid)
        concepts.append(c)
    doc["scientific"] = {"has_intents": bool(intents), "universe_declaration": decl, "concepts": concepts,
                         "patterns": [], "sgp_arcs": [[int(a[0]), int(a[1])] for a in result["arcs"]]}
    _write(path, _finish(doc))


def fca_load_concept_set(path, error):
    """The binding's fca_load_concept_set, for the stand-in tests: the three checks the engine's loader makes itself
    (interchange.cpp LoadConceptSet and GraphPatternFromJson): the stored label-scheme token and definition follow from
    the stored attributes, the stored universe declaration follows from the stored settings
    (UniverseDeclaration::Text), and each pattern's canonical text follows from its stored graph. The file has passed
    the package's Python checks first. Returns the dict shape of fca_build (a stand-in: no concepts are given back)."""
    import json
    with open(path, "rb") as fh:
        raw = fh.read()
    j = json.loads(_gzip.decompress(raw) if path.endswith(".gz") else raw)
    mp = j["mining_parameters"]
    ls = mp["label_scheme"]
    if (token(ls["name"], list(ls["vertex_attributes"]), list(ls["edge_attributes"]), error), definition(
            list(ls["vertex_attributes"]), list(ls["edge_attributes"]))) != (ls["token"], ls["definition"]):
        raise error("the stored label scheme token does not follow from its attributes")
    tok = ls["token"]
    decl = ("contract=GC1;scheme=" + _bl(tok) + ":" + tok + ";min_support=" + str(mp["min_support"]) +
            ";single_vertex=" + ("1" if mp["include_single_vertex"] else "0") + ";max_graph_size=" +
            str(mp["max_graph_size"]) + ";support_universe=" + mp["support_universe"])
    sci = j["scientific"]
    if sci["universe_declaration"] != decl:
        raise error("the stored universe declaration does not match the stored parameters")
    for p in sci["patterns"]:
        if canonical_serialization({"vertex_labels": p["vertex_labels"], "edges": p["edges"]}) != p["canonical"]:
            raise error("a stored canonical serialization does not match its graph")
    # Pass N (E-rc25-38): the concepts, patterns and identity fields as the binding gives them back (FromJson copies
    # them from the file), so that the package's identity check of the loaded set is observable in stand-in runs
    u = j["universe"]
    return {"concepts": [dict(c, support=len(c["extent"])) for c in sci["concepts"]],
            "patterns": [dict(p) for p in sci["patterns"]], "sgp_arcs": [list(a) for a in sci["sgp_arcs"]],
            "stable_poset_covers": [], "object_ids": list(u["object_stable_ids"]),
            "object_id_method": u["object_id_method"], "object_universe_id": u["object_universe_id"],
            "universe_declaration": decl, "has_intents": sci["has_intents"]}
