# Outputs (contract v3)

A completed run writes into the new `--output` folder (JSON excerpts below are from the run in `EXAMPLE.md`; `…` marks omissions):

| File | Always | Content |
|---|---|---|
| `patterns.json` | yes | the stable patterns: extents, support, Δ |
| `arcs.json` | yes | the covering relation over the stable patterns |
| `graph_patterns.json` | yes | the graph patterns passed to the stability step: identity, canonical form, topology, extent |
| `run_record.json` | yes (also when a run stops or fails, if it can be written) | provenance, settings, the regime recorded from this run's result and a temporary save (recorded, not verified), output hashes (`RUN_RECORD.md`) |
| `frequent_population.json` | with `--export-frequent-population` | the ordinary frequent-pattern population |
| `mining_result.json.gz` | with `--export-interchange` | the engine's reloadable result |

A run stopped during mining (exit code 1) writes only `run_record.json`, if it can. A file whose write fails is not
published: nothing appears under its name (below; only the last-resort copy, where neither hard links nor no-replace
renames are supported, can leave an incomplete file after a crash). Do not use results without a run record whose
`status` is `completed`. Identifiers in extents are your input identifiers (JSON)
or `graph_0`, `graph_1`, … (`.tve`). All files are UTF-8 JSON with a trailing newline.

## The output folder

After its other checks, the command makes any missing parent folders, and then the `--output` folder, just before mining.
If that name already exists (a file, a link or any folder, even an empty one) or cannot be created, the command stops
with exit code 2. Nothing is mined, and nothing at that name changes, but parent folders already made are kept. With
`--validate-only`, no folder is made. A failed run leaves its folder as it is, so use a new name for the next run.

The folder is held open from when it is made, and is used only if it is then empty and owned by you. The command's own
JSON files are staged and published inside it and never replace an existing file; `mining_result.json.gz` is written inside it and
published only under a new name. If one of these names appears during the run, the command stops with exit code 1 and
writes no run record. If the folder's name stops referring to that folder (it was moved or replaced) before the run
record is written, the run stops with exit code 1 and "the output folder was moved or replaced during the run; no run
record was written"; for a move after the record is written, see below.

**How the command's JSON files are written.** `patterns.json`, `arcs.json`, `graph_patterns.json`,
`frequent_population.json` and `run_record.json` go through the same publication mechanism as `mining_result.json.gz`
(the package's one mechanism). Each is written into a staged file without a name in the output folder (where the system
cannot make one: a named staging file inside a private folder `.sgp-stage-` followed by 12 characters, mode 0700, never
beside the name), created with the mode a
new file gets (requested as 0666; the system applies your umask and, where the folder has one, its default ACL, as for
any new file; nothing changes the mode afterwards); the staged file is synchronised, its stored bytes are read back once in pieces of 1 MiB (their
SHA-256 must equal that of the bytes written), and only then is that checked file published under its name, by a hard
link that fails if the name exists (where hard links are not supported: the atomic no-replace rename, and only as the
last resort the exclusive copy, both as for `mining_result.json.gz` below); then the folder is synchronised. An
existing name of any kind is never replaced, truncated or followed. A file whose write, synchronisation or check fails
is not published: nothing appears under its name, its staging is removed (a named staging file only while the name is
still its own), and the stop message ends with "nothing was published under NAME" (and names, by its path, any entry
that remains there, with "do not use it"). If, after a failure, an entry is found under the name itself (for example
after a failure that follows the link), the message does not say "nothing was published": it says "NAME was not
confirmed as published by this run; an entry was found at PATH; do not use it". If the name cannot be looked at after
the failure (an error other than "no such entry"), the message says "PATH could not be checked after the failure
(ERROR); do not use it", never "nothing was published". If the folder cannot be synchronised after the link, the file
stays published and the message says "published, durability unconfirmed". Files published before a later failure
stay, and the run record lists them.

