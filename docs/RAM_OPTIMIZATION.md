# The RAM optimization

Copyright © 2026 Dr. Eric George Parakal.

## What costs the memory

The engine's own `sgpminer.save_result` builds the entire interchange document in memory
before writing any of it. Inside `interchange.cpp`, `Finish()` holds a JSON node for
every element of every extent, then takes two full canonical-text copies of the tree and
asks zlib for a `deflateBound()` buffer on top.

That is fine for a small result. It scales badly, because the per-element overhead of a
JSON node is far larger than the few bytes the element occupies as text. On runs with
large extents the serializer, not the mining, sets peak memory.

## What this edition does instead

`lib/streaming_interchange.py` writes the same document without building a JSON tree of it, with
the coverage and limits set out below: equivalence is shown for the shipped equivalence cases only (explicit
`object_universe` lists, also ones that are not the first graphs, are compared in `tests/test_native_more.py`). The pattern
extents and the arcs are generated lazily, one element at a time. The text is produced in pieces
that are collected in a buffer and passed on, joined, when the buffer reaches about 1 MiB
(`CHUNK`): to SHA-256 in the first pass, and to zlib (or, for a plain `.json` file, to the file)
in the second. A single piece can be larger than that, and a document whose text is smaller than
about 1 MiB is held whole at that step. The graph-pattern documents, with their
occurrence lists, are built as one list before they are written, which adds memory in proportion
to the graph patterns and their occurrences.

A save first reads the result once into one plain copy, held during both passes
(see "The result-sized copy" below), so the writer's memory is not constant: it grows with the result.
It also copies the graphs once at the start of a save (see below); the two copies exist at the same time.

