// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// SGP-Miner FCA layer — generic formal-concept structure on top of the public SGP-Miner API.
//
// Semantics: formal concepts over the retained SGP-Miner patterns.
// This layer depends only on sgpminer/sgpminer.hpp. It is domain-neutral and contains no selection policy:
// it exposes concepts, identities, classes, order relations, incidence and exports; choosing among them is research.
#ifndef SGPMINER_FCA_HPP_
#define SGPMINER_FCA_HPP_

#include <cstddef>
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

#include "sgpminer/sgpminer.hpp"

namespace sgpminer::fca {

inline constexpr const char* kGraphContractVersion = "GC1";

// Declared pattern universe P, order-free.
struct UniverseDeclaration {
    std::string graph_contract = kGraphContractVersion;
    std::string label_scheme_token;
    std::uint64_t min_support = 0;
    bool include_single_vertex = true;
    std::int64_t max_graph_size = -1;
    std::string support_universe;   // "scientific" or "all-transactions"
    std::string Text() const;       // canonical text, part of Concept Instance IDs
    static UniverseDeclaration FromConfig(const Config& config);
};

// Object Stable IDs. Order-independent identifiers of host objects; no graph-isomorphism claim.
//  - adapter-supplied (preferred when available): SGPO1A.<SHA-256 of (scheme, opaque id)>;
//  - fallback: SGPO1F.<SHA-256 of the deterministic serialization of the graph exactly as supplied (graph contract,
//    label scheme, vertex records in the supplied order, sorted edge records)>. Invariant to the order of objects in the
//    input; NOT guaranteed invariant to renumbering vertices within a host graph.
std::string ObjectStableIdAdapter(const std::string& id_scheme, const std::string& object_id);
std::string ObjectStableIdFallback(const LabeledGraph& graph, const std::string& label_scheme_token);

// One concept instance. Indices in `intent` and `description` refer to ConceptSet::patterns.
struct Concept {
    std::vector<std::uint64_t> extent;       // scientific extent (object indices, convenience only; never hashed)
    std::uint64_t support = 0;               // |extent|
    std::uint64_t delta = 0;                 // Δ as retained by SGP-Miner
    std::vector<std::size_t> intent;         // complete intent relative to P (filled by AddCompleteIntents)
    std::vector<std::size_t> description;    // max(B) (filled by AddCompleteIntents)
    std::string extent_id;                   // order-independent extent identity
    std::string description_id;              // SGPD1… (after AddCompleteIntents)
    std::string instance_id;                 // SGPI1… (after AddCompleteIntents)
};

struct ConceptSet {
    UniverseDeclaration universe;
    Config config;                                             // the run configuration (single source of truth)
    std::vector<std::string> object_ids;                       // Object Stable IDs, by object index (convenience)
    std::string object_id_method;                              // "adapter:<scheme>" or "fallback:as-supplied-serialization"
    std::string object_universe_id;                            // order-independent
    std::vector<Concept> concepts;                             // the stable selected concepts S of the run
    std::vector<std::pair<std::size_t, std::size_t>> sgp_arcs;  // SGP-Miner arcs (general, specific) — covers within S
    std::vector<GraphPattern> patterns;                        // pattern table for intents and descriptions
    bool has_intents = false;
    RunRecord run_record;
};

// Cheap conversion of a completed run (no enumeration): concepts, Δ, sgp_arcs, object and extent identities.
ConceptSet FromRun(const std::vector<LabeledGraph>& graphs, const Result& run);           // config from run.record
ConceptSet FromRun(const std::vector<LabeledGraph>& graphs, const Config& config, const Result& run);  // validates equality

// Explicit exact operation: complete intents relative to P, descriptions max(B), Description and Instance IDs.
void AddCompleteIntents(ConceptSet& set, const std::vector<LabeledGraph>& graphs);                       
void AddCompleteIntents(ConceptSet& set, const std::vector<LabeledGraph>& graphs, const Config& config);  // validates equality

// Covers of the stable-concept poset (S, ⊆), recomputed from the extents.
std::vector<std::pair<std::size_t, std::size_t>> StablePosetCovers(const ConceptSet& set);

// Extent-equivalence classes and support-closed members over a declared population.
struct EquivalenceClass {
    std::vector<std::uint64_t> extent;
    std::vector<std::size_t> members;         // indices into the population
    std::vector<std::size_t> support_closed;  // maximal members (possibly several)
};
std::vector<EquivalenceClass> EquivalenceClasses(const std::vector<GraphPattern>& population);

// Incidence. Concepts require descriptions (AddCompleteIntents). Works for training and unseen graphs.
std::vector<std::vector<std::uint8_t>> ConceptIncidence(const ConceptSet& set, const std::vector<LabeledGraph>& graphs);
// Patterns × graphs: binary (counts = false) or pattern occurrence counts (distinct mappings).
std::vector<std::vector<std::uint64_t>> PatternIncidence(const std::vector<GraphPattern>& patterns,
                                                         const std::vector<LabeledGraph>& graphs, bool counts);
// Occurrence information of a concept in a graph: one list per maximal member (no scalar aggregate).
std::vector<std::vector<Occurrence>> ConceptOccurrences(const ConceptSet& set, std::size_t concept_index, const LabeledGraph& graph);

// Optional complete concept lattice of K_P over a declared population. Only on request.
struct Lattice {
    std::vector<std::vector<std::uint64_t>> extents;             // all closed extents (the top is the whole universe)
    std::vector<std::pair<std::size_t, std::size_t>> lattice_covers;  // (general, specific)
    bool complete = true;                                        // false if `limit` stopped the construction
};
Lattice FullLattice(const std::vector<GraphPattern>& population, std::uint64_t objects, std::size_t limit);

// Interchange for concept sets: a saved set reloads with its identities, intents and descriptions, without re-mining.
void SaveConceptSet(const ConceptSet& set, const std::string& path);
ConceptSet LoadConceptSet(const std::string& path);

// Export with identities and provenance (JSON text). The poset export lists sgp_arcs; no lattice is implied.
std::string ToJson(const ConceptSet& set);

}  // namespace sgpminer::fca

#endif  // SGPMINER_FCA_HPP_
