# Mining settings

Three settings are chosen independently, on the command line and through the Python API (`MANUAL.md` §3):

| Setting | Default | Other value |
|---|---|---|
| Single-vertex patterns | **included** | **excluded** |
| Support counted over | the **objects** | **all input graphs** (extents are still reported over the objects) |
| Equal-Δ tie at the pattern cap | mining **fails closed** (it stops, with no scientific result) | all tied patterns are **evicted** and mining continues |

The two support universes only differ when the objects are fewer than the input graphs (see `--object-universe` in
`INPUT.md`); by default every input graph is an object and support is the same count either way.

## What each setting does

- **Single-vertex patterns** (`--include-single-vertex`, `include_single_vertex`). A single-vertex pattern has one labelled
  vertex and no edges. When this setting is false, such patterns are not mined.
- **Support population** (`--support-universe`, `support_universe`). With `scientific`, the minimum support is applied to the
  number of objects that contain the pattern. With `all`, it is applied to the number of input graphs that contain it. In
  `patterns.json`, `support` is the number of objects in the extent with both values (`OUTPUTS.md`). Extents contain objects only with both values.
- **Ties at the pattern cap** (`--tie-rule`, `tie_rule`). When, during the search, more eligible patterns are held than
  the cap allows, and threshold adaptation is on, the Δ threshold is raised. If patterns with equal Δ lie on both sides of
  the cut, `fail` stops mining and no scientific result files are produced by that run; `evict-all` removes every tied
  pattern and continues. See `SUPPORT.md`.

When `fail` stops mining at a tie, the two interfaces report it differently:

- **Command line:** the command exits with code 1. It writes no scientific result files. If it can write
  `run_record.json`, that file records the failure, with `status` `failed_closed_on_boundary_tie` (`RUN_RECORD.md`).
- **Python:** the call raises `sgpminer.TieUnresolvedError` (a subclass of `sgpminer.Error`) and returns no result. A
  program can catch this exception and continue. The call itself writes no failure record.

## Requested versus effective settings

Every run record states what was requested. When mining completes and the command can read its effective settings back,
the record also states those settings (`RUN_RECORD.md`, `regime`). Otherwise, `regime.effective` is `null`, or contains
`derived: false` and a reason. For example, when a run with `--support-universe all --tie-rule evict-all` completes and
its settings can be read back, the record shows

    regime.requested_support_universe   "all"                <- as it was requested
    regime.requested_tie_policy         "evict-all"          <- likewise
    regime.effective.support_universe   "all-transactions"   <- recorded as effective
    regime.effective.tie_policy         "evict-all-tied"

`requested_support_universe` and `requested_tie_policy` are the spellings given, or the defaults.
`requested_include_single_vertex` is `true` or `false`. When those settings are
available, `regime.effective` gives the settings recorded as effective.
