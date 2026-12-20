# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""SGP Miner — supported public Python API of this module (API version `sgp-miner-api-2`).

Public here: two generic graph queries, mining and result saving. The `sgpminer` Python package's documented functions
(mining, saving and loading results, the FCA layer) are supported as described in `docs/MANUAL.md`; names starting
with an underscore are internal. The C++ API is not supported; its header is used only to build the package.

Graphs — patterns and hosts alike — are simple undirected graphs in the form below. The JSON file reader applies
stricter endpoint and key checks than these graph queries (see `docs/PYTHON_API.md`):

    {"vertex_labels": ["C", "N", "O"],          # non-empty list; labels are opaque strings (non-strings are str()-ed)
     "edges": [[0, 1, "single"], [1, 2, "double"]]}   # [source, target, label]; simple undirected graph

Rules enforced before the engine is called: at least one vertex; endpoints are integers in range, never True or False
(E-rc25-02); no self-loops; at most one edge per vertex pair (encode multiplicity in the edge label); every key is one
of the graph keys ("vertex_labels", "vertex_attributes", "vertex_sources", "edges", "object_id", "id", "metadata"): the
keys other than "vertex_labels" and "edges" are accepted and not used, any other key is refused (E-rc25-01(c)); every
text can be written as UTF-8 (E-rc25-01(b)). A violation raises `GraphContractError` (a `ValueError`), naming the graph
("pattern" or "host").

