# Python API (`sgp-miner-api-2`)

`lib/sgp_miner_api.py` offers two generic graph queries, described here, and mining and
result saving (`mine`, `save_result`, `SERIALIZER`; see its docstrings). The `sgpminer` Python package is also
supported: mining, saving and loading results (`load_result`) and the FCA layer, as described in `docs/MANUAL.md`
section 5. Saving a result, its intents and its concept sets check the run's graphs and settings ("Reusing a run" there). Names starting with an underscore, the rest of `lib/`, and the C++ API are not supported interfaces. The command-line runner `stablegraph_run` that a source build can produce, and the
compiled module `sgpminer._sgpminer`, are not supported interfaces either.

```python
import sys
sys.path[:0] = ["<package>/engine/prebuilt",      # or the directory given as SGP_MINER_ENGINE_DIR
                "<package>/lib"]
import sgp_miner_api as api
```

## Graphs

Patterns and hosts are simple undirected graphs (see the graph contract in `INPUT.md`), given as
`{"vertex_labels": [...], "edges": [[source, target, label], ...]}`; the keys `id`, `metadata`, `object_id`,
`vertex_sources` and `vertex_attributes` are allowed and `id`/`metadata` are not read; any other key is refused (rc25,
E-rc25-01). `True`/`False` is refused as an edge endpoint (rc25, E-rc25-02). List, tuple and dict subclasses are read by
their stored items.
**The JSON file reader applies stricter endpoint and key checks than these graph queries.** The JSON rules in
`INPUT.md` for endpoints, allowed keys and repeated keys do not apply to patterns and hosts.
Invalid graphs raise `api.GraphContractError` (a `ValueError`) before the engine is called.

## Semantics

A pattern **occurs** in a host under a map from pattern vertices to host vertices that is

* **injective**: distinct pattern vertices go to distinct host vertices;
* **label-preserving**: each pattern vertex goes to a host vertex with the same label;
* **edge-preserving**: every pattern edge goes to a host edge with the same edge label;
* **not induced**: the host may have further edges between the mapped vertices.

## `contains_pattern(pattern, host) -> bool`

`True` if the pattern occurs at least once in the host.

## `find_occurrences(pattern, host, limit=None) -> list[list[int]]`

Every occurrence, as a list of host vertices indexed by the pattern's vertex numbering (`mapping[i]` is the host vertex
matched by pattern vertex `i`). Every distinct map is returned, so a pattern with symmetries gives one mapping per
automorphic image: a two-vertex pattern with equal labels on one matching host edge gives two mappings. With
`limit=None` the number of mappings is the pattern's occurrence count in that host. `limit` must be `None` or a
positive integer; the search stops after that many. **The order of the mappings is not guaranteed.**

## Errors

| Exception | When |
|---|---|
| `api.GraphContractError` (`ValueError`) | the pattern or the host violates the graph contract |
| `ValueError` | `limit` is not `None` or a positive integer |
| `api.QueryError` (`RuntimeError`) | the engine failed on valid graphs (its message is included) |

## Example

```python
path = {"vertex_labels": ["C", "C", "C"], "edges": [[0, 1, "s"], [1, 2, "s"]]}
ring = {"vertex_labels": ["C", "C", "C"], "edges": [[0, 1, "s"], [1, 2, "s"], [0, 2, "s"]]}
api.contains_pattern(path, ring)          # True: not induced
len(api.find_occurrences(path, ring))     # 6
api.contains_pattern(ring, path)          # False
```
