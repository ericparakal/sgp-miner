# SGP-Miner

SGP-Miner is a standalone, domain-independent scientific software instrument for frequent graph-pattern mining and Formal Concept Analysis. It combines a C++ computational engine with Python and command-line interfaces to discover recurring graph structures, identify Δ-stable formal concepts and characterize their partial order.

Version 1.0.0 · Licence: Apache-2.0 · Author: Eric George Parakal

> The authoritative release is the file `SGP-Miner-1.0.0.zip` attached to the GitHub release, with SHA-256
> `85f11b5c647e2c747574d19a9d887f8a369d350bcc4c1f48ae83cc440469533b`. The files in this repository are the contents of that ZIP, unchanged, plus the repository-level files `CITATION.cff`, `SECURITY.md` and this page (`.github/README.md`). The package's own `README.md` (in the repository root) is the original and describes the package in more detail.

## What it does

- Reads a population of simple, undirected, labelled graphs (JSON, or the `.tve` text format). The labels are opaque strings; the tool does not need to know what the graphs represent.
- Enumerates connected labelled graph patterns that occur in at least a chosen number (or percentage) of the graphs ("support").
- Derives closed formal concepts from those frequent patterns, keeps the concepts whose set of graphs is Δ-stable at a chosen threshold, and reports the covering relation (the partial order) among them. The reported concepts are closed patterns derived from the mined frequent graph patterns; a concept's own support can be lower than the minimum support used for mining, and the pattern cap can raise the requested Δ or stop mining (`docs/MANUAL.md`, `docs/SUPPORT.md`).
- Writes `patterns.json`, `arcs.json`, `graph_patterns.json` and a `run_record.json` that records what was asked, the settings, and the checksums of the other files written.
- Offers three independent mining settings: whether single-vertex patterns are mined, which graphs support is counted over, and what happens at an equal-Δ tie at the pattern cap (`--include-single-vertex`, `--support-universe`, `--tie-rule`).
- Is usable as a command (`sgp-miner`) and as a Python package (`docs/PYTHON_API.md`).

## What it does not do

- It does not build graphs from your data: you convert your own data into labelled graphs first (`docs/INPUT.md`).
- It has no domain-specific component and needs no third-party Python package and no network access.
- The C++ header and source are provided only to build the engine; the C++ interface is **not** a supported interface.
- It trusts its caller. Objects written to deceive it, and deliberate interference with its output folders by your own account, are outside what it protects against (`docs/MANUAL.md` section 8).
- The prebuilt engine runs on Linux x86-64 with CPython 3.12 only; other setups need a rebuild from `engine/source` (`INSTALL.md`). The command-line program also needs Linux (it reads `/proc` and uses sealed memory); rebuilding the engine does not remove this requirement.
- It is not independently certified by humans, and it carries no warranty (see "Limitations" and "Licence").

## Scientific background

SGP-Miner is a software implementation of established principles in formal concept analysis, pattern structures, concept stability and stable graph-pattern mining. For a concept c and a direct descendant d, the extent difference is Δ(c, d) = |Ext(c) \ Ext(d)|; the minimum of these differences over the direct descendants gives the Δ-measure by which patterns are selected against a threshold. The project does not claim authorship of the underlying mathematical theories. The works it builds on (Ganter and Wille; Ganter and Kuznetsov; Kuznetsov; Buzmakov, Kuznetsov and Napoli) and the acknowledgements are listed in [`docs/ATTRIBUTION.md`](/docs/ATTRIBUTION.md).

## Installation

Requirements for the bundled engine and the command-line program: Linux (the command line reads `/proc` and uses sealed memory), x86-64, **CPython 3.12**, glibc 2.38 or later, a C++ runtime providing `GLIBCXX_3.4.31` or later, and zlib (for example Ubuntu 24.04 or later). No Python packages beyond the standard library. See [`INSTALL.md`](/INSTALL.md) for building the engine from source on other systems.

From the release ZIP (recommended; place the ZIP and its `.sha256` file in the same folder):

```
sha256sum -c SGP-Miner-1.0.0.zip.sha256
unzip SGP-Miner-1.0.0.zip
cd SGP-Miner-1.0.0
```

Without `unzip`, unpack with Python and restore the executable bits:

```
python3 -m zipfile -e SGP-Miner-1.0.0.zip .
chmod 755 SGP-Miner-1.0.0/bin/sgp-miner SGP-Miner-1.0.0/RUN_ME.sh
cd SGP-Miner-1.0.0
```

Or from a clone of this repository (the repository root is the package folder):

```
git clone https://github.com/ericparakal/sgp-miner.git
cd sgp-miner
```

Check which Python you will use with `python3 -V`; it must print `Python 3.12.x`. If it does not, run every command below with your CPython 3.12 interpreter instead of `python3`.

## Verify the installation

Inside the package folder:

