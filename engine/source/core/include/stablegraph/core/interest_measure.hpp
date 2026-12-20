// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — InterestMeasure port.
//
// Architectural correction. SearchDriver must depend ONLY on
// this abstract, domain/measure-neutral contract — never on a concrete
// measure implementation such as DeltaMeasure. This keeps the dependency
// direction acyclic: stablegraph-core defines this port; a concrete
// measure (in its own separate target) implements it and depends ON
// core, never the reverse.
//
// This file contains NO measure-specific arithmetic of any kind — no
// Delta computation, no threshold comparison logic, nothing named after
// a specific measure. It only shapes the generic SEARCH-facing outcome
// SearchDriver needs to decide Expand/Reject and to drive PatternCache
// admission bookkeeping, expressed in search semantics ("was this report
// useful", "was a candidate admitted"), not measure semantics.

#ifndef STABLEGRAPH_CORE_INTEREST_MEASURE_HPP_
#define STABLEGRAPH_CORE_INTEREST_MEASURE_HPP_

#include <cstdint>

#include "stablegraph/core/extent.hpp"
#include "stablegraph/core/pattern_cache.hpp"

namespace stablegraph::core {

// Measure-neutral outcome of processing one (parent, newly-reported-
// extent) pair through whatever concrete InterestMeasure is configured.
// Field names are based on search semantics, not any specific measure's
// terminology.
struct InterestOutcome {
    // True iff the newly reported extent did not change `parent` at all
    // (a "no-op" match) — `parent` is still USEFUL for this report (per
    // the specification's Expand/Reject usefulness rule), but no new
    // candidate is constructed.
    bool no_op_match = false;

    // True iff a genuinely new candidate was constructed and admitted,
    // according to whatever admission rule the concrete measure applies.
    bool candidate_admitted = false;

    // Non-null iff candidate_admitted is true: the PatternCache record
    // for the admitted candidate.
    PatternCache::Record* candidate_record = nullptr;
};

// The core-side InterestMeasure port. A concrete implementation (e.g.
// DeltaMeasure, outside core) performs whatever measure-specific
// bookkeeping and admission logic it owns, mutating `parent` and
// `cache` as required, and reports back only the measure-neutral
// InterestOutcome shape above.
class IInterestMeasure {
public:
    virtual ~IInterestMeasure() = default;

    // `threshold` is the current pruning threshold (HardThresholdPruner/
    // AdaptiveThresholdPolicy's current value, owned and tracked by
    // SearchDriver) — passed through because a measure's own admission
    // rule may be threshold-sensitive (the specification's Mechanism 2
    // is); SearchDriver itself never interprets this value against the
    // measure's internal semantics, only passes it through opaquely.
    virtual InterestOutcome Process(PatternCache& cache,
                                     PatternCache::Record& parent,
                                     const Extent& reported_extent,
                                     std::uint64_t threshold) = 0;
};

}  // namespace stablegraph::core

#endif  // STABLEGRAPH_CORE_INTEREST_MEASURE_HPP_
