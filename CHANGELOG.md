# Changelog

## Unreleased (changes since 1.0.0)

The compiled mining engine (`8192a36b`) and `mine()`'s mining are unchanged. Every intentional behaviour difference from
1.0.0 is a registered difference (rows E-rc25-01 onwards); no other difference is intended.

### Corrected: saves to a Windows drive (WSL drvfs) reported a failure although the file was published

- **Where `renameat2` is not supported and the save falls back to `os.replace`** (WSL `/mnt/` drives), a renamed
  file cannot be found by its new name while it is still open, and is then found under a new inode number. When the
  name is not the verified file's inode after that rename, the save reads the verified file's SHA-256, closes its
  descriptor of it, looks at the name (no special file is opened), and compares a regular file's bytes with the
  verification pass's SHA-256, checking that the name still denotes the file read: equal bytes are reported as
  published; an error or a change of the name during the check is reported as not determined. Before, every compiled, streaming and `fca.save` save to such a drive raised
  `ReplaceInterfered` ("nothing is at ...; this save's file was not published") although the verified file was at the
  name (and, when replacing, the previous file had been replaced). Absent or different content is still reported, now
  stating which ("nothing is there" or "its content is not the verified file's") and, when replacing, that the previous
  file was already replaced by the rename. The ordinary `renameat2` path is unchanged; nothing new is moved or removed.

### Corrected: private-folder ownership, integer settings converted once, the recorded final threshold

- **The private staging folder must belong to the saving user.** A private folder that does not belong to the saving
  user is refused with `OSError` (PRIVATE_NOT_OURS) before anything is written, and nothing in it is used, made or
  removed; mounts that report another owner for the user's new folders are not supported for saving. Before, a folder
  reported as the destination folder's owner's was accepted on every filesystem. WSL drvfs (`/mnt/` drives) reports the
  user's own ID for the user's new folders and saves as before.
- **`max_graph_size` in `enumerate_frequent` and `max_pattern_number` in `mine()` and `Miner.mine()` are read once** as
  the whole number the engine reads (an `int` subclass by its stored value; a `numbers.Integral` such as a NumPy
  integer by one call), checked, and exactly that `int` is passed (`mine_by_group`: the same value for every group).
  Any other type, also a float or text subclass with `__index__`, is left to the engine as before. Before, an `int` subclass was checked by its `__int__` while the
  engine read its stored value, and a NumPy integer `max_graph_size` was not checked (0 and values below -1 reached the
  engine). A NumPy integer `max_pattern_number` is now accepted (before: `TypeError` from the engine). A
  `max_graph_size` beyond the 64-bit range is refused with `ValueError` (R04) instead of `OverflowError`.
- **Public output change (approved): `True`, `False` and a NumPy bool are refused for these two settings** with
  `TypeError` ("'NAME' is True or False, not a whole number"), as `mine()` already refused them (R03), at the
  maintainer's instruction (correction item 2: Boolean values are not accepted). Before, `enumerate_frequent` passed
  `True` to the engine as 1. Other types (`float`, text) are left to the engine, as before.
- **Public output change (approved): new concept sets record their final threshold** in the provenance entry
  `sgpminer.final_threshold` (`fca.build`, `fca.save`; canonical decimal text). A given entry of that name must equal it
  (one entry; checked on the caller's provenance before any copy, so two keys spelling that name are refused); `fca.load` refuses a malformed, duplicated or inconsistent entry (above a concept's
  delta). The file format, the engine, the identifiers and mining-result files are unchanged; newly saved concept-set
  files differ from earlier ones by that entry.
- **Public output change (approved): `ConceptSet.to_json()` shows the recorded final threshold**, and `null` (not
  recorded) for a concept set without the entry (files saved before this change). Before, a loaded concept set showed
  `"FinalThreshold":0`. A built set's view and its view after saving and loading are now byte-identical. The number is
  replaced only after the view's header is checked to be exactly the engine's form (`sgpminer.Error` otherwise).

### Corrected: saved files that could not be loaded, publication reports, the runtime check

- **A save refuses an `object_id_scheme` with a NUL character when the graphs carry adapter object IDs** (R46, the
  route's class, before anything is written). Both loaders refuse such a file (the method is passed to the engine as a
  C string), so before, a save could write a file that could never be loaded.
- **The last-resort exclusive copy reports what its name holds after a failure while it is filled or synced**, as after a
  copy that does not verify: the operating-system error (`OSError`) is raised as before, now with that report in a note
  and in its attributes `published` and `left` (before, nothing was observed). The command's interchange export then states that outcome instead of the general
  staging sentence.
- **Publication reports:** the destination is named by its absolute path (the caller's spelling follows in parentheses
  where it differs), and an entry in the private folder by that folder's current path; the cleanup warnings after a
  successful save are issued after the folder sync (a warning turned into an error can no longer pre-empt the sync), and
  a staging entry or private folder that cannot be removed after a successful save is now reported (`RuntimeWarning`);
  `restored` is `None` when there was no entry at the name before; the command reports a name it could not observe as
  unknown, never as absent.
- **The save's private staging folder is used only after it is confirmed, through the descriptor the save holds, to be
  the folder it made** (a folder, empty, and owned by you). Otherwise the save stops before writing (`OSError`) and leaves that entry in place (before: another
  entry renamed onto the new folder's name in that instant was used and then removed). Its mode is set to 700 where the
  filesystem keeps modes; a filesystem that reports a fixed mode (WSL drvfs, FAT, exFAT) is not refused for it.
- **`tests/check_engine_runtime.py` loads the engine as the launcher does**, from a sealed in-memory copy of the bytes it
  hashes, and compares `--expect` before anything is loaded (before: it loaded the engine by its path first and hashed
  the file afterwards).

### Changed: staging of the memory-saving writer, and max_graph_size of new mining requests

- **The memory-saving writer no longer makes any entry under a name in the destination folder.** A replacing save's
  temporary name, and the named staged file (only where the system cannot make an unnamed file), are now inside the
  save's private 0700 folder `.sgp-stage-...`, the same folder the engine's writer uses (before: `<name>.partial-`
  and 8 or 12 characters, beside the target). Another program that acts on names in the destination folder can no
  longer reach them. The published bytes, the stored-file check, the single rename and the reports are unchanged;
  the earlier entries below describe the name used before this change.
- **A new mining request (also `enumerate_frequent`) refuses `max_graph_size` 0 and values below -1** (`ValueError`, before the engine is called;
  accepted: -1, no limit, or 1 to 9223372036854775807). Before, they were passed to the engine, which then grew no
  vertex, as with 1. Stored files and their recorded values are read, compared and saved again unchanged.

### Compatibility contract

- Kept: correct scientific results, legitimate supported input, refusal of malformed input with the documented public
  exception classes, accurate messages, protection against data loss and unintended overwrite.
- Discontinued: the exact wording of error messages, and which fault is reported first when one input has two or more
  faults (E-rc25-29). A single fault is always refused by its own rule, with the route's class.
- Objects written to deceive the reader (whose own methods lie) are outside the threat model; the defences against them
  are removed (E-rc25-28). Honest subclasses and lists changed by another thread are still handled.

### Changed: retained delta, concept-set universe, intents and arcs

- **`load_result` and every result save refuse a pattern whose delta is below the run's final threshold**; the
  snapshot routes refuse a delta larger than the extent's size also without an arc; **`fca.load` refuses** a
  support universe that differs from the recorded one, an intent member whose extent does not contain the
  concept's extent, an empty description of a non-empty intent (or the reverse), and an arc of `sgp_arcs` that is
  not a strict cover or exceeds its delta bound (the result arc rule; before, `fca.load` did not check the arcs).
  Files and results made by the engine and by this package are accepted as before (see the manual).

### Corrected

- **mine() no longer fails after mining where the C library's memory-release function cannot be looked up** (for
  example on Windows, where the lookup raises TypeError): any lookup failure now means "not available" and nothing
  happens, as already on systems without glibc. Results are unchanged.

### Changed: cost only, outcomes unchanged

