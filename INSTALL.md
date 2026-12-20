# Installing SGP Miner

For what the commands do and produce, see `README.md` and `docs/`.

The examples use the `sgp-miner` command.

## What you need

* For the bundled engine (Option A), all of:
  * x86-64 Linux;
  * **CPython 3.12**;
  * **glibc 2.38 or later** (the engine file requires the symbol version `GLIBC_2.38`);
  * a C++ runtime library **libstdc++ providing `GLIBCXX_3.4.31` or later** (from GCC 13 or later), and zlib
    (`libz.so.1`), both found by the system's dynamic loader: the engine file records no run path.

  For example Ubuntu 24.04 or later provides these. Any other platform, Python version or older system: build the
  engine from source (Option B).
* No Python packages beyond the standard library.
* To unpack the archive: `unzip`, or Python's own `zipfile` module (see Option A).

## Option A — bundled prebuilt engine (CPython 3.12, Linux x86-64)

```
unzip sgp-miner-<version>.zip
cd sgp-miner-<version>
sha256sum -c --quiet PACKAGE_MANIFEST.sha256     # verifies every listed file (the prebuilt engine file is not listed)
(cd engine && sha256sum -c --quiet BUNDLED_ENGINE.sha256)   # verifies the prebuilt engine file against its expected SHA-256
bin/sgp-miner --version
python3 tests/run_tests.py                       # unit tests (the default set) against the bundled engine
bin/sgp-miner --input tests/data/generic_40.json --min-support 3 --delta 2 --output /tmp/sgp_check
python3 -B tests/check_engine_runtime.py          # engine runtime check (below)
```

Without `unzip`, unpack the archive with Python instead and make the two scripts executable again (Python's `zipfile`
does not keep file modes); then continue with `cd sgp-miner-<version>` as above:

```
python3 -m zipfile -e sgp-miner-<version>.zip .
chmod 755 sgp-miner-<version>/bin/sgp-miner sgp-miner-<version>/RUN_ME.sh
```

The `--output` folder must not already exist. Use a new name each time you run this command, or the one in Option B.

The command uses the Python it is run with (`python3 bin/sgp-miner …` works equally). Nothing is installed on PATH: run
it from the package folder as `bin/sgp-miner …`, or add its folder to PATH first, in the package folder:
`export PATH="$PWD/bin:$PATH"`; then `sgp-miner …` works in that shell. If the engine cannot be
imported the command stops with the reason (usually a different Python version) and nothing is mined.

Before it loads the engine, for every use of the command (also `--version` and `--help`), the command checks the
bundled engine file against `engine/BUNDLED_ENGINE.sha256`. That file must be a regular file of at most 4,096 bytes
holding exactly one line: the SHA-256 as 64 lower-case hexadecimal digits, optionally followed by two spaces (or a
space and `*`) and a file name, with an optional final newline. For the bundled engine the file name is required: it
names the one engine file, relative to `engine/` (`prebuilt/sgpminer/_sgpminer.cpython-312-x86_64-linux-gnu.so`), and
that file is checked and then loaded from a sealed in-memory copy of the bytes that were checked, never by its
path (this needs Linux with `/proc` mounted and in-memory files with seals; otherwise nothing is loaded and the
command stops with exit code 2); nothing searches for another file. If they differ (a changed or
damaged engine file, or a digest file that is changed, missing, not a regular file or not exactly that one line), it stops with exit code 2 and `ENGINE ERROR` / `the bundled engine
does not match its expected SHA-256`, and nothing is mined. If that file can't be read or loaded (it is missing, a
link, not a regular file, longer than 64 MiB, or not for this Python), it stops with exit code 2 and the message that
the engine could not be imported. `tests/run_tests.py` makes the same check before it loads
the engine and then runs no tests (exit code 2). Just before mining, the command checks the loaded engine file again.

