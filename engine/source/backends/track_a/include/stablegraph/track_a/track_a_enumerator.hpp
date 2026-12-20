// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — TrackAEnumerator.
//
// Production implementation of the
// IEnumerator contract, with genuine pre-descent branch
// rejection: SupportsBranchRejection() == true.
//
// Fixed sequencing: a fully-accumulated child
// (complete topology, complete embeddings, final Extent/support) is
// emitted through Next(); the decision for that emitted node arrives on
// the NEXT Next() call, BEFORE any further emission; Expand causes that
// node's children to be accumulated and appended to the explicit,
// heap-owned worklist; Reject causes zero descendants. The worklist is
// processed front-to-back (a documented, deterministic BFS-style
// implementation choice — the specification does not fix one exact incidental
// worklist order); new children are appended in a deterministic order
// (ascending canonical form), never unordered-container order.
//
// This does NOT implement the SearchDriver/Delta integration
// (in core/) — it is driven directly by a test harness supplying scripted
// Expand/Reject decisions, or by SearchDriver in production.

#ifndef STABLEGRAPH_TRACK_A_TRACK_A_ENUMERATOR_HPP_
#define STABLEGRAPH_TRACK_A_TRACK_A_ENUMERATOR_HPP_

#include <cstdint>
#include <deque>
#include <memory>

#include "stablegraph/core/enumerator.hpp"
#include "stablegraph/track_a/canonicalization_cache.hpp"
#include "stablegraph/track_a/frontier.hpp"
#include "stablegraph/track_a/graph_database.hpp"

namespace stablegraph::track_a {

class TrackAEnumerator : public stablegraph::core::IEnumerator {
public:
    TrackAEnumerator(const GraphDatabaseView& view, std::uint64_t min_support, std::int64_t max_graph_size);

    void Init() override;
    stablegraph::core::PatternReport Next(stablegraph::core::UsageDecision last_usage_decision) override;
    void Materialize(const stablegraph::core::PatternHandle& handle) override;
    void Close() override;
    bool SupportsBranchRejection() const override { return true; }

    // Test-inspection accessors (not part of IEnumerator).
    // Single-vertex projection items. Default true: every frequent graph,
    // including single-vertex graphs, is reported (the default). false = single-vertex
    // exclusion: single-vertex graphs are still expanded but never reported.
    void SetReportSingleVertex(bool report) noexcept { report_single_vertex_ = report; }
    bool ReportsSingleVertex() const noexcept { return report_single_vertex_; }

    std::size_t WorklistSizeForTesting() const noexcept { return worklist_.size(); }
    const TrackAFrontierNode& NodeForTesting(std::size_t index) const { return *worklist_.at(index); }

    // Performance-optimization-only accessor: the per-search
    // canonicalization memoization cache's own statistics (hits,
    // misses, unique entries, approximate memory). Never read or
    // compared by SearchDriver, and never affects any scientific
    // decision — reporting/diagnostics only.
    const ExpansionCounters& Counters() const noexcept { return counters_; }
    const CanonicalizationCache& CanonicalizationCacheForTesting() const noexcept { return canon_cache_; }

private:
    const GraphDatabaseView& view_;
    std::uint64_t min_support_;
    std::int64_t max_graph_size_;
    CanonicalizationCache canon_cache_;
    FrequentEdgeTypes frequent_edge_types_;  // edge types reaching min_support
    ExpansionCounters counters_;             // run-scoped diagnostics owned by this enumerator

    // Explicit heap-owned frontier/worklist — never recursive call-
    // stack state. Stored as unique_ptr so PatternHandle tokens (plain
    // indices into a stable sequence) remain valid even as the deque
    // grows.
    std::deque<std::unique_ptr<TrackAFrontierNode>> worklist_;
    std::size_t cursor_ = 0;

    bool has_pending_ = false;
    std::size_t pending_index_ = 0;

    bool initialized_ = false;
    bool report_single_vertex_ = true;
    bool closed_ = false;
};

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_TRACK_A_ENUMERATOR_HPP_
