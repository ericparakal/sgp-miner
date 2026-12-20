# Support, Δ threshold and the pattern cap

## Support

Give exactly one of:

| Option | Meaning |
|---|---|
| `--min-support N` | an absolute number of graphs, 1 ≤ N ≤ number of input graphs |
| `--support-percent P` | a percentage of the input graphs, 0 < P ≤ 100 |

A percentage is converted to a count **exactly and by ceiling**: `ceil(P × N / 100)` computed in exact rational
arithmetic, with no floating point, so "5" means *at least* 5 %. Example: 64.4 % of 250 graphs is exactly 161, and 161
is used. The run record keeps the request, the exact value before rounding, the rule and the resolved count
(`support` in `RUN_RECORD.md`).

**Percentages are refused together with `--object-universe`** (exit code 2): once objects and input graphs differ,
whether the percentage refers to the objects or to all input graphs depends on `--support-universe`, and the command
does not guess. Give an absolute count instead.

Current behaviour to be aware of: the absolute count is checked against the number of **input graphs**. With the
default `--support-universe` and a smaller object universe, support is counted over the objects, so a count larger than the
number of objects is accepted but can never be met: the run completes with at most the top concept (below).

## The top concept

The **top concept** has every object in its extent and is described by no graph pattern. It is a stable pattern like
any other: it is retained when its Δ reaches the threshold, and then it is the first entry of `patterns.json`. Its
reported `support` is the number of objects, which can be below the requested minimum support. A run in which no graph
pattern reaches the support therefore returns at most one stable pattern, the top concept; a run whose Δ threshold
exceeds every Δ returns none.

## Δ threshold (`--delta`, default 5)

Patterns are retained when their Δ-stability is at least the threshold. The measure and its sources are described in
`ATTRIBUTION.md`.

The **requested** Δ is a floor, not a guarantee. The pattern cap (`--max-patterns`, default 100000) is a separate safety
control:

* cap not exceeded: the requested Δ is the effective Δ;
* cap exceeded and the patterns at the cut can be separated: the engine **raises Δ** above the requested value and
  continues;
* cap exceeded with equal-Δ patterns straddling the cut: `--tie-rule` decides. **`fail` (the default) fails closed** (status
  `failed_closed_on_boundary_tie`, exit code 1, no result files). **`evict-all` evicts** every tied pattern and continues.

Exceeding the cap **never changes the support**. Every run records `delta.requested`, `delta.effective`,
`delta.threshold_raised_above_requested` and `cap.cap_reached`, and the engine-reported
`regime.effective.final_threshold`: compare them before comparing results between runs.
