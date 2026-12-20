// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — Canonicalizer.
//
// Implementation of the production
// canonicalizer: initial coloring by vertex label, equitable
// refinement, exhaustive individualization-refinement search (no
// pruning), leaf CODE construction, canonical form as the
// lexicographically MAXIMUM leaf CODE with ALL maximum-code leaves
// retained, and automorphism group / vertex / edge orbits derived from
// those leaves. One unified mechanism for trees, paths, cycles, and
// arbitrary connected simple labelled patterns — no separate tree/cycle
// special-casing.
//
// Written from the mathematical definition and general
// published individualization-refinement / canonical-labeling
// principles. No other
// canonicalizer implementation is used.

#ifndef STABLEGRAPH_TRACK_A_CANONICALIZER_HPP_
#define STABLEGRAPH_TRACK_A_CANONICALIZER_HPP_

#include <cstdint>
#include <vector>

#include "stablegraph/track_a/graph.hpp"

namespace stablegraph::track_a {

// A leaf labeling: position_to_vertex[i] = the ORIGINAL pattern
// VertexId placed at canonical position i by this leaf of the
// individualization-refinement search.
using Labeling = std::vector<VertexId>;

// The complete labelled-adjacency code for one leaf labeling.
// NO_EDGE (represented as -1) compares strictly below every real edge
// label (LabelId is unsigned; -1 as a signed value is always < any
// non-negative label once compared via the signed adjacency vector).
struct Code {
    std::vector<LabelId> vertex_labels;   // size n, in position order
    std::vector<std::int64_t> adjacency;  // size n*(n-1)/2, pairs (i,j), i<j, row-major; -1 = NO_EDGE

    bool operator==(const Code& other) const noexcept {
        return vertex_labels == other.vertex_labels && adjacency == other.adjacency;
    }
    // Lexicographic: vertex label sequence first, then adjacency sequence.
    bool operator<(const Code& other) const noexcept {
        if (vertex_labels != other.vertex_labels) return vertex_labels < other.vertex_labels;
        return adjacency < other.adjacency;
    }
};

struct CanonicalForm {
    std::uint32_t n = 0;
    Code max_code;

    bool operator==(const CanonicalForm& other) const noexcept {
        return n == other.n && max_code == other.max_code;
    }
};

struct CanonicalizeResult {
    CanonicalForm form;
    // ALL leaf labelings achieving the maximum code — never just the
    // first one found.
    std::vector<Labeling> max_labelings;
    // The canonical representative topology, built from (any) one of
    // max_labelings — since every max-code leaf produces, by
    // construction, the byte-identical Graph (same vertex-label
    // sequence, same edge set), the specific choice among
    // max_labelings is immaterial.
    Graph canonical_graph;
};

// Runs the full exhaustive individualization-refinement search on `g`
// and returns the canonical form, all maximum-code leaves, and the
// canonical representative topology. No branch pruning — full unpruned
// branching, as required for correctness.
CanonicalizeResult Canonicalize(const Graph& g);

// Derives the automorphism group of a graph from its CanonicalizeResult,
// as the explicitly-closed set of permutations { L_i ∘ L_0^-1 : L_i in
// max_labelings }, closed under composition/inverse (computed
// explicitly, not merely assumed already closed).
// Each permutation is represented as sigma[v] = image of vertex v.
std::vector<std::vector<VertexId>> AutomorphismGroup(const CanonicalizeResult& result);

// Vertex orbit partition under the given automorphism group: orbit_of[v]
// is the smallest vertex id in v's orbit (a canonical orbit representative).
std::vector<VertexId> VertexOrbits(std::uint32_t n, const std::vector<std::vector<VertexId>>& group);

// Edge orbit partition: returns, for each edge in `g.Edges()` (by
// index), the index of the first edge in its orbit (a canonical
// representative index). Two edges are in the same orbit iff some
// group element maps one's unordered endpoint pair (with matching
// label, guaranteed by automorphism-preservation) onto the other's.
std::vector<std::size_t> EdgeOrbits(const Graph& g, const std::vector<std::vector<VertexId>>& group);

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_CANONICALIZER_HPP_
