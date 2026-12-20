# Using SGP Miner as a replaceable pipeline component

SGP Miner is a standalone program. It is also designed to occupy **one mining stage** in a larger analysis pipeline.
The package contains no code for any particular pipeline; a pipeline connects to it through thin adapters of its own.

```
upstream stage ──(adapter: produce the input contract)──►  sgp-miner  ──►  output contract
                                                                                          │
downstream stage ◄──────────(adapter: read the output contract)──────────────────────────┘
```

## What the stage relies on

| Contract element | Where specified | Role in substitution |
|---|---|---|
| One graph input contract (JSON, `sgp-graph-input-1`) | `INPUT.md` | an upstream adapter writes one format |
| One set of options | `CLI_REFERENCE.md` | the stage sets the three mining settings with their own options, and a new output folder for each run |
| Object universe and identifier scheme | `INPUT.md` | objects keep the upstream's identifiers and provenance scheme end to end |
| Support as an exact count or an exact percentage | `SUPPORT.md` | the stage states support unambiguously |
| Stable patterns with extents, support, Δ | `OUTPUTS.md`, `patterns.json` | the retained stable population |
| Covering relation | `OUTPUTS.md`, `arcs.json` | the partial order, directly usable by FCA-style consumers |
| Graph patterns with persistent identifiers and canonical forms | `OUTPUTS.md`, `graph_patterns.json` | pattern identity that is stable across runs and datasets |
| Ordinary frequent-pattern population (optional) | `OUTPUTS.md`, `--export-frequent-population` | a comparison population for downstream analysis, without re-mining |
| Engine interchange (optional) | `OUTPUTS.md`, `--export-interchange` | the complete engine result in the engine's own format |
| Requested and recorded-effective regime; engine artifact; output hashes | `RUN_RECORD.md` | a downstream stage can see the settings recorded for the run (not verified), the SHA-256 of the engine file found at the loaded module's path before mining (not proof of the bytes that ran), and check each file that has a SHA-256 |
| Two generic graph queries | `PYTHON_API.md` | containment and occurrence mapping on patterns, without depending on engine internals |
| Exit codes | `CLI_REFERENCE.md` | a stage distinguishes completed, stopped and refused runs |

The optional exports are requested by whoever runs the stage; neither is on by default. The package also computes
concept intents and descriptions, from Python (`compute_intents`, `Miner.intents`, `fca.build`, `fca.save` with intents;
`MANUAL.md` section 5). Everything else a downstream stage might need (such as controls, the pipeline's own selections,
or any domain interpretation) is outside the package by design: the miner provides the populations, identities,
relation and provenance, and the pipeline decides how to use them.