```
sha256sum -c --quiet SHA256SUMS.txt
sha256sum -c --quiet PACKAGE_MANIFEST.sha256
(cd engine && sha256sum -c --quiet BUNDLED_ENGINE.sha256)
bin/sgp-miner --version
./RUN_ME.sh
```

The first three commands print nothing when every file matches. `bin/sgp-miner --version` prints `sgp-miner 1.0.0`. `./RUN_ME.sh` takes no arguments and prints `VERIFIED` only if every mandatory check passes (interpreter, engine import, file integrity, and the default test set); its full output goes to a log file in a new temporary folder. Use the package for scientific work only after it prints `VERIFIED`. With a conda or Anaconda CPython 3.12, one known test reports an error and `RUN_ME.sh` prints `NOT VERIFIED`; run it with the system CPython 3.12 first on the PATH (`RELEASE_NOTES.md`, item 6).

## A minimal example

The package ships a synthetic population of 40 labelled graphs (`tests/data/generic_40.json`). The output folder must not exist yet.

```
bin/sgp-miner --input tests/data/generic_40.json --min-support 3 --delta 2 --output results
```

On the bundled data this finds 40 stable patterns (exit code 0) and writes `patterns.json`, `arcs.json`, `graph_patterns.json` and `run_record.json` into `results/`. A worked example with other settings, percentage support and the pattern cap is in [`docs/EXAMPLE.md`](/docs/EXAMPLE.md); the input contract is in [`docs/INPUT.md`](/docs/INPUT.md) and every output file is described in [`docs/OUTPUTS.md`](/docs/OUTPUTS.md). To check an input without mining: `bin/sgp-miner --input FILE --validate-only`.

## Documentation

Start with [`docs/MANUAL.md`](/docs/MANUAL.md). Further: `docs/CONVENTIONS.md` (the three settings), `docs/CLI_REFERENCE.md`, `docs/PYTHON_API.md`, `docs/RUN_RECORD.md`, `docs/RAM_OPTIMIZATION.md`, `RELEASE_NOTES.md`, `KNOWN_LIMITATIONS.md`, `THIRD_PARTY.md`.

## Limitations

The complete list, with severities, is in [`KNOWN_LIMITATIONS.md`](/KNOWN_LIMITATIONS.md); the limitations are accepted for 1.0.0, documented and not corrected. In short:

- The caller is trusted; a few unusual Python setting objects bypass checks (plain values are not affected).
- Another program changing a destination at the same moment as a save can interfere in a short window, especially on drives without an exchange operation.
- Reading from a pipe has no timeout, and calls from several threads at once are not supported.
- Concurrent runs must use separate parent folders for their output. Two runs saving to the same place can overwrite each other's files or expose partly written output (`RELEASE_NOTES.md`, `KNOWN_LIMITATIONS.md`).
- Intents and descriptions of concepts are computed over the frequent patterns enumerated with the run's settings (called FREQ in the manual), not over all common subgraphs. This differs from the literature definition only for a retained concept whose extent has fewer than `min_support` graphs; extents, support, Δ and the list of retained concepts are not affected. FREQ is the project's definition, subject to confirmation by the methodology author (`KNOWN_LIMITATIONS.md` section 6a; `docs/MANUAL.md`).

How version 1.0.0 was checked: tool-based qualification with AI-assisted review of the changes. It is **not** a human certification and not a guarantee of the absence of defects (`RELEASE_NOTES.md`, "How this release was checked").

Some documentation and source comments retain development-reference labels from earlier implementation stages. These do not affect normal software use.

## How to cite

Please cite the software using [`CITATION.cff`](/CITATION.cff) (a machine-readable citation file that platforms such as GitHub and Zenodo can read) and, once published, the Zenodo record: DOI [10.5281/zenodo.25459816](https://doi.org/10.5281/zenodo.25459816). Suggested form:

> Parakal, E. G. (2026). SGP-Miner (version 1.0.0) [Computer software]. DOI [10.5281/zenodo.25459816](https://doi.org/10.5281/zenodo.25459816)

## Licence

Copyright (c) 2026 Eric George Parakal. Licensed under the Apache License, Version 2.0; see [`LICENSE`](/LICENSE) and [`NOTICE`](/NOTICE). The software is provided "AS IS", without warranty of any kind; see [`docs/DISCLAIMER.md`](/docs/DISCLAIMER.md) for the disclaimer of warranty, liability, responsibility, compatibility and support. Third-party software that the package uses but does not include is listed in `THIRD_PARTY.md`.

## Contact

Questions, problems and suggestions: please use GitHub Issues of this repository. Security-related reports: please use GitHub's private vulnerability reporting (Security tab, "Report a vulnerability"); see [`SECURITY.md`](/SECURITY.md). There is no obligation to provide support, maintenance or response times (`docs/DISCLAIMER.md`).
