# SGP-Miner 1.0.0: release notes

SGP-Miner finds Δ-stable patterns in a population of labelled graphs, together with the partial order among them. It works on any labelled graphs; nothing in it is specific to a domain or a dataset. You convert your own data into graphs first: see `docs/INPUT.md` for the input format and `docs/EXAMPLE.md` for a worked example on the bundled generic data.

**Version:** 1.0.0 (`sgp-miner --version` prints `sgp-miner 1.0.0`). Licence: Apache-2.0 (`LICENSE`, `NOTICE`).

## Before you use it

1. Unpack the package and run `./RUN_ME.sh` on the machine that will do the work. Use the package for scientific work only after it prints `VERIFIED`.
2. Requirements: Linux x86-64 and CPython 3.12 for the bundled engine. For another Python, rebuild the engine from `engine/source` (see `INSTALL.md`).
3. **The engine is loaded from a sealed in-memory copy of the checked file.** This needs Linux with `/proc` mounted and in-memory files with seals. Without them the engine is not loaded and the command stops with exit code 2.
4. **Check your Python version first:** run `python3 -V`. If it does not print `Python 3.12.…`, run every command with your CPython 3.12 interpreter instead of `python3` (for example `<your-python3.12> bin/sgp-miner …` and `<your-python3.12> tests/run_tests.py`). Do not assume that a particular path provides Python 3.12; check it with `-V`. This matters in particular when a conda or Anaconda Python comes first on your PATH.
5. **Checking the files:** from inside the folder `SGP-Miner-1.0.0`, `sha256sum -c --quiet PACKAGE_MANIFEST.sha256` verifies the program files (as `INSTALL.md` describes), and `sha256sum -c --quiet SHA256SUMS.txt` verifies every file in the package, including these release notes. `RUN_ME.sh` also checks the program files itself.
6. **One known test error with conda's Python 3.12:** with a conda or Anaconda CPython 3.12 (seen with 3.12.16), the test suite reports one error in `test_rc25_passq.EngineLoadBinding.test_the_hashed_inode_is_the_one_mapped_after_a_replacement_between_hash_and_load` ("ImportError: … PyInit__bisect"). It concerns how that test borrows a module from the Python installation, not SGP-Miner's results. **`RUN_ME.sh` uses the first `python3.12`, else `python3`, on your PATH; if that is a conda Python 3.12, its test step reports this error and the verdict is `NOT VERIFIED`.** In that case run `RUN_ME.sh` with your system CPython 3.12 first on the PATH (for example `PATH=<folder of your system python3.12>:$PATH ./RUN_ME.sh`, after checking that interpreter with `-V`). With the system CPython 3.12 the suite passes and `RUN_ME.sh` prints `VERIFIED`.

## What to know

- **Strict input checks.** Malformed or self-contradictory input and files are refused with documented exception classes. Rely on the exception classes, not on the wording of messages, which may change.
  - `max_graph_size` must be `-1` (no limit) or a whole number from 1 to 9223372036854775807.
  - `True`/`False` (also a NumPy bool), `float` and text values are not accepted for the whole-number settings `max_graph_size` and `max_pattern_number`. NumPy integers are accepted.
  - On/off settings must be exactly `True` or `False`.
- **Safe saving.**
  - Every save checks the stored file before publishing it; a file that fails the check is never published.
  - Nothing of a save is named in your folder until it is published; temporary names live in one private folder (`.sgp-stage-…`) of the save.
  - Replacing a file is one exchange that never moves or removes another program's file. If another program changes the destination at the same moment, the save raises `ReplaceInterfered` and says what each name holds.
  - If the file was published but the folder could not be synchronised, the save raises `DurabilityUnconfirmed`.
  - Saves to Windows drives under WSL (`/mnt/c`, `/mnt/e`, …) work and are reported correctly.