**How the run record is written.** The run record is published last, once, under its own name `run_record.json`, in the
same way. Its `status` is the run's status when the record was written: the publication of the record (or of any other
file) does not make the run completed. The run is completed only if the record is published and its folder synchronised
and the command then ends with exit code 0 without a RUN STOPPED message. After any failure the command replaces nothing
in the output folder and removes nothing it has published; it removes or renames only its own staging entries. In
particular:
- if writing `mining_result.json.gz` fails, the stop message ends with "a staging entry of mining_result.json.gz may
  remain in the output folder; do not use it", except where the save itself observed and reported what its name holds
  (the copy fallback below, and a failed exclusive rename): the stop message then gives that report (for example that
  the name holds an unverified copy that could not be removed; do not use it). If it was published and only the folder synchronisation after it
  failed, it is listed in the run record (its `sha256` and `bytes` null: not returned by the failed save) and the stop
  message says "mining_result.json.gz: published, durability unconfirmed: …", without the staging sentence. This holds whether or not the folder is held open. The checked file is
  published through its open descriptor (a hard link), never by a name (E-rc25-41). Where the system does not support
  hard links, a named staged file is renamed to `mining_result.json.gz` with an atomic no-replace rename (never a
  partial file at the name); only where that is not supported either is `mining_result.json.gz` created exclusively
  and the checked file copied into it (both writers). An existing name of any kind (a file, a link, even a dangling one, or a folder) is never replaced,
  truncated or followed. This copy is not atomic: the name appears before its content is complete, so another program
  can see a partial file; after an ordinary failure while the copy is filled or synced (such as no space or an
  input/output error) the partly written copy is removed (only while the name still refers to it), but a crash during
  the copy can leave a partly written `mining_result.json.gz`; the published file is a copy of the checked file, not that
  file itself, and it is read once more; if its SHA-256 differs from the checked file's, it is removed (only while the
  name still refers to that copy) and the export is refused. Where the folder is held
  open but the engine's writer cannot write through it (no `/proc/self/fd`), that export is refused and nothing is
  written by name. The memory-saving writer stages without a name where the system allows it (an unnamed file); else
  its named staging file is inside a private folder (`.sgp-stage-` followed by 12 characters, mode 0700; never beside
  the output name), and both are removed after a failure, each only while its name is still its own; if one is ever
  left, do not use it. The engine's writer writes into a private folder named `.sgp-export-`
  followed by 12 characters, reads the stored file once and publishes it only if its text hashes to the file's own stored `content_sha256`;
  after any failure or refusal it removes that staged file and folder through the folder's descriptor (never by name),
  the staged file only while it is the file the writer left (an entry put there by another program is left, and the
  folder kept and named in a note on the error);
