# python/ — SGP-Miner Python interface (minimal binding)

A thin interface to the SGP-Miner C++ engine. **No mining logic is in Python:** `mine()` converts Python data to the
C++ API types, runs the C++ engine with the GIL released, and converts the result back. In v1.0 the C++ API is used only to
build the package; it is not a supported interface. The supported interfaces are the Python package and the command.

- `src/_sgpminer.cpp`: CPython extension written directly against the Python C API. No third-party binding tool is used.
- `sgpminer/__init__.py`: pure-Python package with `Miner`, `mine`, `read_graph_file`,
  `pattern_id`, `canonical_serialization`, `label_scheme_token`, `Error`, `TieUnresolvedError` and `RAW_LABEL_SCHEME`.
- `tests/test_sgpminer.py`: checks mining results for two sets of settings, and graph-pattern IDs,
  against the same golden references as the C++ suite; also ID invariance, errors, label schemes, and release of the GIL.

Build: part of the normal CMake build (needs Python 3 development headers). The module is placed in `<build>/python/sgpminer`.

```python
import sgpminer
graphs = sgpminer.read_graph_file("graphs.tve")
res = sgpminer.Miner(objects=len(graphs)).mine(graphs)
res["patterns"][0]      # {'extent': [...], 'support': ..., 'delta': ...}
res["graph_patterns"][0]["id"]                       # 'SGP1.raw.…'
```
