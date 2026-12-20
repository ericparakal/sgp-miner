# Input: labelled graphs

SGP Miner consumes already-built labelled graphs. It does not know or need to know what they represent; labels are
opaque strings.

## The graph contract (`sgp-graph-input-1`)

Every graph is a **simple undirected graph** with vertex and edge labels:

* at least one vertex; vertices are numbered 0, 1, 2, … by their position in `vertex_labels`;
* each edge joins two different vertices (no self-loops), given by their numbers;
* at most one edge per pair of vertices (no parallel edges): encode multiplicity or kind in the **edge label**;
* labels are strings (other JSON values are converted with `str`).

Graphs that break the contract are refused before mining (exit code 2, nothing mined), whichever format they arrive in.

## JSON (recommended)

```json
{"graphs": [
    {"id": "g1",
     "vertex_labels": ["C", "N", "O"],
     "edges": [[0, 1, "single"], [1, 2, "double"]]},
    {"id": "g2",
     "vertex_labels": ["C", "C"],
     "edges": [{"source": 0, "target": 1, "label": "single"}]}
]}
```

* The top level is either an object with a `graphs` list or the list itself. In an object, other top-level keys are
  accepted and ignored.
* Every graph needs an `id` (or `object_id`), unique in the file. **Extents are reported with these identifiers.**
* An edge is `[source, target, label]` or `{"source": …, "target": …, "label": …}` (a missing label is `""`). An edge
  object may have only these three keys, and must have `source` and `target` (an edge object without either is refused
  for that reason; the repeated-key check of its label applies only when both are present). In both forms, `source` and `target` must be whole JSON numbers, written
  without a decimal point or exponent: `1`, not `1.0`, `1e0`, `"1"` or `true`.
* A graph with no `edges` key, or with `"edges": []`, has no edges.
* Optional keys: a file-level `metadata` object and a per-graph `metadata` object. Both are **accepted and ignored**:
  they never reach the engine and are not copied to any output.
* A graph may have only these keys: `id`, `object_id`, `vertex_labels`, `edges` and `metadata`.
* Result files are not graph input. To mine a pattern from a result, write a new input graph that uses only the fields
  described here.
* A key may appear only once in the top-level object, in each graph and in each edge object, even if its values are the
  same. Keys are compared after JSON escapes are decoded, so `"\u0069d"` and `"id"` are the same key. This also applies to every object used as, or inside, a graph identifier, a vertex label or an edge label. Keys
  inside `metadata`, inside the value of another ignored top-level key, or inside `object_id` when `id` is present, are
  not checked for repeats.
* A file that breaks one of these rules for graph keys, edge-object keys, repeated keys or whole-number endpoints is
  refused before mining. The command exits with code 2, and does not create or change any output.

A file is read as JSON unless its name ends in `.tve` or `.txt`, or `--input-format` says otherwise.

## t/v/e text format (`.tve`)

```
t # 0
v 0 6
v 1 7
e 0 1 1
```

Read by the engine's own reader. The command adds its own check that every graph has at least one vertex (the engine's
reader does not refuse a graph with no vertices); the rest of the contract is the engine reader's. In this format **vertex and edge labels must be
non-negative integers** (`v <vertex> <label>`, `e <source> <target> <label>`); `t # <n>` starts each graph. Map other
labels to integers before writing `.tve`, or use JSON, which takes any string label. `.tve` has no identifier field, so graphs are known
by position and **extents are reported as `graph_0`, `graph_1`, … in file order**. Use JSON when extents must carry
meaningful identifiers.

## Objects and input graphs (`--object-universe`)

By default every input graph is an **object**: it can belong to extents and counts towards support.
`--object-universe` declares a smaller set of objects by 0-based input position: indices and inclusive ranges, e.g.
`0..99` or `0..9,20,30..39`. **No input graph is dropped**: all are read and passed to the engine. Extents only ever
contain objects. Whether support counts the objects only or every input graph is decided by
`--support-universe` (`MANUAL.md` §3). With `--object-universe`, support must be given as an absolute count (`SUPPORT.md`).

## Object identifiers (`--object-id-scheme`)

`--object-id-scheme NAME` declares what your graph identifiers are (default `raw`), for example
`--object-id-scheme doc-accession`. It is recorded, and the engine folds it into its stable object identifiers; it never
changes which graphs are mined or any result. NAME: letters, digits and `. _ : + -`, at most 64 characters, starting
with a letter or digit. It is refused for `.tve` input, whose positional names are not external identifiers.

## Checking an input without mining

```
bin/sgp-miner --input graphs.json --validate-only
```