If you rebuilt the engine (Option B), leave the bundled engine and `engine/BUNDLED_ENGINE.sha256` exactly as
shipped: do not copy your engine over the bundled file or edit the digest file, and do not remove or bypass this check. Select
your build with `SGP_MINER_ENGINE_DIR` instead; runs then record your engine file's SHA-256 and `not matched to an authorised
engine` (or `matched` if it equals the authorised digest). `RUN_ME.sh` verifies the bundled engine only; for your build use the
Option B steps (`tests/check_engine_runtime.py`, `tests/run_tests.py`, the example command).

### Engine runtime check

`python3 -B tests/check_engine_runtime.py [ENGINE_DIR] [--expect SHA256]` loads the engine with the Python you
run it with, from `ENGINE_DIR` only (by default `SGP_MINER_ENGINE_DIR` if set, otherwise `engine/prebuilt`): it loads
`sgpminer/__init__.py` by its file path and the engine file as the launcher does (the file is opened once and copied,
while it is hashed, into a sealed in-memory file, and the engine is loaded from that copy, so the bytes loaded are the
bytes hashed), and never searches the import path for them. Before it loads anything, it refuses a symbolic link at
`sgpminer`, `sgpminer/__init__.py` or the engine file, and a file that does not resolve inside `ENGINE_DIR`, and it
compares the engine file's SHA-256 with `--expect` when given: with another digest nothing is loaded. It prints that
Python's version, the SHA-256 and resolved path of the engine file it loaded, the libstdc++
and libz files the process actually loaded (from `/proc/self/maps`), and the number of graph patterns and a SHA-256
of the result for `tests/data/generic_40.json` with fixed settings. The fixed run starts only if the loaded engine
file is the one in `ENGINE_DIR`, loaded from the sealed copy, and the only engine loaded, and one
libstdc++ and one libz are loaded. Every run ends with `RESULT: OK` (exit code 0) or, after the reason,
`RESULT: FAILED` (exit code 1). It writes nothing. Use it to see which runtime libraries your system supplies to the
engine. It does not use the authorisation check of the bundled engine (`engine/BUNDLED_ENGINE.sha256`): `RESULT: OK`
shows that this Python can load and run that engine file, not that the file is authorised. The check reads
`/proc/self/maps`, so it runs on Linux only.

### If the engine cannot be imported

On an older system (for example glibc older than 2.38, or a libstdc++ without `GLIBCXX_3.4.31`) the import fails
even with CPython 3.12. Run `python3 -B tests/check_engine_runtime.py`: it shows the loader's message, for example
`version 'GLIBC_2.38' not found` or `version 'GLIBCXX_3.4.31' not found`. Check your versions with `ldd --version`
(glibc) and `strings $(gcc -print-file-name=libstdc++.so.6) | grep GLIBCXX_3.4.3` (libstdc++). Then either use a
system that meets the requirements above, or build the engine from source with your system's compiler (Option B)
and set `SGP_MINER_ENGINE_DIR`. Do not copy system libraries into the package.

## Option B — build the engine from source

`engine/source/` is the public source of the engine. The bundled engine (`engine/prebuilt/sgpminer/`) is a Release
build (-O3) of this source's engine implementation files, made with GCC 15.3 (conda-forge `gcc` 15.3.0, a compiler outside the system, linked without a run path) for CPython 3.12 on Linux x86-64; the
engine file records no run path (RPATH or RUNPATH). The tests in this source use synthetic data only.
`engine/PUBLIC_SOURCE_MANIFEST.sha256` is its manifest (the same file is also inside `engine/source/`).

Requirements: a C++20 compiler (the qualification used conda-forge GCC 15.3 and CMake 4.5.1 with
CPython 3.12; other compilers, Python versions and platforms are not qualified), CMake ≥ 3.20, zlib development files, Python ≥ 3.10
with development headers. A virtual environment made from the system Python uses the system's headers: on Ubuntu 24.04,
install `python3.12-dev` (for Python 3.12) before you configure.

```
cd engine/source && sha256sum -c --quiet ../PUBLIC_SOURCE_MANIFEST.sha256 && cd ../..   # verify before building
mkdir -p build && cd build
cmake ../engine/source -DCMAKE_BUILD_TYPE=Release -DPython3_EXECUTABLE=$(command -v python3)   # the Python you run the commands with
cmake --build . --target _sgpminer -j4     # the engine only, as in the qualification
export SGP_MINER_ENGINE_DIR=$PWD/python     # the directory that contains the built 'sgpminer' package
cd ..
python3 -B tests/check_engine_runtime.py "$SGP_MINER_ENGINE_DIR"   # Linux only: which engine file and libraries this Python loads
python3 tests/run_tests.py
bin/sgp-miner --input tests/data/generic_40.json --min-support 3 --delta 2 --output /tmp/sgp_check_source
```

The engine runtime check (`tests/check_engine_runtime.py`) runs on Linux only, because it reads `/proc/self/maps`. On
another platform, leave out that line and run exactly these two commands instead, in the package folder with
`SGP_MINER_ENGINE_DIR` set as above: `python3 tests/run_tests.py` and
`bin/sgp-miner --input tests/data/generic_40.json --min-support 3 --delta 2 --output /tmp/sgp_check_source`.
The tests that need Linux (they read `/proc/self/maps`) are then reported as skipped, with a
reason that begins "Linux only". The run record's `engine_artifact` shows the SHA-256 of the engine file that was checked.

`python3 tests/run_tests.py` runs the default test set, listed in the script (the one authoritative list; `docs/MANUAL.md`
§1 names the modules added after the qualification and when). It is the set used after the qualification of version
1.0: the tests the developer ran in that qualification on the reference machine, plus the modules added after it; it
runs no other test. `python3 tests/run_tests.py --list`
prints them without running them. The CTest entries registered in `engine/source` (`ctest`) are developer tests. They were not run in
the qualification of version 1.0.0 and are not part of verifying the package.

If your compiler's own settings add a run path (some toolchains outside the system, for example a conda compiler, add
their library folder), the built engine file records it as `RPATH` or `RUNPATH` (which of the two depends on the
linker), and its SHA-256 differs from the bundled engine's. Check with
`readelf -d python/sgpminer/_sgpminer*.so | grep -E 'RPATH|RUNPATH'` in the build folder; no output means no run path.
Which libstdc++ the engine then uses is decided by the system's dynamic loader when Python loads the engine. On Linux
with glibc (the bundled engine's platform), for a library named by its name: a libstdc++ already loaded into that
process is normally used as it is, if it satisfies the lookup; otherwise the loader looks, in this order, in the
`RPATH` of the engine file and of the Python program that loads it (only if the engine file has no `RUNPATH`), in
`LD_LIBRARY_PATH`, in the engine file's `RUNPATH`, and then in the system's library cache and default folders. Other
platforms and C libraries differ (macOS, for example, uses its own loader, dyld, with other rules): see your system's
documentation. So the
same engine file can use different libraries under different Pythons (a Python whose program records an `RPATH`, as
some distributions' Pythons do, can supply its own), and `tests/check_engine_runtime.py` shows the files actually
loaded. To avoid a run path, build with the system compiler (for example `g++` from your distribution) (untested in the qualification), or configure
that toolchain so that it adds no run path when it links.

With `SGP_MINER_ENGINE_DIR` set, the commands and `tests/run_tests.py` use that engine instead of the bundled one and
refuse to run if it cannot be imported from there. An engine you built yourself is supported: the run record shows the
SHA-256 of its file and `not matched to an authorised engine`, or `matched` if that SHA-256 equals the authorised one
in `engine/BUNDLED_ENGINE.sha256`.

**Verification status of this package:** the bundled engine is the designated release engine of version 1.0.0 (decided on 4 December 2026).
`engine/BUNDLED_ENGINE.sha256` holds the expected SHA-256 of `engine/prebuilt/sgpminer/_sgpminer.cpython-312-x86_64-linux-gnu.so`, so the mining
command (`bin/sgp-miner --input …`) and `tests/run_tests.py` above use the bundled engine by default and record
`matched`; this records that the file has the expected SHA-256, not that the engine is designated or qualified. They
stop with exit code 2 if the engine file or the digest file differs (this check is made before the engine is loaded,
also for `bin/sgp-miner --version`). The engine runtime check (`tests/check_engine_runtime.py`) does not use that check: its `RESULT: OK`
(exit code 0) shows only that this Python can load and run the engine file.

For Option B, the qualification built this source on Linux x86-64 with conda-forge GCC 15.3.0, CMake 4.5.1, Ninja
and CPython 3.12, configured so that no run path is recorded (`-DCMAKE_SKIP_BUILD_RPATH=ON -DCMAKE_SKIP_INSTALL_RPATH=ON` and a
linker setting that stops that compiler from adding its library folder), building only the engine target: that build reproduces
the bundled engine file byte for byte (SHA-256 8192a36b…). The recipe above is the same build steps without that toolchain
setting; with a compiler that adds a run path, or another compiler or version, the engine file has a different SHA-256. Building
with the system compiler is an untested alternative. The present source registers 41 CTest entries with the Python development
headers (34 core, 7 extended), and 40 (33 core) if they are not found; the entries include Python and shell checks and the
optional Python binding test, not only C++ test programs. Running the tests writes Python bytecode caches into `engine/source/`;
verify the manifest before building, as above.

## Which engine did a run use?

Every `run_record.json` has `engine_artifact`: how the engine was chosen (`located_by`), its version, the SHA-256 of the
file found at the loaded engine module's path before mining, and whether that matches an authorised engine
(`authorised_match`). This is a check of that file, not proof of which engine was loaded: a file replaced after loading
can't be ruled out. In this package `engine/BUNDLED_ENGINE.sha256` holds the bundled engine's expected SHA-256, so a run
with the bundled engine records `matched`, and a changed bundled engine file is refused.

## Python API

`lib/sgp_miner_api.py` (API version `sgp-miner-api-2`) offers two generic graph queries,
`contains_pattern(pattern, host)` and `find_occurrences(pattern, host, limit=None)`, and mining and result saving
(`mine`, `save_result`, `SERIALIZER`). The `sgpminer` Python package is also supported (`docs/PYTHON_API.md`). To use them, put the engine
directory and `lib/` on the path:

```python
import sys
sys.path[:0] = ["/path/to/sgp-miner-<version>/engine/prebuilt",      # or your SGP_MINER_ENGINE_DIR
                "/path/to/sgp-miner-<version>/lib"]
