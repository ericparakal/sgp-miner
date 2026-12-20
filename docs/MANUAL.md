# SGP-Miner v1.0 — manual

Copyright © 2026 Dr. Eric George Parakal.

SGP-Miner finds **Δ-stable patterns** in a population of labelled graphs: which
substructures are shared by which groups of graphs, kept only when that grouping is stable
against losing objects, together with the partial order among them.

It works on any labelled graphs. Nothing in it is specific to a domain or a dataset.

---

## 1. Install and verify

```
unzip sgp-miner-1.0.0.zip
cd sgp-miner-1.0.0
./RUN_ME.sh
```

`RUN_ME.sh` takes no arguments. It prints `VERIFIED` only if the interpreter, the engine
file check (made before the engine is imported: the one file named in `engine/BUNDLED_ENGINE.sha256`, checked against
it, then loaded from a sealed in-memory copy of its checked bytes, never by its path; see "How the engine is loaded"
below), the engine import, the file manifest and the default test set (below) all pass, and the memory benchmark
completes. Do not use the package for scientific work until it prints `VERIFIED` on the
machine that will run it.

**How the engine is loaded.** The command, `RUN_ME.sh` and `tests/run_tests.py` read the engine file once; while it is
hashed, its bytes are copied into a sealed in-memory file (Linux `memfd_create`, sealed against writing, shrinking and
growing), and the engine is loaded from that copy through `/proc/self/fd/<descriptor>`. The bytes loaded are therefore
the bytes whose SHA-256 was checked; a change to the file on disk after it was hashed is never loaded. This needs Linux
with `/proc` mounted, so that `/proc/self/fd` reaches the copy, and in-memory files with seals; where either is
missing, nothing is loaded and the command stops with exit code 2. In `/proc/self/maps` the engine appears as
`/memfd:<engine file name> (deleted)`, not by its path. A plain `import sgpminer` in your own program does not go
through this check.

**What the test check covers.** `RUN_ME.sh` (and `python3 tests/run_tests.py`) runs the *default test set* (listed in
`tests/run_tests.py`). It is the set used after the qualification of version 1.0: the test modules and single tests that
the developer ran in that qualification on the reference machine, plus the modules added after it
(`test_streaming_occurrence_positions` in rc17; `test_runner_base_checks`, `test_save_contract_matrix` and
`test_save_contract_matrix_valid` in rc19; `test_single_reader_checks` after rc19; `test_derived_value_rules` and
`test_recheck_rules` in rc22; `test_save_simplification_checks` in rc23; `test_required_members` and
`test_save_regressions` in rc24; `test_v11_a1_mine_settings_refusals`, `test_v11_a2_mine_cap_boundary` and
`test_v11_a3_save_range_refusals` after rc24; `test_targeted_corrections` in rc24 v1.2; `test_v13_corrections` and
`test_v13_native` in rc24 v1.3; `test_v14_corrections` and `test_v14_native` in rc24 v1.4; `test_v15_corrections` in
rc24 v1.5; and, for the changes since version 1.0.0, every `test_rc25_*` module listed in `tests/run_tests.py`;
see CHANGELOG). `RUN_ME.sh` always runs them
against the bundled engine. The runner runs no other test. The default set excludes zero-cap tests (one shipped range
method parametrises 0 and the runner removes it, with its companion range method). Every test that loads other tests
loads them only through the one selection rule (`tests/_selection.py`, `admit()`), which removes those two methods and
refuses the zero-cap modules; `tests/test_fixture_isolation.py` is held out of the default set, because it re-runs
whole modules in a child process, outside the runner's selection and timeout. Some shipped tests are outside the default set and are not run by any script:
held, not part of the qualification: `tests/test_ram_equivalence.py` (serializer equivalence including a 20,000-graph case),
`test_writer_settings_agreement.EffectiveConfig.test_it_equals_both_writers_without_an_explicit_list` and
`test_writer_settings_agreement.EffectiveConfig.test_an_explicit_list_follows_the_engine_writer_only`; kept for reference and not
maintained for version 1.0: `test_modes_and_identity.ModeAndIdentityEquivalence.test_a_non_raw_label_scheme` and
`test_modes_and_identity.ModeAndIdentityEquivalence.test_the_label_scheme_comes_from_the_argument_not_the_record`, which expect a
save with a label scheme other than the run's to succeed (version 1.0 refuses it; see "Reusing a run"), and
`test_public_api_serializer.PublicApiSerializer.test_engine_selection_is_honoured_from_python`. Use the default set to verify the package. `RUN_ME.sh`
writes its full output to `verification_output.log` in a new folder that it makes for each run with `mktemp -d` in
`$TMPDIR` (or `/tmp` if `TMPDIR` is unset or empty), never into the package folder, and prints where it is. It refuses
before any check (VERDICT: NOT VERIFIED, exit code 2) if the package path contains a newline or another control
character (move the package to a folder with a plain name), if `TMPDIR` is not an absolute path to an existing folder
or contains such a character, if `TMPDIR`, resolved to its physical path, is the package folder or inside it (checked
before anything is made, and checked again for the new folder after it is made; the script also refuses if the package
folder was moved meanwhile), if the log file already exists or is a symbolic link, or if a folder cannot be resolved; it
never overwrites an existing file. There is no setting for the log folder. After a refusal that comes once the new
folder exists, the script removes that folder if it is still empty, or prints a `cleanup:` line naming it.
`tests/run_tests.py` makes its own temporary folder in `TMPDIR` (or `/tmp`) and removes it at the end. Before it creates
anything it refuses a `TMPDIR` that is not an absolute path to an existing folder ("TMPDIR must be an absolute path to
an existing folder") and a `TMPDIR` that is the package folder or inside it ("TMPDIR is inside the package folder"; how
this is checked, and its limit, are in `INSTALL.md`); a refusal after its folder was made is reported with its one
`cleanup:` line.

Known limitation: `RUN_ME.sh` checks the package folder it enters, not the script file the shell opened. If the package
folder is replaced (for example by a newer copy at the same path) while `RUN_ME.sh` is starting, the script that runs and
the folder it verifies can differ. Do not replace the package while it starts.

**It needs CPython 3.12 exactly.** The prebuilt engine is a 3.12 extension module; under
3.11 or 3.13 the import fails with `ModuleNotFoundError: No module named
'sgpminer._sgpminer'`. That is a version mismatch, not a corrupt download. On Ubuntu:
`sudo apt install python3.12`. To use a different interpreter,
rebuild from `engine/source` — see `INSTALL.md`.

No third-party Python packages, no network access, no other software.

---

## 2. Your first run

```
bin/sgp-miner --input tests/data/generic_40.json --min-support 3 --delta 2 --output results
```

Input is a JSON file of labelled graphs:

```json
{"graphs": [
  {"id": "g1",
   "vertex_labels": ["task", "gate", "store"],
   "edges": [[0, 1, "seq"], [1, 2, "seq"]]}
]}
```

Labels are opaque strings — they can be anything. `id` is optional but recommended: it
becomes the object identifier, so extents are reported in your own names. `docs/INPUT.md`
describes the graph rules, the JSON format and the `.tve` format.

`--output` must name a new folder. The command makes it just before mining, and refuses any name that already exists,
even an empty folder. If a run fails, use a new name for the next one.

Outputs land in that folder: the patterns, the covering relation between them, per-graph
occurrences, and a run record. Add `--export-interchange` for the reloadable
`mining_result.json.gz`. `docs/OUTPUTS.md` describes each file.

---

## 3. The three mining settings

A single-vertex pattern is a pattern of one labelled vertex and no edges — "this label, on its own, is shared stably by
this set of graphs". Whether those are mined is one of three settings. **Each setting is chosen independently:**

| Command line | Python | Default | Other value |
|---|---|---|---|
| `--include-single-vertex` | `include_single_vertex` | `true` / `True`: single-vertex patterns **included** | `false` / `False`: excluded |
| `--support-universe` | `support_universe` | `scientific`: support counted over the object universe | `all`: over all input graphs |
| `--tie-rule` | `tie_rule` | `fail`: an equal-Δ tie at the pattern cap **fails the run** | `evict-all`: tied patterns evicted |

```
bin/sgp-miner --include-single-vertex false  ...     # changes only this setting
```

From Python:

```python
import json, sys
sys.path[:0] = ["engine/prebuilt", "lib"]         # run from the package folder (INSTALL.md, "Python API")
import sgp_miner_api as sgp
with open("tests/data/generic_40.json") as fh:
    graphs = json.load(fh)["graphs"]
result = sgp.mine(graphs, min_support=20, delta_threshold=5, include_single_vertex=False)
```

The run record states the settings the engine used. The command line and every Python function that takes the two named
settings accept the same spellings:

| setting | value | spellings |
|---|---|---|
| `support_universe` | the object universe | `scientific` |
| `support_universe` | all input graphs | `all`, `all-transactions`, `all_transactions` |
| `tie_rule` | fail the run | `fail`, `fail-closed` |
| `tie_rule` | evict all tied patterns | `evict`, `evict-all`, `evict-all-tied` |

Any other value is an error. The message names the value and lists the accepted ones. A
setting that is left out takes its default (`scientific`, `fail`).

The default test set covers both values of each setting, and compares the memory-saving serializer's files with the
engine's own byte for byte (`docs/RAM_OPTIMIZATION.md`; the larger equivalence suite `tests/test_ram_equivalence.py`
is held: it is not in the default set and is not run by any script; it can be run directly); explicit `object_universe` lists are compared, in plain and
`.gz` files, in the native tests (`tests/test_native_more.py`).

---

## 4. The settings you will actually use

| | |
|---|---|
| `--min-support N` | a pattern must be shared by at least N graphs. `--support-percent` instead, if you prefer a fraction of the population. |
| `--delta N` | the Δ-stability threshold (default 5). Higher is stricter: more objects must be removable before the pattern's extent changes. At `--delta 0`, Δ is computed exactly by its definition for the patterns kept. `--delta 0` does not override the other limits (the pattern cap `--max-patterns`, threshold raising at the cap, `--tie-rule`, the support threshold and the size limits) and does not guarantee the full unpruned lattice; the results are the closed extents of the reported pattern stream whose Δ is at or above the final threshold (which the adaptive policy may raise above the requested one). |
| `--max-patterns N` | the pattern cap (default 100000); 0, or a value that the engine would receive as 0, is refused. Reaching it is reported, never silent. With the default `--tie-rule`, an equal-Δ tie at the cap stops the run rather than making an arbitrary choice. |
| `--include-single-vertex`, `--support-universe`, `--tie-rule` | the three mining settings. See §3. |
| `--object-id-scheme NAME` | names the scheme under which your `id` values become object identifiers (default `raw`). It never changes mining results; it enters the object identifiers and the record. |

`bin/sgp-miner --help` lists everything. `docs/CLI_REFERENCE.md` explains each option and
`docs/SUPPORT.md` covers support and threshold raising in detail.

---

## 5. From Python

```python
import json, sys
sys.path[:0] = ["engine/prebuilt", "lib"]         # run from the package folder (INSTALL.md, "Python API")
import sgp_miner_api as sgp

with open("tests/data/generic_40.json") as fh:
    graphs = json.load(fh)["graphs"]
result = sgp.mine(graphs, min_support=20, delta_threshold=5)
sgp.save_result(result, graphs, "out.json.gz", min_support=20, delta_threshold=5)

host = graphs[0]                                              # a graph from the input
pattern = {"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}  # one edge x between labels A and B
sgp.contains_pattern(pattern, host)      # does this pattern occur in this graph?
sgp.find_occurrences(pattern, host)      # where?
```

**`mine()` checks its inputs before mining.** `graphs` must be a `list` or `tuple` of `dict` graphs. A graph may have only
`vertex_labels` or `vertex_attributes` (not both), `edges`, `vertex_sources`, `object_id`, `id` and `metadata`. Containers,
numbers, true/false settings and text must have exactly the expected type: for example, a count is an `int`, not `True`,
`False` or an `int` subclass, and a true/false setting is `True` or `False`, not `0`, `1` or `None`. `min_support` must be
at least 1, and numbers must be in the engine's range. `object_universe` may be a `list`, `tuple` or `range` of graph
positions, or `None`. `label_scheme` may use only `name`, `vertex_attributes`, `edge_attributes`, `token` and
`definition`, and a scheme taken from `effective_config` can be passed back. Anything else is refused before mining,
usually with `TypeError` or `ValueError`. `Miner.mine()` and `mine_by_group()` use the same checks.
`max_pattern_number` (on `mine`, `Miner.mine` and `mine_by_group`) and `max_graph_size` (on `enumerate_frequent`) are each read ONCE as the whole number the engine reads (an
`int` or `int` subclass by its stored value; a `numbers.Integral`, such as a NumPy integer, by one call of it), that
number is checked (range 0 to 18446744073709551615; `max_graph_size`: -9223372036854775808 to 9223372036854775807 and
the mining rule below) and exactly that number is passed to the engine. There, `True`, `False` and a NumPy bool are
refused with `TypeError` ("'NAME' is True or False, not a whole number"). The other routes that take the settings
(`enumerate_frequent`, `compute_intents`, `Miner.intents`, `fca.build`, `save_result`, `fca.save`) refuse a
`max_pattern_number` of `True` or `False` with `TypeError` ("'max_pattern_number' must be a whole number, not True or
False"; the memory-saving writer: `InterchangeError`, same text; see "Input checks before the engine is called" below). A `float`, text or any other type (also a subclass of
one with `__index__`) is left to the engine, as before. `mine_by_group` reads these settings once and uses the same
values for every group. **Not checked yet:** `support_universe` and `tie_rule` only for being text (a `str` or a
subclass), and a `token` or `definition` that does not match the scheme is not detected.

`result["record"]["effective_config"]` shows the settings the engine used, with the names
and value forms of a saved file's `mining_parameters`. The routes that reuse a run compare the settings you pass to them
with it (see "Reusing a run" below), so pass the settings of the run. Saved files do not contain it.

- **Δ:** it shows the requested Δ, as the engine received it. `record["final_threshold"]` holds the final one.
- **Objects:** without an `object_universe` list, `objects` is the number of objects and `object_universe` is empty.
  With a list, it is the same if the objects are the first input graphs; otherwise `objects` is 0 and `object_universe`
  is the sorted list. In a result's record, an empty list counts as no list. As a setting, an empty list, tuple or range
  is refused on every route that takes it ("the object selection is empty; give at least one object, or leave it out to
  use all graphs"); leave it out, or give `None`, to use all graphs. `objects=0` still means all graphs. A result or
  saved file whose object universe names the same object more than once is refused when it is saved ("the object
  selection names the same object more than once") or loaded; `mine()` never gives one.
- **Engine's own result writer (`sgpminer.save_result`):** for labelled graphs saved with their run's own settings and
  with occurrences off, the package's tests compare the whole item with `mining_parameters` in the saved file (the default
  set with a count of objects and every spelling). They are equal in the cases tested. Two held tests,
  `test_writer_settings_agreement.EffectiveConfig` (§1), cover more cases, with and without a list; they are not run by any
  script and are not part of the qualification.
- **RAM-efficient serializer:** the tests compare it in the same way (with and without an explicit `object_universe`
  list, also one that is not the first graphs: `tests/test_native_more.py`), but only if all of these also hold: `objects`, `min_support`, `delta_threshold`, `max_pattern_number` and `max_graph_size` are
  plain `int` values (not `True` or `False`) in the engine's range; and the label scheme has `name`,
  `vertex_attributes` and `edge_attributes`, with no NUL character. Otherwise, this serializer can record other values,
  write a file that cannot be loaded, or refuse. `True` and `False` in these five settings are refused on every save
  route (see "Supported input types").
- **Occurrences on:** the item says they are on. The engine's writer and the RAM-efficient serializer both record the
  occurrence setting given to the save (`collect_occurrences` and `occurrences_collected`), and both write a result's
  occurrences; the package's tests compare their bytes with occurrences on and off. (The engine's writer recorded them
  as off before.) `fca.save` records the setting in the concept-set file's `mining_parameters` in the same way.
