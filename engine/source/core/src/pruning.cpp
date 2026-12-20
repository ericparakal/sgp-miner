// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see pruning.hpp for the contract this implements.
// Written from the pruning specification.

#include "stablegraph/core/pruning.hpp"

#include <algorithm>
#include <sstream>

namespace stablegraph::core {

std::uint64_t AdaptiveThresholdPolicy::MaybeRaise(const std::vector<std::uint64_t>& live_deltas) {
    // Only currently-eligible deltas (>= threshold_) count toward the
    // population this policy manages.
    std::vector<std::uint64_t> eligible;
    eligible.reserve(live_deltas.size());
    for (std::uint64_t d : live_deltas) {
        if (d >= threshold_) eligible.push_back(d);
    }

    if (eligible.size() <= max_population_) {
        // No raise needed.
        return threshold_;
    }

    // Sort descending; the boundary sits between rank (max_population_-1)
    // (0-indexed) — the last one kept — and rank max_population_ — the
    // first one cut.
    std::sort(eligible.begin(), eligible.end(), std::greater<std::uint64_t>());

    const std::uint64_t boundary_kept = eligible[max_population_ - 1];
    const std::uint64_t boundary_cut = eligible[max_population_];

    if (boundary_kept == boundary_cut && tie_rule_ == TieRule::kFailClosed) {
        // Raising the threshold here would require
        // deciding which of several equal-delta records at the exact
        // cut point survive and which do not — no rule for this exists
        // in the design. Fail closed rather than invent
        // one.
        std::ostringstream oss;
        oss << "AdaptiveThresholdPolicy::MaybeRaise: AdaptiveThreshold "
            << "boundary-tie behavior is not defined. Raising the threshold from "
            << threshold_ << " would require breaking a tie among "
            << "records sharing delta=" << boundary_kept
            << " exactly at the population cut boundary (max_population="
            << max_population_ << "). This case is not supported; the run "
            << "stops rather than choose a tie rule.";
        throw AdaptiveThresholdTieUnresolvedError(oss.str());
    }

    // No tie: boundary_kept > boundary_cut strictly, so
    // new_threshold = boundary_cut + 1 satisfies
    // boundary_cut < new_threshold <= boundary_kept, keeping exactly
    // the top max_population_ eligible records and no more.
    const std::uint64_t new_threshold = boundary_cut + 1;

    // Monotonicity, proven by construction: boundary_cut is itself one
    // of the eligible values, hence boundary_cut >= threshold_, so
    // new_threshold = boundary_cut + 1 > threshold_ whenever a raise
    // occurs at all. threshold_ is never lowered.
    threshold_ = new_threshold;
    return threshold_;
}

}  // namespace stablegraph::core
