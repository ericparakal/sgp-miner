# Worked example (generic data)

`tests/data/generic_40.json` is a synthetic population shipped with the package: 40 graphs (`generic_0` …
`generic_39`), 3 to 6 vertices each, vertex labels `A`, `B`, `C`, edge labels `x`, `y`, no domain meaning. Commands are
run from the package directory. Every number below is the actual output of the command shown.

## Mining with two sets of settings

```
bin/sgp-miner --input tests/data/generic_40.json --min-support 3 --delta 2 --output out_default
bin/sgp-miner --input tests/data/generic_40.json --min-support 3 --delta 2 \
  --include-single-vertex false --support-universe all --tie-rule evict-all --output out_other
```

| | `out_default` | `out_other` |
|---|---|---|
| exit code | 0 | 0 |
| stable patterns (`patterns.json`) | 40 | 27 |
| covering arcs (`arcs.json`) | 65 | 40 |
| graph patterns examined (`graph_patterns.json`) | 37 | 34 |
| of which single-vertex | 3 | 0 |
| Δ range of retained patterns | 2–9 | 2–23 |
| `regime.effective.support_universe` | `scientific` | `all-transactions` |
| `regime.effective.tie_policy` | `fail-closed` | `evict-all-tied` |

Same input, support and Δ: the difference in populations comes only from the three settings. Here every input graph is an
object, so the support universes count the same graphs; the difference comes from single-vertex patterns.

The first stable pattern of `out_default/patterns.json` is the top concept: support 40, Δ 6.
The first arc of `out_default/arcs.json` is `[0, 1]`: pattern 1 (support
34) lies directly below pattern 0 (support
40). A one-edge graph pattern from `out_default/graph_patterns.json`:

```json
{"id": "SGP1.raw.c7049fc5918244b604a45cf9f1ec0df10e2a27556593e8a505ab57bbba082a67", "canonical": "SGP1|n=2|m=1|V:1:A1:A|E:0-1:1:x;", "vertex_labels": ["A", "A"], "edges": [[0, 1, "x"]], "extent_size": 4}
```

## Percentage support

```
bin/sgp-miner --input tests/data/generic_40.json --support-percent 7.5 --delta 2 --output out_pct
```

`run_record.json` → `support`: requested `7.5` %, exact value before rounding
`3/1`, rule `ceil`, resolved count
**3** of 40 graphs.

## The pattern cap with the same two sets of settings

```
bin/sgp-miner --input tests/data/generic_40.json --min-support 2 --delta 1 --max-patterns 5 --output cap_default
bin/sgp-miner --input tests/data/generic_40.json --min-support 2 --delta 1 --max-patterns 5 \
  --include-single-vertex false --support-universe all --tie-rule evict-all --output cap_other
```

| | exit code | `status` | `delta.effective` | `cap.cap_reached` |
|---|---|---|---|---|
| `cap_default` | 1 | `failed_closed_on_boundary_tie` | null | true |
| `cap_other` | 0 | `completed` | 7 (requested 1) | true |

Both runs exceed the cap of 5. The first run meets equal-Δ patterns straddling the cut and stops rather than
return an arbitrary subset (its `failure_reason` says so); only `run_record.json` is written. The second run mines a
different population (no single-vertex patterns) and completes at a raised Δ; had its cut split a tie, it would have
evicted the tied patterns rather than stopped.

## Checking an input

```
bin/sgp-miner --input tests/data/generic_40.json --validate-only
```

prints `Input satisfies the graph contract. Nothing was mined (--validate-only).` (exit code 0).