Semantics (the engine's Graph Contract v1; not induced):
  A pattern occurs in a host under an injective map from pattern vertices to host vertices that preserves vertex
  labels and maps every pattern edge to a host edge with the same label. Host edges between mapped vertices that the
  pattern does not have are allowed (subgraph isomorphism, NOT induced subgraph isomorphism).

Mining and result saving are public as of `sgp-miner-api-2`:

    `mine(graphs, **config)` passes its arguments to the engine's miner and returns its result.
    `save_result(result, graphs, path, **config)` writes the interchange document using
    the RAM-efficient serializer, which is byte-equivalent to the engine's own across the
    package's equivalence suite (explicit object universes are compared in its native tests).

`save_result` here is the SAME serializer the command-line tool uses, so a Python caller
and the CLI get identical behaviour and identical memory characteristics. `SERIALIZER`
names which one is active. Set `SGP_MINER_SERIALIZER=engine` to use the engine's own
serializer instead; see `docs/RAM_OPTIMIZATION.md`.

The mining settings are chosen separately, with the names, values and defaults of `sgpminer.mine`.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from graph_input import GraphInputError, _validate_graph
import result_writer
from result_writer import _exact_names

API_VERSION = "sgp-miner-api-2"
__all__ = ["API_VERSION", "GraphContractError", "QueryError", "contains_pattern", "find_occurrences",
           "mine", "save_result", "SERIALIZER"]

GraphContractError = GraphInputError   # public name; raised when a pattern or host violates the graph contract


class QueryError(RuntimeError):
    """The engine could not answer a query about valid graphs (the engine's own message is included)."""


def _shape(g: Any, role: str) -> Dict[str, Any]:
    """The graph queries' own rules (as v1.5); nothing is imported before they refuse a graph."""
    if not isinstance(g, dict):
        raise GraphContractError(f"the {role} must be an object with 'vertex_labels' and 'edges', got {type(g).__name__}")
    return _validate_graph({**g, "id": role}, 0, set())


def _graph(g: Any, role: str, v: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """One graph: the queries' own rules (`v`: their result, when already checked), then the registered graph rules
    of the engine package on the graph as given (E-rc25-01(b)(c), E-rc25-02), each refusal a GraphContractError."""
    v = _shape(g, role) if v is None else v
    rules = _engine()._r                              # the registered graph rules, on the graph as given (one copy)
    edges = g.get("edges", [])                        # _validate_graph has checked: a list of 3-item or object edges
    try:
        rules.graph_keys(g, role)                     # R16 (E-rc25-01(c))
        for e in edges:                               # an endpoint is never True or False (E-rc25-02)
            for x in ((e.get("source"), e.get("target")) if isinstance(e, dict) else e[:2]):
                rules.stored_whole(x, f"{role}: an edge endpoint")
        rules.graph_text(g, role)                     # R18 (E-rc25-01(b)) on the texts as given ...
        rules.utf8("".join(v["vertex_labels"]) + "".join(label for _a, _b, label in v["edges"]), f"{role} label")
    except rules.Refusal as exc:                      # ... and as passed on (str()-ed labels, tuple and object edges)
        raise GraphContractError(f"{exc} \u2014 the {role}") from None
    return {"vertex_labels": v["vertex_labels"], "edges": v["edges"]}


def _graphs(pattern: Any, host: Any) -> List[Dict[str, Any]]:
    """The pattern and the host: both by the queries' own rules first, then both by the registered graph rules."""
    shaped = [(g, role, _shape(g, role)) for g, role in ((pattern, "pattern"), (host, "host"))]
    return [_graph(g, role, v) for g, role, v in shaped]


def _engine():
    import sgpminer
    return sgpminer


@_exact_names
def contains_pattern(pattern: Dict[str, Any], host: Dict[str, Any]) -> bool:
    """True if `pattern` occurs at least once in `host` (injective, label-preserving, not induced).

    Raises GraphContractError for an invalid pattern or host, QueryError if the engine fails.
    """
    p, h = _graphs(pattern, host)
    try:
        return bool(_engine().contains_pattern(p, h))
    except Exception as exc:                                     # never leak engine exception types
        raise QueryError(f"contains_pattern failed: {type(exc).__name__}: {exc}") from exc


@_exact_names
def find_occurrences(pattern: Dict[str, Any], host: Dict[str, Any], limit: Optional[int] = None) -> List[List[int]]:
    """Every occurrence of `pattern` in `host`, as host-vertex lists indexed by the pattern's own vertex numbering.

    `mapping[i]` is the host vertex matched by pattern vertex i. Every distinct injective map is returned, so a
    pattern with symmetries yields one mapping per automorphic image (a two-vertex pattern with equal labels matched
    to one host edge gives two mappings). The number of mappings with `limit=None` is the pattern's occurrence count
    in that host. `limit`: None for all, or a positive integer to stop after that many. The order of the mappings is
    the engine's and is not part of this contract.

    Raises GraphContractError for an invalid pattern or host, ValueError for an invalid `limit`, QueryError if the
    engine fails.
    """
    if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or int(limit) < 1):
        raise ValueError("limit must be None or a positive integer")     # fixed text: no caller code formats it
    p, h = _graphs(pattern, host)
    try:
        found = _engine().find_occurrences(p, h, 0 if limit is None else int(limit))
    except Exception as exc:
        raise QueryError(f"find_occurrences failed: {type(exc).__name__}: {exc}") from exc
    return [[int(v) for v in mapping] for mapping, _sources in found]


# --------------------------------------------------------------------------------------
# Mining and result saving (public as of sgp-miner-api-2)
# --------------------------------------------------------------------------------------

SERIALIZER = result_writer.SELECTED
"""Which serializer `save_result` uses: "streaming" (RAM-efficient, the default) or
"engine" (the engine's own). Chosen by the SGP_MINER_SERIALIZER environment variable."""


@_exact_names
def mine(graphs: List[Dict[str, Any]], **config: Any) -> Dict[str, Any]:
    """Mine Delta-stable patterns: passes its arguments to the engine's `mine` and returns its result.

    The settings, with their names, values and defaults, are those of `sgpminer.mine`.

    result["record"]["effective_config"] shows the settings the engine used. Saving compares the settings it is given with
    it, and the graphs with result["record"]["input_graphs_sha256"]; saved files contain neither. It follows the engine's own result writer; the RAM-efficient
    one, which `save_result` here uses by default, can record other values or refuse. See `sgpminer.mine` and
    docs/MANUAL.md.
    """
    import sgpminer
    return sgpminer.mine(graphs, **config)


@_exact_names
def save_result(result: Dict[str, Any], graphs: List[Dict[str, Any]], path: str,
                label_scheme: Optional[Dict[str, Any]] = None, **config: Any) -> str:
    """Write `result` to `path` as an interchange document. Returns the serializer used.

    Uses the RAM-efficient serializer by default -- the same one the command-line tool
    uses -- which is byte-equivalent to the engine's `sgpminer.save_result` across the
    package's equivalence suite, with two sets of mining settings and with either object
    identity scheme.

    `config` must be the run's own configuration. `label_scheme` defaults to the raw label
    scheme (a fixed private value; the exported `sgpminer.RAW_LABEL_SCHEME` is not read).
    """
    import sgpminer
    if label_scheme is not None:                      # passed only when given; absent or None means the raw scheme,
        config["label_scheme"] = label_scheme         # resolved by the save request (never the exported constant)
    return result_writer._save_result(sgpminer, result, graphs, path, **config)   # converted once, by the save request