A library save writes to a staged file (without a name, or else inside the save's private 0700 folder), which is
fsynced and exchanged with the name, so a failure leaves either the previous file or none. The command publishes only under a new
name: by a hard link, or where links are not supported, by creating the name exclusively and
copying into it. That copy is not atomic: the name appears before its content is complete; a
failure while the copy is written or synced removes the partly written copy (only while the name
still refers to it), but a crash can leave a partly written `mining_result.json.gz`. After any failure the command's staging (a named staged file only inside its private `.sgp-stage-` folder) is
removed, and the run stops with exit code 1
(docs/OUTPUTS.md); do not use the folder's interchange file.

**This change does not touch the mining engine.** No algorithm changed, no
threshold, support rule, tie rule or stability computation altered. It is a change of
*serializer only*. (`CHANGELOG.md` lists later changes to the engine's Python binding.)

## What has been proven, and how

`tests/test_modes_and_identity.py`, `tests/test_public_api_serializer.py` and
`tests/test_setting_spellings.py` compare this serializer against the engine's own on the same
mining result, so any difference is the serializer's and not the engine's. The engine's
serializer is the authority. Two checks are of a different kind, because each compares two
separate mining runs: `tests/test_ram_cli_integration.py` runs the command-line tool twice, once
with each serializer (`SGP_MINER_SERIALIZER=streaming` and `=engine`), and compares the two
documents leaving out only `non_scientific.wall_seconds` and the `content_sha256` that covers it
(every other field, including the rest of the non-scientific block, must agree); and
`test_api_and_cli_agree` in `tests/test_public_api_serializer.py` compares the command-line tool
with the public Python API, leaving out the whole non-scientific block and `content_sha256`. These tests are in the default test set (`tests/run_tests.py`, `RUN_ME.sh`; the set used after the
qualification of version 1.0, see `docs/MANUAL.md` §1), except three single tests of these modules (two in `tests/test_modes_and_identity.py`, one in
`tests/test_public_api_serializer.py`; named in `docs/MANUAL.md` §1). `tests/test_ram_equivalence.py`, which adds the cases in the
"held, not run" column below, is **held**: it is not in the default set, it is not run by `tests/run_tests.py`, and it was not part of the
qualification of version 1.0.0.

Coverage (byte-identical files, except where the row says otherwise):

| area | default test set | held, not run (`tests/test_ram_equivalence.py`) |
|---|---|---|
| population shape | 60 graphs with three motifs | a lower support floor; 3 graphs; 1 graph; support above the population so nothing is frequent |
| label content | non-ASCII object identifiers and object-identifier scheme names | quotes, backslashes, control characters, non-ASCII labels |
| single-vertex | single-vertex patterns present with the default settings and absent with the other values | a corpus whose only stable pattern is single-vertex |
| scale | — | **20,000 graphs, 191,952 extent elements** |
| mining settings | the default values of the three settings and their other values, every accepted spelling; a pattern cap of 3 with threshold adjustment off, in both modes (the cap is recorded as configuration but does not act: both modes must mine and both are compared; any error fails the test); an active cap (threshold adjustment on, the cap reached, both tie rules, including a real tie at the cap) on the small inputs of `tests/data/check2_regression`, each result checked against the independent reference `tests/check2_reference.py` before both writers are compared, and the tie refused with the fail-closed rule | — |
| object identity | the `SGPO1F.` fallback **and** the `SGPO1A.` supplied/adapter scheme, with non-ASCII content; a half-supplied identifier set is refused by the memory-saving writer | — |
| label scheme | the raw scheme (a scheme that differs from the run's is refused by both writers; see `docs/MANUAL.md`, "Reusing a run") | — (no maintained test compares the two writers with a non-raw scheme) |
| entry point | the command-line tool and the public Python API, compared against each other as parsed documents (the non-scientific block, which holds the run time, and the content hash excluded) | — |

In the held `tests/test_ram_equivalence.py`, beyond byte equality the documents are parsed and
compared independently of ordering: pattern identities, vertex labels, edges, support, Δ, extents,
occurrences, canonical forms, every top-level field, object stable identifiers and
`object_id_method`, and the `SGPO1F.` identifiers are re-derived by the test's own implementation of their construction.

A run that includes single-vertex patterns is only meaningfully tested if a single-vertex pattern is
actually produced. In the default set, `tests/test_modes_and_identity.py` fails if the default
settings produce no single-vertex pattern, and asserts that the other values produce none, so the
setting is shown to change results and not merely recorded parameters. The held equivalence
suite includes single-vertex patterns in every case and checks only that its cases, taken
together, produce at least one; it does not check the other value of the setting.

`test_ram_cli_integration.py` excludes `non_scientific.wall_seconds` and the
`content_sha256` covering it when comparing two separate runs: they record how long the
run took and differ between any two runs. `test_api_and_cli_agree` excludes the whole
non-scientific block and `content_sha256`.

## What the saving actually is

Measured by `tests/ram_benchmark.py`, which runs each serializer in its own subprocess so
peak RSS is attributable, and subtracts a baseline to isolate the serializer's own cost.

On the bundled 20,000-graph corpus (191,952 extent elements), measured with `tests/ram_benchmark.py` on the developer's reference
machine (peak RSS; the serializer's own cost is the peak minus the mining-only peak):

| | an earlier measurement, made before this copy was added (3 Nov 2026) | 3 Dec 2026 (median of 3 runs) | 4 Dec 2026 (one `RUN_ME.sh` run) |
|---|---|---|---|
| engine's `save_result` | 178 MB (own cost 122 MB) | 202.3 MB (own cost 125.6 MB) | 200.6 MB (own cost 127.3 MB) |
| this serializer | 99 MB (own cost 42 MB) | 102.9 MB (own cost 26.2 MB) | 101.2 MB (own cost 27.8 MB) |

**Read the table with care.** The serializer's own memory cost is largely removed; on this tested corpus total peak falls by
about 44 to 50% (44.4%, 49.1% and 49.6% in the three measurements). These figures hold for this corpus only. On other workloads
the saving in total peak can be smaller, because holding the result and the graphs in memory (yours, and the save's
private copies of both) may dominate. For one larger result (about 39.65 million extent elements), single measurements of both writers are given
in `docs/MANUAL.md` ("Memory use of the engine's own result writer"); they are not a guarantee for other workloads.

So the honest headline is: *the serializer stops being the memory bottleneck.* It is not a
fixed percentage off every workload, and a run dominated by the engine or by the result
itself will see proportionally less. `RUN_ME.sh` measures it on your machine rather than
asking you to take any of these figures on trust.

## The result-sized copy

A save reads the result once into one plain copy (a new list or dict for every list or dict of the fields that are read: each pattern, extent, arc list, graph pattern and occurrence list, holding the numbers and text by their stored values) and holds it during both passes, so its memory grows with the result by about one pointer (8 bytes) per extent element and occurrence entry plus the container overheads. It is one copy: it replaces, and is not added to, the earlier copy of the result's containers, and the engine's writer route uses the same one. Measured on 3 Dec 2026 with the earlier copy (`tests/ram_benchmark.py`, the bundled 20,000-graph set with 191,952 extent elements, median of 3 runs): peak RSS of the memory-saving writer 102.9 MB, against 103.1 MB before that copy was added; mining alone 76.7 MB; the engine's writer 202.3 MB. On results with many more extent elements the copy adds memory in proportion; the memory of an earlier release candidate was measured on its final code (5 Dec 2026; `docs/RAM_OPTIMIZATION.md`, "Historical measurements"). Those figures are historical: they were made before this version's changes to the save routes and do not measure this version (in particular not the check of a concept set with intents before it is published).

The writer also copies the graphs once at the start of a save (a dict graph by its stored items, a mapping graph by one
call of its `items()`), and its checks and both passes read only that copy (`docs/MANUAL.md`, "What is copied by a
save"). This copy grows with the number of vertices and edges of the graphs, not with the result. **The result copy and
the graph copy coexist during a save** (with the small copy of the settings): their memory must be considered together.
The figures above were measured before the graph copy and the present reader were added.

### Historical measurements

**Historical: measured on the final code of an earlier release candidate** (5 Dec 2026; the save request: every save reads
its inputs once into one private request; exact tuples of whole numbers or text given by you are shared, not copied, and a
list or tuple of 64 or more items met twice is copied once). These figures were not repeated for this version: they were
made before its changes to the save routes, and they do not include the check of a concept set with intents before it is
published (`fca.save` with `intents=True`; see `docs/MANUAL.md`, "Saved identities, the raw scheme and the engine's
staged write"). Below, "this version" and "the previous version" mean that earlier candidate and the one before it.

Measured on 5 Dec 2026 on the developer's reference machine, on the final code of that earlier candidate, by `tests/ram_peak_check.py`
(held: not run by any script, nor by `RUN_ME.sh`). Population: K synthetic path graphs of 2 to 6 vertices (five kinds in turn;
no real data), mined by the bundled engine with `min_support=1`, `delta_threshold=1`, `max_pattern_number=1000`; each
configuration gives 5 patterns and 21 graph patterns. Each configuration ran as one process (mining, then each save route in
turn) in its own control group with a 14 GiB memory limit and swap disabled (`systemd-run --user --scope -p MemoryMax=14G
-p MemorySwapMax=0`); the control-group peak and swap are that group's `memory.peak` and `memory.swap.peak` when the process
ended. For these measurements the script's limit for the engine's writer routes was raised from 1,000,000 to 2,000,000 extent
elements, so that those routes were also measured at 334,000 graphs; nothing else was changed. 1 MiB = 2^20 bytes.

Per configuration (the whole process). "Save request" is the Python allocation of one whole save request made alone
(memory-saving writer / engine writer). "Process peak" is the largest resident high-water mark of the process (read before
every reset and at the end); "whole-process peak" is the largest of the process peak, the process's maximum resident size and
the control-group peak.

| configuration | extent elements | occurrence rows | private graph copy | private result copy | save request | process peak | control-group peak | whole-process peak | swap |
|---|---|---|---|---|---|---|---|---|---|
| A: 334,000 graphs, occurrences off | 1,002,000 | 0 | 188.6 MiB | 38.2 MiB | 265.0 MiB / 226.8 MiB | 4,269.4 MiB | 4,294.4 MiB | 4,294.4 MiB | 0 |
| B: 100,000 graphs, occurrences on | 300,000 | 1,100,000 | 56.5 MiB | 209.1 MiB | 277.7 MiB / 266.2 MiB | 7,325.1 MiB | 7,346.3 MiB | 7,346.3 MiB | 0 |
| C: 1,670,000 graphs, occurrences off (route R1 only) | 5,010,000 | 0 | 942.8 MiB | 191.1 MiB | 1,325.1 MiB / not measured (engine routes not run) | 5,852.9 MiB | 5,857.5 MiB | 5,857.5 MiB | 0 |

The copy and request columns are the Python allocations of each made alone. The peaks include mining, the interpreter, the
loaded engine and memory kept from earlier routes of the same process.

Per save route: R1 `sgp_miner_api.save_result` (the memory-saving writer), R2 its exclusive save, R3 its save inside a held
folder, R4 `sgp_miner_api.save_result` with `SGP_MINER_SERIALIZER=engine`, R5 its exclusive save, R6 its save inside a held
folder, R7 `sgpminer.save_result`, R8 `sgpminer.fca.save`, L2 `sgpminer.load_result(path, graphs)` of the file R7 writes.
"Python allocation peak" is the peak of Python allocations during the save (`tracemalloc`); the previous version's figure is
the same route on the same population, measured the same day by the same script; "save-phase process peak" is the resident
high-water mark during the save minus the resident size just before it. The file size includes the run's recorded time, so it
can differ by a few bytes between runs.

| configuration | route | Python allocation peak | previous version | save-phase process peak | time | file size |
|---|---|---|---|---|---|---|
| A | R1 | 316.6 MiB | 385.4 MiB | 234.1 MiB | 9.9 s | 10,872,225 bytes |
| A | R2 | 316.6 MiB | 385.4 MiB | 232.9 MiB | 10.0 s | 10,872,225 bytes |
| A | R3 | 316.6 MiB | 385.4 MiB | 231.4 MiB | 9.9 s | 10,872,225 bytes |
| A | R4 | 250.8 MiB | 304.6 MiB | 2,253.5 MiB | 10.0 s | 10,872,225 bytes |
| A | R5 | 250.8 MiB | 304.6 MiB | 2,043.1 MiB | 7.5 s | 10,872,225 bytes |
| A | R6 | 250.8 MiB | 304.6 MiB | 2,016.9 MiB | 9.3 s | 10,872,225 bytes |
| A | R7 | 250.8 MiB | 304.6 MiB | 2,016.0 MiB | 9.4 s | 10,872,225 bytes |
| A | R8 | 431.9 MiB | 485.7 MiB | 2,244.6 MiB | 18.3 s | 10,876,015 bytes |
| A | L2 | 840.0 MiB | 891.2 MiB | 1,112.8 MiB | 14.5 s | 10,872,225 bytes |
| B | R1 | 610.5 MiB | 803.7 MiB | 573.4 MiB | 23.5 s | 12,403,115 bytes |
| B | R2 | 610.5 MiB | 803.7 MiB | 572.1 MiB | 21.4 s | 12,403,115 bytes |
| B | R3 | 610.5 MiB | 803.7 MiB | 571.1 MiB | 23.1 s | 12,403,115 bytes |
| B | R4 | 312.0 MiB | 413.0 MiB | 600.2 MiB | 12.6 s | 12,403,115 bytes |
| B | R5 | 312.0 MiB | 413.0 MiB | 984.4 MiB | 9.8 s | 12,403,115 bytes |
| B | R6 | 312.0 MiB | 413.0 MiB | 344.0 MiB | 10.5 s | 12,403,115 bytes |
| B | R7 | 312.0 MiB | 413.0 MiB | 342.4 MiB | 10.4 s | 12,403,115 bytes |
| B | R8 | 327.4 MiB | 427.8 MiB | 291.1 MiB | 6.7 s | 3,251,690 bytes |
| B | L2 | 1,054.9 MiB | 1,070.2 MiB | 954.4 MiB | 21.9 s | 12,403,115 bytes |
| C | R1 | 1,580.6 MiB | - | 1,160.1 MiB | 47.2 s | 54,177,443 bytes |

On every route of A and B the Python allocation peak of this version is below the previous version's: the save request adds no
complete copy of the result.

**The result copy and the graph copy coexist during a save.** Both are made at the start of every save route, inside the save
request, and held until it ends, so their memory adds (the save request column above holds both).

**Measured limit (previous form of the save, not repeated).** With occurrences on, the 334,000-graph population (1,002,000
extent elements) did not complete under the 14 GiB limit with the previous version: in two runs the measuring process was ended
by the control group's out-of-memory kill at about 14.0 GiB resident, before its figures were written. At that scale with
occurrences on, such a process needs more than 14 GiB.

These are single measurements of one synthetic population on one machine, not a guarantee. A save after the engine's writer
(R4) in the same process starts from a larger resident size, because memory used by that route was kept by the process. For
your own data, measure on your own machine.

## Choosing the serializer

```
SGP_MINER_SERIALIZER=streaming    # memory-saving (the default; memory grows with the result, see above)
SGP_MINER_SERIALIZER=engine       # the engine's own save_result
```

This applies to both the command-line tool and the public Python API. `engine` is always
available — use it to reproduce a figure from an older run, or whenever a result must come
from the engine's serializer and nothing else. Its C++ writer checks the write, flush
and close, and records the occurrence setting given to the save. An unrecognised value
stops the run rather than being ignored.

## Limits — what is not established

- Equivalence is established **for the cases listed above**, at the scales listed. It is
  not a proof for all inputs.
- The largest of the shipped equivalence cases is 191,952 extent elements. Equivalence is not
  claimed beyond that. The single memory measurements of larger results in `docs/MANUAL.md`
  are measurements of memory, not equivalence results.
- Peak RSS is a process-level measure and includes the interpreter and the loaded engine.
  The baseline subtraction isolates the serializer's contribution but does not partition
  memory within it.
- Memory figures and timings come from one machine. `RUN_ME.sh` exists so you get your own.
- `engine/source` was not rebuilt for this release. The prebuilt engine requires
  CPython 3.12 exactly; rebuilding for another version is documented but untested.
- Three defects in this serializer were found and corrected during testing. Each had reached the
  written document rather than raising an error, and each is now pinned by a test.
