// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — Pruning policies: HardThresholdPruner and
// AdaptiveThresholdPolicy.
//
// Implementation of the pruning contract of the specification.
// Written from that specification.
//
//
// The AdaptiveThreshold boundary-tie behaviour is deliberately left open.
// AdaptiveThresholdPolicy implements ONLY the unambiguous raising
// mechanism; when raising would require breaking a tie among
// equal-delta records at the raising boundary, it throws
// AdaptiveThresholdTieUnresolvedError rather than inventing a
// secondary rule — see the class comment below for the exact list of
// criteria this deliberately never uses to break such a tie.

#ifndef STABLEGRAPH_CORE_PRUNING_HPP_
#define STABLEGRAPH_CORE_PRUNING_HPP_

#include <cstdint>
#include <stdexcept>
#include <string>
#include <vector>

namespace stablegraph::core {

// HardThresholdPruner: exact, integer, unconditional threshold check.
// No hidden secondary criteria, no floating-point conversion.
class HardThresholdPruner {
public:
    // True iff delta >= threshold (eligible under this policy alone).
    // False iff delta < threshold (reject).
    static bool Accepts(std::uint64_t delta, std::uint64_t threshold) noexcept {
        return delta >= threshold;
    }
};

// Thrown by AdaptiveThresholdPolicy::MaybeRaise when determining the
// new threshold would require breaking a tie among equal-delta
// records exactly at the raising boundary — the design leaves this
// unresolved, and no secondary rule may be invented to resolve it.
//
// In particular, this implementation NEVER breaks such a tie using:
// Extent hash, insertion order, memory address, PatternHandle,
// lexical serialization, random order, container iteration order,
// topology, or any other criterion not already fixed by the
// design. If a real boundary tie is ever encountered, this
// exception is the only defined outcome; no tie rule for this case is
// defined.
class AdaptiveThresholdTieUnresolvedError : public std::runtime_error {
public:
    explicit AdaptiveThresholdTieUnresolvedError(const std::string& what)
        : std::runtime_error(what) {}
};

// Tie rule at the adaptive cut. The default
// keeps the original behaviour (fail closed). kEvictAllTied evicts every pattern whose
// delta equals the cut value, so at most max_population patterns remain.
enum class TieRule { kFailClosed, kEvictAllTied };

class AdaptiveThresholdPolicy {
public:
    AdaptiveThresholdPolicy(std::uint64_t initial_threshold, std::uint64_t max_population,
                            TieRule tie_rule = TieRule::kFailClosed)
        : threshold_(initial_threshold), max_population_(max_population), tie_rule_(tie_rule) {
        // MaybeRaise reads the last kept rank, max_population_ - 1, so a population of zero has no such rank.
        if (max_population_ == 0) throw std::invalid_argument("AdaptiveThresholdPolicy: max_population must be positive");
    }
    TieRule GetTieRule() const noexcept { return tie_rule_; }

    std::uint64_t CurrentThreshold() const noexcept { return threshold_; }
    std::uint64_t MaxPopulation() const noexcept { return max_population_; }

    // Given the current set of live delta values (e.g. gathered from
    // PatternCache records currently eligible under the existing
    // threshold_), determines whether the threshold must be raised to
    // bring the surviving population within max_population_, and if
    // so, raises it and returns the new (raised) threshold. Never
    // lowers threshold_ (monotonic by construction — the computed new
    // threshold is always strictly greater than the previous one
    // whenever a raise occurs at all).
    //
    // `live_deltas` need not be pre-filtered to >= threshold_; values
    // already below threshold_ are ignored (they are not part of the
    // "eligible" population this policy manages).
    //
    // Throws AdaptiveThresholdTieUnresolvedError if raising would
    // require distinguishing between two-or-more records that share
    // the exact delta value at the cut boundary — see the class
    // comment on AdaptiveThresholdTieUnresolvedError.
    std::uint64_t MaybeRaise(const std::vector<std::uint64_t>& live_deltas);

private:
    std::uint64_t threshold_;
    std::uint64_t max_population_;
    TieRule tie_rule_ = TieRule::kFailClosed;
};

}  // namespace stablegraph::core

#endif  // STABLEGRAPH_CORE_PRUNING_HPP_
