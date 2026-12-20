// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — canonicalization memoization cache.
//
// Performance optimization. Does NOT change the
// canonicalization algorithm: canonicalizer.hpp/.cpp are completely
// unmodified by this file. A cache miss calls the existing
// Canonicalize() exactly as before; a cache hit returns a
// stored copy of the exact result that same, unmodified function
// already produced for the same input graph. No scientific decision
// changes — only WHEN the computation happens.
//
// Motivated by profiling: almost all Canonicalize() calls repeat a
// graph structure already canonicalized earlier in the same run.
// Individual calls are cheap and lightly
// branching -- the dominant cost is redundant
// recomputation of identical work, not per-call combinatorial cost.
//
// Cache key: exact serialization of the input graph's vertex labels
// (in order) and edges (in order) -- O(V+E) to build, and an exact,
// collision-free identity of the input (not a hash used as a
// substitute for equality) -- substantially cheaper than
// canonicalization itself, which is combinatorial in the general case.
// This does not require running canonicalization, or any isomorphism
// operation, to compute.
//
// Scope: owned by exactly one TrackAEnumerator instance, constructed
// fresh per search (reset in Init()) -- never a global or static, so
// cached results can never leak between unrelated runs, tests, or
// configurations.

#ifndef STABLEGRAPH_TRACK_A_CANONICALIZATION_CACHE_HPP_
#define STABLEGRAPH_TRACK_A_CANONICALIZATION_CACHE_HPP_

#include <cstdint>
#include <string>
#include <unordered_map>

#include "stablegraph/track_a/canonicalizer.hpp"
#include "stablegraph/track_a/graph.hpp"

namespace stablegraph::track_a {

// Exact-identity cache key for a graph: vertex labels in order, then
// edges in order. O(V+E) to build. Two graphs with the same key are
// the same input in every respect Canonicalize() can observe (labels,
// vertex order, edge endpoints/labels, edge order) -- this is an exact
// identity encoding, not a hash collapsed for speed.
std::string CanonicalizationCacheKey(const Graph& g);

class CanonicalizationCache {
public:
    CanonicalizationCache() = default;
    CanonicalizationCache(const CanonicalizationCache&) = delete;
    CanonicalizationCache& operator=(const CanonicalizationCache&) = delete;

    // On a cache miss: calls the real, unmodified Canonicalize(g),
    // stores a copy of its result, and returns it. On a cache hit:
    // returns a stored copy of the result the same, unmodified
    // Canonicalize() already produced for an identical input -- never
    // a different computation, never a different decision.
    const CanonicalizeResult& GetOrCompute(const Graph& g);

    // Resets the cache to empty (also resets all statistics below).
    // Called at the start of every Init() so no result can leak
    // between separate searches sharing one TrackAEnumerator instance.
    void Reset();

    std::uint64_t TotalCalls() const noexcept { return total_calls_; }
    std::uint64_t Hits() const noexcept { return hits_; }
    std::uint64_t Misses() const noexcept { return total_calls_ - hits_; }
    std::size_t UniqueEntries() const noexcept { return entries_.size(); }

    // Approximate resident memory of the cache's own stored entries,
    // for diagnostic/reporting use only -- not exact (does not account
    // for allocator overhead, map node overhead, or string
    // small-buffer-optimization thresholds), but a reasonable order-
    // of-magnitude estimate.
    std::size_t ApproximateBytes() const noexcept;

private:
    std::unordered_map<std::string, CanonicalizeResult> entries_;
    std::uint64_t total_calls_ = 0;
    std::uint64_t hits_ = 0;
};

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_CANONICALIZATION_CACHE_HPP_
