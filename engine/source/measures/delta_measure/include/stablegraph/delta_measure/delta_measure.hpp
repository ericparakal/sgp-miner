// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — DeltaMeasure.
//
// Implementation of the Δ-measure
// semantics, which have TWO distinct mechanisms
// — not the naive "minimum drop to admitted children" simplification.
// Written from the Δ-measure
// specification.
//
// Mechanism 1 (existing pattern A vs newly reported enumerator graph
// extent G): updates A's own Δ-bookkeeping UNCONDITIONALLY whenever G
// non-trivially refines A — regardless of whether any resulting
// candidate is ever admitted.
//
// Mechanism 2 (new candidate B, sibling-consistency check): a genuinely
// new candidate B (B.extent = Intersect(A.extent, G), only attempted
// when Mechanism 1 found a non-trivial reduction) must remain stable
// against every extent already in A's PRE-EXISTING children list —
// snapshotted BEFORE Mechanism 1's own append for this same G, per the
// ordering requirement — before being admitted at all.
//
// Both mechanisms are implemented together, in one function, precisely
// to make this snapshot-before-mutation ordering impossible to get
// wrong by a caller invoking two separate functions in the wrong order.

#ifndef STABLEGRAPH_DELTA_MEASURE_DELTA_MEASURE_HPP_
#define STABLEGRAPH_DELTA_MEASURE_DELTA_MEASURE_HPP_

#include <cstdint>

#include "stablegraph/core/extent.hpp"
#include "stablegraph/core/interest_measure.hpp"
#include "stablegraph/core/pattern_cache.hpp"

namespace stablegraph::delta_measure {

using stablegraph::core::Extent;
using stablegraph::core::PatternCache;

struct PreimageResult {
    // Mechanism 1's extDiff = |A.extent| - |Intersect(A.extent, G)|.
    // 0 if G did not refine A at all (Mechanism 1 then made no change
    // to A's delta/children — see ext_diff_1_was_zero below).
    std::uint64_t ext_diff_1 = 0;

    // True iff ext_diff_1 == 0, i.e. G did not refine A at all. When
    // true, Mechanism 2 is never attempted (candidate_attempted is
    // false) and A's delta/children are provably unchanged by this
    // call.
    bool ext_diff_1_was_zero = false;

    // True iff ext_diff_1 > 0, i.e. Mechanism 2 was attempted for a
    // candidate B with B.extent = Intersect(A.extent, G).
    bool candidate_attempted = false;

    // True iff B survived every sibling-consistency check and was
    // admitted into `cache`. False if B was rejected (sibling check
    // failed) or if candidate_attempted is false.
    bool candidate_admitted = false;

    // Non-null iff candidate_admitted is true: the PatternCache record
    // for B (freshly inserted, or the existing record if B's extent
    // coalesced with an already-known equal extent elsewhere in the
    // cache).
    PatternCache::Record* candidate_record = nullptr;
};

// Applies BOTH mechanisms, in the required order, for one (parent, g)
// pair:
//
//   1. Mechanism 1 against `parent` (mutates parent.delta / parent.children
//      iff ext_diff_1 > 0 — NEVER when ext_diff_1 == 0).
//   2. If ext_diff_1 > 0: Mechanism 2 attempts to admit candidate B
//      into `cache`, checking B against parent's children list AS IT
//      EXISTED BEFORE step 1's own append for this same g (snapshotted
//      first, per the ordering requirement) — never against a
//      list that already includes this call's own contribution.
//
// `threshold` is the current Δ-threshold (HardThresholdPruner's
// value) — Mechanism 2 rejects B if ANY prior-sibling check yields
// extDiff2 < threshold, or extDiff2 == 0 (B contained in that prior
// sibling's extent); i.e. it rejects when extDiff2 < max(threshold, 1).
// For threshold >= 1 this is extDiff2 < threshold (strict;
// extDiff2 == threshold is NOT a rejection); at threshold 0 only
// extDiff2 == 0 is a rejection.
//
// All arithmetic is exact, non-negative integer arithmetic (Extent
// cardinalities are unsigned by construction, and Intersect(X, Y) is
// always a subset of X, so |X| - |Intersect(X,Y)| never underflows).
PreimageResult ProcessPreimage(PatternCache& cache,
                                PatternCache::Record& parent,
                                const Extent& g,
                                std::uint64_t threshold);

// Adapts ProcessPreimage to the core-side IInterestMeasure port
// (core/interest_measure.hpp), so that
// stablegraph-core does not depend on this module (see
// search_driver.hpp's dependency note). This is a thin
// wrapper only: it introduces no new scientific behavior, calls
// ProcessPreimage exactly as before, and simply translates
// PreimageResult's Delta-specific field names into InterestOutcome's
// measure-neutral ones (no_op_match <- ext_diff_1_was_zero;
// candidate_admitted / candidate_record passed through unchanged).
class DeltaInterestMeasure : public stablegraph::core::IInterestMeasure {
public:
    stablegraph::core::InterestOutcome Process(PatternCache& cache,
                                                PatternCache::Record& parent,
                                                const Extent& reported_extent,
                                                std::uint64_t threshold) override;
};

}  // namespace stablegraph::delta_measure

#endif  // STABLEGRAPH_DELTA_MEASURE_DELTA_MEASURE_HPP_