- if `run_record.json` appears during the run, nothing is written at that name ("an output name appeared during the run;
  nothing was replaced and no run record was written");
- if the folder is moved or replaced after the record is written, the record stays in the moved folder, unchanged, and
  the message is "the output folder was moved or replaced during the run; a run record may remain in the moved folder;
  do not use it";
- if writing the record fails before it is published, nothing is published under `run_record.json` ("the run record
  could not be written (…); nothing was published under run_record.json; do not use this folder");
- if the folder cannot be synchronised after the record is published, the record stays, with the status it was written
  with, and the run stops with exit code 1 ("run_record.json: published, durability unconfirmed: …; do not use this
  folder").
A run record with a completed status is valid only when the command ended with exit code 0 and printed no RUN STOPPED
message.

The folder is made with mode 0700 (only you can open it). Before it is made, the command refuses a parent folder that
other users can write to (writable by group or others, without the sticky bit) with exit code 2 and "the parent folder
can be written by other users; choose a parent folder that only you can write to"; nothing is made at the name. Right
after making the folder, the command records the device and inode number found at the name; it then opens the name
without following a link and uses the folder only if it is that same folder (same device and inode), owned by you and
empty. Otherwise the run stops with exit code 2 and "the output folder was moved or replaced before mining". Making the
folder and recording it are two separate steps: an empty folder owned by you that one of your own processes puts at the
name between them is not detected and is used.

**Limits.** Your own processes (anything running as the same user) can still move, replace or add to the folder; the
checks above detect a replacement before mining and a move or replacement of the name during the run, but they do not
stop such a process. Concurrent runs must not share the same output root (the parent folder of `--output`): give each run
its own parent folder. Where the system cannot hold the folder open by a descriptor, the folder is used by name and a
later move of it is not detected.

**This does not protect against other files added to the folder during a run.** It does not cover the temporary folder
used to read back the settings, or files saved from Python.

## `patterns.json` (contract `sgp-miner-output-2`, unchanged)

```json
{"output_contract_version": "sgp-miner-output-2", "input_graph_count": 40,
 "objects": ["generic_0", "generic_1", "…"],
 "patterns": [{"index": 0, "support": 40, "delta": 6, "extent_size": 40,
               "extent": ["generic_0", "generic_1", "…"], "extent_sha256": "…"}, "…"]}
```

* `objects`: the object identifiers, in input order.
* One entry per stable pattern (Δ-stable closed pattern), identified by its extent. Order: larger extents first, then
  lexicographic. `index` is the position, used by `arcs.json`. `support` = `extent_size` = number of objects in the
  extent. `extent_sha256` = SHA-256 of the compact JSON list of the sorted identifiers.
* When the top concept is retained, it is the first entry (`SUPPORT.md`). A run can retain no pattern at all.
* Size: every extent is listed in full. On thousands of graphs this file can reach hundreds of megabytes.

## `arcs.json` — the partial order (contract `sgp-miner-output-3`)

```json
{"output_contract_version": "sgp-miner-output-3",
 "relation": "covering relation over the stable patterns of patterns.json",
 "direction": "[general, specific]: …",
 "arcs": [[0, 1], "…"]}
```

Each arc `[general, specific]` pairs two `index` values of `patterns.json`: the specific pattern's extent is strictly
inside the general pattern's extent, **and no other stable pattern lies between them**. The arcs are the covering
(Hasse) relation of the stable patterns ordered by extent inclusion: the lattice structure of the result, not
decoration. Every ordering between stable patterns follows from the arcs by transitivity, so consumers that work with
the concept order (FCA tools, navigation, downstream analysis) can use the file directly instead of recomputing
inclusions.

What the package checks (E-rc25-42): every result save, `fca.save`, `build_document`, `load_result` and the routes
that take a result (`compute_intents`, `Miner.intents`, `fca.build`) refuse an arc whose specific extent is not
strictly inside its general extent (equal, incomparable or reversed extents, or a pattern to itself), and an arc
`[g, s]` with delta(g) larger than |Ext(g)| - |Ext(s)| (by the delta definition in `ATTRIBUTION.md`, delta(g) is a
minimum over the direct descendants of g, one of which lies between g and s). Not checked: that no other stable
pattern lies between the two (the covering minimality). `fca.load` applies the same rule to a concept set's
`sgp_arcs`. See
docs/MANUAL.md, "Changes since version 1.0.0".

## `graph_patterns.json` (contract `sgp-miner-output-3`)

```json
{"output_contract_version": "sgp-miner-output-3",
 "population": "graph patterns passed to the stability step (engine stream)",
 "label_scheme": "raw",
 "graph_patterns": [{"id": "SGP1.raw.c7049fc5…", "canonical": "SGP1|n=2|m=1|V:1:A1:A|E:0-1:1:x;",
                     "vertex_labels": ["A", "A"], "edges": [[0, 1, "x"]],
                     "extent": ["…"], "extent_size": 4, "extent_sha256": "…"}, "…"]}
```

* `id`: the persistent pattern identifier (`SGP1.<label scheme>.<hash>`). It depends only on the labelled graph and the
  label scheme, never on the dataset, run order or settings, so the same graph pattern has the same `id` in every run.
* `canonical`: the canonical serialization the identifier is computed from.
* `extent`: the objects containing the pattern. With `--support-universe all`, support is counted over all input graphs,
  so a pattern's support there can exceed its `extent_size`.
* This is the population the engine's stability step actually examined. It is not the full set of frequent patterns;
  for that, use `--export-frequent-population`.

## Optional exports

Both are generic outputs, off by default; request them when a consumer needs them.

**`--export-frequent-population` → `frequent_population.json`.** Every frequent connected graph pattern under the run's
object universe, support, graph-size and single-vertex settings, from the engine's own enumeration, whether or not it
contributed to a stable pattern. Entries have the same fields as `graph_patterns.json`. Only `extent_size` is given; with
`--support-universe all`, support counts all input graphs, and the enumeration does not report that count, so none is
invented. Its `output_contract_version` is `sgp-miner-frequent-population-4`. `configuration_passed_to_engine` records what was passed; the mining run's settings, as its result reports them, are in
`run_record.json`. Costs one extra enumeration.

**`--export-interchange` → `mining_result.json.gz`.** The run's complete result in the engine's interchange
format (gzip-compressed JSON): stable patterns, arcs, graph patterns, configuration and universe, written by the
selected serializer (the RAM-efficient one by default; `SGP_MINER_SERIALIZER=engine` selects the engine's own). `sgpminer.load_result` reloads it; it is part of the supported Python package (`MANUAL.md`
section 5, `PYTHON_API.md`). It is a full-size serialization of the result: expect memory
use and file size comparable to the result itself.

**Occurrences in the result and in the interchange file.** When occurrences are collected, each graph pattern of the
result has `occurrences`. In the result of `mine()` each occurrence is a pair: the position of the graph and the list of
host vertices, one for each vertex of the pattern. In the interchange file each occurrence is written as an object with
`graph`, `host_vertex` (the host vertices) and `host_source`: the graph's `vertex_sources` at those host vertices, or an
empty list when the graph has no `vertex_sources`. The functions that save a result also accept an occurrence given in
that object form, as a dict with exactly the keys `graph`, `host_vertex` and `host_source` (a row with any other key is
refused). Its `host_source` must equal
the graph's `vertex_sources` at its host vertices, or be empty when the graph has none; otherwise it is refused ("an
occurrence's host sources are not its graph's vertex sources at its host vertices"). It is written exactly as the
same occurrence given as a pair is written (the same object, the same bytes). See `MANUAL.md`, "Supported input types".

## Intents and descriptions (restricted definition, FREQ)

The command's output folder holds no intents or descriptions. They are produced from Python by `compute_intents`,
`Miner.intents`, `fca.build` and `fca.save` (with intents), and they follow an **explicitly restricted** definition
(FREQ; full text in `MANUAL.md` section 5, "Intents and descriptions: a restricted definition (FREQ)"):

- a concept's **intent** ranges over the patterns of the supplied result, i.e. the frequent patterns (support of at
  least `min_support` in the support universe, under the run's projections): those that occur in every graph of the
  extent;
- its **description** is the maximal elements of that intent under subgraph containment (non-induced, exact labels).

**Difference from the literature (D-INT; Ganter & Wille 1999, Ganter & Kuznetsov 2001):** there the intent is the
derivation over all connected common subgraphs of the extent, with no frequency restriction. The two definitions
differ **exactly** for a retained concept whose extent has **fewer than `min_support` graphs**: its FREQ intent omits
the common subgraphs with support below `min_support`, and its description can lack infrequent maximal common
subgraphs. For every concept whose extent has at least `min_support` graphs, and always when `min_support` is 1, the
two coincide. Extents, support, Δ and the retained concepts are unaffected.

**Status:** subject to confirmation by the methodology author that FREQ is the intended methodology.

## Hashes

`run_record.json` → `outputs` lists the files this run wrote, except the run record itself. For the command's own JSON
files, the SHA-256 and size come from the bytes as written (in memory; these files are not re-read). For
`mining_result.json.gz`, per writer:

- streaming (memory-saving) writer: the SHA-256 and count of the bytes written, confirmed by a read of the stored file
  before publication;
- engine (compiled) writer: `sha256` and `bytes` are `null` (the compiled writer returns no digest); its stored file is
  checked against its own stored content hash before publication, and the summary notes this.

No file is read back by name for these values. A re-read straight after the sync is normally served from the page
cache: it shows what the system returns for the file, not what the storage medium holds.

**The package's output-error check.** `engine/source/tests/golden/output_error_check.py` confirms that `stablegraph_run`
gives "cannot write PATH" and exit code 1 when an output file cannot be opened, written or closed. It does not tell
whether a failure was found while writing or when the file was closed, and it has no write-phase case for `--stats`.