- **Loading:** after `load_result()`, the item shows the settings stored in the file, as the loader reads them. With a
  text path, a file that is not valid UTF-8 is refused with `sgpminer.Error` before anything is loaded (see the input
  checks below). A path that is not a text string is refused in Python with `TypeError` before any file is opened.

These comparisons do not cover other inputs or large data. They do not show that the settings are right for a study.

**Reusing a run: its graphs and settings are checked.** `save_result` (both writers, including `sgp_miner_api.save_result`
and the command), `compute_intents`, `Miner.intents`, `fca.build` and `fca.save` take a result and the graphs and settings
of its run. They check them, before the engine is called, and refuse with `sgpminer.Error` (`InterchangeError` from the
memory-saving writer) and fixed text:

- **The number of graphs** must equal the result's `record["input_graphs"]`, when the record has it.
- **The graphs** must be the run's graphs. `mine()` (and `Miner.mine`, `mine_by_group` and `sgp_miner_api.mine`) puts
  `record["input_graphs_sha256"]` in its result: a SHA-256 of the labelled graphs as the engine read them (vertex labels
  in order, edges as an unordered set of (smaller end, larger end, label), `vertex_sources` and `object_id`; `id` and
  `metadata` are not read). Saved files do not contain it. A result from `load_result()` is compared through its stored
  `object_stable_ids`, recomputed from the graphs by the stored method (as-supplied content, or the `object_id` values
  with the adapter's scheme). Graphs of the right number that do not match are refused.
- **A result with neither is not verified.** A result built by hand and a result whose graphs cannot be read are
  handled as before, without this check, and nothing reports them as verified. **Attributed graphs (changed since 1.0.0):**
  `mine()` also records `input_graphs_sha256` for attributed runs, over the labels resolved under the run's scheme; the
  memory-saving routes compare it with the graphs given and refuse a mismatch, and refuse a save of attributed or mixed
  graphs whose result has no digest (`InterchangeError`; see "Changes since version 1.0.0" below). **A result that carries an identity** (`input_graphs_sha256`, or stored
  `object_stable_ids`) is refused by the functions that save a result, and by `load_result(path, graphs)`, when that
  identity, or the recheck of its saved patterns, cannot be established from the graphs given (for example attributed
  graphs given for a run of labelled graphs): it is never skipped there. A record `object_universe` given as a `range`
  is rechecked as its own members. An identity that is present but malformed or incomplete (`object_stable_ids` without
  `object_id_method` or the reverse, a method other than the two the engine writes, ids that are not a list of text, or a
  fallback method without a text `label_scheme_token`) is refused by the same functions ("the result's graph identity is
  not valid"); it is never treated as absent. `compute_intents`, `Miner.intents` and `fca.build` handle such results as before. The check guards against mistakes; a caller who edits the record can defeat it.
- **More checks before the engine (Python only, valid results unchanged).**
  - `mine_by_group` checks the types of `objects` and `object_universe` (and a negative `objects`) before it reads the
    graphs or any group, also when there are no groups, with the texts of `mine()`.
  - `compute_intents` and `enumerate_frequent` take `object_universe=None` as all graphs (before, the engine refused it).
  - The engine's `save_result` route refuses a pattern or graph-pattern extent member or record object-universe member
    that is `True` or `False` ("an object universe or extent member is True or False, not a whole number"), as the
    memory-saving writer does (every field in which the save routes refuse `True` and `False` is listed in "Supported
    input types"), and a record `wall_seconds` or diagnostic value the engine cannot read as a number ("a
    measurement in the record (wall_seconds or a diagnostic) is not a number"), before any file is touched: a float is
    read as it is; any other value is converted once, and only if its type has a float or index conversion (as the
    engine converts it, a text subclass with one included); a value without one, or a conversion that fails, gets that
    text. A record object universe that is an empty list counts as no list
    in both writers (the first `objects` graphs).
  - `load_result` and `fca.load` refuse a file whose graph-pattern `id` is not `SGP1.` + the file's own label-scheme
    token (its stored `mining_parameters.label_scheme.token`) + `.` + the SHA-256 of its stored canonical text (the engine
    checks that the canonical text follows from the stored graph).
- **A saved result is rechecked against the graphs it is reused with.** `load_result(path, graphs)`, and the routes
  above when they compare a result through its stored `object_stable_ids`, check that the graphs still give what the
  file saved: each saved frequent pattern (`graph_patterns`) must occur in exactly the graphs of its `extent` among the
  saved object universe, and, when occurrences were saved, each saved occurrence must still map the pattern one-to-one
  onto vertices with the same labels and edges with the same labels in its graph, with the saved sources equal to the
  graph's `vertex_sources` (occurrences saved without sources count as having empty sources, so a graph that now has
  `vertex_sources` is refused). Otherwise the result is refused with "the supplied graphs do not match the saved result"
  (`InterchangeError` from the memory-saving writer). The saved format is unchanged. For a loaded result, a saved
  occurrence that does not map its pattern's labels and edges onto its graph gets this text on
  `sgp_miner_api.save_result` (either serializer) and on `sgpminer.save_result`, not the occurrence-check text "an
  occurrence does not map the pattern's labels and edges onto its graph", which is given for other results (see "Known
  limitations of version 1.0: resources and testing"). `fca.save` makes this recheck of a loaded result too (its rows
  without the one-to-one and embedding rules; see "Supported input types"); `compute_intents`, `Miner.intents` and
  `fca.build` make it with the full row rules. These four routes read a result's occurrence rows for this recheck only
  (E-rc25-10). This matters most for object IDs
  from `object_id_scheme`, which identify a graph by its ID only, not by its content.
  **What it cannot see:** a change that leaves every saved pattern's containment and every saved occurrence as they
  were (for example, in labels or parts of a graph that no saved pattern covers, or a pattern that would now be
  frequent); containment in graphs outside the saved object universe; occurrences missing from the saved list. A
  result with no saved patterns or without stored identities (for example a result built by hand) is not rechecked; on
  the save routes and `load_result(path, graphs)`, a result with stored identities whose recheck cannot be made (for
  example with graphs that cannot be read as labelled graphs) is refused, as said above. Passing the recheck does not
  show that the graphs are the run's graphs.
  **Cost:** one containment search per saved pattern and graph of the object universe (about the work of the intents
  step), plus one pass over the saved occurrences, at each reuse. Exception: a save of the very result object that
  `load_result(path, graphs)` returned, unchanged, with graphs that give the same hosts, does not repeat the containment
  search that load already passed (the occurrence pass and every other check still run). The load remembers a digest of
  everything that search read (the object universe, each graph's labels and edges, each saved pattern's labels, edges
  and extent) for that object; any change to them, a copy of the result, or other graphs makes the save run it again.
- **The settings the output depends on** must equal the run's (`record["effective_config"]`), compared by value:
  `"all"` and `"all-transactions"` are the same, a setting left out counts as its default, and the label scheme is
  compared by its token. A record without `effective_config` is not compared. A true/false setting given
  (`adjust_threshold`, `include_single_vertex`, `occurrences`) is read once, by its truth, and that value is compared and
  passed on (every save route does the same for `collect_occurrences`, another name for `occurrences`; see "Supported
  input types"); `fca.save` reads `intents` once.

| Setting | Saved results (both writers) | `fca.save` | `compute_intents`, `Miner.intents` | `fca.build` |
|---|---|---|---|---|
| `min_support`, `max_graph_size`, `include_single_vertex`, `support_universe`, `label_scheme` | compared | compared | compared | compared |
| `delta_threshold`, `max_pattern_number`, `adjust_threshold`, `tie_rule` | compared | compared | not compared (not read by the intents) | not compared (not in its output) |
| the objects selected by `objects` / `object_universe` | compared (a given selection must select the record's objects; the writer takes them from the result) | compared | compared | compared unless `intents=False` |
| `object_id_scheme` | compared (with `effective_config` and with a stored adapter method) | compared (as for saved results) | not compared | not compared |
| `occurrences`, `provenance` | not compared (output only) | not compared | not compared | not compared |

`objects`, `min_support`, `delta_threshold` and `max_pattern_number` must also be whole numbers from 0 (1 for
`min_support`) to 18446744073709551615 on these routes and on `enumerate_frequent`, as in mining (`ValueError`); the
engine would otherwise read a negative number as a very large one. The memory-saving writer refuses `min_support` 0 and
values of 2^64 or more in the same way, and still refuses negative values when it writes them.

`save_result` uses the RAM-efficient serializer — the same one the command-line tool uses,
so Python callers and the CLI behave identically and have the same memory profile.
`sgp.SERIALIZER` names which is active. `docs/PYTHON_API.md` is the reference.

Occurrence semantics are subgraph isomorphism, **not** induced: extra host edges between
mapped vertices are allowed.

### Intents and descriptions: a restricted definition (FREQ)

The intents and descriptions given by `compute_intents`, `Miner.intents`, `fca.build` and `fca.save` (with intents)
follow an **explicitly restricted** definition, called FREQ here. For a concept with extent A:

- **intent(A)** = the frequent connected graph patterns that occur in every graph of A. These patterns (the attribute
  universe) are not read from the supplied result: the intent routes enumerate them again from the graphs with the
  run's settings (support of at least `min_support` in the run's support universe, under the run's `max_graph_size`
  and `include_single_vertex` settings), keeping each pattern whose extent contains at least one retained extent. This
  re-enumerated frequent table is what `compute_intents` returns as `graph_patterns`, and each intent lists positions
  in it (`fca.build` and `fca.save` keep it as the concept set's patterns).
- **description(A)** = the maximal elements of intent(A) under subgraph containment: an injective, label-preserving,
  edge-preserving map, **not induced**, with labels compared by exact equality. Maximality is decided by containment
  between the patterns, never by inclusion of their extents.

**How this differs from the literature definition (D-INT).** In formal concept analysis and pattern structures
(Ganter & Wille 1999; Ganter & Kuznetsov 2001; `ATTRIBUTION.md` [1], [2]) the intent of A is the derivation over **all**
connected common subgraphs of the graphs in A, subject only to the projections (`max_graph_size`,
`include_single_vertex`), and the description is the set of maximal common subgraphs. `min_support` is not part of
that derivation.

**The exact condition under which the two differ.** They differ only for a retained concept whose extent has
**fewer than `min_support` graphs** (|A| < `min_support`). Otherwise every common subgraph of A has support at least
|A| ≥ `min_support`, so it is frequent and is in the re-enumerated table, and FREQ and D-INT give the same intent and
description. For a concept with |A| < `min_support`:

- its FREQ intent omits the common subgraphs of A whose support is below `min_support`;
- its FREQ description can therefore lack infrequent maximal common subgraphs, and an element of it can be contained
  in such a subgraph.

Results can retain such concepts in either support universe (a concept can be a conjunction of frequent patterns
whose joint extent falls below `min_support`); with `min_support` = 1 they arise only for the empty extent (support
0), which a result can retain. Extents, support, Δ and the
list of retained concepts are not affected by this choice; only intents and descriptions are. Example: with four
graphs and `min_support` 2, a retained concept with extent {g0} has the FREQ description {A-x-B, E-z-F}; if g0 also
contains C-y-D, which occurs in no other graph (support 1), the D-INT description is {A-x-B, C-y-D, E-z-F}.

**Status.** FREQ is the project's definition, **subject to confirmation by the methodology author** that it is the
intended methodology. Until then, results that retain a concept with |A| < `min_support` should be read with this
restriction in mind.

### Changes since version 1.0.0 (registered differences)

The engine and what `mine()` mines are unchanged. Every intended difference is a registered difference (rows E-rc25-01
onwards); anything else is a defect. In short:

- **What is compared, and what is not.** Valid input gives the same files (byte for byte) and results as v1.5. For
  invalid input the decision (refused or accepted) and the exception class are kept; the exact message text and, for
  an input with two or more faults, which fault is reported first are no longer part of the contract.
- **Objects written to deceive** (whose own `__eq__`, `__hash__`, `__iter__`, `__bool__`, conversions or metaclass lie)
  are out of scope: their outcome is not defined. Honest subclasses are read by their stored items, and an input changed
  by another thread during a call still cannot reach the engine or a writer (one private copy is made first).
- **Inputs (E-rc25-01 to -06).** On every route: list, tuple and dict subclasses are read by their stored items; an
  unknown graph key is refused; text that cannot be written as UTF-8 is refused in Python with the route's class;
  `True`/`False` is refused as a position; an `int` subclass count or object-universe member is read by its value;
  true/false settings must be exactly `True` or `False`; `support_universe` is compared by meaning on the intent routes.
- **Writers.** Both writers are kept and chosen explicitly; for large results use the streaming writer (see "For large results" below).
- **`load_result`.** Built in Python from the checked bytes in one bounded pass, with no temporary copy
  (E-rc25-27). `fca.load` keeps the compiled loader and its limits.
- **Stored-file check, `DurabilityUnconfirmed`, verification by qualification (E-rc25-23 to -25).** See "Staging, the
  stored-file check and publication" below. Qualification-based verification is not a guarantee of correct
  serialization on every future individual save.
- **Engine identity (E-rc25-15).** With `SGP_MINER_ENGINE_DIR`, only `<dir>/sgpminer/_sgpminer<suffix>` for a suffix in
  `importlib.machinery.EXTENSION_SUFFIXES` (the first that exists) is hashed and loaded; a folder whose module is not
  an extension file is refused (exit code 2).
- **Attributed graphs (E-rc25-16 to -22) and attributed populations without a digest (E-rc25-21, -14).** `mine()` records the digest for attributed
  runs; the memory-saving routes compare it, check occurrences under the resolved labels and the scheme-named
  attributes, and refuse an all-attributed or mixed population whose result has no digest. Results of labelled graphs
  are unaffected.
- **Engine load.** The engine is loaded from a sealed in-memory copy of the checked file, never by its path (see
  "How the engine is loaded" in §1; Linux with `/proc` only).
- **Freed memory after mining.** After `mine()` has converted the result, the C library's freed working memory is
  returned to the operating system (glibc `malloc_trim`, where the C library has it; elsewhere nothing is done). No
  value changes.
- **Digests (E-rc25-26).** The streaming writer's returned SHA-256 (and the run record's value) is the SHA-256 of the
  bytes written, confirmed by a read of the stored file before publication; with the engine's writer it is `null`.
- **Arcs are strict covers, and delta is bounded by each arc (E-rc25-42).** For every arc `[general, specific]` whose
  two extents are known lists of whole numbers, the specific extent must be strictly inside the general one (smaller,
  and every member of it in the general extent), and the general pattern's `delta` must be at most the number of
  objects its extent has beyond the specific one (|Ext(general)| - |Ext(specific)|). This follows from the definitions
  in docs/OUTPUTS.md (arcs) and docs/ATTRIBUTION.md (delta: a minimum over the direct descendants). An arc between
  equal extents (a self-arc included), incomparable extents or in the reversed direction, and a delta above that bound,
  are refused by: every result save (`sgpminer.save_result`, `sgp_miner_api.save_result` with either writer,
  `streaming_interchange.save_result_streaming` and the command's exports; nothing is written), `fca.save` (with and
  without intents; nothing is written), `streaming_interchange.build_document` (arcs given as a list or as an
  iterator), `load_result` (with or without graphs) and the routes that take a result (`compute_intents`,
  `Miner.intents`, `fca.build`; before the engine is called). The class
  is the route's: `streaming_interchange.InterchangeError` on the memory-saving routes and `build_document`,
  `sgpminer.Error` on the others; `load_result` refuses with its fixed text ("the result file is not a valid SGP-Miner
  mining result; nothing was loaded"). Before, an arc was checked only for its range and (on the save and load routes,
  E-rc25-37) for a self-arc; those three routes accepted a self-arc. Results made by the engine always satisfy both
  conditions, and valid covers (delta exactly at the bound, an arc to the empty extent) are accepted as before.
  **Not checked:** that no other stable pattern lies between the two patterns of an arc (the covering minimality).
  `fca.load` applies the same rule to a concept set's arcs (`sgp_arcs`); see the next item.
- **Loaded and saved values follow the retention, intent and arc rules.** (a) `load_result` (with or without
  graphs) refuses a file in which a pattern's `delta` is below the file's `final_threshold`, and every result save
  (`sgpminer.save_result`, `sgp_miner_api.save_result` with either writer, `streaming_interchange.save_result_streaming`,
  the command's exports) and `fca.save` (with and without intents) refuse such a result (nothing is written by that
  save; the command's other JSON files, such as `patterns.json`, are written from its own run before its interchange
  export and stay, and the run stops with an error): the
  engine keeps a pattern only if its delta is at or above the threshold in force, and the final threshold is the one in
  force at the end. A delta exactly at the final threshold is accepted as before. (b) `compute_intents`,
  `Miner.intents` and `fca.build` refuse, before the engine is called, a pattern whose `delta` is larger than its
  extent's size also when no arc leaves it (before: only through an arc). (c) `fca.load` refuses, as not a valid concept
  set: a file whose `universe.support_universe` differs from `mining_parameters.support_universe`; with intents, a
  concept whose description is empty while its intent is not (or the reverse), or with an intent member whose stored
  extent does not contain the concept's extent; and an arc of `sgp_arcs` that is not a strict cover or whose general
  concept's `delta` is larger than |Ext(general)| - |Ext(specific)| (the same rule as for result arcs above; equal,
  incomparable, reversed and self arcs). The check of `sgp_arcs` uses the extents the loader has already built (no
  second read of the file). Not checked: the covering minimality, that a description holds exactly the maximal
  members of the intent, and the result file's selection rule beyond E-rc25-43(a) (unchanged). Files written by the
  engine and by this package's writers satisfy all of these.
- **The result file's universe and the concept set's universe id (E-rc25-43).** (a) `load_result` refuses a file
  whose recorded `mining_parameters` contradict its `universe`: the recorded `support_universe` must equal the
  universe's; a non-empty recorded `object_universe` must hold exactly the universe's members (in any order); otherwise
  a recorded `objects` other than 0 must mean the universe 0 to `objects`-1. `objects` 0 with an empty list records no
  selection and is not compared. Refused with `sgpminer.Error` and the loader's fixed text. (b) `fca.load` refuses a
  concept-set file whose `object_universe_id` is not the id derived (as the engine derives it) from the stored object
  ids, the universe (or 0 to `objects`-1 when it is empty), the support universe and the object-ID method; before, it
  was checked only as text. Refused with `sgpminer.Error` and "the concept-set file is not a valid SGP-Miner concept
  set; nothing was loaded". The engine and every writer of this package write agreeing values.

### Supported input types

This section is the input contract of the functions that save a result: `sgp_miner_api.save_result` with either
serializer (the memory-saving writer, `SGP_MINER_SERIALIZER=streaming`, the default, and the engine's writer,
`SGP_MINER_SERIALIZER=engine`), the command's `--export-interchange`, `sgpminer.save_result` and `sgpminer.fca.save`. It
also covers the `graphs` given to `load_result(path, graphs)`. These functions accept the types below, which include
everything `mine()` and `load_result()` return, and refuse everything else with `sgpminer.Error` (`InterchangeError`
from the memory-saving writer) and one of the fixed texts below, before any file or folder is made and before the
engine is called.

**Read once.** Each function reads the result, the graphs and the settings once, field by field, by that field's rule,
into private copies of plain lists and dicts holding exact values (a `str` or `int` subclass by its stored value). The
kind of a value is checked before it is read: a value of a kind the field does not accept (for example a mapping where a
list is expected, or a list where a dict is expected) is refused by its type without being read. Everything checked
afterwards, compared with the run, passed to the engine's writer or written to the file is read from these copies. Of
the result, only the fields in the table below (and a loaded result's `object_stable_ids` and `object_id_method`, and a
graph pattern's `occurrence_sources`) are read; other keys are not read or copied. Of a graph, only `vertex_labels`,
`vertex_attributes`, `vertex_sources`, `edges` and `object_id` are read; `id`, `metadata` and other keys are not used or
copied. The copies protect against changes made to your objects during the save; they do not protect against objects
written to deceive the reader (see §8). The functions that do not save a result are not covered by this section (see "Known limitations of
version 1.0").

In plain words:

- **Sequences** (the list of graphs; a graph's `vertex_labels`, `vertex_sources` and `edges`, and each edge; the
  result's `patterns`, each extent, `arcs` and each arc; `graph_patterns` with their `vertex_labels`, `edges`,
  `extent` and `occurrences`; an occurrence's host vertices; a dict occurrence row's `host_source`) must be a `list` or a
  `tuple`. A subclass of `list` or `tuple` is accepted and read by its stored items: its own methods, such as an
  overriding `__iter__`, are not called. A `range` is accepted only for `object_universe`, in the record and as a
  setting. Anything else in a sequence field, such as a generator, an iterator, a `collections.deque`, a `set` or
  `frozenset`, a `dict` or dict view, a `str` or `bytes`, a `range` elsewhere or another iterable, is refused by its
  type, without being read.
- **Dicts** (a graph, the result, its record, a pattern, a graph pattern, `provenance`, `diagnostics`,
  `effective_config`) must be a `dict` or a `dict` subclass, read by its stored items. `sgp_miner_api.save_result`, with
  either serializer, also accepts the mappings described in §8 ("What to do in practice"); the engine package's own
  functions (`sgpminer.save_result`, `fca.save`, the graphs of `load_result`) take dicts only.
- **Whole numbers** (edge endpoints, extent and universe members, `delta`, arc items, the record's `objects`,
  `input_graphs` and `final_threshold`, occurrence positions, and the settings `objects`, `min_support`,
  `delta_threshold`, `max_pattern_number` and `max_graph_size`): `True` and `False` are refused first; then an `int` or
  `int` subclass is read by its stored value; any other value (a `float`, text, `None`) is refused ("'FIELD' is not a
  whole number", for a setting with the setting's name). The value read is the value used: compared with the run,
  passed to the engine and written. The range rules then apply, with their existing texts. For a NEW mining request
  (`mine`, `Miner.mine`, `orchestration.mine_by_group`, `sgp_miner_api.mine`, the command, `enumerate_frequent`), `max_graph_size` must be `-1` (no limit) or
  from 1 to 9223372036854775807: values outside -9223372036854775808 to 9223372036854775807 are refused with
  `ValueError` ("'max_graph_size' must be from -9223372036854775808 to 9223372036854775807"), and `0` and the other
  values below `-1` with `ValueError` ("'max_graph_size' must be -1
  (no limit) or from 1 to 9223372036854775807"), before the engine is called (in `enumerate_frequent`, after the value is
  read once as described in section 5's settings paragraph). A value recorded in a stored file is read,
  compared and saved again as before, whatever it is. The members of the
  `object_universe` setting are checked in the same way on every save route: whole numbers, positions of the graphs
  given, each once ("the object selection names the same object more than once"), and not an empty list.
- **Text** (vertex labels, vertex sources, edge labels, a graph pattern's `id`, `canonical` and `vertex_sources`, the
  record's `engine_version`, the items of a dict row's `host_source`, and, for attributed graphs, attribute names and
  values): a `str` or `str` subclass, read by its stored text, which must be encodable as UTF-8. Any other value is
  refused. **Provenance names and values** follow the same rule, item by item,
  with their own text ("a provenance name or value is not text; such a file could not be loaded"), on every save route.
- **Attributed graphs** (graphs with `vertex_attributes`): each row of `vertex_attributes` is a dict (or, on
  `sgp_miner_api.save_result`, a mapping) of text names to text values, and each edge's third item is such a dict;
  plain text as an attributed edge label is refused ("'edge attributes' must be a dict ..."). `load_result(path, graphs)`
  refuses a graph with `vertex_attributes` and no `vertex_labels` before the engine's loader is called ("load_result(path,
  graphs) checks a saved result against labelled graphs only (graphs with 'vertex_labels'); a graph with
  'vertex_attributes' and no 'vertex_labels' cannot be given").
- **True/false settings** (`include_single_vertex`, `adjust_threshold`, `occurrences` / `collect_occurrences`): only
  `True` and `False` are accepted; any other value (`1`, `0`, `"false"`, `None`, ...) is refused with the route's class
  on every route (rc25, E-rc25-04). `collect_occurrences` is another name for
  `occurrences` and is accepted by every save route. If both names are given, they must agree; otherwise the save
  is refused ("'occurrences' and 'collect_occurrences' are both given with different values").
- **One save request.** Every save route (both writers of `sgp_miner_api.save_result` and the command, `sgpminer.save_result`,
  `fca.save`), the graphs of `load_result(path, graphs)` and the streaming module's `build_document` (which is not a
  save) first read their inputs once into one private request (never changed after it is built, never handed to your code); the checks, the comparisons with the run and
  both writers read only that request, never your objects again. Every fault is refused by its own rule; when one input
  has two or more faults, which of them is reported (and so which documented class) is not fixed (rc25, E-rc25-29).
  The comparisons with the run (which may run the engine's containment search) come after the input checks, and the
  writer last. A `range` object universe is accepted as before and held as its members.
- **Label scheme** (`label_scheme`, every save route): exactly what `mine()` accepts: a `dict` (not a subclass or
  another mapping) with text keys from `name`, `vertex_attributes`, `edge_attributes`, `token` and `definition`;
  `name` and `vertex_attributes` required; `name` text of letters, digits, `_` or `-`; each attribute list a `list` or
  `tuple` of text (`str`, not a subclass); `vertex_attributes` not empty. Anything else is refused with `mine()`'s
  text, before any list is read (`TypeError` or `KeyError`; the two `sgpminer.Error` texts come as the route's error).
  Leaving it out, or `None`, gives the raw scheme. A scheme other than the run's is refused ("a setting differs from
  the run's setting: 'label_scheme'").
- **Other settings.** `provenance` (as a setting) and `object_id_scheme` follow `mine()`'s rules ("'provenance' must be
  an ordinary dict of text to text"; "'object_id_scheme' must be ordinary text"). The `provenance` setting is accepted
  and checked, so that the run's own configuration can be passed unchanged, but it is not written: the file's
  provenance is the record's. `support_universe` and `tie_rule`
  must be one of their accepted spellings: another text is refused on every save route ("NAME: unknown value ...;
  accepted values: ...") before the engine is called. `object_id_scheme` is compared with the run's (above).
- **The run's settings in a result.** A result whose `effective_config` is present but lacks, or holds in a form that
  cannot be read, a setting that is compared is refused ("the run's setting 'NAME' cannot be read from the result's
  record"); a result without `effective_config` is not compared, as before.
- **Settings snapshot.** The settings are read once into one private copy before any rule is applied: the
  `object_universe` setting is copied before any true/false setting's truth is read, so nothing read later can change
  it. That copy is what is checked, compared with the run, passed to the engine and written. A setting name that is not
  a setting is refused before anything is read (by the engine package's own functions with Python's text "'NAME' is an
  invalid keyword argument for this function", as before).
- **Measurements** (`wall_seconds`, diagnostic values): converted once to a number, as the engine's writer converts them,
  before anything is made, on every save route; a value that cannot be converted is refused ("a measurement in the record
  (wall_seconds or a diagnostic) is not a number").
- **Occurrence rows.** A row is either a pair, as `mine()` returns it (a list or tuple of exactly 2 items: the graph
  position and the host vertices), or a dict with exactly the keys `graph`, `host_vertex` and `host_source`, the form of
  the saved file (`sgp_miner_api.save_result` also takes a mapping with these keys); a row with any other key, text or
  not, is refused. A dict row's `host_source` must
  equal the graph's `vertex_sources` at its host vertices, or be empty when the graph has no `vertex_sources`; the row is
  then written exactly as the same occurrence given as a pair is written. A row is checked in this order: its shape; its graph and host positions (whole
  numbers, `True` and `False` refused); the graph range; the host range (below 2^32, below the graph's vertex count, and
  below its number of vertex sources when it lists them); for a dict row, `host_source` and the sources rule; one
  different host vertex for each pattern vertex; and the embedding of the pattern. `fca.save` reads the rows only to
  recheck a loaded result, and then does not check the last two (see the route differences below).

The table lists, for each field, what each save route accepts. Each row is a field of the contract; `@gp` and `@row`
stand for any graph pattern and any occurrence row.

| id | field | streaming writer (FAC_S) | engine writer via sgp_miner_api (FAC_E) | sgpminer.save_result | fca.save | load_result graphs |
|---|---|---|---|---|---|---|
| G1 | graphs | L,T | L,T | L,T | L,T | L,T |
| G2 | graph | D,M | D,M | D | D | D |
| G3 | vertex_labels | L,T | L,T | L,T | L,T | L,T |
| G3x | vertex label | Y | Y | Y | Y | Y |
| G4 | vertex_sources | L,T | L,T | L,T | L,T | L,T |
| G4x | vertex source | Y | Y | Y | Y | Y |
| G6 | edges | L,T | L,T | L,T | L,T | L,T |
| G6e | edge | L,T | L,T | L,T | L,T | L,T |
| G6p | edge endpoint | Y | Y | Y | Y | Y |
| G5 | vertex_attributes | L,T | O1 | O1 | O1 | O1LG |
| G6l | edge label | Y | Y | Y | Y | Y |
| R1 | result | D,M,Pm | D,M,Pm | D | D | - |
| R2 | patterns | L,T | L,T | L,T | L,T | - |
| R2p | pattern | D,M | D,M | D | D | - |
| R3 | extent | L,T | L,T | L,T | L,T | - |
| R3e | extent member | Y | Y | Y | Y | - |
| R4 | delta | Y | Y | Y | Y | - |
| R5 | arcs | L,T | L,T | L,T | L,T | - |
| R5a | arc | L,T | L,T | L,T | L,T | - |
| R5e | arc item | Y | Y | Y | Y | - |
| R6 | graph_patterns | L,T | L,T | L,T | L,T | - |
| R6p | graph pattern | D,M | D,M | D | D | - |
| R6i | graph pattern id | Y | Y | Y | Y | - |
| R6c | graph pattern canonical | Y | Y | Y | Y | - |
| R7 | graph pattern vertex_labels | L,T | L,T | L,T | L,T | - |
| R7x | graph pattern vertex label | Y | Y | Y | Y | - |
| R7d | graph pattern edges | L,T | L,T | L,T | L,T | - |
| R7e | graph pattern edge | L,T | L,T | L,T | L,T | - |
| R7p | graph pattern edge endpoint | Y | Y | Y | Y | - |
| R7l | graph pattern edge label | Y | Y | Y | Y | - |
| R7s | graph pattern vertex_sources | L,T | L,T | L,T | L,T | - |
| R7sx | graph pattern vertex source | Y | Y | Y | Y | - |
| R8 | graph pattern extent | L,T | L,T | L,T | L,T | - |
| R8e | graph pattern extent member | Y | Y | Y | Y | - |
| R9 | occurrences | L,T | L,T | L,T | L,T | - |
| R10 | occurrence row | L,T,D,M | L,T,D,M | L,T,D | L,T,D | - |
| R10g | occurrence graph | Y | Y | Y | Y | - |
| R11 | host_vertex | L,T | L,T | L,T | L,T | - |
| R11e | occurrence host vertex | Y | Y | Y | Y | - |
| R12 | dict occurrence row | Y | Y | Y | Y | - |
| R12s | host_source | L,T | L,T | L,T | L,T | - |
| R13 | record | D,M,Pm | D,M,Pm | D | D | - |
| R14o | objects | Y | Y | Y | Y | - |
| R14i | input_graphs | Y | Y | Y | Y | - |
| R14f | final_threshold | Y | Y | Y | Y | - |
| R15 | object_universe | L,T,Rg | L,T,Rg | L,T,Rg | L,T,Rg | - |
| R15e | record universe member | Y | Y | Y | Y | - |
| R16p | provenance | D,M,Pi | D,M,Pi | D | D | - |
| R16d | diagnostics | D,M,Pi | D,M,Pi | D | D | - |
| R16pv | provenance value | Y | Y | Y | Y | - |
| R16dv | diagnostic value | Y | Y | Y | Y | - |
| R17v | engine_version | Y | Y | Y | Y | - |
| R17w | wall_seconds | Y | Y | Y | Y | - |
| R18 | effective_config | D,M | D,M | D | D | - |
| C2a | objects (setting) | Y | Y | Y | Y | - |
| C2b | min_support | Y | Y | Y | Y | - |
| C2c | delta_threshold | Y | Y | Y | Y | - |
| C2d | max_pattern_number | Y | Y | Y | Y | - |
| C2e | max_graph_size | Y | Y | Y | Y | - |
| C3 | include_single_vertex, adjust_threshold, occurrences / collect_occurrences | Y | Y | Y | Y | - |
| C3b | occurrences and collect_occurrences together | Y | Y | Y | Y | - |
| C6 | object_universe | L,T,Rg | L,T,Rg | L,T,Rg | L,T,Rg | - |
| C6e | object_universe (setting) member | Y | Y | Y | Y | - |
| G7 | object_id | Y | Y | Y | Y | Y |
| R17t | label_scheme_token | Y | Y | Y | Y | - |
| R17d | input_graphs_sha256 | Y | Y | Y | Y | - |
| R18r | run settings (effective_config entries) | Y | Y | Y | Y | - |
| R19 | object_stable_ids, object_id_method | Y | Y | Y | Y | - |
| R20 | occurrence_sources | Y | Y | Y | Y | - |
| C1c | settings container (positional helper) | D | D | - | - | - |
| C1n | setting names | Y | Y | Y | Y | - |
| C4s | support_universe | Y | Y | Y | Y | - |
| C4t | tie_rule | Y | Y | Y | Y | - |
| C5 | label_scheme | Y | Y | Y | Y | - |
| C7p | provenance (setting) | Y | Y | Y | Y | - |
| C7o | object_id_scheme | Y | Y | Y | Y | - |
| L1 | the file (load_result with graphs) | - | - | - | - | Y |
| ORD | boundary order | Y | Y | Y | Y | - |

Codes in the table:

- **L**: a `list`, or a subclass of `list`, read by its stored items.
- **T**: a `tuple`, or a subclass of `tuple`, read by its stored items.
- **Rg**: a `range`.
- **D**: a `dict`, or a subclass of `dict`, read by its stored items (a key that is a `str` subclass is read as its
  text). For C1c (the settings given positionally to the command's private helper
  `result_writer._write_result`): an exact `dict` only, checked before it is read.
- **M**: a mapping registered as `collections.abc.Mapping` (for example `types.MappingProxyType`), read by one call of
  its `items()`.
- **Pm**: an object read like a mapping without being registered as one (its type has `__getitem__` and `items()` or
  `keys()`); the result and the record only.
- **Pi**: any object whose own `items` (looked up on the object itself, as an ordinary call finds it) can be called,
  read by one call of it; `provenance` and `diagnostics` only, on `sgp_miner_api.save_result` with either serializer.
- **O1**: refused on that route: attributed graphs are saved by the memory-saving writer only (see below).
- **O1LG**: refused by `load_result(path, graphs)`: it takes labelled graphs only.
- **Y**: the field is accepted on that route, under the value rules above (whole number, text, true/false setting or
  measurement), or, for the dict occurrence row, under the occurrence-row rules above.
- **-**: the field is not an input of that route.
- **E-rc25-10:** on `fca.save` the cells of the occurrence-row fields (R9 to R12s) apply only to a loaded result (one
  compared through its stored object identities), whose rows its recheck reads. For any other result `fca.save` does
  not read the rows: any value is accepted there and has no effect.

Fixed texts of the refusals (FIELD stands for the field's name):

- "a result or graph part is not a supported type: 'FIELD' must be a list or tuple (see docs/MANUAL.md, 'Supported input
  types')"
- "a result or graph part is not a supported type: 'FIELD' must be a list or tuple, or a range (see docs/MANUAL.md,
  'Supported input types')" (`object_universe`)
- "a result or graph part is not a supported type: 'FIELD' must be a dict (see docs/MANUAL.md, 'Supported input
  types')" (the engine package's own functions)
- "a result or graph part is not a supported type: 'FIELD' must be a dict or a mapping (see docs/MANUAL.md, 'Supported
  input types')" (`sgp_miner_api.save_result`)
- "an edge endpoint is True or False, not a whole number"
- "'FIELD' is True or False, not a whole number"
- "'FIELD' is not a whole number"
- "'FIELD' must be text"
- "an object universe or extent member is True or False, not a whole number"
- "an occurrence position is not a whole number"
- "an occurrence refers to a graph that is not given"
- "an occurrence maps to a vertex that is not in its graph"
- "an occurrence must have exactly 2 items"
- "an occurrence row must be a pair (a list or tuple of 2 items) or a dict with exactly the keys 'graph',
  'host_vertex' and 'host_source' (see docs/MANUAL.md, 'Supported input types')"
- "an occurrence's host sources are not its graph's vertex sources at its host vertices"
- "the result and its record must each be a dict or a mapping; nothing was written" (`sgp_miner_api.save_result`)
- "'max_pattern_number' must be a whole number, not True or False"
- "a provenance name or value is not text; such a file could not be loaded"
- "a measurement in the record (wall_seconds or a diagnostic) is not a number"
- "'occurrences' and 'collect_occurrences' are both given with different values"
- "the object selection names the same object more than once"; "the object universe has a position that is not a graph"
- "load_result(path, graphs) checks a saved result against labelled graphs only (graphs with 'vertex_labels'); a graph
  with 'vertex_attributes' and no 'vertex_labels' cannot be given"
- the range texts of each field, and the texts for results of attributed graphs given in "Known limitations of
  version 1.0: resources and testing".

**Differences between the save routes that remain.** Apart from these, the routes accept and refuse the same inputs,
with the same texts:

- **Attributed graphs** (graphs with `vertex_attributes`) are saved by the memory-saving writer only. With
  `SGP_MINER_SERIALIZER=engine`, `sgp_miner_api.save_result` refuses them with the text of `sgpminer.save_result`, and
  `sgpminer.save_result` and `fca.save` refuse them with their own texts. So, for attributed graphs, whether a save is
  accepted depends on `SGP_MINER_SERIALIZER`.
- **Mappings** that are not dicts are accepted by `sgp_miner_api.save_result` only (either serializer): a mapping may
  stand for any dict of the result or for a graph (read by one call of `items()`), the result and the record may also
  be read like a mapping without being registered as one, and `provenance` and `diagnostics` may be any object with
  `items()`. The engine package's own functions take dicts, and their texts say "must be a dict" where
  `sgp_miner_api.save_result` says "must be a dict or a mapping".
- **A result or record that cannot be read as a mapping** gets "the result and its record must each be a dict or a
  mapping; nothing was written" from `sgp_miner_api.save_result`, and the "must be a dict" text from the engine
  package's own functions.
- **`fca.save`** does not check the occurrence rows of a result and does not pass them to the engine (E-rc25-10):
  it does not write them to the concept set (the concept set is built from the graphs and the result's patterns; its
  intent patterns are computed again when `intents=True`, without occurrence lists), and the bundled engine's output
  was shown by a test to be byte-identical with and without them. `compute_intents`, `Miner.intents` and
  `fca.build` do the same. A loaded result given to any of these routes is still rechecked against the graphs, its
  occurrence rows included (see "A saved result is rechecked against the graphs it is reused with"); on `fca.save`
  that recheck reads the rows for their shape, whole-number positions, ranges and (for dict rows) sources only.
- **Loaded results:** an occurrence whose labels or edges do not match its graph gets "the supplied graphs do not match
  the saved result" on `sgp_miner_api.save_result` (either serializer) and `sgpminer.save_result`.
- **Error classes** differ by function: `InterchangeError` from the memory-saving writer and `sgpminer.Error` from the
  others; `max_pattern_number` given as `True` or `False` keeps `TypeError` on the engine package's own functions.
- A record `input_graphs` count other than the number of graphs, and a `provenance` or `diagnostics` name that is not
  text, keep each route's existing refusal text.
- **Required parts.** A part that the route's writer always reads must be present; a missing one is refused with "a
  result part is missing: 'PART' (see docs/MANUAL.md, 'Supported input types')" (`InterchangeError` from the
  memory-saving writer and `build_document`, `sgpminer.Error` from the others), in the contract walk, before any file
  or folder is made and before the engine is called. PART is the result's `patterns`, `arcs`, `graph_patterns` or
  `record`, or a dotted path to a part inside it: 'record.NAME', 'pattern.NAME' or 'graph_pattern.NAME' (for example
  'record.objects'). Every save needs the result's `patterns`, `arcs`
  and `record`, each pattern's `extent` and `delta`, each graph pattern's `vertex_labels`, and the record's `objects`,
  `final_threshold` and `engine_version`. The result saves (`sgpminer.save_result`, `sgp_miner_api.save_result` with
  either serializer, the command's export) also need the result's `graph_patterns` and each graph
  pattern's `extent`. The memory-saving writer and `build_document` also need the record's `input_graphs`,
  `provenance`, `wall_seconds` and `diagnostics`, and each graph pattern's `edges`. These parts are exactly those the
  writers read without a default (the engine's binding and the memory-saving writer); a part missing before gave an
  error of another kind (`KeyError`), sometimes after a private folder was made. A graph pattern without `id` keeps its
  own text ("a saved pattern's identity does not follow from its graph").

---

### Saved identities, the raw scheme and the engine's staged write

Every save route derives the values it writes once, in Python, inside the one save request, and holds them there: the
label-scheme definition and token (from the scheme's names, NUL characters included; the token is cross-checked once
with the engine's, and a difference is refused with "the engine's label-scheme token differs from the checked
request's; nothing was written"), the object identities, the object universe and its identity, and each graph pattern's
canonical text (one engine call per graph pattern). Both writers write these values.

- **Stored identities must be well formed** before anything is compared: a stored token, object-identity method, object
  identities, pattern id or graph digest that is present but malformed (not text, not UTF-8, a bare `adapter:` method or
  one with a NUL character, identities of the wrong form or number, identities without a method or the reverse, the
  fallback method without the record's token, a run token that does not follow from its scheme's names, an adapter
  method whose name is not the run's `object_id_scheme`) is refused with "the result's graph identity is not valid".
- **One token.** Every stored token (the record's, the run settings', each pattern id's) must be the save's token,
  otherwise "a setting differs from the run's setting: 'label_scheme'". A result that stores identities cannot be
  re-saved under another label scheme; mine again with the new scheme instead.
- **Stored identities follow from the request.** Stored object identities must equal the ones the writers derive
  (otherwise "the graphs given are not the run's graphs: they do not match the result's graph identity"); each graph
  pattern needs an `id`, and its id and any stored `canonical` must follow from its graph (otherwise "a saved
  pattern's identity does not follow from its graph").
- **The raw scheme.** A label scheme left out or given as None is the raw scheme, a fixed private value on every save
  route (`sgp_miner_api.save_result`, `save_result_streaming` and the engine package's routes alike). The exported
  `sgpminer.RAW_LABEL_SCHEME` stays public and changeable and is never read by a save. A scheme without
  `edge_attributes` has none (written as `[]`) on every route. A scheme name or attribute that cannot be written as
  UTF-8 is refused ("'label_scheme': 'NAME' must be text that can be written as UTF-8").
- **Provenance and diagnostics.** A provenance name or value that is not text is refused; so is a diagnostics name that
  is not text or has a NUL character (except on `fca.save`), and a diagnostic value that cannot be written. With several
  such faults, which one is reported is not fixed (rc25, E-rc25-29).
- **Measurements** (`wall_seconds` and each diagnostic) must be finite and short enough for the file's `%.6f` text (at
  most 63 bytes); otherwise every route refuses with "'wall_seconds' must be a finite number that can be written in
  the file" (or 'diagnostics'), before anything is written. A diagnostics name that is not text is refused with the
  'diagnostics' text on every route, before anything is written. A diagnostic value is converted to a number with
  `float()` (rc25; which values are converted before a refusal is no longer fixed).
- **Several faults in one input.** Each fault is refused by its own rule. Which fault is named first, and therefore
  which of the routes' documented classes is raised, is not part of the contract (rc25, E-rc25-29). A scheme named
  'raw' with other attributes is refused on every route.
- **The run settings** (`effective_config`) are read setting by setting: a container where a single value belongs is
  refused as unreadable without being read; the stored scheme `definition` and unknown keys are not read.
- **Staging, the stored-file check and publication (rc25, one mechanism for every save).** Every save (both writers,
  `fca.save`, and the command's exports) opens the target's parent folder (the path's own parent, as the system
  resolves it) and stages the file there WITHOUT A NAME (an unnamed file, `O_TMPFILE`; where the system cannot make
  one, under a new name inside the save's private folder `.sgp-stage-`, mode 700, which the memory-saving writer also
  uses for a replacing save's temporary name); the engine's writer writes into a private folder (`.sgp-stage-` or
  `.sgp-export-`, mode 700) through `/proc/self/fd` (Linux), where its file name (`result.json[.gz]`) is a link to the
  unnamed file, so a system without `/proc/self/fd` refuses those saves and nothing is written. The staged file is synced and then **read once, in bounded memory, before it is published**
  (E-rc25-24):
  - streaming (memory-saving) routes: the raw SHA-256 of the stored bytes must equal the SHA-256 of the bytes written;
  - engine-writer routes (`sgpminer.save_result`, the engine route of `sgp_miner_api.save_result`, `fca.save`): the
    stored text (for `.gz`, one complete gzip member with nothing after it) must hash, over the loaders' domain, to the
    file's own stored `content_sha256` (the engine's writer returns no digest, so this is the per-save reference).

  A file that fails the check is not published: the staged entry is removed (only while it is still this save's) and
  an existing target is left as it was. **The file that was checked is published through its open descriptor, never by
  a name (E-rc25-41).** Exclusive saves: as a new name only (a hard link of the descriptor; `FileExistsError` if the
  name exists). Where hard links are not supported, a named staged file is given the new name by an atomic no-replace
  rename (never a partial file at the name; the name is checked to be the checked file afterwards), and only where that
  is not supported either is the new name created exclusively and the checked file copied into it; the copy is then
  read once more and, if its SHA-256 differs from the checked file's, it is removed and the save is refused (nothing is
  reported as published). Ordinary saves: the checked file is linked under a new temporary name and exchanged with the
  destination in one step (`RENAME_EXCHANGE`; a no-replace rename when the destination does not exist); a directory at
  the destination is refused first (`IsADirectoryError`, as in v1.5). The save is published only if the destination is
  then the checked file and the entry moved out of the way is the one found at the destination just before. The
  destination is changed by this one rename only, never a second time: otherwise nothing is moved back, the original
  file stays under the temporary name, and the save raises `ReplaceInterfered`, whose message states what is at the
  destination and at the temporary name (see "What the checks do not cover" below). After publication the folder is synced; **if that sync fails, the save raises `DurabilityUnconfirmed`**
  (a subclass of the route's class: `sgpminer.DurabilityUnconfirmed` or `streaming_interchange.DurabilityUnconfirmed`;
  attributes `path` and `published = True`; message "published, durability unconfirmed: ..."). The published file is
  kept; the command prints the message and exits 1 (E-rc25-23). A failure before publication is refused with the
  route's class and nothing is published (on the copy fallback, a failure while the copy is filled or synced removes
  the partly written copy, only while the name still refers to it; the operating-system error (`OSError`) is raised as
  before, and now carries what the name holds afterwards, as for a copy that does not verify: nothing, the unremoved
  copy, another entry, or could not be checked, in a note and in its attributes `published` and `left`). A re-read straight after the sync is normally served from the page cache: it
  shows what the system returns for the file, not what the storage medium holds.
- **Serialization is verified by qualification, not per save (E-rc25-25).** The engine's writer's document is no longer
  predicted on every save, and `fca.save(intents=True)` no longer loads its staged file with `fca.load` on every save.
  Correct serialization is to be shown by qualification tests (writer byte identity, the differential against v1.5,
  round trips, the intent and attributed-graph oracles) that also detect deliberately seeded serialization faults. Which of them were
  run on a given candidate, and whether with the real engine or a stand-in, is stated in that candidate's qualification
  record, not here; a stand-in run tests the Python steps only and does not show native bytes. **Qualification-based
  verification is not a guarantee of correct serialization on every future individual save.** A fault that appears
  only on an input class the qualification does not exercise, or one introduced after qualification, is not detected
  per save. The input checks, the successful-write checks, the stored-file check and safe publication stay on every
  save.
- **What the checks do not cover (publication; E-rc25-41).** The stored-file check reads the staged file once, through
  its open descriptor, and that same descriptor is what is published. A different file put at a staged name, or a
  staged entry renamed, replaced or removed after the check, is therefore never published: the memory-saving writer's
  staged file has no name at all, and the engine's writer's link in its private folder only leads the writer to its
  file. On the named staging (only where the system cannot make an unnamed file) a staged entry replaced after the
  check leaves the checked file without a name: the save is refused and nothing is published. What remains, per route:
  - a write INTO the staged file by another process after the check (possible only through this process's
    `/proc/<pid>/fd`, so by the same user or root) is not detected;
  - **ordinary saves replace the destination; residual race (detected, not prevented).** Linux has no operation that
    replaces a name by an open file, so the checked file is first linked under a new temporary name inside the
    save's private folder `.sgp-stage-...` (mode 0700, so only you can enter it; the same folder for both writers;
    no staging or temporary entry is ever named in the destination folder itself). The destination is looked at once, without following a link: a directory
    there is refused with `IsADirectoryError` before anything is moved, and the directory and its contents stay as
    they are. Then ONE exchange (or, when the destination did not exist, one no-replace rename) is made; it is never
    retried. The destination is changed by exactly one rename, ever: it is never retried and never undone. The save is
    published only if, afterwards, the destination is the checked file AND the entry moved to the temporary name is
    the one found at the destination just before. Otherwise the save raises
    **`ReplaceInterfered`** (a subclass of the route's class: `sgpminer.ReplaceInterfered` or
    `streaming_interchange.ReplaceInterfered`), and nothing is moved back, because a second rename by name could move
    another program's completed file. **If the destination is not the checked file after the exchange, nothing
    is moved back:** the destination is left as it is (it may hold another program's file, or an entry that replaced
    this save's staged file before the exchange: a file this save did not check, which the error says not to use), and
    the original file (the one found at the destination just before the exchange) stays under the temporary name. When
    the destination is the checked file but the entry moved to the temporary name is not the one found just before (an
    entry arrived between the look and the exchange), nothing is moved back either: the checked file stays at the
    destination (`published = True`) and the entry that arrived stays under the temporary name. The error's message
    states what is at the destination and at the temporary name, each with its absolute path and its condition (this
    save's checked file, the original file, an entry another program made, nothing, or could not be checked), and never
    says that anything was restored. The destination's absolute path is taken from the folder the save holds open, with
    the path as you gave it in parentheses where that differs; an entry in the private folder is named by that folder's
    current path. The error's attributes are each computed from the entries' identities afterwards:
    `path`; `published` (True if the destination refers to the checked file; False if it does not; `None` (unknown) if
    the destination could not be looked at); `restored` (True only when the rename did not take place, because the
    destination changed before it, and the destination still holds the entry found there before; False otherwise;
    `None` (unknown) when it could not be looked at, or when there was no entry at the destination before); and `left` (the absolute path of an entry that this save did not
    make, the original file or another program's entry, found, or not ruled out, at its temporary name, or None). A
    look at an entry that fails (an error other than "no such entry") is reported as unknown, never as absent. Such an
    entry (another program's file, or the original file) is never removed: it is left where it is, its path is in `left` and in
    a note on the error, and the private folder that holds it is kept (both writers; a private folder can
    also be kept after a successful save when another program put an entry in it). Nothing is removed by the save
    except its own checked file, its own staging entries, its own private folder (only while that name is still the
    folder it holds) and, after a successful exchange, the previous file, and each only while the name still refers
    to it. The destination is opened (without following a link) before it is looked at, and its identity is taken
    from that open descriptor, so the file compared with afterwards is the file that was looked at and its identity
    cannot pass to another file meanwhile. If the previous file cannot be removed after a successful save, or the
    temporary name no longer holds it, the save still succeeds and a `RuntimeWarning` names the path and what is
    there; the file is kept. The same holds for a staging entry or private folder of this save that cannot be removed
    after a successful save. These warnings are issued after the folder is synced, so a warning turned into an error
    (`-W error`) is raised only after the file is published and synced, and its message says that it was published. Limits: a substituted entry can be at the destination name (it is reported, not moved back); a change made
    after the check, or between that check and a removal, is not seen; an entry another program puts at the
    destination before the save looks at it is the entry the save replaces, as with any replacing save; a write into
    the same file after the check is not seen; where the system has no exchange (`renameat2`), `os.replace` is used as
    in v1.5: it is the one rename, replaces the destination (it refuses a directory itself), cannot be undone, and a
    mismatch is reported with `restored = False`. The failure is always reported; the save never reports success for a destination that is not
    the checked file at the check. Two saves to the same name each publish their own checked file (their bytes are
    not mixed) or one of them raises `ReplaceInterfered`; a symbolic link at the destination is replaced, not
    followed;
  - **exclusive saves** (`exclusive=True`, and the command's exports) never replace an existing name: if a name appears
    first, the save raises `FileExistsError`. Where hard links are not supported, the no-replace rename is atomic (never
    a partial file at the name); it is made only while the staged entry is still the checked file, and if afterwards
    the name does not refer to the checked file, nothing is moved back by name: the save is refused with
    `published = None` (unknown) and `left` = the name (the name may refer to a file this save did not check; do not
    use it). Only where that is not supported either is the new name created exclusively and the file copied into
    it: the name is visible before the copy is complete; a failure while the copy is filled or synced removes the
    partly written copy (only while the name still refers to it), but a crash during the copy can leave it; a
    completed copy that differs from the checked file, or whose name no longer refers to that copy after it was read
    back, is removed (only while the name still refers to it) and the save is refused, and the error states what the
    name holds afterwards: nothing (nothing was published); the copy, because it could not be removed (`published =
    None`, "holds an unverified copy"); an entry that could not be looked at (`published = None`); or another
    program's entry (`published = False`).

  SGP-Miner protects against accidental faults, not against other processes working in the same folder at the same
  time. Save into a folder that only you can write to, do not let two programs write the same file name at
  the same time, and use exclusive saves when an existing file must never be replaced. This residual interval is
  disclosed for independent assessment; it is not claimed to be closed.
- **A concept set with intents** (`fca.save` with `intents=True`) is written by the engine's writer (about 600 B of
  memory per extent element during the save; there is no streaming route for it). In the same single pass as the
  stored-file check, the predictable members are compared with the request (every member other than the intents:
  the envelope, extents, deltas, ids, arcs and the universe declaration; true is never taken for 1), and every pattern
  must have an empty occurrence list. Which patterns form each intent is not predicted; it rests on the engine
  and on qualification. **Size limit.** An output larger than the loader's input-size limit (2 GiB, or
  `SGP_MINER_MAX_INPUT_BYTES`, see §7) is refused before publication (checked from the file's size), so no published
  concept set is too large for `fca.load` (the save does not load its file with `fca.load`; see E-rc25-25 above). A value of `SGP_MINER_MAX_INPUT_BYTES` that cannot be read is refused with the
  settings, before any engine call.
- **fca.save** reads `intents` once, before anything else is called, and writes the record's object selection: a given
  `objects` or `object_universe` must select the same objects (otherwise "a setting differs from the run's setting:
  'objects' or 'object_universe'"), and the saved settings show the record's `objects`.
- **The path** is converted once, before anything else is read: text, or an object with `__fspath__` that gives text (a
  str subclass by its stored text). Bytes, other objects, a NUL character, or a last part that is empty, `.` or `..`
  are refused ("the path must be text or a path-like object naming a file"). The file goes into the path's own parent
  folder as the system resolves it (a symbolic link followed by `..` leads where the system leads it; the path is never
  normalised as text). Every library save (both writers, replace and exclusive) opens that folder once, directly after
  the path is converted and before any other input is read or checked (so before any of your callbacks runs), and
  holds it until the save ends (so it needs read permission on the folder). If the folder cannot be opened, that error
  is reported where it was before: after every refusal of your inputs (and, on the engine's writer, after the `.gz`
  size refusal), with the same error. Every later step (the input checks, both passes of the memory-saving writer,
  the engine's writer, the staging, the publication and the sync) uses that one folder: a change of the working
  folder, or of the folder's name, while the save runs does not move the file, cannot replace a file elsewhere and
  creates nothing (no file and no staging file) elsewhere. The only interval in which such a change still decides the
  folder is the conversion of the path itself (from reading the path to opening its folder; none of your code runs
  there), as for any call that takes a path. Two consequences of a change made while the save runs: a folder that did
  not exist when the save began is not used even if one is made at that name later (the missing folder is reported);
  a held folder that is removed while the save runs makes the save fail with an error, and nothing is published. The
  command's own output folder is opened and held by the command before its save, as before. One rule decides compression on every route: the path's file-system bytes, the whole path as
  given and not only its last part, are longer than `.gz` and end with `.gz`. So the path `.gz` is written as plain
  text, while `./.gz` (the same file) is compressed, and a name that is not UTF-8 but ends with `.gz` is compressed.
- **`graph_contract`** of `save_result_streaming` must be 'GC1', the only graph contract of this engine; any other value,
  `None` included, is refused ("graph_contract must be 'GC1', the only graph contract of this engine").
  `build_document` (not a save) writes the text it is given. When the result stores `object_stable_ids` or
  `object_id_method`, `build_document` compares them with the method and the object ids it derives once under the
  graph_contract it is given (one stored without the other is compared as absent), and refuses a difference, or ids
  that cannot be derived, with InterchangeError ("the graphs given are not the run's graphs: they do not match the
  result's graph identity"); when neither is stored, nothing is compared.
- **Negative counts** (`objects`, `min_support`, `delta_threshold`, `max_pattern_number`) are refused with the settings,
  before the graphs and the result are read, on every save route with their range texts (the engine routes with ValueError, as `mine()` does; the memory-saving
  routes with InterchangeError). `build_document` (not a save) refuses a value of 2^64 or more and a `min_support` of 0
  with the same texts, and takes a negative value as earlier versions did.
- **The object selection on result saves.** A given `objects` or `object_universe` must select the record's objects, as on
  `fca.save` (otherwise "a setting differs from the run's setting: 'objects' or 'object_universe'", also when the
  record's selection cannot be read).
- **Stored identities.** A graph pattern id that is not text (or cannot be written as UTF-8), and a stored run token whose
  scheme parts cannot be read, are refused as "the result's graph identity is not valid".
- **Routes that reuse a run without saving** (`compute_intents`, `Miner.intents`, `fca.build`) refuse a run value or a
  given value that cannot be read, instead of leaving it unchecked.
- **The loaders** refuse a file whose adapter object-identity method names another `object_id_scheme` than the one it
  stores.

### Input checks before the engine is called

The Python package checks some inputs before passing them to the engine, and raises `sgpminer.Error` with a fixed
message that shows no values:

- an edge endpoint that is a whole number but not a vertex of its graph;
- a graph with no vertices, in the graphs given to `mine`, `Miner.mine`, `enumerate_frequent`, `compute_intents`,
  `Miner.intents`, `save_result`, `load_result` (with graphs), `fca.build`, `fca.save` and `ConceptSet.incidence`, with
  "a graph has no vertices; every graph needs at least one vertex — graph at position N" (N counts from 0). Graphs with
  one vertex, single-vertex patterns and `include_single_vertex` are not affected;
- in `enumerate_frequent`, a target extent in `extent_contains_any` that is empty, with "a target extent is empty; give
  at least one object in each target extent — target at position N", or that names an object outside the selected
  objects (the first `objects` graphs, or all graphs when `objects` is 0), with "a target extent names an object outside
  the selected objects — target at position N". Before, an empty target matched every pattern, and members outside the
  selected objects were silently left out. An empty list of targets still means no target condition;
- an object universe or extent member that isn't a position in the given graphs, or an extent outside the object universe
  (for `compute_intents`, `Miner.intents`, `save_result` and the `fca` build and save routes);
- a pattern or graph-pattern extent that names the same object more than once, on every save route (`save_result`,
  `fca.save`, both writers of `sgp_miner_api.save_result`, `save_result_streaming` and the command's exports) and in
  `build_document`: "a pattern's extent names the same object more than once" or "a graph pattern's extent names the
  same object more than once", in the route's error class, with the other result checks, before any engine call or
  file. An extent is a set of objects and its support is its size, so a repeated member would inflate the support;
  it is never removed or recounted for you. An invalid member (True or False, not a graph, outside the object
  universe) is refused by its own rule (with several faults, which one is reported is not fixed, E-rc25-29). Results from `mine()` and `load_result()`
  never repeat a member. The same rule, with the same texts in `sgpminer.Error`, holds on every route that takes a
  caller's extents without saving them: the pattern extents of the result given to `fca.build`, `compute_intents` and
  `Miner.intents` ("a pattern's extent names the same object more than once"; after that member's checks for not a
  graph and outside the object universe), and the extents of the population given to `fca.equivalence_classes` and
  `fca.full_lattice` ("a graph pattern's extent names the same object more than once"; for `fca.full_lattice` after
  that member's check against the first `objects` graphs), before any engine call. Extent members are distinct in
  every result and population; one check is used on every route. Population members that are not whole numbers from 0
  below 2**64 are refused (in Python or by the engine). When such a malformed item and a repeat are both present, either
  refusal may be reported: the repeat (`sgpminer.Error`) or the engine's refusal of the item (`TypeError`, `KeyError`
  or `OverflowError`); the v1.4/v1.5 precedence rule is discontinued (rc25, E-rc25-29). Populations from `enumerate_frequent()` never repeat a member;
- a saved concept-set file that `fca.load` can't fully check: it is read once and checked in Python before the engine
  loads the same bytes from a private copy, except two that are left to the engine's loader: that each canonical text
  follows from its stored graph, and that the universe declaration follows from the stored settings (the stored
  object-universe id itself is derived and compared in Python, E-rc25-43). That the
  label-scheme token and definition follow from the stored attributes is checked in Python ("the stored label-scheme
  token or definition does not match its attributes"). Its `wall_seconds` and diagnostic values must have the
  writer's number form (as in result files), so a number followed by other characters, such as `"2.5x"`, is refused. A
  file that fails a Python check is refused with "the concept-set file is not a valid SGP-Miner concept set; nothing
  was loaded";
- a saved mining-result file given to `load_result` as a text path: it is read once and checked in Python (the
  compression, UTF-8, the canonical JSON form, the content hash, and the fields, ranges and cross-references the loader
  relies on; that the label-scheme token and definition follow from the stored attributes is derived in Python, and
  that each canonical text follows from its stored graph is checked with the compiled helper `canonical_serialization`). A provenance or diagnostics name
  that contains a NUL character is refused (the loaded name would be cut at it, and two names could become one). Both
  result writers refuse such a name before any file is made ("a provenance or diagnostics name contains a NUL
  character; such a file could not be loaded"), and `mine()`, `Miner.mine()` and `mine_by_group()` refuse it in
  `provenance` ("'provenance' has a name that contains a NUL character"). A file
  that fails a Python check is refused with "the result file is not a valid SGP-Miner mining result; nothing was
  loaded", and a file that can't be opened or read with "cannot open or read the result file". Since version 1.0.0 the
  result is then built in Python from the bytes that were checked, in the same bounded pass; no
  temporary copy is written, so no usable `TMPDIR` is needed (E-rc25-27). Which files are accepted or refused is
  unchanged except for the registered differences E-rc25-37 (a pattern whose delta exceeds its extent's size, or an arc
  from a pattern to itself, is refused), E-rc25-42 (an arc that is not a strict cover, or a delta above an arc's bound,
  is refused), E-rc25-43 (a recorded selection or support universe that contradicts the universe is refused) and, for
  `fca.load`, E-rc25-38 and E-rc25-43 (an object-universe id that does not follow from the stored content is refused),
  and the retention, intent and arc checks (a delta below the final threshold in a result file; for `fca.load`, a support universe that
  differs from the recorded one, an intent or description that contradicts the extents, and an arc that is not a
  strict cover with its delta bound; the intent and arc checks of `fca.load` run on the engine loader's result, after
  its private copy was written: a refusal writes no output of yours, and that copy is removed when the load ends). A path that is not a text string is refused in
  Python with `TypeError` ("load_result() argument 1 must be str, ..."), before anything is opened. `fca.load` (plain
  or gzip) writes the bytes to one private copy for the engine's loader WHILE its pre-check reads them, so a file
  refused by the depth or size pre-check can already be partly copied; that copy is removed when the load ends.

On both routes, a file that fails one of these named checks is refused with `sgpminer.Error` and that check's own
message ("the stored label-scheme token or definition does not match its attributes", "a stored canonical serialization
does not match its graph", or the engine loader's message for the universe declaration of a concept set), not with
the fixed text above.

Every list-like or dict input that the engine would read is read once, checked, and passed on as that copy. On the save
routes and for the graphs of `load_result(path, graphs)`, only the types in "Supported input types" are accepted.

The command refuses a graph with no vertices in `.tve` input with the same message, as a graph input error (exit code 2,
nothing mined). JSON input already refused it ("'vertex_labels' must be a non-empty list").

**Size and nesting limits for `fca.load` and `load_result`.** Both calls (for `load_result`, with a text path) also
refuse, with `sgpminer.Error`, before the engine is called (`load_result` without making a private copy; `fca.load`
writes its private copy while the pre-check reads, so a refused file can already be partly copied, and that copy is
removed when the load ends, as said above):

- a file larger than 2 GiB (2^31 bytes), or a `.gz` file whose text is larger than 2 GiB after decompression, with
  "the input file is larger than the allowed size". The file is read in pieces and decompression stops as soon as
  the limit is passed (at most one byte past the limit is decompressed, to tell that the text is longer). A file or
  text of exactly the limit is accepted;
- JSON nested more than 64 levels deep (lists and objects counted together; brackets inside strings don't count),
  with "the input file is nested too deeply". This is checked before the JSON is parsed. 64 levels are accepted.

The file is opened without waiting: a named pipe (FIFO) with no writer does not make the call wait; it reads as empty
and is refused as not a valid file. A pipe whose writer is already connected, or that already holds the bytes, is read
as before; a writer that connects only after the call has opened the pipe is not waited for (the pipe reads as empty).

To allow larger files, set `SGP_MINER_MAX_INPUT_BYTES` to the limit in bytes, as a positive whole number written
with the digits 0 to 9 only, for example `SGP_MINER_MAX_INPUT_BYTES=4294967296` for 4 GiB. It sets the limit for both
the file and the decompressed text, and can also lower it. Any other value (empty, 0, a sign, spaces, a decimal point,
an exponent or other characters) is refused with "SGP_MINER_MAX_INPUT_BYTES must be a positive whole number", before
the file is opened. The nesting limit can't be changed. Memory use still grows with the file and can be several times
the size of the text.

**Object universes that don't start at the first graph (version 1.0).** The FCA routes use the objects 0 to
`objects`-1 (the first `objects` graphs), and the meaning of a lattice's top concept for any other object universe is
not yet defined. So, in version 1.0:

- `fca.full_lattice(population, objects, limit=0, object_universe=None)` uses objects 0 to `objects`-1. It refuses a
  population with an extent outside them ("fca.full_lattice refuses this population: its object universe does not start
  at the first graph (version 1.0)"). From extents and a count alone it can't tell a population mined over another
  universe whose extents happen to lie inside 0 to `objects`-1, or an empty or filtered population; give the optional
  `object_universe` (the population's object universe, as input positions) to have it checked: it must be exactly 0 to
  `objects`-1, in any order, or the call is refused with the same message ("the declared object universe does not have
  'objects' positions" if its length differs; a TypeError if it is not an ordinary list, tuple or range of ordinary
  whole numbers). Without it, behaviour is as before.
- `fca.build` and `fca.save` refuse a result whose object universe is not exactly the first `objects` graphs, with
  "fca.build and fca.save refuse this result: its object universe is not the first 'objects' graphs (version 1.0)".
- `fca.load` refuses a concept-set file whose object universe does not start at the first graph (it is refused as not
  a valid concept set): a non-empty universe must be exactly 0 to k-1, in any order, and with an empty universe every
  extent member must be below `objects`. Concept-set files written by `fca.save` from such results could be read before.
- `compute_intents` and `Miner.intents` refuse a result or setting whose object universe is not exactly the first graphs
  (in any order), with "compute_intents and Miner.intents refuse an object universe that is not the first graphs (version
  1.0)". The engine's intent route takes no object universe and enumerates over the first `objects` graphs, so such a
  result got wrong intents before when the setting was left out. A first-graphs `object_universe` setting (an ordinary
  list, tuple or range of whole numbers, exactly 0 to k-1 in any order, with `objects` 0 or left out) is passed to the
  engine as `objects=k`; before, the engine refused it with a TypeError.
- `enumerate_frequent` refuses an `object_universe` setting that is not the first graphs, with "enumerate_frequent refuses
  an object universe that is not the first graphs (version 1.0)". It was refused before by the engine with a TypeError.
  A first-graphs `object_universe` (as for `compute_intents` above) is passed to the engine as `objects=k`, and target
  extents are checked against those objects; before, the engine refused it with a TypeError. `objects` behaves as before.
- The command refuses `--export-frequent-population` with an `--object-universe` that is not the first input graphs, with
  "FREQUENT POPULATION ERROR" and exit code 2, before mining; nothing is written. Before, it mined, wrote four files and
  stopped with exit code 1. Runs without that export, or with a first-graphs universe, are not affected.

**Numbers that are not whole, and the memory-saving writer.**

- `fca.full_lattice` (`objects`), `orchestration.mine_by_group` (group members), and the graph checks of the graph
  queries in `sgp_miner_api` (edge endpoints) refuse any number that is not whole, such as `Decimal("2.5")` or
  `Fraction(3, 2)`, with their fixed messages ("an edge endpoint is not a whole number" for endpoints). Before, only a
  fractional `float` was refused and other numbers were cut to a whole number silently. Whole values of any number type
  (for example `3.0` or `Decimal("3")`), and text such as `"3"`, are converted as before.
- The memory-saving writer reads the result twice. If the second reading gives a different document from the first, it
  raises an error with "the result read differently on the writer's second pass (use lists, not one-pass iterators);
  nothing was written" and publishes no file. Before, it published a file whose content hash did not match. A result
  that holds one-pass iterators instead of lists is now refused before it is read (see "Supported input types"), so
  this check is a second line of defence. Results from `mine()` and `load_result()` hold lists.
- `fca.load` refuses a concept-set file with a pattern extent member outside its object universe (as not a valid concept
  set).
- `fca.load` and `load_result` refuse a file whose pattern, concept or graph-pattern extent names the same object more
  than once (as not a valid concept set or mining result), before the engine reads it.
- **Reserved provenance names.** Provenance names that begin with `sgpminer.` are reserved for SGP-Miner's own
  entries (`sgpminer.final_threshold`, and `sgpminer.group` and `sgpminer.group_size` of `mine_by_group`); do not use
  them for other metadata.
- **The recorded final threshold of a concept set.** `fca.build` and `fca.save` record the result's final threshold
  in the concept set's provenance under the reserved name `sgpminer.final_threshold` (canonical decimal text, e.g.
  `"5"`); the file format and the engine are unchanged, and identifiers (extent, description, instance and object-universe
  ids) and mining-result files do not depend on it. A provenance entry of that name given in the result's record or in
  the settings is accepted only if it is exactly that text (it is then kept once); otherwise `sgpminer.Error` ("the
  provenance name 'sgpminer.final_threshold' is reserved for the result's final threshold; the entry given is not that
  value"). `fca.load` refuses a file whose entry is not a whole number from 0 below 2^64 in canonical form (no sign, no
  leading zero except "0") or is above a concept's delta (the retention rule), with `sgpminer.Error` ("the concept-set
  file's recorded final threshold (provenance 'sgpminer.final_threshold') is not a whole number in canonical form or
  does not agree with its concepts' deltas; nothing was loaded"); the same name twice is refused as not a valid concept
  set. `ConceptSet.to_json()` shows `"FinalThreshold"` as the recorded value, or `null` (not recorded) for a concept set
  without the entry, such as a file saved before this change or by the C++ library from a run without it (before, a
  loaded concept set showed 0). A built set's view and the same set's view after `fca.save` and `fca.load` are
  identical. Only that number of the engine's view is replaced, after the view's header is checked to be exactly the
  engine's form; otherwise `sgpminer.Error` ("the concept set's JSON view (to_json) is not in the engine's form ...").
  Re-saving a loaded concept set with the C++ library keeps its one entry.
- `ConceptSet.to_json()` refuses (sgpminer.Error, "the concept set has text with a control character that its JSON view
  (to_json) cannot show; the concept set and its saved file keep the text") when a provenance name or value, the
  engine version or the object-ID method holds a control character (U+0000 to U+001F, a line break or tab included):
  the engine's JSON view writes such text as given, which is not valid JSON. Before, it returned that invalid text.
  The view's check counts the concepts the engine wrote the view for (taken when the concept set is made): editing the
  public `concepts` list afterwards changes neither the view nor its check. Nothing else is restricted: such text is
  still accepted, kept by the concept set and written escaped by `fca.save`, with one exception: a NUL character in the
  object-ID method is refused by `fca.load` (as not a valid concept set) and by `load_result`, so every save (both
  writers, `fca.save` with and without intents, the command's exports) now refuses, with adapter object IDs, an
  `object_id_scheme` that contains a NUL character ("... must not contain a NUL character ...; a saved file could not be
  loaded"; the route's class) before anything is written. Before, such a file was written and could not be loaded.
- `fca.load` refuses a concept-set file whose `input_graph_count` (or, when that is 0, `objects`) is larger than the
  number of stable object IDs it lists, and a file whose `objects` is larger than a recorded (non-zero)
  `input_graph_count` (each as not a valid concept set), before the engine reads it.
- The routes that search for a pattern in a graph refuse a graph with two edges between the same pair of vertices,
  whatever their labels and in either direction, with the graph reader's text ("duplicate edge between 0 and 1: the
  contract is a SIMPLE graph. Encode bond order or multiplicity in the edge LABEL, never as a second edge — host"):
  `contains_pattern`, `find_occurrences`, `maximal_elements`, `fca.equivalence_classes`, `ConceptSet.incidence` (and
  `transform`), `ConceptSet.concept_occurrences`, `fca.build` and `fca.save`, before the engine. Before, the search kept
  one edge per pair, and some of these routes answered as if the graph had that one edge. `mine()` already refused
  such a graph and is unchanged; graphs with at most one edge per pair are handled as before.
- `fca.equivalence_classes` compares extents as sets of objects: members whose extents name the same objects in any
  order (for example [1, 0] and [0, 1]) are in one class, and the class extent is given in ascending order. Classes keep
  their order of first appearance and members their positions. Before (version 1.0 up to rc24 v1.2), extents were
  compared in the order given, so the same set in another order made another class. Populations from
  `enumerate_frequent()` list each extent in ascending order and are grouped as before.

**Known limitations of version 1.0 (kept for compatibility; they don't change any result).**

- `support_universe` and `tie_rule` given as a `str` subclass: the engine reads the stored text, whatever the subclass's
  methods say, so the run uses exactly the spelled value: a value whose stored text is `"all"` selects all transactions
  even if its `__eq__` or `__str__` says otherwise, and a stored text that is not an accepted spelling is refused as for
  a `str`.
- Counts given as an `int` subclass, where they are accepted (`max_pattern_number` on every route; the counts of the
  routes that compare settings with a run): the stored integer value is read, whatever the subclass's `__int__` or
  `__index__` returns. Values that are not whole numbers of type `int` (or a subclass), such as `2.0`, `"5"`,
  `None` or an object with only `__index__`, are refused by the engine with `TypeError`; on the save routes they are
  refused before the engine ("'NAME' is not a whole number", see "Supported input types"). Exception: `mine()` and
  `Miner.mine()` and `mine_by_group` (`max_pattern_number`) and `enumerate_frequent` (`max_graph_size`) accept a
  `numbers.Integral` such as a NumPy integer (read by one call of it, checked, and passed as that `int`).
- Dict subclasses and other iterables on the routes that take a snapshot and do not save a result (for example
  `compute_intents`, `Miner.intents`, `fca.build`, `enumerate_frequent`, `maximal_elements`, the settings held by `Miner`
  and the groups of `mine_by_group`). This item does not apply to the save routes (`sgp_miner_api.save_result` with
  either serializer, the command's export, `sgpminer.save_result` and `fca.save`) or to the graphs given to
  `load_result(path, graphs)`: they accept only the types in "Supported input types" and refuse any other iterable
  without reading it. On the other routes, each is read once, as the engine would read it,
  and only that plain copy reaches the engine. A dict, list or tuple, or a subclass of one, is read by its stored items, as
  the engine reads it, so none of its own methods runs (not even a key's hashing or comparison); a key that is a `str`
  subclass is read as its text, unless an exact `str` key has the same text (that one is read, as the engine's lookup
  finds it); two `str`-subclass keys with the same text and no exact key are refused with `TypeError` ("a dict has two
  keys with the same text"). A setting name held by `Miner` (for `Miner.intents`) that is not exactly a `str` is refused,
  as in a call. The routes that read labelled graphs only do not read `vertex_attributes` (the engine ignores it there).
  The settings, the `expand` and `output` dicts of `enumerate_frequent`, the settings held
  by `Miner` (for `Miner.intents`) and the groups of `mine_by_group` are read in the same way. The copy that is checked is
  the copy that reaches the engine. `expand`, `output` and `mine_by_group`'s `provenance` must be a dict (or a dict
  subclass) or `None` ("'expand' must be a dict or None", and the same for `output` and `provenance`); `None` means no
  filter or no provenance. A key of `expand` other than `support_at_least`, `max_vertices` and `extent_contains_any`,
  or of `output` other than `min_support`, `max_support`, `min_vertices` and `max_vertices`, is refused with `TypeError`
  ("'expand' has a key that is not one of its keys", and the same for `output`). The members of one group of `mine_by_group` may be any iterable: a list or tuple (or a subclass)
  is read by its stored items, any other iterable (a `range`, a `set`, a generator) is iterated once, in its own order
  (a `set` in Python's iteration order), and that order is the group's member order. Each member is converted with
  `int()`: `1`, `True`, `1.0` and the text `"1"` are all read as position 1; a number that is not whole (`1.5`) is
  refused; a position may appear more than once and is then mined more than once.
- The graph queries in `sgp_miner_api` turn labels that are not text into text with `str()` (so `1` and `"1"` are the same
  label, `True` is the label `"True"` and `1.0` is the label `"1.0"`, not `"1"`), as documented there.
- `load_result` reads number text in a result file (`max_graph_size`, `wall_seconds`, diagnostics) by its value: a text
  such as `"0007"` or `"0001.250000"` is read as 7 or 1.25, and a later save writes the usual form. Exactly:
  `max_graph_size` may be an optional `-` and 1 to 19 digits (leading zeros allowed, `"-0"` is 0) within the signed 64-bit
  range; `wall_seconds` and each diagnostic may be an optional `-`, 1 to 308 digits (leading zeros allowed), a point and
  exactly 6 digits, or `inf` or `nan` (with an optional `-`); each is read as the number it spells (the 6 decimals as
  written, then as the nearest double). Any other form is refused as not a valid mining result. `fca.load` applies the
  same number-text rule to a concept set's `wall_seconds` and diagnostics.
- `fca.load` doesn't check the occurrences stored with a concept set's patterns against the graphs: it checks their form
  (types and number ranges) and that each gives one host vertex for each pattern vertex, all different, with none or
  one `host_source` entry per host vertex (rc18); the engine reads them, and they are not returned.
- `fca.save` writes `input_graph_count` 0 in the concept-set file: the engine's value for "not recorded" (it does not take
  the count from the result). The object universe and every concept, pattern and identity are not affected; the number
  of input graphs is not stored in concept-set files of version 1.0.
- The exit-code table names the most common causes of exit code 2; output-name and engine-file refusals also give it.

**Known limitations of version 1.0: resources and testing.**

- If memory runs out while the engine compresses or decompresses a `.gz` file, the call fails with an error and a small
  amount of compression-library memory may not be released. Start a new Python process before continuing.
- If memory runs out while mining, the call ends with an error. A partly updated internal record of matches is then
  discarded without being read, so no returned or saved result is affected.
- Saved files nested up to 64 levels deep are accepted, and deeper nesting is refused before parsing. Randomised testing
  of saved files covered nesting up to 32 levels.
- `fca.full_lattice` uses memory and time that grow with `objects` and with the size of the population. A very large
  `objects` value can use up the available memory. Use `limit`, and give only the objects you need.
- Every function of the package that saves a result (`sgpminer.save_result` and `sgp_miner_api.save_result` with
  either serializer; `compute_intents`, `Miner.intents`, `fca.build` and `fca.save` for a loaded result only,
  E-rc25-10) checks, before anything is written and before the engine's result writer is called, that every occurrence names one of the given
  graphs and maps only to vertices of that graph (below its vertex count, below its number of vertex sources when it
  lists them, and below 2^32), and refuses with fixed text (`sgpminer.Error`; `InterchangeError` from the memory-saving
  writer). The vertex count of an attributed graph (one given with `vertex_attributes`) is its number of
  `vertex_attributes`, as in mining. `sgp_miner_api.save_result` and the command's export, with either serializer, also
  refuse a graph or host position that is not a whole number (for example a float, a text, `True` or `False`: "an
  occurrence position is not a whole number"), and an occurrence that is not an embedding of its pattern: it must give
  one host vertex for each pattern vertex, all different ("an occurrence does not map each pattern vertex to its own
  vertex of the graph"); in a labelled graph each pattern vertex must have its host vertex's label and each pattern edge
  must be an edge of the graph with the same label, and in an attributed graph each pattern edge must be an edge of the
  graph, and on the memory-saving routes each pattern vertex and edge must have the label that the run's label scheme
  makes from the graph's attributes (E-rc25-16) ("an occurrence does not map the pattern's labels and edges onto its
  graph"). The memory-saving writer makes these checks before any engine function is called; with
  `SGP_MINER_SERIALIZER=engine` they are made before the engine's result writer is called. A result returned by
  `mine()` always passes. An occurrence row is either a pair, as `mine()` returns it (a list or tuple of the graph
  position and the list or tuple of host vertices), or a dict with exactly the keys `graph`, `host_vertex` and
  `host_source`, the form of the saved file. A dict row is accepted on every save route; its `host_source` must equal
  the graph's `vertex_sources` at its host vertices, or be empty when the graph has no `vertex_sources` ("an
  occurrence's host sources are not its graph's vertex sources at its host vertices"), and it is then saved as the
  equivalent pair. For a loaded result, an occurrence that does not map onto its graph gets the recheck text (see "A
  saved result is rechecked against the graphs it is reused with").
- The engine package's own routes (rc18, extended in rc19). `sgpminer.save_result` makes the same occurrence checks as
  `sgp_miner_api.save_result`, with the same texts, before its compiled writer is called: positions must be whole
  numbers (`True` and `False` are refused), and each occurrence must be an embedding of its pattern (one different host
  vertex for each pattern vertex, the same labels, and each pattern edge an edge of the graph with the same label); for
  a loaded result the text is the recheck text above. `fca.save` refuses `True` and `False` in the fields listed in
  "Supported input types" (for a pattern-extent, graph-pattern-extent or object-universe member: "an object universe
  or extent member is True or False, not a whole number"). It does not check the occurrence rows of the result
  (E-rc25-10), because it does not write them to the concept set. A loaded result given to `fca.save` is still
  rechecked against the graphs, occurrences included (their shape, whole-number positions, ranges and, for dict rows,
  sources), as described in "A saved result is rechecked against the graphs it is reused with". `sgpminer.load_result` given a path, and `fca.load`, refuse a file in which an occurrence does not give
  one host vertex for each pattern vertex, all different, or gives a number of `host_source` entries other than none or
  one per host vertex (as not a valid mining result or concept set). Without graphs, `load_result` checks occurrence
  rows against the file only; give the graphs to recheck them against their graphs (`sgpminer.load_result(path,
  graphs)` checks the full embedding for labelled graphs).
- A result mined from attributed graphs can be saved only by the memory-saving writer, and only with adapter object IDs
  (every graph has an `object_id` and the run used an `object_id_scheme`). Without adapter object IDs neither writer can
  save it: the memory-saving writer stops with an error before anything is written, and the engine's result writer reads
  labelled graphs only. So, for a result of attributed graphs, whether `sgp_miner_api.save_result` accepts it depends on
  `SGP_MINER_SERIALIZER`: the default memory-saving writer can save it, and `SGP_MINER_SERIALIZER=engine` refuses it. `sgpminer.save_result` refuses a result of attributed graphs before its compiled writer is
  called, with "sgpminer.save_result saves results of labelled graphs only (graphs with 'vertex_labels'); a result mined from attributed graphs can be saved by the memory-saving writer (the default serializer of sgp_miner_api.save_result) when the run used adapter object IDs", and `fca.save` with "fca.save saves concept sets of labelled graphs only (graphs with 'vertex_labels'); a concept set of attributed graphs cannot be saved".
- **Memory use of the engine's own result writer.** `sgpminer.save_result` (and `sgp_miner_api.save_result` with
  `SGP_MINER_SERIALIZER=engine`) builds the whole result document in memory before writing it. It holds one in-memory node
  for each extent element and further whole-document copies. Its memory need therefore grows with the total number of
  extent elements and is far larger than the saved file.
  - *Measured, within the tested scale:* the largest result measured with this writer in the shipped benchmark has
    191,952 extent elements (20,000 graphs, `tests/ram_benchmark.py`, run by `RUN_ME.sh`). One run on the reference
    machine gave a peak of 200.6 MB, of which the writer's own cost was 127.3 MB.
  - *Measured, beyond it:* a real result with about 39.65 million extent elements (31,125 stable patterns) was mined in
    about 50 seconds. Saving it with this writer did not finish within an 8 GiB or a 15 GiB memory limit with swap
    disabled. The process was stopped at a measured peak resident memory of 8,187 MB and 15,341 MB, before any output was
    written.
  - *Secondary record, different process composition:* an earlier record from the development of this software reports
    that a save of a result of this size with this writer completed at a peak resident memory of 17,450 MB, under a
    26 GiB memory limit, in a process that also held a large text form of the result. It is not a measurement of the
    current package.
  - *Estimate, not measured:* roughly 18 GB or more in total for such a result.

  **For large results use the memory-saving (streaming) writer** — `save_result_streaming`, `sgp_miner_api.save_result`
  with the default serializer, or the command's default export. Both writers are kept and you choose one explicitly
  by the function or option you use; nothing switches writer by size. The engine's writer's save peak
  grows by about 430 B per extent element (a result of about 39.65 million extent elements needs about 15.8 GiB and
  does not fit in 14 GiB).
  It does not materialize the whole JSON tree of the document. Its memory use is **not constant**: it keeps one copy of the result's
  containers and builds the graph-pattern documents with their occurrence lists, so it still grows with the result.
  - *Measured, within the tested scale:* 191,952 extent elements: peak 101.2 MB in the same run.
  - *Measured, beyond it (one run on the reference machine):* the result of about 39.65 million extent elements above
    was mined and saved with this writer (`sgp_miner_api.save_result`) under a 15 GiB memory limit with swap disabled,
    in a process that also held the prepared input. `mine()` took 52.8 s, with a resident peak of 2,089 MiB (the
    high-water mark reset at the start of mining). The save took 34.9 s, with a resident peak of 2,121 MiB during the
    save; this includes the memory already held after `mine()` and is not the save's own cost. The peak of the
    memory-limited group was 2,192 MiB.
  - *Measured, at a larger scale (one run on the reference machine):* a result with 204,439 stable patterns was mined and
    saved with this writer under a 15 GiB memory limit with swap disabled, in a process that also held the prepared input.
    `mine()` took 2,700 s; the resident high-water mark read right after `mine()` returned was 9,001.5 MiB. The save took
    116.5 s; the high-water mark read after the save was 9,153 MiB. This is the cumulative high-water mark of the process
    through the save, not a separate peak of the save. No swap was used, and the 15 GiB limit was not reached.
  - These are single measurements on one machine, not a guarantee. Memory use grows with the result; for other or
    larger results, measure on your own machine before relying on it.

  If the operating system ends a save (for example at a memory limit), no clean-up can run. A save with the engine's
  writer (`sgpminer.save_result`, `sgpminer.fca.save`, `sgp_miner_api.save_result` with `SGP_MINER_SERIALIZER=engine`,
  or the command's export with that writer) can then leave its private folder (`.sgp-stage-`, or `.sgp-export-` for the
  command's exports, followed by 12 characters, mode 700) in the target's folder, holding an incomplete or empty file
  (for a `.gz` concept set with intents, possibly the uncompressed measuring copy). A save with the memory-saving
  writer (`streaming_interchange.save_result_streaming`, `sgp_miner_api.save_result` by default, the command's JSON
  files) can likewise leave a `.sgp-stage-` folder: it may hold the checked file under a temporary name, a partly
  written named staged file, or, if the save was ended just after its exchange with an existing file, the ORIGINAL
  file that was at the destination (keep it if you need it). Remove such a folder once no save is running.
  A private folder is used only after it is confirmed, through the descriptor the save holds, to be the folder it
  made (a folder, empty, and yours: owned by the saving user); otherwise the save stops before writing with `OSError`
  ("the save's private staging folder is not the folder it made ...") and leaves that entry alone: nothing in it is
  used, made or removed. A private folder that does not belong to the saving user is refused; mounts that report
  another owner for the user's new folders are not supported for saving. Where `renameat2` is not supported (WSL `/mnt/` drives), the one
  rename is `os.replace`; when the name then is not the verified file's inode (such a drive finds a renamed file by
  its new name only once it is closed, and under a new inode number), the save closes its descriptor of the verified
  file, looks at the name without opening a special file, and compares a regular file's bytes with the SHA-256 of the
  verification pass, checking that the name still denotes the file read: the same bytes are published; otherwise
  `ReplaceInterfered` states what is at the name (nothing, another entry, other content) and, when replacing, that
  the entry found there before was replaced, or, after any error or change of the name, that the name could not be
  checked. Its mode is set to 700 where the filesystem keeps modes (WSL `/mnt/` drives, FAT and exFAT
  report a fixed mode, which is not a reason to refuse).
- Known limitation of the compiled module's own result
  writer (`sgpminer._sgpminer.save_result`, not a supported interface): it converts each host position as an unsigned
  64-bit number and then reduces it to 32 bits before its range checks, so a position from 2^32 to 2^64−1 given to it
  directly is reduced modulo 2^32 and can pass them; a negative position or one of 2^64 or more is refused by that
  conversion. Use the supported functions.
- The brute-force reference used by the C++ unit tests (`engine/source/backends/track_a/src/brute_force_oracle.cpp`,
  not part of the engine library) refuses a graph with more than 24 edges; the package's tests give it at most 7 edges.
- The default test set (`RUN_ME.sh`, `tests/run_tests.py`) is the set used after the qualification: the tests the
  developer ran in the qualification on the reference machine, plus the modules added after it (named in §1 and in
  CHANGELOG). It is the only set these scripts run. Three held tests and three tests kept for reference are
  shipped but not run (§1).
- Other limits are stated where they apply: the population identity's dependence on edge endpoint order, concurrent runs
  that share an output root, and the scope of the output-error check of `stablegraph_run` (all in §8).

**These checks are not complete.** For `.tve` files, `read_graph_file` reads the file once, gives the native reader a
private copy of those bytes and compares its graph, vertex and edge counts with the reader's result; the native reader's
parsing is not otherwise checked. `load_result` with a path that is not text goes to
the engine without them. Apart from the size limit above, memory use is not bounded. These checks copy the file
format's rules, so a later change to the native format must change them too.

**More checks before the engine (no engine change; valid results are unchanged).**

- `mine`, `Miner.mine`, `sgp_miner_api.mine` and `mine_by_group` refuse, with `sgpminer.Error` and fixed text, inputs that
  the engine refused itself with messages that could show your text: a label scheme `name` that is empty or not ASCII
  letters, digits, `_` or `-` ("'label_scheme': 'name' must be letters, digits, '_' or '-'"); an empty
  `vertex_attributes` ("'label_scheme': 'vertex_attributes' must not be empty"); an attributed graph whose vertex or edge
  has no value for an attribute the scheme names, the raw scheme if none is given ("graph N: a vertex has no value for
  an attribute of the label scheme", "graph N: an edge has no value for an attribute of the label scheme"); and
  `vertex_sources` that is neither empty nor one entry per vertex ("graph N: 'vertex_sources' must be empty or have one
  entry per vertex").
- Every route that takes the settings, and the memory-saving writer, refuses `max_pattern_number` given as `True` or
  `False` before the engine is called (the engine read them as 1 and 0 before), with this class and fixed text:
  `mine`, `Miner.mine` and `orchestration.mine_by_group`: `TypeError`, "'max_pattern_number' is True or False, not a
  whole number" (the `Miner(...)` constructor itself does not check it; `Miner.mine` does); `enumerate_frequent`,
  `compute_intents`, `Miner.intents`, `fca.build`, `save_result` and `fca.save`: `TypeError`, "'max_pattern_number'
  must be a whole number, not True or False"; the memory-saving writer (`sgp_miner_api.save_result`,
  `streaming_interchange.save_result_streaming`): `InterchangeError`, with that same text. Whole numbers, including `int` subclasses and
  objects with `__index__`, are read as before, except that the mine routes (`mine`, `Miner.mine`, `mine_by_group`)
  pass an `int` subclass to the engine as the exact `int` of its stored value, and the save routes read a whole-number
  setting by its stored `int` value and refuse an object with only `__index__` ("'max_pattern_number' is not a whole
  number", see "Supported input types").
- Every route that takes `support_universe` or `tie_rule` refuses a value that is not text with `TypeError`
  ("'support_universe' must be text", "'tie_rule' must be text"). Text, including a `str` subclass, is read as before.
- `mine_by_group` checks the settings before it reads the graphs or any group, also when there are no groups; it reads a
  list or tuple of graphs (or a subclass of one) by its stored items, and mines each group from the copy it checked.
- The memory-saving writer refuses, as the engine's route does, a result whose object universe (also a `range`) has a
  length other than its `objects`, whose universe or extents hold `True` or `False` ("an object universe or extent member
  is True or False, not a whole number"), or with an arc of other than 2 items ("an arc must have exactly 2 items").
  Before, it could write a file that no loader reads, or write only the first two items of an arc.
- Every save route (`sgp_miner_api.save_result` with either serializer, the command's export, `sgpminer.save_result`
  and `fca.save`) refuses `True` and `False` in every whole-number field of the graphs, the result and the settings
  (rc19; earlier entries of this list named only some of these fields):
  - an edge endpoint of a graph or of a graph pattern: "an edge endpoint is True or False, not a whole number";
  - a pattern or graph-pattern extent member, a record object-universe member, and a member of the `object_universe`
    setting: "an object universe or extent member is True or False, not a whole number";
  - an occurrence's graph or host position: "an occurrence position is not a whole number";
  - an arc item, a pattern's `delta`, the record's `objects`, `input_graphs` and `final_threshold`, and the settings
    `objects`, `min_support`, `delta_threshold` and `max_graph_size`: "'NAME' is True or False, not a whole number",
    where NAME is the field's name (`arc` for an arc item);
  - the setting `max_pattern_number`: "'max_pattern_number' must be a whole number, not True or False".

  Before rc19 some of these were written as 1 or 0 by the engine package's routes, or written by the memory-saving
  writer as a file that could not be loaded. The true/false settings (`include_single_vertex`, `adjust_threshold`,
  `occurrences`, `collect_occurrences`) still accept `True` and `False`.
- The command's `--object-universe` checks its positions against the input before it expands any range (same messages).
- After the output folder is found moved, the command renames, replaces and removes nothing: a run record written
  before the move stays in the moved folder, unchanged, and the reason is "the output folder was moved or replaced
  during the run; a run record may remain in the moved folder; do not use it" (docs/OUTPUTS.md). After a late file error, the run record keeps the entries of the files that were
  completely written. `sgp-miner` exits with code 1 when its output cannot be flushed at the end.
- `sgp_miner_api.find_occurrences` refuses an invalid `limit` with "limit must be None or a positive integer" (the
  value is no longer shown).
- The memory-saving writer refuses, before it publishes a file, a result whose object count differs from its object
  universe, a universe position that is not a graph, and a pattern or graph-pattern extent member outside the universe
  (the messages of `sgpminer.save_result`). It records the object selection in `mining_parameters` as the engine's
  writer does: the object count with an empty list for a universe that is exactly the first graphs in order, otherwise
  0 and the universe. Files of runs with any other explicit object universe now have the engine writer's bytes.
- The private copies given to the engine are reached through the private folder's descriptor where the system allows
  it (Linux), so the engine reads the copy in the folder that was made.

**Size limit for compressed saves with the engine's writer.** The engine's own `.gz` writer can't compress a text of
4 GiB (2^32 bytes) or more correctly. So `sgpminer.save_result` and `sgpminer.fca.save` refuse a save to a path ending in
`.gz` whose uncompressed text would be 2^32 bytes or more, with `sgpminer.Error` and the message "the result is too large
to save as a compressed (.gz) file; save it without .gz". The refusal comes before the target file is created, changed
or replaced, and before the engine writes the `.gz` file. The size is the length of the uncompressed text. On a result
save (`sgpminer.save_result` and the engine-writer route of `sgp_miner_api.save_result` and of the command) it is
computed before the engine's writer is called, from the checked request in pieces (only the length is kept; as in
v1.5). It is a size rule only: since rc25 the written document is not compared with a prediction (E-rc25-25).
For a concept set with intents (`fca.save`'s default), the engine first writes the uncompressed text into the save's
own private folder beside the target; the save measures it and removes it; then the engine writes the `.gz` file
itself, with the same bytes as before. So that save needs space for the whole text and takes about twice as long. Saves to any other path (for example `.json`) are not affected: they are not checked and are
written as before. `sgp_miner_api.save_result` and the command use the memory-saving writer by default, which compresses
in Python and is not affected; with `SGP_MINER_SERIALIZER=engine`, `sgp_miner_api.save_result` uses
`sgpminer.save_result` and has this limit.

## 6. Memory

Results are written by a memory-saving serializer instead of the engine's own, which
builds the whole document in memory first. This removes most of the serializer's memory
cost; total peak falls by less, since your result and graphs, and the save's private copies of them, are still held.
During a save, the private copy of the result and the private copy of the graphs exist at the same time (with the small
copy of the settings), on every save route: consider their memory together.
A save reads the result once into one plain copy (a new list or dict for every list or dict of the fields that are read: each pattern, extent, arc list, graph pattern and occurrence list, holding the numbers and text by their stored values) and holds it during both passes, so its memory grows with the result by about one pointer (8 bytes) per extent element and occurrence entry plus the container overheads. It is one copy: it replaces, and is not added to, the earlier copy of the result's containers, and the engine's writer route uses the same one. Measured on 3 Dec 2026 with the earlier copy (`tests/ram_benchmark.py`, the bundled 20,000-graph set with 191,952 extent elements, median of 3 runs): peak RSS of the memory-saving writer 102.9 MB, against 103.1 MB before that copy was added; mining alone 76.7 MB; the engine's writer 202.3 MB. On results with many more extent elements the copy adds memory in proportion; the memory of an earlier release candidate was measured on its final code (5 Dec 2026; `docs/RAM_OPTIMIZATION.md`, "Historical measurements"). Those figures are historical: they were made before this version's changes to the save routes and do not measure this version (in particular not the check of a concept set with intents before it is published).
The checks of every save route (and of `build_document`) also hold, for one extent at a time, the set of its members
seen so far (the repeated-member check): it grows with the widest extent (about 0.13 MB for an extent of 3,000 members)
and is released after that extent; `fca.load` and `load_result` hold one such set per extent while they check a file.
The writer therefore does not run in constant memory: besides that copy, it builds the graph-pattern documents, with their occurrence lists, as one list before writing them (only the pattern extents and the arcs are written as they are generated).
Historical, measured on an earlier release candidate (5 Dec 2026, its final code; not repeated for this version), one synthetic population of path graphs on the reference machine, each configuration one process in its own control group with a 14 GiB limit and swap disabled; `docs/RAM_OPTIMIZATION.md`, "Historical measurements", has the method and the figures for every save route R1 to R8 and for `load_result(path, graphs)`): 334,000 graphs with occurrences off (1,002,000 extent elements): private graph copy 188.6 MiB, private result copy 38.2 MiB, save request 265.0 MiB, process peak 4,269.4 MiB, control-group peak 4,294.4 MiB, swap 0; 100,000 graphs with occurrences on (300,000 extent elements, 1,100,000 occurrence rows): graph copy 56.5 MiB, result copy 209.1 MiB, save request 277.7 MiB, process peak 7,325.1 MiB, control-group peak 7,346.3 MiB, swap 0; 1,670,000 graphs with occurrences off (5,010,000 extent elements, memory-saving writer only): graph copy 942.8 MiB, result copy 191.1 MiB, save request 1,325.1 MiB, process peak 5,852.9 MiB, control-group peak 5,857.5 MiB, swap 0. On every route the save's Python allocation peak is below the previous version's on the same population. The process and control-group peaks include mining and every save route run in the same process. The result copy and the graph copy coexist during a save, so their memory adds. Measured limit (previous version, not repeated): with occurrences on, the 334,000-graph population did not complete within the 14 GiB limit (two runs, each ended by the out-of-memory kill at about 14.0 GiB): at that scale with occurrences on, such a process needs more than 14 GiB. These are single measurements on one machine, not a guarantee.
`RUN_ME.sh` measures it on your machine. `docs/RAM_OPTIMIZATION.md` has the figures, the
method, and what is and is not established.

To use the engine's own serializer instead — to reproduce a figure from an older run, say:

```
SGP_MINER_SERIALIZER=engine bin/sgp-miner --input ... --output results_engine
```

Library saves can always use it. For the command's `--export-interchange`, where the command holds its output folder
open, the engine's writer works only if that folder can be reached through `/proc/self/fd` (Linux); where it cannot,
that export is refused (exit code 1) and nothing is written by name. An unrecognised value stops the run.

**Known limit: canonicalisation.** Computing the canonical form of a graph can take a long time or use a lot of
memory for some small graphs that are highly symmetric (many vertices and edges with the same labels that can be
swapped). There is no time or memory limit for it. Keep such inputs small.

---

## 7. If something goes wrong

Stop and keep the output. Do not change a support, a threshold or a cap to make a run
complete — if a check stops it, the check is doing its job. Runs that hit the pattern cap,
raise the threshold, or fail on a tie all say so in the run record.

If you suspect the serializer, set `SGP_MINER_SERIALIZER=engine` and run again (for the command's
`--export-interchange`, see the `/proc/self/fd` condition in §6). Any
disagreement other than `non_scientific.wall_seconds` and the `content_sha256` covering it
— those record how long the run took and differ between any two runs — is worth reporting
with both output files.

---

## 8. Operating scope and limitations

SGP-Miner is a scientific computation library. It is designed to be called by your own programs and scripts, and it
trusts its caller. The checks described in this manual are there to catch honest mistakes: malformed or corrupted input
files, wrong or misspelled parameters, values of the wrong type, accidental reuse of an output name, and results saved
or reloaded with the wrong graphs or settings. In these cases SGP-Miner refuses with a clear message, or stops with a
non-zero exit code, rather than produce a wrong result.

These are deliberate design boundaries. By design, the following are outside what SGP-Miner protects against:

1. Deliberately unusual Python objects in your own program. Where SGP-Miner copies what you give it (see "What is
   copied" below), it reads each dict, list or tuple by its stored contents, without calling that object's own
   methods, and uses only that copy. It does not defend against objects written to behave inconsistently: for example,
   classes that override `__eq__`, `__iter__`, `keys()` or `items()`, custom metaclasses, or a settings object whose
   `items()` returns different contents each time it is called.
2. Changing your inputs while a call is running. Do not modify a graph, settings dict, label scheme or result from
   another thread while SGP-Miner is using it. Wait for the call to return, or pass a copy. Calls into the package
   from several threads of one process at the same time have not been tested and are not a supported use; use one
   thread, or separate processes.
3. Interference by your own processes with the output folder. The command makes a new private output folder (mode
   0700) and checks that the folder it writes to is the one it made. Another process running as you can still move,
   replace or add to that folder; the command detects most such changes and stops, but it cannot prevent them. There is
   also a very short interval between making the folder and recording it: an empty folder of yours that one of your own
   processes puts at that name in that interval is not detected.

What to do in practice:

- Give each run a new `--output` name, inside a parent folder that only you can write to. The command refuses a parent
  folder that other users can write to (writable by group or others), unless that folder has the sticky bit set (as
  `/tmp` has), and refuses an output name that already exists.
- When you run several mining jobs at the same time, give each job its own parent folder for `--output`. Do not share
  one output root between concurrent runs, and do not run other tools in that folder while a run is in progress.
- Trust a run's folder only when the command ended with exit code 0 and printed no RUN STOPPED message. If a run
  stopped, the folder may keep a private staging folder of the memory-saving writer (`.sgp-stage-...`, which may hold
  a staged file) or a run record; do not use them. The engine's writer removes its private folder (`.sgp-export-...`) and staged file by
  descriptor after any failure or refusal (the staged file only while it is the file the writer left; otherwise the
  folder is kept and named in a note on the error). Start a new run with a new output name.
- From Python, pass ordinary dicts, lists, tuples, strings and numbers. Which subclasses are accepted depends on the
  route (for the save routes, see "Supported input types"):
  - `mine()` and `Miner.mine()` require exact containers (§5): a dict, list or tuple subclass is refused there.
    `mine_by_group()` also accepts its list or tuple of graphs and each group's members as a list or tuple subclass,
    read once by their stored items (§5).
  - The result writers accept a result whose dicts, lists and tuples are subclasses, and read them by their stored
    contents (the full list of accepted types is in "Supported input types"). `sgp_miner_api.save_result`, with either
    serializer (the memory-saving writer is its default and the command's), also accepts a graph, result, record or
    other part of the result that is a mapping but not a dict (for example `types.MappingProxyType`), read by one call
    of its `items()`, and a result or record that is read like a mapping without being registered as one (its type has
    `__getitem__` and `items()`, read by one call of `items()`, or `__getitem__` and `keys()`, read by one call of
    `keys()` and one lookup per key); with `SGP_MINER_SERIALIZER=engine` these are read once into dicts before the
    engine package's save is called; the engine's writer (`sgpminer.save_result`) refuses a result, record or pattern
    that is not a dict, as does `fca.save`, and both take graphs as dicts only. `sgp_miner_api.save_result` refuses any other result or record (for example a wrapper
    whose type has only `__getitem__`, with `items` set on the object or forwarded by `__getattr__`) with "the result
    and its record must each be a dict or a mapping; nothing was written", because its checks could not be applied.
  - Provenance names and values must be text. Every save route refuses a provenance name or value that is not text (for
    example a number, a dict or a list) with "a provenance name or value is not text; such a file could not be loaded", because
    `load_result` refuses such a file; nothing is written. Write structured metadata as text (for example JSON text).
  - `Miner.config` may also be a mapping that is not a dict: it is read by one call of `items()`, each name must be
    exactly a `str`, and that one copy is the one checked and used.
- What is copied by a save (both writers, and `sgpminer.save_result` and `fca.save`): at the start of a save the result
  is read once, field by field (see "Supported input types", "Read once"), into the save request's own dicts and tuples of exact values:
  the record, its run settings (`effective_config`), provenance, diagnostics, and the patterns, arcs and graph patterns
  with their extents and occurrences; an exact tuple of whole numbers or text that you give is shared, not copied, and a
  list or tuple of 64 or more items given twice is copied once (a shorter one is copied each time). Keys that no field has are not read or copied. The settings
  you give are read once into one copy (the `object_universe` setting before any true/false setting's truth is read),
  and the label scheme is checked by `mine()`'s rules and copied. The run check and the writing read only these
  copies. A dict key that is a `str` subclass is read as its text; in a dict occurrence row any other key is refused; in
  provenance and diagnostics a name that is not text is refused as before (the key itself is not hashed). A provenance or
  diagnostics mapping that is not a dict is read by one call of its own `items()`, so that mapping's own lookups run
  first (`collections.abc.Mapping.items()`, for example, looks up and so hashes each name). The graphs are copied once
  at the start of a save (a dict graph by its stored items, a mapping graph by one call of its `items()`), and the
  checks, the run check and the writing read only that copy.
- Save a result with the run's own graphs and settings. SGP-Miner compares them with the result where the result
  records them, and refuses a mismatch.
- Give `label_scheme` as a complete dict (`'name'` and `'vertex_attributes'`), or leave it out for the raw scheme. An
  empty dict `{}` is refused by `mine()` and by both result writers.
- The population identity printed by the command, and saved in `run_record.json` as `population_identity_sha256`,
  depends on the order in which each edge's two endpoints are written. The same graphs written with an edge's
  endpoints reversed get a different identity. It is computed from an ordered representation: the graphs in their
  given order, each graph's vertex labels in vertex order (its vertex numbering) and its edge rows sorted, each row
  keeping its endpoint order; object identifiers and other metadata are not part of it. The identity is sensitive only
  to changes that alter this ordered representation. Another graph order or other vertex numbering alters it in
  general, but not always: swapping two graphs that have the same vertex labels and edge rows, or renumbering vertices
  that have the same label so that the sorted edge rows come out the same, leaves the identity unchanged. Equal
  identities therefore show equal ordered representations, not the same graph order or vertex numbering. Mining
  results are not affected. Compare
  populations by this identity only when they were written by the same tool in the same way.

The package's own output-error check for `stablegraph_run` (`engine/source/tests/golden/output_error_check.py`)
confirms that a failed open, write or close of an output file gives "cannot write PATH" and exit code 1. It does not
tell whether a failure was found while writing or when the file was closed, and it has no write-phase case for
`--stats`.