- **Large results:** use the memory-saving writer (`save_result_streaming`, `sgp_miner_api.save_result` with the default serializer, or the command's default export). The engine's own writer needs far more memory on large results. Nothing switches writer automatically.
- **Concept sets record their final threshold** in the provenance entry `sgpminer.final_threshold`, and `ConceptSet.to_json()` shows it.
- **Reserved provenance names.** Names that begin with `sgpminer.` are reserved for SGP-Miner's own entries (`sgpminer.final_threshold`, `sgpminer.group`, `sgpminer.group_size`). Do not use them for your own metadata.

## Where to save

- **Save into folders that you own.** SGP-Miner's private staging folder must belong to you; otherwise the save stops before writing, with a clear message. WSL Windows drives work as usual. A network or removable drive mounted for another user is refused: mount it with your own user ID, or save elsewhere.
- **Shared group folders (setgid):** a saved file can get your own group instead of the folder's group. Check the group after saving and correct it with `chgrp` if colleagues need to read the file.
- **Unusual umask:** with a umask that removes your own read permission, saves stop before writing.
- **Concurrent runs** of the command must not share the same parent output folder.

## Known limitations

The complete list, with severities, is in `KNOWN_LIMITATIONS.md`. In short:
- the caller is trusted (objects written to deceive SGP-Miner, and deliberate interference by your own account during a save, are not protected against);
- a few unusual setting objects bypass checks; plain values are not affected;
- another program changing the destination at the same moment as a save can still interfere in a short window, especially on drives without an exchange operation;
- some consistency checks are not made on files that SGP-Miner did not write;
- reading from a pipe has no timeout; calls from several threads at once are not supported;
- small compiled saves are slower than before; one synthetic memory measurement sits at its limit;
- no independent human certification.

## How this release was checked

- **Reference outputs reproduced exactly** on real datasets of several sizes (from about one million to over one hundred million extent elements): every result the same as its preserved reference.
- **The full test suite with the real engine** on two Python installations: `RUN_ME.sh` on a fresh unpack of this package prints `VERIFIED` (1,609 tests, 0 failures; the only tests not run are those excluded by design in `tests/_selection.py`). With conda's CPython 3.12 the one known test error above appears. Real saves on a WSL Windows drive (new name, replace, streaming, concept set) were all published with the right bytes, and a clean build of the engine from source imports and runs.
- **Memory measurements** against fixed limits: all pass except one synthetic measurement at its limit.
- **Independent AI-assisted reviews** of the changes; their remaining findings are listed, with their severities, in `KNOWN_LIMITATIONS.md`.
- This is tool-based qualification with AI-assisted review. It is not a human certification and not a guarantee of the absence of defects.

## Notes on the manuals

Five places where the documents in this package are inaccurate:

1. **`CHANGELOG.md`:** the section "Unreleased (changes since 1.0.0)" describes this release, 1.0.0, relative to an earlier unpublished build; the section headed "1.0.0" describes that earlier build.
2. **Internal labels:** `docs/MANUAL.md`, `docs/OUTPUTS.md` and `docs/CLI_REFERENCE.md` contain internal reference labels (for example `E-rc25-…`, `rc25`, `v1.5`). They can be ignored; `v1.5` means the earlier build of note 1.
3. **Engine loading (`docs/CLI_REFERENCE.md`, "Engine selection"; `INSTALL.md`, run record):** an engine chosen with `SGP_MINER_ENGINE_DIR` is not loaded "by that path". Like the bundled engine, it is hashed while being copied into a sealed in-memory file and loaded from that copy. The check before mining confirms that this copy is still the one loaded, so the recorded digest is that of the loaded bytes (the documents understate this).
4. **Pipes (`docs/MANUAL.md`, loading from a FIFO):** `load_result` and `fca.load` read a pipe with blocking reads and no timeout. If the writer has connected and then stops without closing, the call waits until it writes or closes.
5. **Failed saves (`docs/RAM_OPTIMIZATION.md`, the description in `lib/streaming_interchange.py`):** "a failure leaves either the previous file or none" is too optimistic. After a failure the destination can also hold the verified new file or another program's entry, the previous file can be in the save's `.sgp-stage-…` folder, and a staging folder can remain. The exact outcomes are in `docs/MANUAL.md` and in each error's report.
