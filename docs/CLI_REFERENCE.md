# Command reference

The options of `sgp-miner`.

```
bin/sgp-miner --input FILE (--min-support N | --support-percent P) --output DIR [options]
bin/sgp-miner --input FILE --validate-only
```

Nothing is installed on PATH. Run the command from the package folder as `bin/sgp-miner …` (or `python3 bin/sgp-miner …`),
or add its folder to PATH first, in the package folder: `export PATH="$PWD/bin:$PATH"`; then `sgp-miner …` works in that shell.

| Option | Default | Meaning |
|---|---|---|
| `--input FILE` | — | graph population (`INPUT.md`) |
| `--input-format {json,tve}` | by extension | override the format detection |
| `--min-support N` | — | absolute support (`SUPPORT.md`) |
| `--support-percent P` | — | percentage support, resolved by ceiling (`SUPPORT.md`) |
| `--delta D` | 5 | Δ threshold: retain patterns with Δ ≥ D (`SUPPORT.md`) |
| `--max-patterns C` | 100000 | pattern cap (`SUPPORT.md`); 0, or a value that the engine would receive as 0, is refused |
| `--include-single-vertex {true,false}` | `true` | mine single-vertex patterns (`MANUAL.md` §3) |
| `--support-universe NAME` | `scientific` | the graphs that support is counted over (names: `MANUAL.md` §3) |
| `--tie-rule NAME` | `fail` | what happens at an equal-Δ tie at the pattern cap (names: `MANUAL.md` §3) |
| `--object-universe SPEC` | all input graphs | declare the objects by input position (`INPUT.md`) |
| `--object-id-scheme NAME` | `raw` | declare the scheme of the input identifiers (`INPUT.md`) |
| `--export-frequent-population` | off | also write `frequent_population.json` (`OUTPUTS.md`) |
| `--export-interchange` | off | also write `mining_result.json.gz` (`OUTPUTS.md`) |
| `--output DIR` | — | new result directory, made just before mining; a name that already exists is refused, even an empty directory (`OUTPUTS.md`) |
| `--validate-only` | off | check the input against the graph contract and exit; nothing is mined |
| `--version`, `--help` | | |

Threshold 0: at `--delta 0`, Δ is computed exactly by its definition for the patterns kept. `--delta 0` does not override the other limits (the pattern cap `--max-patterns`, threshold raising at the cap, `--tie-rule`, the support threshold and the size limits) and does not guarantee the full unpruned lattice; the results are the closed extents of the reported pattern stream whose Δ is at or above the final threshold (which the adaptive policy may raise above the requested one).

There is no `--mode` option; it is refused. `--support` is ambiguous and is also refused: write `--support-percent` or
`--support-universe` in full.

## Exit codes

| Code | Meaning | Files written |
|---|---|---|
| 0 | completed (or the input is valid, with `--validate-only`) | all result files, `run_record.json` |
| 1 | mining started but stopped (`failed_closed_on_boundary_tie`, `resource_limit` or `error`), or the output files, the run record or the messages could not be completed | `run_record.json`, if it could be written; after a write error, possibly incomplete files; after a message error, also any files already written |
| 2 | refused before mining: refused input; a JSON input file that cannot be opened or read for parsing, or is not valid UTF-8, as covered by the JSON reader's error rules; invalid options or support; invalid object universe or scheme | none |

Exit code 2 is also given, before mining, for an output name that already exists or cannot be created (missing parent
folders may have been made) and for an engine-file refusal (see "Engine selection").

## Engine selection

The bundled engine (CPython 3.12, Linux x86-64) is used unless `SGP_MINER_ENGINE_DIR` names a directory containing an
engine built from `engine/source/` (`INSTALL.md`). If the engine cannot be imported from the chosen place, the command
stops with exit code 2.

Before the engine is imported, for every use of the command (also `--version` and `--help`), the command checks the
engine file: it refuses, with exit code 2, a file that is not in the chosen engine folder,
and a bundled engine file whose SHA-256 doesn't match `engine/BUNDLED_ENGINE.sha256` (so a damaged engine file gives
that message, not an import error). The digest file must be a regular file of at most 4,096 bytes holding exactly one
line: the SHA-256 as 64 lower-case hexadecimal digits, optionally followed by two spaces (or a space and `*`) and a file
name, with an optional final newline; anything else is refused. The bundled engine is the one file that this file name
names, relative to `engine/` (`prebuilt/sgpminer/_sgpminer.cpython-312-x86_64-linux-gnu.so`; required): it must be a
regular file, not a link, inside the package and at most 64 MiB; it is checked and then loaded from a sealed in-memory copy of the
bytes that were checked, never by its path (this needs Linux with `/proc` mounted and in-memory files with seals;
otherwise nothing is loaded and the command stops with exit code 2), and nothing searches for another file. Any other problem with it (missing, a link, not a regular file, too long, not for
this Python, or an error while it is read or loaded) stops the command with exit code 2 and the fixed message that the
engine could not be imported. For an engine chosen with `SGP_MINER_ENGINE_DIR` (rc25, E1): the file checked and loaded
is the first `sgpminer/_sgpminer<suffix>` in that folder for a suffix in `importlib.machinery.EXTENSION_SUFFIXES`, in
that order, and it is loaded as an extension module by that path; nothing else is searched. A folder whose module is not
an extension file (for example a pure-Python `_sgpminer.py`) is refused with exit code 2, and so is an entry that can't
be looked at or read: `the engine file could not be read`. The user folder's file has no size limit.

Just before mining, the command checks the file found at the loaded engine module's path. It refuses with exit code 2,
mines nothing and creates no output if the engine can't be identified, if it isn't in the chosen engine folder, if more
than one engine is loaded, or if the bundled engine's SHA-256 doesn't match its expected value. **In this package
`engine/BUNDLED_ENGINE.sha256` holds the bundled engine's expected SHA-256, so the bundled engine is accepted (recorded
as `matched`) only while its file has that SHA-256; a changed engine file or a changed, missing or badly formed digest
file is refused. `matched` records that SHA-256 only; the bundled engine is the designated release engine of
version 1.0.0 (decided on 4 December 2026).** An engine chosen with `SGP_MINER_ENGINE_DIR`, such as one you built yourself,
is accepted and recorded as `not matched to an authorised engine` unless its SHA-256 matches. The record shows the
checked file's SHA-256 (`RUN_RECORD.md`, `engine_artifact`). **This is a check of that file, not proof of which engine
was loaded.**
