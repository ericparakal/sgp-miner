# The run record (`run_record.json`, version `sgp-miner-run-record-7`)

Written by runs that reach mining, including runs that stop, when it can be written safely. It states what was asked,
the settings recorded as effective for the run, and what was produced. It is **not** a statement of what the engine
executed: the recorded values come from this run's own `mine()` result and a temporary save (see the regime section),
none is verified, and the engine file check identifies only the file found at the loaded module's path before mining.

## Identity and outcome

| Field | Meaning |
|---|---|
| `sgp_miner_version`, `run_record_version` | software and record versions |
| `output_contract_version` | contract of `patterns.json` (`sgp-miner-output-2`); `arcs.json` and `graph_patterns.json` carry `sgp-miner-output-3`, and `frequent_population.json` carries `sgp-miner-frequent-population-4` |
| `entry_point` | `name` |
| `single_vertex_patterns` | the requested setting (`included` / `excluded`) |
| `status` | `completed`, `failed_closed_on_boundary_tie`, `resource_limit` or `error`. `error` also covers output files that could not be completed; `outputs` is then empty, and the other fields still describe the mining |
| `failure_reason` | why a run stopped or failed, else `null` |
| `run_utc`, `seconds`, `peak_rss_mb` | when, how long (mining), peak memory in MB |
| `environment.platform`, `environment.python` | platform and Python version |

## Input and objects

| Field | Meaning |
|---|---|
| `input.file`, `input.file_sha256`, `input.format` | the input file, its SHA-256, `json` or `tve` |
| `input.graph_contract_version` | the graph contract applied (`sgp-graph-input-1`) |
| `input.input_graph_count` (= `population_size`) | number of input graphs |
| `input.population_identity_sha256` | a hash of the graphs' labels and edges, independent of file format and identifiers; it depends on the order in which each edge's two endpoints are written (`docs/MANUAL.md` §8) |
| `input.object_identity` | how extents name objects (explicit ids, or positional `graph_i`) |
| `object_universe.requested`, `object_universe.object_universe_size` | the declared objects (default: all input graphs) and their number |
| `object_universe.engine_parameter` | how the object universe was passed to the engine |
| `object_universe.engine_reported_objects`, `object_universe.engine_reported_input_graphs` | the engine's own counts |
| `object_universe.positions` | how the object universe is expressed (0-based input positions, file order) |
| `object_ids.requested_scheme`, `object_ids.requested_scheme_source` | the declared identifier scheme and whether it was the default |
| `object_ids.effective_scheme` | the scheme the engine applied |
| `object_ids.effective_method` | `null`: the result has no source for it |
| `object_ids.engine_positions`, `object_ids.external_identifiers` | the separation of the engine's 0-based positions from your identifiers, and how your identifiers were obtained |

## Support

| `support.` | Meaning |
|---|---|
| `request_mode` | `absolute` or `percent` |
| `requested_min_support_count` / `requested_support_percent` | the request (the other is `null`) |
| `exact_value_before_rounding`, `exact_value_decimal` | a percentage request as an exact fraction and as a decimal |
| `support_rounding_rule` | `ceil` |
| `resolved_min_support_count` | the count the engine received (also top-level `min_support_used`) |
| `resolved_percent_of_population` | that count as a percentage of the input graphs |
| `mining_population_size`, `mining_population_identity` | the number of input graphs the support was resolved against, and the input file it came from |
| `pattern_enumeration_cap`, `cap_note` | the cap, and a reminder that exceeding it never changes the support |
| `resolver_version` | version of the support resolution rules |
| `warning` | present only when the resolved support is 1: every pattern occurring in any single graph is then frequent, so the cap is likely to be exceeded |

## Δ and the cap

