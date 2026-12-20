// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see track_a_enumerator.hpp for the contract this
// implements, written from the enumerator specification.

#include "stablegraph/track_a/track_a_enumerator.hpp"

#include <algorithm>

namespace stablegraph::track_a {

using stablegraph::core::PatternHandle;
using stablegraph::core::PatternReport;
using stablegraph::core::UsageDecision;

TrackAEnumerator::TrackAEnumerator(const GraphDatabaseView& view,
                                    std::uint64_t min_support,
                                    std::int64_t max_graph_size)
    : view_(view), min_support_(min_support), max_graph_size_(max_graph_size) {}

void TrackAEnumerator::Init() {
    // No stale state may leak into this run: fully reset.
    worklist_.clear();
    cursor_ = 0;
    has_pending_ = false;
    pending_index_ = 0;
    closed_ = false;
    canon_cache_.Reset();  // per-search lifetime: never leaks across Init() calls

    frequent_edge_types_ = ComputeFrequentEdgeTypes(view_, min_support_);  // edge types reaching min_support
    counters_ = ExpansionCounters{};  // run-scoped diagnostics
    std::vector<TrackAFrontierNode> roots = BuildRoots(view_, min_support_, canon_cache_);
    // Deterministic root order (by canonical form) — BuildRoots already
    // iterates labels via std::set (ascending), so this is already
    // deterministic; sort defensively/explicitly for clarity.
    std::sort(roots.begin(), roots.end(), [](const TrackAFrontierNode& a, const TrackAFrontierNode& b) {
        if (a.canon.form.n != b.canon.form.n) return a.canon.form.n < b.canon.form.n;
        return a.canon.form.max_code < b.canon.form.max_code;
    });
    for (TrackAFrontierNode& r : roots) {
        worklist_.push_back(std::make_unique<TrackAFrontierNode>(std::move(r)));
    }

    initialized_ = true;
}

PatternReport TrackAEnumerator::Next(UsageDecision last_usage_decision) {
    if (has_pending_) {
        TrackAFrontierNode& pending = *worklist_[pending_index_];
        if (last_usage_decision == UsageDecision::Expand) {
            std::vector<TrackAFrontierNode> children =
                AccumulateChildren(pending, view_, min_support_, max_graph_size_, canon_cache_, &frequent_edge_types_, &counters_);
            for (TrackAFrontierNode& c : children) {
                worklist_.push_back(std::make_unique<TrackAFrontierNode>(std::move(c)));
            }
        }
        // Reject: generate zero descendants — simply do not expand.
        has_pending_ = false;
    }

    if (cursor_ >= worklist_.size()) {
        PatternReport r;
        r.end_of_stream = true;
        return r;
    }

    // With single-vertex exclusion, single-vertex graphs are
    // expanded (so larger graphs grow exactly as before) but not reported.
    while (!report_single_vertex_ && cursor_ < worklist_.size() &&
           worklist_[cursor_]->canon.canonical_graph.VertexLabels().size() == 1) {
        TrackAFrontierNode& silent = *worklist_[cursor_++];
        std::vector<TrackAFrontierNode> children =
            AccumulateChildren(silent, view_, min_support_, max_graph_size_, canon_cache_, &frequent_edge_types_, &counters_);
        for (TrackAFrontierNode& c : children) {
            worklist_.push_back(std::make_unique<TrackAFrontierNode>(std::move(c)));
        }
    }
    if (cursor_ >= worklist_.size()) {
        PatternReport r;
        r.end_of_stream = true;
        return r;
    }
    const std::size_t idx = cursor_++;
    has_pending_ = true;
    pending_index_ = idx;

    PatternReport r;
    r.end_of_stream = false;
    r.extent = worklist_[idx]->extent;
    r.handle = PatternHandle(static_cast<std::uint64_t>(idx));
    return r;
}

void TrackAEnumerator::Materialize(const PatternHandle& handle) {
    // Exposes the canonical pattern for the given opaque
    // handle — for later export/debugging use only, per the
    // Enumerator contract. Introduces no new scientific identity
    // through the handle value itself (it is a plain worklist index,
    // never read or compared by SearchDriver or any other caller).
    const std::uint64_t token = handle.OpaqueTokenForEnumeratorUseOnly();
    (void)worklist_.at(static_cast<std::size_t>(token));  // validates the handle; fail-closed via .at() if invalid
}

void TrackAEnumerator::Close() {
    // Safe and deterministic; no stale state leaks into a subsequent
    // Init() (Init() itself fully resets on entry, matching the
    // Enumerator lifecycle contract).
    closed_ = true;
}

}  // namespace stablegraph::track_a
