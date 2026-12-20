# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Graph input — the public boundary of SGP Miner.

The miner consumes **already-constructed labelled graphs**. It knows nothing about where they came from: whether
molecules, program dependency graphs, semantic graphs or anything else. Labels are opaque strings to the engine.

Two serialisations of the same accepted graph contract are supported. Both are converted to one internal
representation before mining, so the choice of file format cannot change a scientific result.

**A. JSON** (recommended)

    {"graphs": [
        {"id": "g1",
         "vertex_labels": ["C", "N", "O"],
         "edges": [[0, 1, "single"], [1, 2, "double"]]}
    ]}

**B. t/v/e text format (`.tve`)** — the engine's native format, read by `sgpminer.read_graph_file()`

    t # 0
    v 0 0
    v 1 1
    e 0 1 0

**The difference that matters: object identity.** JSON carries an explicit `id` per graph, so extents come back
as the identifiers you supplied. `.tve` has no identifier field — graphs are known only by position, so extents
come back as `graph_0`, `graph_1`, … in file order. If you need meaningful extents, use JSON or keep your own
index. This is a property of the `.tve` format, not a limitation added here.

Optional per-graph `metadata` is accepted and ignored: it **never** reaches the engine and is not copied to any output
file, so it cannot affect mining. A producer may keep a source identifier or a provenance note there for its own use.
"""

from __future__ import annotations

import hashlib
import io
import json
import numbers
import os
from typing import Any, Dict, List, Optional, Tuple

GRAPH_CONTRACT_VERSION = "sgp-graph-input-1"


class GraphInputError(ValueError):
    """The input does not satisfy the graph contract. Raised before mining starts."""


def _fail(msg: str, where: str = "") -> None:
    raise GraphInputError(f"{msg}{(' — ' + where) if where else ''}")


def _validate_graph(g: Any, position: int, seen_ids: set) -> Dict[str, Any]:
    where = f"graph at position {position}"
    if not isinstance(g, dict):
        _fail(f"each graph must be an object, got {type(g).__name__}", where)

    gid = g.get("id", g.get("object_id"))
    if gid is None:
        _fail("each graph needs an 'id'", where)
    gid = str(gid)
    if gid in seen_ids:
        _fail(f"duplicate graph id {gid!r}: identifiers must be unique, because extents are reported by id",
              where)
    seen_ids.add(gid)

    labels = g.get("vertex_labels")
    if not isinstance(labels, list) or not labels:
        _fail("'vertex_labels' must be a non-empty list", f"graph {gid}")
    labels = [str(x) for x in labels]
    n = len(labels)

    raw_edges = g.get("edges", [])
    if not isinstance(raw_edges, list):
        _fail("'edges' must be a list", f"graph {gid}")

    edges: List[Tuple[int, int, str]] = []
    seen_pairs = set()
    for e in raw_edges:
        if isinstance(e, dict):
            try:
                a, b, lab = e["source"], e["target"], e.get("label", "")
            except KeyError:
                _fail("an edge object needs 'source' and 'target'", f"graph {gid}")
        elif isinstance(e, (list, tuple)) and len(e) == 3:
            a, b, lab = e
        else:
            _fail(f"each edge must be [source, target, label] or an object, got {e!r}", f"graph {gid}")
        given = (a, b)
        try:
            a, b = int(a), int(b)
        except (TypeError, ValueError):
            _fail(f"edge endpoints must be integers, got {a!r}, {b!r}", f"graph {gid}")
        if any(isinstance(x, numbers.Number) and int(x) != x for x in given):     # int() would cut it silently
            _fail("an edge endpoint is not a whole number", f"graph {gid}")
        if not (0 <= a < n and 0 <= b < n):
            _fail(f"edge ({a}, {b}) refers to a vertex outside 0..{n - 1}", f"graph {gid}")
        if a == b:
            _fail(f"self-loop at vertex {a}: the accepted graph contract is simple and undirected",
                  f"graph {gid}")
        key = (min(a, b), max(a, b))
        if key in seen_pairs:
            _fail(f"duplicate edge between {key[0]} and {key[1]}: the contract is a SIMPLE graph. Encode bond "
                  "order or multiplicity in the edge LABEL, never as a second edge", f"graph {gid}")
        seen_pairs.add(key)
        edges.append((a, b, str(lab)))

    out = {"vertex_labels": labels, "edges": edges, "object_id": gid}
    if isinstance(g.get("metadata"), dict):
        out["_metadata"] = g["metadata"]      # carried through; never passed to the engine
    return out


_FILE_KEYS = ("graphs", "metadata")
_GRAPH_KEYS = ("id", "object_id", "vertex_labels", "edges", "metadata")
_EDGE_KEYS = ("source", "target", "label")


def _object_hook(repeated: Dict[int, Tuple[dict, str]]):
    """Build each JSON object as usual, and note the ones that repeat a key.

    Nothing is refused here: this hook cannot tell whether an object is inside `metadata`. Each noted object is kept
    in `repeated`, so its id() stays valid.
    """
    def build(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            seen = set()
            for key, _ in pairs:
                if key in seen:
                    repeated[id(obj)] = (obj, key)
                    break
                seen.add(key)
        return obj
    return build


def _refuse_repeated_key(obj: dict, repeated: Dict[int, Tuple[dict, str]], known: Tuple[str, ...], where: str) -> None:
    if id(obj) in repeated:
        key = repeated[id(obj)][1]
        _fail(f"the key '{key}' appears more than once" if key in known else "a key appears more than once", where)


def _refuse_unknown_key(obj: dict, known: Tuple[str, ...], where: str) -> None:
    for key in obj:
        if key not in known:
            _fail("a key is not allowed here; the allowed keys are " + ", ".join(f"'{k}'" for k in known), where)


def _has_repeated_key(value: Any, repeated: Dict[int, Tuple[dict, str]]) -> bool:
    """True if `value` is, or contains, an object that repeats a key.

    This uses a to-do list, not recursion. It visits each item of the parsed value at most once.
    """
    if type(value) is not dict and type(value) is not list:
        return False
    todo = [value]
    while todo:
        item = todo.pop()
        if type(item) is dict:
            if id(item) in repeated:
                return True
            todo.extend(item.values())
        elif type(item) is list:
            todo.extend(item)
    return False


def _refuse_repeated_key_in_used_values(g: dict, edges: list, where: str, repeated: Dict[int, Tuple[dict, str]]) -> None:
    """Check only the values that `_validate_graph` uses as the identifier and the labels."""
    if _has_repeated_key(g["id"] if "id" in g else g.get("object_id"), repeated):
        _fail("a key appears more than once in the graph identifier", where)
    labels = g.get("vertex_labels")
    if type(labels) is list:
        for k, label in enumerate(labels):
            if _has_repeated_key(label, repeated):
                _fail("a key appears more than once in a vertex label", f"{where}, vertex label at position {k}")
    for k, e in enumerate(edges):
        label = None
        if type(e) is list:
            label = e[2]                  # a list edge with another number of items has already been refused
        elif type(e) is dict and "source" in e and "target" in e:
            label = e.get("label")
        if _has_repeated_key(label, repeated):
            _fail("a key appears more than once in an edge label", f"{where}, edge at position {k}")


def _check_json_graph(g: Any, position: int, repeated: Dict[int, Tuple[dict, str]]) -> None:
    """Checks for JSON files only. A malformed graph or edge skipped here is refused by `_validate_graph`, called next."""
    where = f"graph at position {position}"
    if type(g) is not dict:
        return
    _refuse_repeated_key(g, repeated, _GRAPH_KEYS, where)
    _refuse_unknown_key(g, _GRAPH_KEYS, where)
    # An omitted "edges" key cannot be told apart from a graph that really has no edges.
    edges = g.get("edges")
    if type(edges) is not list:
        edges = []
    for j, e in enumerate(edges):
        if type(e) is dict:
            at = f"{where}, edge at position {j}"
            _refuse_repeated_key(e, repeated, _EDGE_KEYS, at)
            _refuse_unknown_key(e, _EDGE_KEYS, at)
            if "source" not in e or "target" not in e:
                continue
            a, b = e["source"], e["target"]
        elif type(e) is list:
            if len(e) != 3:
                at = f"{where}, edge at position {j}"
                _fail("a list edge must have exactly three items: [source, target, label]", at)
            a, b = e[0], e[1]
        else:
            continue
        if type(a) is not int or type(b) is not int:
            _fail("edge endpoints must be integers: the "
                  + ("source" if type(a) is not int else "target") + " is not a whole JSON number",
                  f"{where}, edge at position {j}")
    if repeated:
        _refuse_repeated_key_in_used_values(g, edges, where, repeated)


def read_json(path: str) -> Dict[str, Any]:
    return _read_json(path)[0]


def _read_json(path: str) -> Tuple[Dict[str, Any], bytes]:
    """(the population, the exact bytes it was parsed from). The file is read once; the text is decoded and its line
    ends translated exactly as reading it in text mode does."""
    repeated: Dict[int, Tuple[dict, str]] = {}
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except (OSError, ValueError):
        raise GraphInputError("cannot open or read the JSON input file") from None
    try:
        doc = json.load(io.TextIOWrapper(io.BytesIO(data), encoding="utf-8"), object_pairs_hook=_object_hook(repeated))
    except json.JSONDecodeError as exc:
        raise GraphInputError(f"{os.path.basename(path)} is not valid JSON: {exc}") from exc
    except UnicodeDecodeError:
        raise GraphInputError("the JSON input file is not valid UTF-8") from None
    except OSError:
        raise GraphInputError("cannot open or read the JSON input file") from None

    # Other top-level keys are ignored. Unknown graph and edge keys are refused.
    if type(doc) is dict:
        _refuse_repeated_key(doc, repeated, _FILE_KEYS, "top level of the file")
    graphs = doc.get("graphs") if isinstance(doc, dict) else doc
    if not isinstance(graphs, list):
        _fail("expected a 'graphs' list, or a top-level list of graphs")
    if not graphs:
        _fail("the graph population is empty: there is nothing to mine")

    seen: set = set()
    validated = []
    for i, g in enumerate(graphs):
        _check_json_graph(g, i, repeated)
        validated.append(_validate_graph(g, i, seen))
    return {
        "graphs": validated,
        "format": "json",
        "graph_contract_version": GRAPH_CONTRACT_VERSION,
        "object_identity": "explicit ids supplied in the file",
        "dataset_metadata": doc.get("metadata") if isinstance(doc, dict) else None,
    }, data


def read_tve(path: str) -> Dict[str, Any]:
    """Read the engine-native t/v/e format via the engine's own reader.

    The engine's own reader is used rather than a reimplementation, so the records are read exactly as the accepted
    engine reads them. The refusal of a graph with no vertices is this reader's own check, not the engine reader's.
    """
    return _read_tve(path)[0]


def _read_tve(path: str) -> Tuple[Dict[str, Any], bytes]:
    """(the population, and the exact bytes the engine's reader parsed). A path that is not text or holds a NUL goes to
    the engine's reader unchanged, which refuses it (its path argument is text without a NUL)."""
    import sgpminer
    data = None
    try:
        if not isinstance(path, str) or "\x00" in path:
            raw = sgpminer.read_graph_file(path)
        else:
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
            except (OSError, ValueError):
                raise sgpminer.Error("cannot open " + path) from None
            raw = sgpminer._read_tve_bytes(data)       # the package's one reader of bytes (count check, private copy)
    except Exception as exc:
        raise GraphInputError(f"{os.path.basename(path)} could not be read as a t/v/e (.tve) file: {exc}") from exc
    if not raw:
        _fail("the graph population is empty: there is nothing to mine")
    for i, g in enumerate(raw):
        if not g["vertex_labels"]:
            _fail("a graph has no vertices; every graph needs at least one vertex", f"graph at position {i}")

    graphs = []
    for i, g in enumerate(raw):
        graphs.append({
            "vertex_labels": [str(x) for x in g["vertex_labels"]],
            "edges": [(int(a), int(b), str(lab)) for a, b, lab in g["edges"]],
            "object_id": f"graph_{i}",          # .tve has no identifier field
        })
    return {
        "graphs": graphs,
        "format": "tve",
        "graph_contract_version": GRAPH_CONTRACT_VERSION,
        "object_identity": ("positional: .tve carries no graph identifier, so extents are reported as "
                            "graph_0, graph_1, … in file order. Use JSON if meaningful extents are needed."),
        "dataset_metadata": None,
    }, data


def read_graphs(path: str, fmt: Optional[str] = None) -> Dict[str, Any]:
    """Read a graph population, choosing the reader by extension unless `fmt` says otherwise."""
    if not os.path.exists(path):
        raise GraphInputError(f"input file not found: {path}")
    chosen = fmt or ("tve" if path.endswith((".tve", ".txt")) else "json")
    result, data = _read_tve(path) if chosen == "tve" else _read_json(path)
    result["input_file"] = os.path.basename(path)
    # the digest of exactly the bytes that were parsed (the file is not read again)
    result["input_sha256"] = hashlib.sha256(data).hexdigest()
    result["population_size"] = len(result["graphs"])
    return result


def engine_graphs(population: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Strip to exactly what the engine consumes: labels, edges, object_id. Nothing else reaches it."""
    return [{"vertex_labels": g["vertex_labels"], "edges": g["edges"], "object_id": g["object_id"]}
            for g in population["graphs"]]


def population_identity(population: Dict[str, Any]) -> str:
    """A content hash of the graph population, independent of file format.

    The hash is taken over an ordered representation: the graphs in their given order, and for each graph its vertex
    labels in vertex order (so its vertex numbering) and its edge rows sorted, each row keeping its endpoint order.
    Object identifiers and other metadata are not part of it. Two files in different serialisations describing the
    same graphs in the same order and vertex numbering, with each edge's two endpoints written in the same order,
    produce the same identity — which is what makes the JSON/.tve equivalence test meaningful; the same graphs written
    with an edge's endpoints reversed get a different identity. The identity is sensitive only to changes that alter
    this ordered representation. Another graph order or other vertex numbering alters it in general, but not always:
    swapping two graphs that have the same vertex labels and edge rows, or renumbering vertices that have the same
    label so that the sorted edge rows come out the same, leaves the representation and so the identity unchanged.
    Equal identities therefore show equal ordered representations, not the same graph order or vertex numbering
    (docs/MANUAL.md §8, the population identity entry).
    """
    blob = json.dumps([[g["vertex_labels"], sorted(map(list, g["edges"]))] for g in population["graphs"]],
                      sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()