import sgp_miner_api as api
api.contains_pattern({"vertex_labels": ["C", "C"], "edges": [[0, 1, "s"]]},
                     {"vertex_labels": ["C", "C", "O"], "edges": [[0, 1, "s"], [1, 2, "d"]]})   # True
```

Nothing else in `lib/` or in the `sgpminer` engine module is a supported interface.

The commands, `RUN_ME.sh` and `tests/run_tests.py` never write into the package directory. The runner uses `TMPDIR`, or
`/tmp` if it is unset or empty, like `RUN_ME.sh`. `TEMP` and `TMP` are not used. Both resolve that folder to its
physical path (links and `..` resolved) before they create anything, and refuse, before they create anything:

- a `TMPDIR` that is not an absolute path to an existing folder (the runner: "TMPDIR must be an absolute path to an
  existing folder"; a relative or nonexistent folder is refused, not created);
- a `TMPDIR` that is the package folder or inside it ("TMPDIR is inside the package folder" from the runner; "the log
  folder would be inside the package folder" from `RUN_ME.sh`). The runner compares the resolved path and the identity
  (device and inode) of every folder on the path with every folder of the package, so an alias, a differently spelled
  path or a second mount on the same device of the package folder or of any folder inside it is refused too; a second
  mount with a different device number, of the package folder or of a folder inside it, is not detected.
  `RUN_ME.sh` compares resolved paths only.

Each then makes its own new folder in that resolved folder and checks it again after making it. The runner removes
its folder at the end, and nothing else; a refusal after its folder was made is reported with its one `cleanup:` line.
`RUN_ME.sh` keeps its log folder; after a refusal it removes that new folder if it is still empty, or prints a
`cleanup:` line naming it. Known limitation: `RUN_ME.sh` checks the package folder it enters, not the script file the
shell opened; do not replace the package folder (for example with a newer copy at the same path) while `RUN_ME.sh` is
starting (`docs/MANUAL.md`, section 1).

A Python process that imports the API from `lib/` caches bytecode there by default (standard Python behaviour, left under the caller's control). To keep the
package directory byte-for-byte as shipped, install it read-only (Python then skips caching) or set
`PYTHONDONTWRITEBYTECODE=1` in the importing process.

## Uninstall

Delete the directory. Nothing is installed elsewhere.
