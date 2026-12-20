// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — the enumeration backend frontier node, root construction, raw
// extension enumeration, and full canonical-child accumulation.
//
// Implementation of the frontier specification and the
// full canonical-child accumulation rule, written from that
// specification.

#ifndef STABLEGRAPH_TRACK_A_FRONTIER_HPP_
#define STABLEGRAPH_TRACK_A_FRONTIER_HPP_

#include <cstdint>
#include <set>
#include <tuple>
#include <vector>

#include "stablegraph/core/extent.hpp"
#include "stablegraph/track_a/canonicalization_cache.hpp"
#include "stablegraph/track_a/canonicalizer.hpp"
#include "stablegraph/track_a/embedding.hpp"
#include "stablegraph/track_a/graph_database.hpp"

namespace stablegraph::track_a {

// One accepted frontier node: exactly one canonical graph-
// isomorphism class, with its complete, deduplicated embedding set and
// derived Extent/support — the "canonical representative for
// frontier node" requirement.
struct TrackAFrontierNode {
    CanonicalizeResult canon;           // canonical_graph is the representative topology
    EmbeddingStore embeddings;  // compact storage, exact mappings;  // complete, exact-duplicate-free; automorphism-related mappings retained
    stablegraph::core::Extent extent = stablegraph::core::Extent::CreateEmpty(0);  // reuses the core Extent type; overwritten before use
    std::uint64_t support = 0;
};

// Builds all root frontier nodes (one per distinct vertex label present
// in the scientific view), applying MinSupport. Roots failing
// MinSupport are NOT included in the returned list.
// `cache`: routes every Canonicalize() call through the caller-owned
// CanonicalizationCache (performance optimization only — see
// canonicalization_cache.hpp; a cache miss calls the unmodified
// Canonicalize() exactly as before, so this changes no decision).
std::vector<TrackAFrontierNode> BuildRoots(const GraphDatabaseView& view, std::uint64_t min_support,
                                            CanonicalizationCache& cache);

// Generates ALL legal one-step raw extensions (VertexExtension and
// EdgeClosing) from EVERY retained embedding of `parent`, against the
// host graphs in `view`. Honors max_graph_size (-1 = unbounded) by
// skipping VertexExtension generation once parent's vertex count has
// already reached the cap; EdgeClosing is never blocked by the cap.
struct RawChildOccurrence {
    Graph raw_topology;
    Embedding raw_embedding;
};
std::vector<RawChildOccurrence> GenerateRawExtensions(const TrackAFrontierNode& parent,
                                                       const GraphDatabaseView& view,
                                                       std::int64_t max_graph_size);

// Full canonical-child accumulation for one expanded parent: generates
// all raw extensions, applies the forward-acceptance rule
// (canonical_form(R(C_raw)) == canonical_form(parent)), groups accepted
// occurrences by the CHILD's own canonical_form, unions embeddings
// (translated into canonical-position numbering) per group, removes
// exact duplicates only, applies MinSupport, and returns exactly one
// TrackAFrontierNode per surviving canonical child class — never a
// partial/mutated-after-emission node.
std::vector<TrackAFrontierNode> AccumulateChildren(const TrackAFrontierNode& parent,
                                                    const GraphDatabaseView& view,
                                                    std::uint64_t min_support,
                                                    std::int64_t max_graph_size,
                                                    CanonicalizationCache& cache);

// The set of edge types (smaller endpoint label,
// larger endpoint label, edge label) whose support over the scientific graphs reaches
// min_support. Computed once per enumeration and passed to AccumulateChildren.
// Counters incremented by AccumulateChildren; counting only,
// no effect on any computation.
struct ExpansionCounters {
    std::uint64_t expansions = 0;                 // AccumulateChildren calls
    std::uint64_t raw_extensions = 0;             // raw extension occurrences kept after the edge-type filter
    std::uint64_t raw_extensions_edge_filtered = 0; // raw extension occurrences removed by the edge-type filter
    std::uint64_t descriptors = 0;                // distinct extension descriptors
    std::uint64_t descriptors_pruned_before_canon = 0; // descriptors in buckets below min_support
    std::uint64_t parent_tests = 0;               // canonical-parent computations performed
    std::uint64_t children_frequent = 0;          // accepted children reaching min_support
    std::uint64_t occurrences_stored = 0;         // embeddings stored in those children
};
// counters are owned by the caller (the enumerator). No process-global mutable diagnostic state exists.

using FrequentEdgeTypes = std::set<std::tuple<LabelId, LabelId, LabelId>>;
FrequentEdgeTypes ComputeFrequentEdgeTypes(const GraphDatabaseView& view, std::uint64_t min_support);
std::vector<TrackAFrontierNode> AccumulateChildren(const TrackAFrontierNode& parent,
                                                    const GraphDatabaseView& view,
                                                    std::uint64_t min_support,
                                                    std::int64_t max_graph_size,
                                                    CanonicalizationCache& cache,
                                                    const FrequentEdgeTypes* frequent_edge_types,
                                                    ExpansionCounters* counters);

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_FRONTIER_HPP_
