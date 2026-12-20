# SGP-Miner — version and composition

**SGP-Miner, version 1.0.0** — standalone, domain-independent, RAM-optimized.

Copyright © 2026 Dr. Eric George Parakal.
Software developer: Dr. Eric George Parakal.

## What this is

One self-contained graph-pattern miner. It mines Δ-stable patterns over any population of
labelled graphs. It has **no domain dependency of any kind** — no chemistry, no molecular
software, no third-party Python package, no network access — and it is not specialised to
any dataset or research project.

Three mining settings are chosen independently:

| Setting | Default | Other value |
|---|---|---|
| single-vertex patterns | **included** | excluded |
| support counted over | the object universe | all input graphs |
| equal-Δ ties at the pattern cap | fail the run | tied patterns evicted |

Use `--include-single-vertex`, `--support-universe` and `--tie-rule` on the command line, or
`include_single_vertex`, `support_universe` and `tie_rule` through the Python API. See
`docs/CONVENTIONS.md` and `docs/MANUAL.md`.

## Composition

| | |
|---|---|
| mining engine | `SGP-Miner O10 (library boundary v1)` (the engine's recorded version string) |
| engine source | included under `engine/source`, for rebuilding against another interpreter |
| Python API | `sgp-miner-api-2` — graph queries, mining, result saving |
| serializer | memory-saving (no JSON tree of the document; text passed on in chunks of about 1 MiB; one copy of the result's containers, see `docs/RAM_OPTIMIZATION.md`), byte-equivalent to the engine's own across the equivalence suite; explicit `object_universe` lists are compared in the native tests |

The engine's Python binding is described in `CHANGELOG.md`; the bundled engine is built for this version.
Interchange files use format 1.0. The run record and the frequent-pattern export record their own versions (see
`CHANGELOG.md`).

## Requirements

- Linux x86-64.
- **CPython 3.12 exactly**, for the prebuilt engine. Under any other version the import
  fails with `ModuleNotFoundError: No module named 'sgpminer._sgpminer'`. To use another
  interpreter, rebuild from `engine/source` — see `INSTALL.md`.
- Nothing else.

## Verifying

```
./RUN_ME.sh
```

No arguments. Four mandatory checks — interpreter, engine import, file integrity against
`PACKAGE_MANIFEST.sha256`, and the default test set (the set used after the qualification of version 1.0: the tests run
in the developer's qualification on the reference machine plus the modules added after it; see `docs/MANUAL.md` §1) — then the memory measurement, which is
reported separately. `VERIFIED` is printed only if every mandatory check passes and the
benchmark completes.

What the tests do and do not establish is set out in `docs/RAM_OPTIMIZATION.md` under
*Limits*. Read it once before using the package for scientific work.
