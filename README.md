# SGP-Miner v1.0

> **Version 1.0.0.** `engine/prebuilt/sgpminer/` holds the bundled build of the engine and `engine/BUNDLED_ENGINE.sha256`
> its expected SHA-256, so the command uses the bundled engine by default (recorded as `matched`) and refuses it if
> the engine file or the digest file differs. The bundled engine is the designated release engine of version 1.0.0 (decided on 4 December 2026);
> `matched` records only that the file has the expected SHA-256. To run a copy of the engine instead,
> copy `engine/prebuilt/sgpminer/` into a separate folder and name that folder with `SGP_MINER_ENGINE_DIR`
> (recorded as `matched` if its SHA-256 equals the authorised one, otherwise `not matched to an authorised engine`).


Mines **Δ-stable graph patterns** over a population of labelled graphs: which
substructures are shared by which groups of graphs, retained when that grouping is stable,
together with the partial order among them.

**One standalone product.** Domain-independent and dataset-independent — no chemistry, no
molecular software, no third-party Python package, no network access. It works on any
labelled graphs.

**Three settings are chosen independently:** whether single-vertex patterns are mined, which graphs support is
counted over, and what happens at an equal-Δ tie at the pattern cap. By default, single-vertex patterns are included,
support is counted over the objects, and such a tie stops the run. The options are `--include-single-vertex`,
`--support-universe` and `--tie-rule`; Python uses the same names with underscores. See `docs/MANUAL.md` §3.

**RAM-optimized.** Results are written by a memory-saving serializer (it builds no JSON tree of the
document and passes the text on in chunks of about 1 MiB; it holds one plain copy of the result's
containers, see `docs/RAM_OPTIMIZATION.md`) that is
byte-equivalent to the engine's own across the package's equivalence suite (which does not cover
an explicit `object_universe`). The mining engine is unchanged.

**Needs CPython 3.12 exactly** for the prebuilt engine, or rebuild from `engine/source`.

## Start here

```
./RUN_ME.sh
```

No arguments. It verifies the package on your machine and prints `VERIFIED` only if every
mandatory check passes. Its test check runs the default test set listed in `tests/run_tests.py`, against the bundled
engine: the tests the developer ran in the qualification of version 1.0 plus the modules added after it, so it is not
the qualification's own set (`docs/MANUAL.md` §1). No other test is run. The full output goes to
`verification_output.log` in a new temporary folder, not into the package folder. Then (the output folder must be new):

```
bin/sgp-miner --input tests/data/generic_40.json --min-support 3 --delta 2 --output results
```

| | |
|---|---|
| `docs/MANUAL.md` | start here — install, first run, the three mining settings, the other settings |
| `docs/MANUAL.md` §8 | operating scope and limitations: what SGP-Miner checks, what it relies on you to do, and how |
| `docs/CONVENTIONS.md` | the three mining settings |
| `docs/INPUT.md`, `docs/OUTPUTS.md` | the input contract and every output file |
| `docs/PYTHON_API.md` | the supported Python API |
| `docs/RAM_OPTIMIZATION.md` | the memory work: method, figures, and limits |
| `VERSION.md` | version, composition and requirements |
| `docs/ATTRIBUTION.md` | whose scientific ideas this implements |

## Supported interfaces

This version supports the `sgp-miner` command and the Python package (`docs/MANUAL.md` §5, `docs/PYTHON_API.md`). The
C++ header and source in `engine/source/` are provided only to build the engine. **The C++ API is not a supported
interface**, and the Python input checks described in `docs/MANUAL.md` don't apply to programs that call it directly.

## This package

`sgp-miner`'s **defaults** are Scientific: single-vertex patterns are included, support is counted over the objects, and an equal-Δ tie at the pattern cap stops the run. Each is configurable (`--include-single-vertex`, `--support-universe`, `--tie-rule`; `docs/CLI_REFERENCE.md`).

Verify the package on your machine — one command, no arguments:

```
./RUN_ME.sh
```

Then mine something. Each run needs a new output folder, so this one has another name:

```
bin/sgp-miner --input tests/data/generic_40.json --min-support 3 --delta 2 --output results2
```

To write results with the engine's own serializer instead of the memory-saving one:

```
SGP_MINER_SERIALIZER=engine bin/sgp-miner --input ... --output results_engine
```

Each output folder then holds `patterns.json` (stable patterns), `arcs.json` (their covering relation), `graph_patterns.json`
(the graph patterns examined) and `run_record.json` (what was asked, the settings recorded for the run (not verified),
the SHA-256 of the engine file found at the loaded module's path before mining, and the SHA-256 of
each other file, except an interchange file written by the engine's own serializer).

## Documentation

| | |
|---|---|
| `INSTALL.md` | installation: bundled engine, or building the engine from source |
| `docs/CONVENTIONS.md` | the three mining settings; requested versus effective settings |
| `docs/INPUT.md` | the graph input contract, JSON and `.tve`, objects and identifiers |
| `docs/SUPPORT.md` | support (absolute, percentage), Δ threshold, pattern cap, ties |
| `docs/OUTPUTS.md` | every output file, including the partial order and the optional exports |
| `docs/RUN_RECORD.md` | every field of the run record |
| `docs/CLI_REFERENCE.md` | options and exit codes |
| `docs/PYTHON_API.md` | the two supported Python queries |
| `docs/PIPELINE_COMPONENT.md` | using the package as a replaceable mining stage |
| `docs/EXAMPLE.md` | a worked example on the bundled generic data |
| `docs/ATTRIBUTION.md` | the scientific works this software builds on |
| `docs/DISCLAIMER.md` | disclaimer of warranty, liability, responsibility, compatibility and support |

## Scientific foundations

The mathematical and scientific foundations of SGP-Miner, together with scientific references and acknowledgements, are described in `docs/ATTRIBUTION.md`.

## Disclaimer

See `docs/DISCLAIMER.md` for the disclaimer of warranty, liability, responsibility, compatibility and support.

## Licence

Copyright © 2026 Dr. Eric George Parakal

Licensed under the Apache License, Version 2.0 (the "License"); you may not use this software except in compliance
with the License. A copy of the License is in `LICENSE`; see also `NOTICE`. Unless required by applicable law or agreed
to in writing, software distributed under the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR
CONDITIONS OF ANY KIND, either express or implied. See the License for the specific language governing permissions and
limitations under the License.

The licence covers all project-authored material distributed as SGP Miner and owned by Dr. Eric George
Parakal, including the command-line tool, the Python API, the engine source and the corresponding prebuilt engine, the
project tests, the project documentation and the project-owned synthetic fixtures. It does not assert ownership of the
Apache License text, of the scientific works cited in `docs/ATTRIBUTION.md`, or of any third-party material.
