// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — Brute-force differential oracle (TEST-ONLY).
//
// Independent of the production canonical-construction
// traversal: isomorphism is decided here by trying ALL vertex
// permutations directly (correct but exponential — fine only for the
// tiny fixtures this oracle targets), not by individualization-
// refinement. Purpose is correctness comparison, never production use.

#ifndef STABLEGRAPH_TRACK_A_BRUTE_FORCE_ORACLE_HPP_
#define STABLEGRAPH_TRACK_A_BRUTE_FORCE_ORACLE_HPP_

#include <cstdint>
#include <vector>

#include "stablegraph/track_a/embedding.hpp"
#include "stablegraph/track_a/graph_database.hpp"

namespace stablegraph::track_a::bruteforce {

struct BruteForceClass {
    Graph representative;               // one concrete representative topology (numbering is incidental, NOT canonical)
    std::vector<Embedding> embeddings;   // ALL distinct injective embeddings across the scientific view, up to MaxVertices bound
    std::uint64_t support = 0;
};

// True iff `a` and `b` are isomorphic (as labelled graphs), checked by
// exhaustive permutation search — independent of the production
// canonicalizer entirely.
bool AreIsomorphic(const Graph& a, const Graph& b);

// Exhaustively enumerates all distinct connected induced subgraphs of
// `view`'s scientific graphs with vertex count in [1, max_vertices],
// groups them into isomorphism classes via AreIsomorphic, and derives
// each class's complete embedding set / Extent / support, applying
// min_support. This is the independent ground truth the enumeration backend is
// compared against — never itself built from the enumeration backend's own traversal.
std::vector<BruteForceClass> EnumerateGroundTruth(const GraphDatabaseView& view,
                                                   std::uint32_t max_vertices,
                                                   std::uint64_t min_support);

}  // namespace stablegraph::track_a::bruteforce

#endif  // STABLEGRAPH_TRACK_A_BRUTE_FORCE_ORACLE_HPP_