- **Saving a loaded result does not repeat the load's containment search** when it is the very object
  `load_result(path, graphs)` returned, unchanged, with graphs that give the same hosts (see the manual, "A saved result
  is rechecked against the graphs it is reused with"). Any change makes the save run it as before.
- **After mining, the C library's freed working memory is returned to the operating system** (glibc `malloc_trim`), so
  a process no longer keeps the run's released memory resident after the result is converted. No value changes.

### Corrected

- **A replacing save changes its destination by one rename only and never undoes it.** When another program changes
  the destination or the temporary name while the save replaces it, nothing is moved back: the original file stays
  under the temporary name, and the save never overwrites or moves back another program's file. The destination is
  opened before it is looked at, and the previous file is removed only while the temporary name is still that held
  file (Linux cannot remove a name through a descriptor: a change of that name in the instant before the removal is
  neither prevented nor detected, and the entry then at that name is removed). A previous file that cannot be removed after a successful save is kept
  and reported as a warning with its path.
  `ReplaceInterfered` states what is at the destination and at the temporary name, each with its absolute path and its
  condition (this save's checked file, the original file, another program's entry, nothing, or could not be checked),
  and never says that anything was restored. Where the destination is the checked file but another entry was
  displaced (an arrival between the save's look and its exchange), that entry now stays under the temporary name
  (`published = True`, `restored = False`, `left`) instead of the exchange being undone. The undisturbed save is
  unchanged.

### Corrected

- **Replacing saves never move an entry back.** When the destination is not the checked file after the one
  exchange, nothing is moved back (an undo is a second rename by name and could move another program's completed file
  away from the name); the entries are reported (`published`/`restored` False, `left`). The exchange is never undone
  (see the correction above). An observation that fails is reported
  as unknown (`None`), never as absent. A private staging folder is removed only while its name is still the folder
  the save holds.
- **Exclusive fallbacks.** The no-replace rename is made only while the staged entry is the checked file, and a
  mismatch after it is never moved back (`published = None`, `left` = the name). The copy fallback's error states what
  the name holds after its cleanup (nothing; an unverified copy that could not be removed; an entry that could not be
  checked; another program's entry), never "the copy was removed" when it was not.
- **The command's files.** Created with mode 0666 through the kernel (umask and default ACL apply, as for any new
  file; no later mode change). A name that cannot be checked after a failure is reported as such, never as "nothing
  was published". `mining_result.json.gz` published with its folder synchronisation failed is listed in the run record
  and reported as "published, durability unconfirmed".
- **Concept queries.** `ConceptSet.incidence`, `transform` and `concept_occurrences` check the caller's graphs with the
  registered graph-key and UTF-8 rules (E-rc25-01), as the pattern functions do.
- **Engine load.** The engine is loaded from a sealed in-memory copy made while the file is hashed, so the bytes loaded
  are the bytes hashed; where `/proc/self/fd` cannot reach that copy, nothing is loaded (no load by path).
- **Documents.** The publication and loader guarantees state these outcomes; the support module's float example is a
  true one.

### Changed

- The command's own JSON files (`patterns.json`, `arcs.json`, `graph_patterns.json`, `frequent_population.json`,
  `run_record.json`) are written through the package's one publication mechanism, the one `mining_result.json.gz` already
  used: staged without a name, synchronised, the stored bytes read back and checked against the bytes written, then
  published exclusively by a hard link (an existing name is never replaced), and the folder synchronised (E-rc25-44).
  Before, they were created directly under their final names, and a failed write left the bytes written under the name.
  Now a failed write publishes nothing under that name, and the stop message says so ("nothing was published under
  NAME"); a failed run record gives "the run record could not be written (…); nothing was published under
  run_record.json; do not use this folder". If an entry is found under the name after a failure (for example a failure
  after the link), the message never says "nothing was published": it says "NAME was not confirmed as published by this
  run; an entry was found at PATH; do not use it". A file published before a later failure stays and is listed in the run
  record. A folder that cannot be synchronised after a publication stops the run with "published, durability
  unconfirmed". The separate writing path of the command is removed.
- The arc check of `load_result`, the saves and the snapshot routes (E-rc25-42) visits the arcs grouped by their general
  pattern, with one set of each general extent, instead of reading the whole general extent for every arc. The same
  arcs are refused with the same messages (the first failing arc in the file's order decides); about 40 % less time for
  that check on large results.

### Changed: arcs and the universe (E-rc25-42, E-rc25-43)

- **Arcs are strict covers; delta is bounded by each arc (E-rc25-42).** For every arc `[general, specific]` whose two
  extents are known, the specific extent must be strictly inside the general one, and the general pattern's delta
  must be at most |Ext(general)| - |Ext(specific)| (the definitions in docs/OUTPUTS.md and docs/ATTRIBUTION.md). An arc
  between equal extents (a self-arc included), incomparable extents or in the reversed direction, and a delta above
  that bound, are refused by every result save and `fca.save` (nothing written), `streaming_interchange.build_document`
  (list or iterated arcs), `load_result` (its fixed text), and `compute_intents`, `Miner.intents` and `fca.build`
  (before the engine is called; before, these accepted a self-arc). Classes: `InterchangeError` on the memory-saving
  routes and `build_document`, `sgpminer.Error` elsewhere. Engine-made results always satisfy both conditions; valid
  covers, including delta exactly at the bound, are unchanged. Not covered: the covering minimality (no stable pattern
  between the two). `fca.load` applies the same rule to the arcs (`sgp_arcs`) of a concept set (see "Changed:
  retained delta, concept-set universe, intents and arcs" above).
  Cost: loading a large result takes longer (measured about one third more on the largest results tried); peak
  memory is unchanged.
- **Universe consistency (E-rc25-43).** `load_result` refuses a file whose recorded support universe differs from its
  universe's, or whose recorded selection (a non-empty `object_universe`, else a non-zero `objects`) does not equal
  its universe; `objects` 0 with an empty list records no selection and is not compared. `fca.load` refuses a concept
  set whose `object_universe_id` does not equal the id derived from its object ids, universe, support universe and
  object-ID method (before, it was checked only as text). Both refuse with `sgpminer.Error` and the loader's fixed
  text. The engine and the package's writers write agreeing values.
- **Tests.** `test_rc25_passs`; test fixtures that contradicted these definitions (an arc between
  equal extents, a reversed arc, a delta above an arc's bound, an object-universe id that was not derived) were
  corrected to valid values; no assertion was loosened.

### Simplified

- **One pair rule and one loop rule for saved graphs.** The duplicate-edge rule of the graph checks and the
  "simple, without loops" rule of the saved-result rechecks (result loader and save routes) now use the same two
  rule functions of the package's rule module instead of four separate copies. No input is accepted or refused
  differently; the refusal texts are unchanged.

### Corrected

- **The engine's writer, named staging.** Where no unnamed staged file can be made, the file the engine's writer leaves
  at its staged name is identified once, right after the writer returns or fails; only that file is checked, published
  or removed. An entry put at that name by another program is never published or removed: the save is refused (or the
  writer's error stands), the private folder is kept and the entry is named in a note on the error.

### Corrected

- **Ordinary saves (publication).** A directory at the destination is refused with `IsADirectoryError` (as v1.5), before
  anything is moved. The exchange is made once, never retried; a save is published only if the name then refers to the
  checked file and the displaced entry is the one found there just before. `published`, `restored` and `left` of
  `ReplaceInterfered` are computed from the entries' identities; an entry the save did not make (another program's
  file, or the original file) is never removed and is reported by its absolute path in `left`; the
  engine's writer's private folder that holds it is kept.
- **Exclusive saves.** The last-resort copy is published only while its name still refers to the verified copy; a
  name that does not refer to the checked file after the no-replace rename is never moved back and is reported as
  possibly published (`published = None`, `left` = the name).
- **Engine load.** The engine is loaded from the bytes whose SHA-256 was checked (from a sealed in-memory copy, see
  the later correction above; never by its path), and its mapping is confirmed (fail closed); the later check returns that recorded digest and reports CHANGED if
  the path names another file.
- **Tests.** One selection rule (`tests/_selection.py`, `admit()`) for the runner and every test that loads other
  tests; `test_fixture_isolation` is held out of the default set; `test_rc25_passq` added (with a guard that every
  loader goes through `admit()`).
- **Documents.** The manual's publication, loader and qualification statements corrected to what the code does.

### Changed (interface)

- **One rule per check (E-rc25-01 to -13).** On every route: a list, tuple or dict subclass is read by its stored items;
  a graph key other than `vertex_labels`, `vertex_attributes`, `vertex_sources`, `edges`, `object_id`, `id`,
  `metadata` is refused; text that cannot be written as UTF-8 is refused in Python with the route's class (was
  `UnicodeEncodeError` on some routes); `True`/`False` is refused as a position (edge endpoint, extent or universe
  member, arc, occurrence position, target member); an `int` subclass count or object-universe member is read by its
  value; `adjust_threshold`,
  `include_single_vertex`, `occurrences` and `collect_occurrences` must be exactly `True` or `False` (1, 0, `"false"`,
  `None` are refused). The run setting `support_universe` is compared by meaning on the intent routes.
- **Scientific invariants, the JSON view, the lattice limit and publication (E-rc25-37 to -41).**
  Every result save, `build_document` and `load_result` refuse a pattern whose delta exceeds its extent's size and an
  arc from a pattern to itself (one delta rule and one cover rule). `fca.load` refuses a concept whose delta exceeds
  its extent's size, whose description is not within its intent, or whose extent, description or instance id does not
  follow from the stated content. `ConceptSet.to_json()` refuses a view in which an unescaped identifier has a
  quotation mark or a backslash. `fca.full_lattice(limit=n)` returns at most n extents (was n + 1 when incomplete).
  Every save publishes the checked file through its open descriptor (an unnamed staged file where the system allows
  it); exclusive saves never replace a name (hard link; else an atomic no-replace rename; the copy only as the last
  resort); an ordinary (replacing) save exchanges the file with the destination once, checks it and, on a mismatch,
  moves nothing back and raises the new `ReplaceInterfered` (`sgpminer.ReplaceInterfered`,
  `streaming_interchange.ReplaceInterfered`); the residual race is documented in docs/MANUAL.md.
- **Occurrence rows on the intent and FCA routes (E-rc25-10).** `compute_intents`, `Miner.intents`, `fca.build` and
  `fca.save` do not pass a result's occurrence rows to the engine (a test showed byte-identical outputs with and
  without them on the bundled engine) and do not check them, except in the recheck of a loaded result, which reads them
  as before. For any other result a row of any form (for example one outside its graph) is no longer refused there.
- **Writers: both kept, chosen explicitly.** The caller chooses the writer by the function or option used; there
  is no automatic selection. **For large results use the streaming (memory-saving) route**: `save_result_streaming`,
  `sgp_miner_api.save_result` with the default serializer, or the command's default export. The compiled writer's save
  peak grows by about 430 B per extent element (a result of about 39.65 million extent elements does not fit in
  14 GiB); the streaming writer saved that result in one measured run (see docs/MANUAL.md, the memory use of the
  writers).
- **`load_result`.** Results are now built in Python from the checked bytes in one bounded pass; no temporary copy
  is written to `TMPDIR` (E-rc25-27). The public result representation is unchanged; `fca.load` keeps its compiled
  loader and its documented limitations.
- **Stored-file check (E-rc25-24).** Every result save reads the staged file once, in bounded memory, before it is
  published: the streaming routes compare the raw SHA-256 of the stored bytes with the digest of the bytes written; the
  compiled-writer routes check the stored text against the file's own `content_sha256` (and a `.gz` file must be one
  complete gzip member). Where hard links are not supported, the exclusive copy is also re-read and removed if it differs.
- **Serialization verification by qualification (E-rc25-25).** The per-save prediction of the compiled writer's document
  and the per-save check-load of `fca.save(intents=True)` are removed; correct serialization is shown by qualification
  tests that also detect seeded serialization faults. Qualification-based verification is not a guarantee of correct
  serialization on every future individual save. `fca.save(intents=True)` still compares the predictable members with
  the request in the same stored-file pass.
- **`DurabilityUnconfirmed` (E-rc25-23; corrects a v1.5 defect).** If the file was published but the folder sync after
  the rename or link fails, the save now raises `DurabilityUnconfirmed` (a subclass of the route's class:
  `sgpminer.Error` or `InterchangeError`; attributes `path` and `published = True`) instead of reporting success. The
  published file is kept. The command prints the message and exits 1.
- **Engine identity (E-rc25-15).** With `SGP_MINER_ENGINE_DIR`, only `<dir>/sgpminer/_sgpminer<suffix>` for a
  suffix in `importlib.machinery.EXTENSION_SUFFIXES` (the first that exists) is hashed and loaded. A folder whose module
  is not an extension file (for example a pure-Python `_sgpminer.py`) is refused (exit code 2). The bundled engine is
  unchanged.
- **Attributed graphs (E-rc25-16 to -22).** `mine()` records `input_graphs_sha256` also for attributed
  runs (over the labels resolved under the run's scheme). The memory-saving routes compare it with the graphs given,
  refuse an occurrence that is not an embedding under the resolved labels, and refuse a missing scheme-named attribute.
  `compute_intents`, `Miner.intents` and `fca.build` refuse a result carrying an attributed digest, as before.
- **Attributed populations without a digest (E-rc25-21, -14).** A memory-saving save of all-attributed or mixed labelled/attributed graphs
  whose result has no `input_graphs_sha256` is refused (`InterchangeError`); nothing is written.
- **Digest wording (E-rc25-26).** The streaming writer's returned SHA-256 and the run record's `sha256` for
  `mining_result.json.gz` are the SHA-256 of the bytes written, confirmed by a read of the stored file before
  publication. With the compiled writer the value is `null` (the writer returns no digest); its stored file is checked
  against its own content hash before publication. The earlier phrase "not independently verified" is withdrawn. The
  1.0.0 entry below is history and is not rewritten.

### Tests

- `tests/run_tests.py`: the default set now includes `test_rc25_passl`, `test_rc25_passl2`, `test_rc25_passm` and
  `test_rc25_passn` (the tests of E-rc25-10 and -37 to -41), so they run on the real engine too.
- `test_exact_names` lists `sgpminer.ReplaceInterfered` and `streaming_interchange.ReplaceInterfered` (exception classes,
  E-rc25-41); its exemption digest is renewed for these two rows only.
- The test of the one selection rule (`admit`) and the test that a test module run on its own uses the selected
  engine folder were rewritten: the first builds no test suite of its own; the second runs, in a child process, only
  each such module's lines before its engine import (under a neutral module name), so no test module is imported
  there.

## 1.0.0

### Changed (interface)

- **Repeated-member check precedence (rc24 v1.5; Python only; the compiled engine, mining, the file format and every
  valid result are unchanged).** On `fca.build`, `compute_intents`, `Miner.intents`, `fca.equivalence_classes` and
  `fca.full_lattice` the repeated-member check also stops at the first pattern or population member the engine refuses
  when it reads them (not a dict, a required field missing, a `delta` or `id` it cannot read), so the engine's own
  refusal of a malformed earlier item comes first, as before rc24 v1.3. New default test module
  `test_v15_corrections`. See `docs/MANUAL.md`.

- **Delegated defect corrections (rc24 v1.4; Python only; the compiled engine, mining, the file format and every
  valid result are unchanged).** Every library save opens and holds its destination folder directly after the path
  is converted, before any other input is read or checked, so a change of the working folder or of the folder's name
  while the save validates its inputs can no longer replace or create a file elsewhere; a folder that cannot be opened
  is still reported after every input refusal, with the same error. `ConceptSet.to_json()` checks its view against
  the concept count taken when the concept set was made, not the public list. On `fca.build`, `compute_intents`,
  `Miner.intents`, `fca.equivalence_classes` and `fca.full_lattice` the repeated-member check stops at the first
  member the engine refuses, which keeps the engine's refusal of it first. `fca.load` and `load_result` no longer wait
  on a named pipe with no writer. New default test modules `test_v14_corrections` and `test_v14_native`. See
  `docs/MANUAL.md`.

- **Extents are sets on every route (rc24 v1.3; Python only; the compiled engine, mining, the file format and every
  valid result are unchanged).** A pattern extent that names the same object more than once is now refused also by
  `fca.build`, `compute_intents` and `Miner.intents` ("a pattern's extent names the same object more than once"), and
  a population extent that does so by `fca.equivalence_classes` and `fca.full_lattice` ("a graph pattern's extent names
  the same object more than once"), in `sgpminer.Error`, after that member's own checks and before any engine call;
  one check serves every route, the save routes included. `fca.equivalence_classes` compares extents as sets: the same
  objects in another order (for example [1, 0] and [0, 1]) are one class, given in ascending order (before, they made
  two classes). New default test modules `test_v13_corrections` and `test_v13_native`. See `docs/MANUAL.md`.

- **Save routes and loaders: targeted corrections (rc24; Python only; the compiled engine, mining, the file format and
  the bytes of every valid save are unchanged).** A pattern or graph-pattern extent that names the same object more
  than once is refused on every save route and in `build_document` ("a pattern's extent names the same object more than
  once", "a graph pattern's extent names the same object more than once"), and by `fca.load` and `load_result` (as not
  a valid file); it is never removed or recounted. The memory-saving writer now opens the target's parent folder before
  its first pass (it was opened after it), so a change of the working folder, or of the folder's name, during the first
  pass can no longer publish the file elsewhere or replace another file. A concept set with intents: the loader's
  checks run on exactly the bytes the comparison read (the staged file is not opened again), under the save's one
  input-size limit, and the comparison checks the nesting depth before it parses; `fca.load` reads its limit once.
  On the save routes a diagnostic value is converted only after its name is checked. `ConceptSet.to_json()` refuses a
  view that would not be valid JSON (a control character in a provenance name or value, the engine version or the
  object-ID method) instead of returning it. New default test module `test_targeted_corrections`. See
  `docs/MANUAL.md`.

- **Save routes: one derivation of each value, checks before the engine (rc24; Python only; the compiled engine,
  mining, the file format and the bytes of every valid save are unchanged).** A concept set with intents is checked
  before publication by a comparison of its staged bytes with the request (canonical text, gzip stream, content hash,
  every member that does not depend on the intents, the concepts' deltas, extents and ids, each description within its
  intent, and empty occurrence lists, which the engine's writer always writes) and by `sgpminer.fca.load`'s own checks
  and load on the staged bytes; the earlier hand-written read-back of such files is removed. Such a save inherits the loader's
  input-size limit (2 GiB, or `SGP_MINER_MAX_INPUT_BYTES`) and needs temporary space for the loader's private copy;
  a value of `SGP_MINER_MAX_INPUT_BYTES` that cannot be read is refused with the settings, before any engine call.
  A result part that a route's writer always reads and that is missing is refused with "a result part is missing:
  'PART' (see docs/MANUAL.md, 'Supported input types')" before any file or engine call (was a `KeyError`). A size
  prediction that cannot be made is refused before the engine's writer is called. The diagnostics are refused in
  stored order (name, NUL character, value) after the provenance. Stale saved occurrences are refused before any
  engine call. The memory-saving writer holds the target's parent folder open from before its first pass to the end of the save (it needs read
  permission on it) and publishes relative to it. `build_document` takes negative counts as earlier versions did.
  New default test modules `test_required_members`, `test_save_regressions`, `test_v11_a1_mine_settings_refusals`,
  `test_v11_a2_mine_cap_boundary` and `test_v11_a3_save_range_refusals`. See `docs/MANUAL.md`, "Supported
  input types" and "Saved identities, the raw scheme and the engine's staged write".

- **Save routes: simplified (Python only; the compiled engine, mining, the file format and the bytes of every valid save
  are unchanged).** One save function for the engine's writer (private folder made and used by descriptor only; the
  staged file opened once, without following links or blocking; a predictable save is read back by one content hash
  against the prediction, and a concept set with intents by a comparison with the request and by `fca.load` itself
  (see below); only the verified file is
  published, except where the command's exports fall back to a copy because the system does not support
  hard links: the copy of the verified file is then published and not read back again, see `docs/OUTPUTS.md`); one path
  conversion (`os.fspath`; bytes and other objects refused), one destination rule (the path's own parent, resolved by
  the system) and one gzip rule (the whole path's file-system bytes) on every route; `save_result_streaming` accepts only the graph contract 'GC1'; negative counts are
  refused with the settings on the memory-saving routes; a given `objects` or `object_universe` on a result save is
  compared with the record's selection; a pattern id that is not text is "not valid"; a diagnostics name that is not
  text is refused on every route; a hash read-back refusal names 'content'; a predictable `.gz` save is size-checked
  from its prediction (no measuring copy). New default test module `test_save_simplification_checks`. See
  `docs/MANUAL.md`, "Saved identities, the raw scheme and the engine's staged write", and `docs/OUTPUTS.md`.

- **Save routes: derived values (Python only; the compiled engine, mining and the file format are unchanged).** Every
  save route derives the token and definition, the object identities, the object universe and its identity and each
  graph pattern's canonical text once in the save request; stored identities must be well formed, carry the save's
  token and follow from the request; the raw scheme is one private value (`RAW_LABEL_SCHEME` is never read by a save;
  schemes without `edge_attributes` are accepted everywhere; NUL characters in attribute names are written in full);
  provenance is checked item by item; the engine's writer writes into a private staging folder, the file is read back
  against the request and replaces the target only if it matches (staged files are removed by descriptor after any
  failure); `fca.save` reads `intents` once and writes the record's selection; the path is converted once; the routes
  that reuse a run refuse values that cannot be read; the loaders refuse an adapter method of another
  `object_id_scheme`. See `docs/MANUAL.md`, "Saved identities, the raw scheme and the engine's staged write".

- **Save routes: measurements and refusal order.** A `wall_seconds` or diagnostic value that is not finite, or whose
  `%.6f` text would exceed 63 bytes, is refused on every route before anything is written; checks that need no engine
  call refuse first; a 'raw'-named scheme with other attributes is refused before the run settings on every route; a
  read-back that fails in any way is a refusal ('content'), and the staging folder is always removed.

- **Save routes: one private save request (Python only; the compiled engine, mining and the saved file format
  are unchanged).** Every save route, the graphs of `load_result(path, graphs)` and `build_document` first read their
  inputs once into one private request (its own tuples and dicts, never changed after it is built and never handed to your
  code; the compiled engine receives plain dicts and tuples); the checks, the comparisons with the run, both
  serializers and the compiled writer read only that request. The memory-saving serializer takes the label-scheme token,
  the object identities and the object-universe identity from the request (derived once), not from your objects.
  - **Label scheme**: exactly what `mine()` accepts, on every save route (a `dict` subclass or other mapping, a `deque`,
    generator or other iterable, a `str` subclass, or an unknown key is now refused with `mine()`'s text).
  - **Settings of the command's private helper** `result_writer._write_result` (not a supported interface): an exact
    `dict` only, checked before it is read.
  - **Identities**: a malformed or incomplete stored identity is refused ("the result's graph identity is not valid");
    `object_id_scheme` is compared with the run's; a result whose `effective_config` cannot show a compared setting is
    refused ("the run's setting 'NAME' cannot be read from the result's record").
  - **Order**: an unknown setting name is refused before anything else is read; provenance values and measurements are
    refused before any engine call.
  - `support_universe` and `tie_rule` values outside their spellings are refused on every save route before the engine
    is called; the `provenance` setting follows `mine()`'s rule on every save route.
  - `build_document` (not a save) no longer applies the save-only checks; an edgeless graph without an `edges` key is
    saved by the memory-saving serializer.
  - The conformance matrix (`tests/save_contract.tsv`) now has cases for every row: 10,058 cases (the 6,413 of an earlier
    entry belong to that earlier version). Memory for this change was measured on its final code on every save route, R1 to R8 and `load_result(path, graphs)`, with occurrences off and on (`docs/RAM_OPTIMIZATION.md`, "Measurements of this version"): no route's Python allocation peak is above the previous version's.

- **Save routes: the input is read once, and the value checked is the value used (Python only; the compiled engine,
  mining and the saved file format are unchanged).** `sgp_miner_api.save_result` with either serializer, the command's
  export, `sgpminer.save_result`, `sgpminer.fca.save` and the graphs of `load_result(path, graphs)`:
  - **One reader.** The result is read once, field by field, by the same reader on every route; a value of a kind its
    field does not accept is refused by its type without being read (before, the two writers first copied every container
    whatever its field, and a mapping given where a list was expected had its `items()` called before the refusal). A dict
    occurrence row with any key other than `graph`, `host_vertex` and `host_source` is refused on every route (before, the
    memory-saving writer dropped a key that was not text and accepted the row). Keys that no field has are not read or
    copied; tuples become lists in the private copy. A graph's `metadata` and `id` are not used or copied. A graph
    pattern's `vertex_sources` must be a list or tuple of text.
  - **One settings snapshot.** The settings are read once; the `object_universe` setting is copied before any true/false
    setting is evaluated; whole numbers are read by their stored value, and that value is the one compared with the run,
    passed to the engine and written (before, the memory-saving writer could record the value of an `int` subclass's own
    conversion). A whole-number setting that is not a whole number is refused ("'NAME' is not a whole number"); members of
    the `object_universe` setting are checked on every route (whole numbers, positions of the graphs, each once). A name
    that is not a setting is refused before anything is read.
  - **`collect_occurrences`** is accepted by every save route as another name for `occurrences` (before, only by the
    memory-saving writer); both given with different truth are refused.
  - **Provenance values and measurements** are made text or numbers once, before anything is made, on every route (before,
    the engine's writer refused them after its staging folder was made, and the memory-saving writer converted the
    measurements on each pass). `engine_version` must be text.
  - **Attributed graphs:** attribute names and values, and attributed edge labels, must be text (an attributed edge label
    a dict of text); `load_result(path, graphs)` refuses an attributed-only graph before its loader.
  - **Identity rechecks fail closed** on the save routes and `load_result(path, graphs)`: a result carrying an identity
    that cannot be established from the graphs given, or whose saved patterns cannot be rechecked, is refused (before, the
    check was skipped). A record universe given as a `range` is rechecked as its own members.
  - `streaming_interchange.build_document` (not a save) resolves its settings first again and accepts an arcs iterable
    that is not a list, checking each arc as the document is built.
  - `RUN_ME.sh` resolves `TMPDIR` physically (`cd -P`) and makes its log folder under the resolved path.

- **rc19: one documented input contract for the functions that save a result (Python only; the compiled engine,
  mining and the saved file format are unchanged).** `sgp_miner_api.save_result` with either serializer, the command's
  export, `sgpminer.save_result` and `sgpminer.fca.save`, and the graphs given to `load_result(path, graphs)`, now
  accept the input types listed in `docs/MANUAL.md`, "Supported input types", and refuse everything else with a fixed
  text. These are compatibility changes:
  - **Refused now (accepted or refused later before):**
    - In a sequence field, a generator, iterator, `collections.deque`, `set`, `frozenset`, `dict`, dict view, `str`,
      `bytes` or other iterable is refused by its type, before it is read ("a result or graph part is not a supported
      type: 'FIELD' must be a list or tuple (see docs/MANUAL.md, 'Supported input types')"). Lists and tuples, including
      their subclasses (read by their stored items), are accepted as before. Before, `sgpminer.save_result`, `fca.save`
      and the graphs of `load_result` read such values once and converted them (a `set` in its own iteration order, so
      the order of an occurrence's host vertices could be misread), and the memory-saving writer kept them as given and
      refused most of them late or wrote them.
    - A `range` is accepted only for `object_universe` (in the record and as a setting). Before, `sgpminer.save_result`
      and `fca.save` also accepted it for extents and host vertices.
    - `True` and `False` are refused as an edge endpoint of a graph or graph pattern, an arc item, a pattern's `delta`,
      the record's `objects`, `input_graphs` and `final_threshold`, the settings `objects`, `min_support`,
      `delta_threshold` and `max_graph_size`, and a member of the `object_universe` setting, on every save route,
      the memory-saving writer included (the texts are in `docs/MANUAL.md`). Before, the engine package's save routes
      wrote some of them as 1 or 0, and the memory-saving writer wrote some of them into a file that could not be
      loaded.
    - A value that is not a whole number in a whole-number field (a `float`, text, `None`) is refused in Python
      ("'FIELD' is not a whole number"; "an occurrence position is not a whole number"). Before, it was left to the
      compiled binding on the engine package's routes, or written as given by the memory-saving writer (a file that
      could not be loaded).
    - A value that is not text, or not encodable as UTF-8, in a text field (vertex labels and sources, edge labels, a
      graph pattern's `id` and `canonical`, the items of a dict occurrence row's `host_source`) is refused in Python
      ("'FIELD' must be text"). Before, it was left to the compiled binding, or the memory-saving writer failed while
      writing.
    - A field that must be a dict, given as another kind, is refused with "... 'FIELD' must be a dict ..." (the engine
      package's own functions) or "... 'FIELD' must be a dict or a mapping ..." (`sgp_miner_api.save_result`). This is
      new for a `provenance`, `diagnostics` or `effective_config` that is not a mapping given to
      `sgp_miner_api.save_result` (before, the memory-saving writer failed while writing).
    - An edge endpoint of a graph that is not one of its vertices is refused by the memory-saving writer too (before, it
      was not checked there).
    - The `vertex_sources` of a graph given to a save must be empty or have one entry per vertex, as in `mine()`
      ("graph N: 'vertex_sources' must be empty or have one entry per vertex"). Before, this was not checked on the
      save routes.
    - A pattern's `delta` and the record's `input_graphs` and `final_threshold` must be from 0 to
      18446744073709551615 ("'delta' must be from 0 to 18446744073709551615", and the same for the other two), and the
      record's `objects` from 0 up, on every save route.
    - A dict occurrence row whose `host_source` differs from its graph's `vertex_sources` at its host vertices (or is
      not empty when the graph has none) is refused on every route ("an occurrence's host sources are not its graph's
      vertex sources at its host vertices"). Before, the memory-saving writer wrote such a row as given: a row with the
      wrong number of sources gave a file that `load_result` refuses, and a row with wrong values was found only by
      `load_result(path, graphs)`.
  - **Accepted now (refused before):**
    - A dict occurrence row `{graph, host_vertex, host_source}` (the form of the saved file) is accepted by
      `sgpminer.save_result` and `fca.save` (before: "an occurrence must have exactly 2 items") and by
      `sgp_miner_api.save_result` with `SGP_MINER_SERIALIZER=engine`, under the sources rule above. It is saved as the
      equivalent pair.
    - With `SGP_MINER_SERIALIZER=engine`, `sgp_miner_api.save_result` accepts the mappings that the memory-saving writer
      already accepted: a graph, result, record, pattern, graph pattern or occurrence row that is a
      `collections.abc.Mapping`, a result or record read like a mapping, and `provenance` or `diagnostics` given as any
      object with `items()`. They are read once into dicts before the engine package's save is called. The engine
      package's own functions still take dicts only.
    - A list or tuple subclass whose own `__iter__` gives other items than it stores is accepted on every save route
      and read by its stored items.
  - **Texts and order:**
    - A refusal by this contract comes before any file or staging folder (`.sgp-export-*`) is made and before the
      engine is called, on every save route. An input with a contract defect and another defect gets the contract text.
    - For a loaded result, an occurrence whose labels or edges do not match its graph gets "the supplied graphs do not
      match the saved result" also from the memory-saving writer (before, it gave the occurrence-check text).
    - On `sgpminer.save_result`, `fca.save` and the graphs of `load_result`, the earlier texts for unsupported
      containers (for example "graphs must be a sequence of dicts" or "graph must be a dict") and their `TypeError` are
      replaced by the contract texts with `sgpminer.Error`. The functions that do not save keep their texts.
    - In the private copies, an `int` or `str` subclass in a whole-number or text field is replaced by its stored value,
      so the value written is the value checked (a `str` subclass's own `encode` can no longer change what the
      memory-saving writer writes).
    - The memory-saving writer's second-pass check ("the result read differently on the writer's second pass") stays,
      but a one-pass iterator in a result is now refused before it is read.
  - **Copies:** the graphs are copied once at the start of every save, and for `load_result(path, graphs)` (a dict graph
    by its stored items, a mapping graph by one call of `items()`); the checks, the run check and both writing passes of
    the memory-saving writer read only that copy. Before, the memory-saving writer read the caller's graphs in each
    pass. `sgpminer.save_result` and `fca.save` now also copy the record's `effective_config`.
  - **Differences between the save routes that remain** (`docs/MANUAL.md`, "Supported input types"): results of
    attributed graphs are saved by the memory-saving writer only, so for them acceptance depends on
    `SGP_MINER_SERIALIZER`; mappings that are not dicts are accepted by `sgp_miner_api.save_result` only, and the texts
    differ accordingly; `fca.save` checks occurrence rows only to recheck a loaded result
    (E-rc25-10), because it does not write them; the error class differs by function (`InterchangeError` from the
    memory-saving writer, `sgpminer.Error` elsewhere, `TypeError` for `max_pattern_number` given as `True` or `False` on
    the engine package's own functions). Acceptance does not depend on the serializer except for these.
  - **Corrections of earlier statements.** Earlier entries of this changelog (rc18) and `docs/MANUAL.md` said that the
    save routes refuse `True` and `False`. That held for occurrence positions, for extent and record object-universe
    members, and for `max_pattern_number`, but not for the `object_universe` setting, arc items, `delta`, edge
    endpoints or the record's counts. The full list is now in `docs/MANUAL.md`.
- **rc19: test runner and verification script (tests and scripts only).**
  - `tests/run_tests.py` resolves `TMPDIR` (or `/tmp`) once to its physical path, and uses that one path for the
    containment check, for making its own folder and for the check after the folder is made, which also confirms that
    the folder was made in that path (otherwise the run is refused through the cleanup). Before, the check used the
    resolved path but the folder was made under the path as spelled, so with a link followed by `..` it could be made
    in another folder, be left behind and be reported wrongly.
  - `tests/run_tests.py` compares the identity of every folder on the temporary folder's path with every folder of the
    package, not only with the package folder, so a second mount of a package subfolder on the same device is refused.
    A second mount with a different device number is still not detected (`INSTALL.md`).
  - `tests/run_tests.py` refuses a relative or nonexistent `TMPDIR` with "TMPDIR must be an absolute path to an existing
    folder" (before, it said "TMPDIR is inside the package folder"), and keeps "TMPDIR is inside the package folder" for
    that case. `INSTALL.md` now states these rules and the limitation about the script file the shell opened.
  - `RUN_ME.sh` resolves `TMPDIR` to its physical path and refuses one that is the package folder or inside it before it
    makes any folder. Before, `mktemp -d` made the log folder inside the package first, and the script then removed it
    and refused. The check after the folder is made stays. A relative, nonexistent or unresolvable `TMPDIR` is refused
    before anything is made.
  - `RUN_ME.sh`: the three refusals about the log file (it already exists, it cannot be created, it is not a new empty
    file) now remove the new log folder if it is empty, or print a `cleanup:` line naming it. Before, the folder was
    left without a message.
  - `tests/test_streaming_occurrence_positions.py`: the helper that compares saved bytes keeps the ending of the file
    name and checks that a `.gz` name gives gzip bytes and any other name does not. Before, a counter after `.gz` made
    those saves plain JSON, so the comparisons named `.gz` did not test compressed files.
  - New test module `tests/test_runner_base_checks.py` (in the default set): unit tests of the runner's base-folder
    checks above.
  - New test modules `tests/test_save_contract_matrix.py` and `tests/test_save_contract_matrix_valid.py` (in the default
    set): the supported-input contract checked case by case from `tests/save_contract.tsv` (6,413 cases). Every refusal
    is checked with a stand-in engine (no compiled engine is loaded); only accepted, valid inputs are written and loaded
    by the real engine, with the bytes of the plain form. The default set is the set used after the qualification of version 1.0 (`docs/MANUAL.md` §1).
  - Documents: the default set is described as the set used after the qualification everywhere; the memory-saving
    writer "does not materialize the whole JSON tree" of the document; the equivalence scale limit refers to the
    shipped equivalence cases; the text for a loaded result whose occurrences do not match; `fca.save`'s recheck of a
    loaded result.

- **Δ at threshold 0.** At threshold 0, each kept pattern's Δ is now computed exactly by its definition (before, some patterns could be reported with Δ = 0, and a threshold raised from 0 at the pattern cap could then remove patterns or stop on an equal-Δ tie). Threshold 0 does not override the other limits (pattern cap, threshold raising, tie rule, support and size limits) and does not guarantee the full unpruned lattice; the results are the closed extents of the reported pattern stream whose Δ is at or above the final threshold (which the adaptive policy may raise above the requested one). Results at thresholds of 1 or more are unchanged.
- **The requested Δ threshold now applies also when the search finds no frequent pattern.** Before, the pattern of all
  objects (Δ = the number of objects N) was returned even when N was below the requested threshold; now it is returned
  only when N is at least the threshold, on every route (`mine`, `Miner`, `mine_by_group`, the command and
  `stablegraph_run`). All other results are unchanged.
- **`stablegraph_run` reports output-file failures.** When the `--out`, `--patterns` or `--stats` file cannot be opened,
  written or closed, it prints "cannot write PATH" and exits with code 1 (before: a crash for `--patterns`/`--stats`, or
  exit code 0 with a short file). Successful runs write the same bytes.
- **The engine's save route checks more before writing (Python binding).** An occurrence that maps to a vertex outside
  its graph is refused also when the graph has no vertex sources, and a non-numeric `wall_seconds` or diagnostic is
  refused before the file is touched.
- **The command's output folder is made with mode 0700 and checked by identity.** A parent folder that other users can
  write to (without the sticky bit) is refused; the folder is used only if it is the one just made (see
  `docs/OUTPUTS.md`, including its limits).
- **Stricter types (Python only).** `enumerate_frequent`'s `expand` and `output`, and `mine_by_group`'s `provenance`, must
  be a dict or None; `fca.load` refuses a concept-set file whose explicit object universe list does not have `objects`
  entries.

- **Run record (Python and documents only; the engine, mining and the saved format are unchanged).** After a failure
  the command renames, replaces and removes nothing: a run record written just before the folder was moved stays in the
  moved folder, with "a run record may remain in the moved folder; do not use it" (before, it was taken back by name,
  which could remove or replace another entry). The
  memory-saving writer refuses two label-scheme keys with the same text at once; the engine's save route names a
  True/False universe or extent member where its range is checked, and no longer replaces another error with that text;
  `enumerate_frequent` checks the spellings of `expand` and `output` keys before resolving two keys with one spelling;
  measurements are converted only by a float or index conversion, as the engine converts them; `Miner.intents` refuses a
  setting name that is not exactly text also when its settings are not a dict; `output_error_check.py` exits with the
  skip code 77 when its /dev/full cases cannot run. Documents: MANUAL (scheme token, concept-set count, the checks left
  to the engine's loader), INSTALL (test counts), OUTPUTS (run record).

- **Corrections (Python, tests and documents only; the engine, mining and the saved format are unchanged).**
  After a failed `mining_result.json.gz` write, the command leaves the staging entry in place also where the output
  folder is used by name, and its stop message says a staging entry may remain; the engine's writer refuses the export
  where it cannot write through the held output folder, instead of writing by name; both result writers refuse a
  provenance or diagnostics name that contains a NUL character before any file is made (`load_result` refuses such a
  file), and `mine()`, `Miner.mine()` and `mine_by_group()` refuse such a `provenance` name instead of cutting it.
  Documents: CHANGELOG, OUTPUTS, MANUAL and RAM_OPTIMIZATION (publication by link or by copy; the copy route is not
  atomic).

- **Corrections (Python, tests and documents only; the engine, mining and the saved format are unchanged).**
  The memory-saving writer refuses, before any file is made, a provenance value that is not text (`load_result` refuses
  such a file) and a result or record that it could not read as a mapping (its checks could not be applied). Refusing a
  provenance or diagnostics name that is not text runs no attribute hook of the name's metaclass. Documents: the
  writer's memory is described as growing with the result (no constant-memory claim), the graph-pattern documents are
  built as a list, the mapping-lookup limit for provenance and diagnostics, and the population identity's ordered
  representation.

- **Corrections (Python, tests and documents only; the engine, mining and the saved format are unchanged).**
  The memory-saving writer's copy is keyed by object and copy rule: a dict used both in an ordinary field and in
  provenance or diagnostics is copied separately for each, so a name that is not text there is refused as before
  instead of being dropped. True/false settings are evaluated once by their truth as given, before the settings are
  copied (as before). A provenance or diagnostics name that is not text is refused as before without being hashed.
  A result or record read like a mapping without being registered as one (`__getitem__` with `items()` or `keys()`) is
  converted like a dict, so the NUL-name check and the run check apply. Documents: the result-sized copy and its
  measured memory, the copy and subclass description per route, and the `population_identity` docstring.

- **Corrections (Python, tests and documents only; the engine, mining and the saved format are unchanged).**
  The memory-saving writer reads the items of a result or record that is not a dict once and refuses, with its fixed
  "must each be a dict or a mapping" error and before any file is made, items that are not pairs (for example an
  `items()` that returns the dict itself). Documents: the writer's text is passed on in chunks of about 1 MiB (a smaller
  document is held whole at that step), and the population identity is sensitive only to changes that alter its
  ordered representation (equal identities do not show the same graph order or vertex numbering).

- **Corrections (Python, tests and documents only; the engine, mining and the saved format are unchanged).**
  At the start of a save the memory-saving writer converts the whole result into one plain copy, every level read once
  (the record, its run settings and their label scheme, provenance, diagnostics, patterns, arcs and graph patterns), and
  the label scheme and settings given likewise; the run check, the NUL-name check and both passes read only these
  copies. A result or record that is a mapping but not a dict (for example `types.MappingProxyType`) is converted the
  same way, so the same checks apply. A `str`-subclass key is read as its text without calling its methods. A library
  save's staging name keeps its earlier length (`.partial-` and 8 characters); the command's keeps 12 hex
  characters; staging works where `os.O_NOFOLLOW` does not exist. MANUAL §8 states what is copied, which routes accept
  subclasses, and the sticky-bit exception for the parent folder.

- **Corrections (Python, tests and documents only; the engine, mining and the saved format are unchanged).**
  The memory-saving writer takes one plain snapshot of the result's record (with its provenance and diagnostics),
  checks that snapshot and writes only from it in both passes; `Miner.intents` reads a settings dict once and checks
  and uses that copy; an empty `label_scheme={}` is refused also by the memory-saving writer, as by `mine()` and the
  engine's writer (before, it was saved as the raw scheme); the command's stop message names a possible staging entry
  after every failed interchange export; where the output folder is used by name, the staging file is
  `mining_result.json.gz.partial-` followed by 12 hex characters; the engine's writer checks `/proc/self/fd` before it
  makes anything in the held output folder. Documents: MANUAL §8 "Operating scope and limitations" (new), the engine
  writer's `/proc/self/fd` condition, the population identity's dependence on edge endpoint order, and the limits of
  the output-error check.

- **Corrections (Python, tests and documents only; the engine, mining and the saved format are unchanged).**
  `Miner.intents` reads each pair of a non-dict settings object once, and checks and uses that copy; measurements are
  converted only by a float or index conversion defined in the type's own classes (a metaclass can neither hide nor
  invent one), and every failed conversion gets the fixed text; the engine's save route names a True/False
  pattern-extent member at that member's range check; `enumerate_frequent` reads each filter dict once; `load_result`
  refuses a file with a NUL character in a provenance or diagnostics name; after a failed `mining_result.json.gz`
  write, the command leaves the staging entry in its output folder instead of removing it by name; the memory-saving
  writer gets a snapshot of a label-scheme dict, never the raw scheme in its place. Documents: MANUAL (run record,
  loader checks left to the engine and their messages), OUTPUTS (staging entry), CHANGELOG.

- **More checks (Python, tests and documents only; the engine, mining and the saved format are unchanged).** Both loaders
  require a graph-pattern ID to be exactly `SGP1.`, the file's label-scheme token, `.` and the digest of its canonical
  text; `fca.load` refuses a concept-set file whose `objects` is larger than its input graph count; a key of
  `enumerate_frequent`'s `expand` or `output` that is not one of its keys is refused ("'expand' has a key that is not one
  of its keys", the same for `output`); the memory-saving writer copies the label scheme's lists, refuses two scheme keys
  with the same text as the engine package does, and counts an empty list subclass as no object list, as the engine's
  save route does; the engine's save route converts a measurement as the binding does and gives the fixed text for any
  failed conversion, and names a True/False position before a range error; the command leaves an entry that is not its
  own run record at that name in place. A golden check compares whole graph-pattern rows, and a new source test checks
  `stablegraph_run`'s output-file failures.

- **Only the `.tve` and `.txt` endings select the t/v/e reader.** A file with any other ending is read as JSON unless
  `--input-format` (or `read_graphs(..., fmt=...)`) says otherwise; `.tve` and `.txt` files are read as before.
- **The C++ shorthand for the three alternative settings is removed** from the public header (`sgpminer.hpp`) and
  from `stablegraph_run`, which now refuses its shorthand option like any unknown option. Set the three settings
  explicitly for the same results: `include_single_vertex = false`, `support_universe =
  SupportUniverse::kAllTransactions` and `tie_rule = TieRule::kEvictAllTied` on `Config`, or `--single-vertex exclude
  --support-universe all --tie evict-all`. Each setting, its default and its effect are unchanged.
- **A result whose object universe names the same object more than once is refused (Python only).** `save_result`
  (both writers) refuses it with "the object selection names the same object more than once"; `load_result` refuses
  such a saved file as not a valid mining result. `mine()` never gives one; valid results and files are unchanged.
  `compute_intents`, `Miner.intents`, `fca.build`, `fca.save` and concept-set loading already refused it.
- **An explicitly empty object selection is refused (Python only).** `object_universe` given as an empty list, tuple or
  range is refused with "the object selection is empty; give at least one object, or leave it out to use all graphs" by
  `mine`, `Miner`, `mine_by_group` (before the graphs or any group is read), `save_result` (both writers),
  `compute_intents`, `fca.build`, `fca.save`, `enumerate_frequent` and `fca.full_lattice`. Leaving it out, `None`, the
  defaults and `objects=0` still select all graphs; non-empty selections are unchanged.
- **Corrections (Python only; the engine, mining and the saved format are unchanged).** Whole-number checks read a
  value's type only; `load_result` reads a text path's `.gz` ending once; the memory-saving writer reads graphs given as
  a list or tuple subclass once by their stored items and refuses an arc that refers to a pattern not in the result (as
  the engine's save route does); a private copy's cleanup keeps the first error when closing fails and reports a private
  folder that was moved away; the launcher exits with code 1 whenever its final flush fails, also after code 2 and after
  `--help` or `--version`.
- **Corrections (Python only; the engine, mining and the saved format are unchanged).** `mine_by_group` checks the
  settings before it reads the graphs or a group; `Miner.intents` refuses a held setting name that is not exactly `str`;
  snapshots prefer an exact `str` key and refuse two `str`-subclass keys with the same text; routes that read labelled
  graphs only no longer read `vertex_attributes`; true/false settings are read once before they are compared;
  `enumerate_frequent` passes a first-graphs `object_universe` as `objects`; the memory-saving writer refuses a range
  universe of the wrong length, `True`/`False` members and arcs of other than 2 items; the command keeps completed files
  in a failed run's record, leaves a run record written before its folder was moved in place (see "Run record" above), checks `--object-universe` bounds before expanding a range, and exits with code 1 when its output
  cannot be flushed. See `docs/MANUAL.md`.

- **The routes that reuse a run check its graphs and settings.** `save_result` (both writers and the command),
  `compute_intents`, `Miner.intents`, `fca.build` and `fca.save` refuse graphs that are not the run's graphs (their number,
  then the new `record["input_graphs_sha256"]` that `mine()` adds, or a loaded result's stored object identities), and
  settings that differ from the run's where their output depends on them (docs/MANUAL.md, "Reusing a run"). A result
  without an identity is not verified and is handled as before. The saved format is unchanged, and files saved before
  load as before.
- **Counts outside the engine's range are refused outside mining.** `objects`, `min_support`, `delta_threshold` and
  `max_pattern_number` must be from 0 (1 for `min_support`) to 18446744073709551615 on the routes above and on
  `enumerate_frequent` (`ValueError`); the engine would read a negative value as a very large one.
- **`fca.load` refuses concept-set number text that is not in the writer's form** (`wall_seconds` and diagnostics), as
  `load_result` already did for result files.
- **`fca.load` refuses a concept-set file whose declared input graph count is larger than its list of stable object
  IDs** (or, with a count of 0, whose `objects` is larger than that list), as not a valid concept set, before the
  engine (Python only). Before, such a small file made the engine reserve memory for the declared count. Files written
  by `fca.save` are unchanged and load as before.
- **Pattern searches refuse a graph with two edges between the same pair of vertices** (any labels, either direction)
  with the graph reader's text, before the engine (Python only): `contains_pattern`, `find_occurrences`,
  `maximal_elements`, `fca.equivalence_classes`, `ConceptSet.incidence`/`transform`, `ConceptSet.concept_occurrences`,
  `fca.build` and `fca.save`. Before, the search kept one edge per pair. `mine()` is unchanged (it already refused).
- **A saved result reused with graphs is rechecked against them** (Python only; the saved format is unchanged).
  `load_result(path, graphs)` and the routes that compare a loaded result through its stored object IDs refuse graphs
  in which a saved pattern no longer occurs in exactly its saved extent, or a saved occurrence is no longer valid, with
  "the supplied graphs do not match the saved result". It cannot see changes that no saved pattern or occurrence
  covers. See `docs/MANUAL.md`.
- The former compatibility preset was removed; set include_single_vertex, support_universe and tie_rule explicitly.
- **New options: `--include-single-vertex`, `--support-universe` and `--tie-rule`**, with the same names and defaults as
  in Python. `--support` could now mean two options and is refused; use `--support-percent`.
- **The run record is `sgp-miner-run-record-7`.** `engine_artifact` has `authorised_match`; `module_dir` and
  `extension_file` are `null`. It no longer has `mode`, `regime.mode`,
  the former preset's override field, `entry_point.mode_locked` or `entry_point.shipped`.
  `regime.requested_support_universe` and `regime.requested_tie_policy` now show what was requested. The values in
  `regime.effective` keep their names and meaning.
- **`frequent_population.json` is `sgp-miner-frequent-population-4`.** `configuration_passed_to_engine` no longer has
  the former preset's setting. The other result files and the interchange format (1.0) keep their versions, and `load_result()` still
  reads result files in format 1.0. Scripts that read the removed fields must be changed.
- **The command refuses some JSON files that it read before.** It refuses a repeated key in the top-level object, a graph
  or an edge object, or in any object used as, or inside, a graph identifier or a label; a graph or edge-object key that is not listed in `docs/INPUT.md`; and an edge endpoint that is not
  a whole JSON number, such as `1.0`, `"1"` or `true`. These refusals happen before mining, with exit code 2, and do not
  create or change any output. Repeated keys inside `metadata` or other ignored top-level values are not refused. Other
  top-level keys and a missing `edges` key are still accepted. An endpoint that was already refused for its type, such as
  `null`, may now give a different message.
  A list edge that does not have exactly three items has a new message. A JSON input file that cannot be opened or read for parsing, or is not valid UTF-8, now gives exit code 2. If the path is missing, a direct `read_json` call now raises `GraphInputError` with "cannot open or read the JSON input file". `read_graphs` and the command still report a path missing at their first check as before. If the file disappears after that check but before it is opened for parsing, they use the same new message. The later read for the SHA-256 is not covered.
  Result files are not graph input: write input graphs using only the fields
  described in `docs/INPUT.md`.
- **`sgp-miner` needs a new output folder.** It makes the folder just before mining, and refuses any name that already
  exists, even an empty folder, with exit code 2. The run record lists only files written by that run. An interchange
  file's SHA-256 and size are `null` with the engine's writer; with the memory-saving writer they are the writer's own
  digest and count of the bytes it wrote. Failed writes and messages give exit code 1. The folder is held open from
  when it is made: the command's own files are created inside it (never through a link), the interchange file is
  published only under a new name (never replacing a file that appeared), and if the folder's name stops referring to
  that folder before the run record is written, the run stops with exit code 1 and "the output folder was moved or
  replaced during the run; no run record was written" (after it is written: "...; a run record may remain in the moved
  folder; do not use it").
- **The command checks the engine file before mining.** It refuses, with exit code 2, an engine that can't be identified, is
  outside the chosen engine folder or is loaded twice, and a bundled engine whose SHA-256 doesn't match its expected value
  (`engine/BUNDLED_ENGINE.sha256`). An engine chosen with `SGP_MINER_ENGINE_DIR` is
  accepted and recorded as `not matched to an authorised engine` unless it matches. This is a check of the file found at the
  loaded module's path, not proof of which engine was loaded.
- **The Python package checks more inputs before calling the engine** (`docs/MANUAL.md` §5). Endpoints that aren't vertices,
  universe or extent members that aren't graph positions, extents outside the universe, and saved concept-set files that
  fail the Python checks now raise `sgpminer.Error`. These checks are not complete.
- **More checks before the engine** (`docs/MANUAL.md` §5; no engine change, valid results unchanged). Mining refuses
  label scheme names and empty attribute lists that the engine refused, attributed graphs missing a scheme attribute,
  and `vertex_sources` of the wrong length, with fixed text; `support_universe` and `tie_rule` that are not text are
  refused with `TypeError` on every route. `mine_by_group` mines the copies it checked. `fca.load` refuses concept sets
  whose universe is not the first graphs; `fca.full_lattice` accepts a declared universe given as a range in either
  order; `compute_intents` and `Miner.intents` accept a first-graphs `object_universe` setting. The memory-saving
  writer refuses results that the engine wrapper's `save_result` refuses, records the object selection as the engine's
  writer does (changed bytes only for explicit universes that are not the first graphs); in a library save it removes
  its staged file after a failure, and in the command it leaves it in place. The command uses its output folder only if
  it is empty and yours when opened, writes and publishes the interchange file inside the held folder, and leaves a
  run record written just before the folder was moved in place, unchanged (see `docs/OUTPUTS.md`).
- **Supported interfaces:** the `sgp-miner` command and the Python package. The C++ API is not supported.
- **Some Python functions refuse names that are not ordinary strings.** A setting or argument name given in a call must be
  exactly a `str`. Otherwise the call raises `TypeError`, or `InterchangeError` in `save_result_streaming()`,
  `build_document()` and `effective_config()`. For the last two, the configuration must also be exactly a `dict` with
  names that are exactly `str`. This does not cover every function, or values and other containers. Calls with ordinary
  names are unchanged.
- **`mine()` refuses some inputs that it accepted before**, and so do `Miner.mine()`, `mine_by_group()` and
  `sgp_miner_api.mine()`. Refused before mining: graphs given as an iterator or another container type; containers,
  numbers or text that are not exactly `list`/`tuple`, `dict`, `int`, `bool` or `str` (subclasses included); unknown graph
  or label-scheme keys; both `vertex_labels` and `vertex_attributes` in one graph; `True` or `False` used as a number;
  `0`, `1` or `None` used as a true/false setting; `min_support=0`; and numbers outside the engine's range. Most give
  `TypeError` or `ValueError`; some still give `sgpminer.Error`. Some of these were already refused, later or with another
  message. Calls that pass these checks reach the engine with the same values as before. A label scheme taken from
  `effective_config` can be passed back. **Not checked yet:** `max_pattern_number`, `support_universe` and `tie_rule`
  (as before), and whether a `token` or `definition` matches the scheme.
- **Unchanged:** the mining algorithm, the defaults, and results for the same effective settings and input that both
  versions accept.
- `tests/run_tests.py` has no `--all` option and no `SGP_MINER_ALL_TESTS` switch; the zero-pattern-cap tests and two
  unmaintained test modules are not distributed.
- The tests' temporary files go to one folder that the runner makes and removes; entries it cannot remove are reported.
- `RUN_ME.sh` runs its test check against the bundled engine even if `SGP_MINER_ENGINE_DIR` is set, and no longer lets its
  memory benchmark write bytecode into the package.

### Added

- **Bundled engine with its expected SHA-256.** `engine/BUNDLED_ENGINE.sha256` holds the SHA-256 of the bundled engine
  file, so the command and `tests/run_tests.py` use the bundled engine by default (recorded as `matched`). The bundled
  engine is the designated release engine of version 1.0.0 (decided on 4 December 2026). The digest file
  must be exactly one line (the SHA-256, an optional file name, nothing else) of at most 4,096 bytes, in a regular file
  (a link, folder, pipe or device is refused without being read). The command (for every use, also
  `--version`) and `tests/run_tests.py` check the engine file against it before they load the engine, so a changed or
  damaged engine file, or a digest file that is changed, missing or not that one line, is refused with exit code 2
  ("the bundled engine does not match its expected SHA-256") and nothing is mined. The bundled engine is the one file
  named in the digest file (relative to `engine/`; the name is required): a regular file, not a link, inside the package,
  at most 64 MiB, checked and then loaded by its path (no search for another file); any other problem with it gives exit
  code 2 and the fixed message that the engine could not be imported. For an engine chosen with `SGP_MINER_ENGINE_DIR`
  the file checked is the one the import system will load (an entry that is not a regular file is skipped, as the
  import skips it, when the import takes another file; if it takes none, such an entry is refused, and so is an entry
  that can't be looked at or read, for example in a folder without search permission). `RUN_ME.sh` makes the same check and load before it imports the
  engine.
- **Tests on other systems.** The tests that read `/proc/self/maps` or write to `/dev/full` are skipped on other
  platforms with a reason that begins "Linux only" (the suite's own aggregate checks accept these skips there). The tests of the engine runtime check, and `test_exact_names` run on
  its own, use the engine folder the package would use (`SGP_MINER_ENGINE_DIR` when it is set); the runtime-check tests
  are skipped, with the loader's message, if this system cannot load that engine.

- **Engine runtime check and runtime requirements.** `tests/check_engine_runtime.py` shows which engine file a
  Python imports (resolved path and SHA-256), the libstdc++ and libz files actually loaded, and a fixed result for
  `tests/data/generic_40.json`. INSTALL.md now states the bundled engine's runtime requirements (x86-64 Linux,
  CPython 3.12, glibc 2.38 or later, libstdc++ providing `GLIBCXX_3.4.31` or later) and what to do if the engine
  cannot be imported on an older system. Before it loads anything, the check refuses symbolic links at `sgpminer`,
  `sgpminer/__init__.py` and the engine file, and files that do not resolve inside the engine folder. It runs on Linux
  only.

- **Three input refusals, before the engine is called.** A graph with no vertices is now refused on every route that
  takes the graph population: the command's `.tve` input (exit code 2) and the Python routes listed in
  `docs/MANUAL.md`, section 5, with "a graph has no vertices; every graph needs at least one vertex — graph at position N".
  Before, the `.tve` input and these Python routes could accept it; the command's JSON input already refused it, with its
  existing message. In `enumerate_frequent`, an empty target extent is now refused ("a target extent is empty; give at
  least one object in each target extent — target at position N"); before, it matched every pattern. A target member
  outside the selected objects is now refused ("a target extent names an object outside the selected objects — target
  at position N"); before, it was silently left out. N counts from 0. An empty list of targets still means no target
  condition. Graphs with one vertex, single-vertex patterns and `include_single_vertex` are not affected.
- **Results show the settings that were used.** `record["effective_config"]` in every result from `mine()` gives the
  settings the engine used, with the names and forms of a saved file's `mining_parameters`. A result
  from `load_result()` shows the settings stored in its file. The routes that reuse a run compare the settings they are
  given with it (see "The routes that reuse a run check its graphs and settings" above); saved files do not contain it. It follows the engine's own result writer. The RAM-efficient serializer records the
  object selection as the engine's writer does; it can record other values, write a file that cannot be loaded, or
  refuse, for example with `True` used as a number. The conditions, and what was compared, are in `docs/MANUAL.md`, section 5.
- **`load_result()` now checks a saved result file before loading it.** With a text path, the file is read once and
  checked in Python; a file that fails any check, including one whose stored `object_id_scheme` is not valid UTF-8, is
  refused with `sgpminer.Error` and nothing is loaded. The engine then loads the same bytes from a private copy. A path
  that is not text goes to the engine as before, which refuses it with `TypeError` before it opens any file. Before, such a file could
  load if its content hash matched. Size and nesting limits are in the next item.
- **Size and nesting limits for `fca.load()` and `load_result()`.** With a text path, both refuse, with
  `sgpminer.Error`, a file larger than 2 GiB (2^31 bytes) or a `.gz` file whose text is larger than 2 GiB after
  decompression ("the input file is larger than the allowed size"; decompression stops as soon as the limit is passed),
  and JSON nested more than 64 levels deep ("the input file is nested too deeply"; checked before parsing). Set
  `SGP_MINER_MAX_INPUT_BYTES` to a positive whole number of bytes to change the size limit; any other value is refused
  with "SGP_MINER_MAX_INPUT_BYTES must be a positive whole number". Files within the limits load exactly as before.
  `docs/MANUAL.md`, section 5, has the details.

### Fixed (behaviour)

- **More checks (Python and tests only; the engine, mining and the saved format are unchanged):** `mine_by_group` checks the
  types of `objects` and `object_universe` before reading the graphs or any group; `compute_intents` and
  `enumerate_frequent` take `object_universe=None` as all graphs; an empty record object universe counts as no list in
  both writers; the engine's save route refuses `True`/`False` positions and unreadable measurements before any file is
  touched; both loaders refuse a graph-pattern ID that does not follow from its canonical text; a saved result whose
  occurrences have no sources is rechecked as having empty sources; the memory-saving writer reads the label scheme
  once; the command's `.tve` reader for engine packages without a reader of bytes compares record counts and reports a
  cleanup failure; the command never removes or replaces another entry at the run record's name (see "Run record"
  above). The two synthetic core golden cases are back, with the three alternative settings
  given explicitly and graph-pattern IDs checked.

- **The engine's result writer records the occurrence setting.** `sgpminer.save_result` and `fca.save` called with
  `occurrences=True` now write `collect_occurrences: true` (and, for results, `occurrences_collected: true`) as the
  memory-saving writer does; they wrote `false` before. With occurrences off the files are unchanged. This is a change in
  the engine.
- **`max_pattern_number` given as `True` or `False` is refused** on every route that takes the settings, with fixed text.
- **Settings and inputs are read by their stored items.** Dicts, lists and tuples, including subclasses, are copied once
  without running their own methods; the checked copy is the one the engine gets. Results for ordinary inputs are
  unchanged.
- **More checks in the Python layer (no engine change, no change to valid results).**
  `mine` and `Miner.mine` pass the engine a checked copy of the graphs and settings (a change after the check no longer
  reaches the engine); a whole-number `max_pattern_number` outside 0 to 2^64-1 is refused (the engine would have read
  it modulo 2^64); a repeated `object_universe` position, `objects` given with an `object_universe`, and a label scheme
  without `name` or `vertex_attributes` are refused before the engine, which refused them itself.
  `orchestration.mine_by_group` refuses a group member that is negative, not a graph position or a fraction (before, a
  negative member counted from the end and a fraction was cut), and checks every group before mining any.
  `compute_intents` and `Miner.intents` pass the checked settings; the label scheme is read once, as a snapshot, on
  every route that rebuilds a result and in `label_scheme_token`.
  `save_result` refuses a record whose object count does not match its object universe, an extent or graph-pattern
  extent outside it, and graphs whose number differs from the result's input graph count (each would have written a
  file that cannot be loaded, or bound the result to other graphs). `enumerate_frequent` checks targets in order.
  `load_result` and `fca.load` check the file's format, version, kind, semantic versions, object-ID method and
  settings spellings before the engine; `fca.load` also checks the concept fields' types and refuses a NUL in identity
  text (which the engine would have cut short). A path with a NUL gives the fixed open/read message. Decompression
  stops at the size limit plus one byte of look-ahead (to tell that the text is longer). A private copy is removed relative to its own folder.
  `fca.full_lattice` takes an optional declared `object_universe`; `fca.build` and `fca.save` refuse a result whose
  object universe is not the first graphs (version 1.0; see `docs/MANUAL.md`).
  The command: the input digest is of the bytes that were parsed; `regime.effective` takes `min_support`,
  `delta_threshold_requested`, `max_pattern_number`, `backend`, `final_threshold` and `objects` from this run's result;
  `delta.effective` is never the requested Delta in place of a missing final one; the engine check refuses a second
  engine module and an engine outside the resolved selected folder; launcher messages show no path. The
  memory-saving writer writes a result's occurrences as the engine's writer does.

- **`support_universe` and `tie_rule` spellings.** Every Python function that takes these settings now accepts the same
  spellings: `scientific`; `all`, `all-transactions` or `all_transactions`; `fail` or `fail-closed`; `evict`, `evict-all`
  or `evict-all-tied`. Before, `mine()` and the memory-saving result writer each refused some of them.
- **Valid spellings are no longer ignored.** Before, `compute_intents()`, `enumerate_frequent()`, `fca.build()`, `fca.save()`
  and the engine's `save_result()` silently used the default for `all-transactions`, `all_transactions`, `evict` and
  `evict-all-tied`. They now use the requested setting. **Results and files from those calls can therefore differ from
  earlier versions, but only if one of these spellings was passed without the former compatibility preset.** `enumerate_frequent()`
  applies no tie rule, so only its universe spelling matters.
- **Unknown values are now errors everywhere.** Before, the calls in the previous item silently used the default for unknown
  text (`enumerate_frequent()` ignored `tie_rule`), and the memory-saving result writer did not check these two settings
  when the former compatibility preset was set. Every function now checks the exact text and refuses anything else, as `mine()` already did for
  unknown text. The error names the value and lists the accepted ones. Values that are not text were usually refused before;
  the error now has the same form. The checks
  apply when a call reads the settings: `Miner` checks them when it is used, not when it is created, and `mine_by_group()`
  with no groups reads none.
- **A refused spelling leaves files alone.** The result writers leave no partial file and do not touch an existing one.
- **Unchanged:** the mining algorithm, the defaults, and results and
  files from spellings that already took effect. A rebuilt engine has a new checksum, which the command-line tool writes in
  `run_record.json` (`engine_artifact.extension_sha256`).

- **A pattern cap of zero is refused.** With `max_pattern_number=0` and threshold adaptation on, mining could read outside
  an array. Some other runs with a cap of 0 completed. Now every mining call refuses a cap that the engine
  receives as 0 (0 itself, or a value that becomes 0 as an unsigned 64-bit number, such as 2^64) before it mines,
  whether adaptation is on or off. Python raises `sgpminer.Error`, and C++ raises `sgpminer::Error`. `sgp-miner` stops
  with exit code 2 and leaves output files alone. `stablegraph_run` prints the error and stops with exit code 1 before
  it opens its output file. Calls that do not mine do not refuse a cap of 0 for being 0 (a route that compares its
  settings with the run's still refuses a cap that differs from the run's). Other caps are treated as before.

- **Large compressed saves with the engine's writer are refused instead of damaged.** The engine's `.gz` writer passes
  sizes to zlib as 32-bit values, so `sgpminer.save_result` and `sgpminer.fca.save` could write a damaged `.gz` file, and
  report success, for a text of 4 GiB (2^32 bytes) or more. They now refuse such a save with `sgpminer.Error` ("the result
  is too large to save as a compressed (.gz) file; save it without .gz") before the target file is touched. A `.gz` save
  through these calls now writes the text to a private temporary file first, so it needs temporary space and takes about
  twice as long; the `.gz` file it writes has the same bytes as before. Saves without `.gz`, and the memory-saving writer
  used by default by `sgp_miner_api.save_result` and the command, are not affected.

### Known limitation

- `tests/run_tests.py` and `RUN_ME.sh` run only the default test set: the set used after the qualification of version
  1.0, that is the tests run in the developer's qualification on the reference machine plus the modules added after it
  (`docs/MANUAL.md` §1). The held tests and the tests kept for reference are listed in `docs/MANUAL.md` §1. `RUN_ME.sh` writes its
  log to a new folder made for each run with `mktemp -d` in `$TMPDIR` (or `/tmp`), never into the package folder;
  it refuses if the package path contains a newline or another control character, if `TMPDIR` is not an absolute path
  to an existing folder, if that folder, resolved, is inside the package (checked before anything is made, checked
  again for the new folder after it is made, and refused if the package folder moved meanwhile), if the log file already exists or is a symbolic link, or if a folder cannot be resolved, and it never
  overwrites an existing file. Paths are resolved without losing trailing characters. There is no setting for the log
  folder. It checks the package folder it enters, not the script file the shell opened: do not replace the package
  folder (for example with a newer copy at the same path) while `RUN_ME.sh` is starting.
- The compiled module's result writer (`sgpminer._sgpminer.save_result`, not a supported interface) converts each
  occurrence host position as an unsigned 64-bit number and then to 32 bits before its range checks: a position from
  2^32 to 2^64−1 given to it directly is reduced modulo 2^32; a negative position or one of 2^64 or more is refused by
  the conversion. The supported functions refuse a position of 2^32 or more before the engine is called (see
  `docs/MANUAL.md`, "Known limitations of version 1.0: resources and testing"). The memory-saving writer now refuses an
  occurrence outside its graph, and a graph or host position that is not a whole number, as the engine package's save
  route refuses an occurrence outside its graph (before, it wrote such a position when the graph listed no vertex
  sources).
- rc18: `sgp_miner_api.save_result` and the command's export, with either serializer, refuse an occurrence that is not
  an embedding of its pattern (a repeated host vertex, the wrong number of positions, or, in a labelled graph, a label
  or edge that differs; in an attributed graph, a missing edge), and a graph or host position that is not a whole number
  (`True` and `False` included) also with `SGP_MINER_SERIALIZER=engine`, before the engine's result writer is called.
  The memory-saving writer checks every occurrence before any engine function is called, and counts the vertices of an
  attributed graph by its `vertex_attributes` (rc17 refused every occurrence of an attributed graph). A result
  mined from attributed graphs is saved only by the memory-saving writer and only with adapter object IDs. Valid results
  are written as before.
- rc18: the engine package's own routes (Python only; the compiled engine is unchanged). `sgpminer.save_result` refuses
  an occurrence position that is not a whole number (`True` and `False` included; before, it wrote them as 1 or 0) and
  an occurrence that is not an embedding of its pattern, with the memory-saving writer's texts, before its compiled
  writer is called (for a loaded result, the text is "the supplied graphs do not match the saved result").
  `fca.save` refuses a `True` or `False` extent or record object-universe member (before, it wrote it as 1 or 0; rc19
  extends this to the other whole-number fields); it does not write the result's occurrence rows and checks only their
  ranges, as before (rc19 adds their shape, whole-number positions and dict-row sources), and a loaded result given to
  it is still rechecked against the graphs, occurrences included. Both refuse a result
  of attributed graphs with their own text before the engine is called (before, the refusal came from a later check
  with a less accurate message). `sgpminer.load_result(path)` and `fca.load` refuse a file whose occurrence rows do
  not give one different host vertex for each pattern vertex, or whose `host_source` count is neither none nor one per
  host vertex. Valid results are saved and loaded as before.
- rc18: `tests/run_tests.py` checks `TMPDIR` (or `/tmp`) before it creates anything, also by folder identity, and
  reports a refusal after its temporary folder was made through its one `cleanup:` line; `RUN_ME.sh` reports a log folder that it could not
  remove; `tests/ram_benchmark.py` removes its temporary file also when closing it fails; the API/CLI comparison test
  compares the top-level keys first. The default test set includes `test_streaming_occurrence_positions`, added after
  the qualification of version 1.0 (in rc17).
- Version 1.0 refuses object universes that are not the first graphs on the intent and frequent-enumeration routes:
  `compute_intents` and `Miner.intents` (which could give wrong intents before), `enumerate_frequent` (refused before by
  the engine with a TypeError) and the command's `--export-frequent-population` (exit code 2 before mining; before, the
  run stopped with exit code 1 after mining). See `docs/MANUAL.md`.
- `fca.full_lattice`, `orchestration.mine_by_group` and the graph queries' endpoint checks now refuse numbers that are not
  whole of any type (they were cut silently); the memory-saving writer refuses a result that reads differently on its
  second pass (it published a file with a wrong content hash); `fca.load` refuses a pattern extent outside the object
  universe. Valid results are unchanged.
- Kept for compatibility (results unchanged; see `docs/MANUAL.md`): `str` subclasses for `support_universe` and
  `tie_rule`; dict subclasses and iterables on the snapshot routes that do not save a result (rc19: the save routes
  accept only the supported input types); `str()` of labels in the graph queries; number text in
  result files read by value; concept-set occurrences not checked against the graphs (the engine loads them; they are
  not returned); `fca.save` writes `input_graph_count` 0
  ("not recorded"); the exit-code-2 table lists the common causes only.
- Computing the canonical form of a graph can take a long time or use a lot of memory for some small, highly
  symmetric graphs. There is no limit for it; keep such inputs small.
- With an explicit `object_universe`, both writers record the selection from the result; the package's tests compare
  their bytes for explicit universes (`tests/test_native_more.py`). The equivalence suite (`tests/test_ram_equivalence.py`)
  does not cover this case.
