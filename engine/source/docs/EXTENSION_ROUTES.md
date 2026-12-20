# SGP-Miner — Architecture and Extension Routes

SGP-Miner is a domain-neutral stable graph-pattern mining engine. Domain-specific semantics belong in adapters and
downstream applications.

Graph mining, FCA, domain adapters, predictive models and interpretability/intervention methods are separate layers
with explicit contracts, so that one layer can change without unnecessarily coupling the others.

The scientific foundations of SGP-Miner are domain-independent. The underlying mathematical principles apply to collections of labelled graphs and are not restricted to any particular application domain.

## Permitted routes for domain- or research-specific needs
1. **Generic configuration**: parameters meaningful for any labelled graph (support, threshold, universe, limits).
2. **Domain adapters**: convert domain data (SMILES/SDF via a chemistry toolkit, another research project, triples, networks, …) into Graph Contract v1
   graphs, and document their conversion choices.
3. **Label schemes**: named, versioned choices of which attributes become labels; part of every pattern identifier.
4. **Optional plug-ins behind generic interfaces**: e.g. an alternative interest measure or enumerator implementing the
   engine's generic interfaces.
5. **Downstream layers**: FCA, ML/neural models, interpretability and intervention methods, and domain conclusions. These
   consume generic results and never change the miner.

## Not permitted in the core
Logic of the form `if domain == social_networks`, `if dataset == X`, `if task == fraud_detection`,
`if domain == software_dependencies`, or equivalent hidden assumptions. No dependency on a domain toolkit (for example
for road networks, citation graphs or image regions) or on a machine-learning framework. No endpoint, class-label or
task-specific outcome logic.

## Provenance
Callers may pass free-form provenance (dataset name, hash, split, adapter and preprocessing versions, …). The core stores
and returns it unchanged and never behaves differently because of its values. A test checks exactly that.

## Datasets
- **Test datasets** (random and synthetic families) test correctness.
- **Real-world benchmarks** test scale, memory and usability.
- **Research datasets** are chosen by the user.

None of them defines the software. A generic bottleneck is fixed in the core, a conversion issue in the adapter, and a
research question in the research layer.

## Enforcement
- `architecture_guard` (core suite): no domain/ML library requested by engine/API build files or included by their sources;
  public header uses only standard headers; engine binaries link no such library; domain words reported as a soft lint only.
- `nonmolecular_e2e_check` and the Python non-molecular test: a knowledge-graph-style dataset through the full pipeline.
- `public_api_check` compiles against the public header alone.
- Pattern-ID dataset-order independence tests (toy knowledge graphs reversed).
