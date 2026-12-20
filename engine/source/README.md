# StableGraph Engine (the SGP-Miner C++ engine)

This directory holds the C++ source of the SGP-Miner mining engine and its Python binding.

The engine is designed and implemented as part of this project and builds only this project's own source. The
scientific works it builds on are credited in `docs/ATTRIBUTION.md` at the package root.

## Layout

- `api/` — the C++ API (`include/sgpminer/sgpminer.hpp`, `fca.hpp`) and its implementation. In v1.0 the C++ API is used only to
  build the package; it is not a supported interface. The supported interfaces are the Python package and the command.
- `core/` — domain-neutral search core: SearchDriver, Extent / ExtentAlgebra, PatternCache, pruning policies, ports.
- `backends/track_a/` — the graph-pattern enumeration backend (canonicalizer, canonical-parent rule, enumerator, loaders).
- `measures/delta_measure/` — the exact integer Δ-measure.
- `python/` — the CPython extension module and the `sgpminer` package sources.
- `apps/` — the command-line runner.
- `tests/` — unit, integration and golden-result tests (synthetic fixtures only).
- `config/`, `export/`, `examples/` — reserved directories; see their READMEs.

## Building

```
mkdir build && cd build
cmake ..
cmake --build . --target _sgpminer
```

The C++ tests (`ctest`) are developer tests; they were not run in the qualification of SGP-Miner 1.0.0.

A C++20 compiler and CMake are required; the Python module additionally needs the Python 3 development headers.