| Field | Meaning |
|---|---|
| `delta.requested` / `delta.effective` | the requested threshold / the threshold the engine finished with (`null` if the run stopped) |
| `delta.policy` | a description of the adaptive-threshold rule |
| `delta.threshold_raised_above_requested` | `true` if the cap made the engine raise Δ |
| `delta.realized_min`, `delta.realized_max` | smallest and largest Δ among the retained patterns |
| `cap.pattern_cap`, `cap.cap_reached` | the cap and whether it was reached (Δ raised, boundary tie, or count at the cap) |
| `cap.cap_reached_basis`, `cap.tie_policy` | how `cap_reached` is decided; a pointer to `regime.effective.tie_policy` |

## Regime: requested versus engine-effective

`regime.requested_support_universe`, `requested_tie_policy` and `requested_include_single_vertex` record what was requested,
or the defaults. **`regime.effective` records the settings recorded as effective for the run.** It is not a statement
of what the engine executed, and no value in it is verified. Some rows come from this run's own `mine()` result; the rows
not yet taken from this run's result are kept, as before, from a pattern-free temporary save, whose writer `source` names:

| `regime.effective.` | Meaning |
|---|---|
| `support_universe` | `scientific` (objects) or `all-transactions` (every input graph) |
| `tie_policy` | `fail-closed` or `evict-all-tied` |
| `include_single_vertex` | whether single-vertex patterns were mined |
| `min_support` | the support the engine applied |
| `delta_threshold_requested`, `final_threshold` | the Δ threshold received and the one the engine finished with |
| `max_pattern_number`, `adjust_threshold` | the cap and whether adaptive raising was enabled |
| `max_graph_size` | pattern size limit (`-1`: none) |
| `input_graph_count`, `objects`, `object_universe_size`, `object_universe_sha256` | the universe: `input_graph_count` and `objects` from this run's result; `object_universe_size` and `object_universe_sha256` kept from the temporary save (not yet taken from this run's result) |
| `object_universe_id` | `null` from record version 7: the run's result has no source for it |
| `object_id_scheme` | the identifier scheme, from this run's result |
| `object_id_method`, `object_stable_ids_sha256` | `null` from record version 7: the run's result has no source for them; never worked out from the scheme |
| `measure`, `backend` | the stability measure (`delta_stability`) and the engine's name for its enumeration back end (`track_a`, an internal engine component name; it refers to no external pipeline) |
| `derived` | `true` only when the settings taken from this run's own result were all obtained; it never means verified. If `false`, `reason` says why and **no value is guessed** |
| `source` | one text naming where each group of values came from (this run's result, the temporary save and its writer, or `null`) |
| `serialised_bytes` | the size of the temporary save (not yet taken from this run's result) |

Why `requested` and `effective` can differ: see `CONVENTIONS.md`. When a run stops on a boundary tie, no result exists
to read the regime from; `regime.effective.derived` is then `false` with the reason.

## Engine and outputs

| Field | Meaning |
|---|---|
| `engine_version` | the engine's version string |
| `engine_artifact` | `located_by` (the bundled prebuilt engine, or `SGP_MINER_ENGINE_DIR`; no path is shown), `engine_version`, `extension_sha256` and `authorised_match` (`matched`, or `not matched to an authorised engine`). `module_dir` and `extension_file` are `null` in version 7, so private folders are not shown. `extension_sha256` is the SHA-256 of the file found at the loaded engine module's path, checked once before mining. **This is a check of that file, not proof of which engine was loaded: a file replaced after loading can't be ruled out** |
| `export_options.frequent_population`, `export_options.interchange` | whether the optional exports were requested |
| `outputs` | the files this run wrote, except the run record, with SHA-256 and size. For `mining_result.json.gz`: with the memory-saving (streaming) writer, the SHA-256 and count of the bytes written, confirmed by a read of the stored file before publication; with the engine's writer, `sha256` and `bytes` are `null` (the compiled writer returns no digest; its stored file is checked against its own content hash before publication) (`OUTPUTS.md`) |
| `results.stable_patterns`, `results.graph_patterns_streamed` | counts of the two result populations |
