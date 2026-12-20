// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — SearchDriver.
//
// Written from the specification of the projection-loop
// ordering (the all-objects-addition driver loop and the
// preimage/next-projection pair of each step).
//
//
//
// SearchDriver is the domain-neutral outer control loop. It knows only
// the abstract Enumerator, PatternCache, the core InterestMeasure port
// (interest_measure.hpp), and pruning-policy contracts — it never
// inspects graph topology, PatternHandle content, backend-specific
// state, or canonical forms, and never names or
// depends on any concrete measure implementation such as DeltaMeasure.
//
// Dependency structure: SearchDriver depends
// only on the core-side IInterestMeasure port (interest_measure.hpp). The concrete DeltaMeasure
// implementation (measures/delta_measure/) implements this port from
// its own separate target, which depends on core — never the reverse.
// The scientific
// behavior (Mechanism 1, Mechanism 2, addChild/subsumption, equal-Extent
// first-arrival-wins, integer Δ semantics) is independent of this structure.
//
// Projection-loop ordering (as specified):
//   - The live PatternCache population is snapshotted BEFORE each
//     projection step's per-pattern processing. Candidates admitted
//     DURING a step are collected separately and only become part of
//     the live population AFTER that step's full snapshot has been
//     processed — never processed as a parent within the same report
//     (the list of new admissions is kept separate from the
//     live list and merged only after the full
//     inner loop over the pre-existing live set completes).
//   - "Useful" (Expand) is per-pattern: a no-op match OR the candidate
//     was genuinely admitted — set BEFORE any hard-threshold pruning of
//     that pattern is evaluated, so a pattern that was useful but is
//     then pruned still counts toward this step's Expand decision
//     (usefulness is set in the per-pattern step itself;
//     pruning is a separate, later check).
//   - First-call convention: Expand (the usefulness flag
//     starts true).
//
// One bounded, documented implementation choice not fully fixed by
// the specification: HardThresholdPruner is applied to the
// FULL population for this step (pre-existing survivors AND this
// step's new admissions alike) as a single pass after the full
// per-pattern loop, rather than interleaved per-pattern within the
// loop. Applying it to new
// admissions too matters: a vacuously-admitted candidate (no prior
// siblings to compare against) can have any measure value, since
// Mechanism 2's own threshold rejection only fires when a sibling
// exists to compare against. This is scientifically equivalent to any
// per-pattern-interleaved alternative (no pattern's measure value in
// this step depends on another live pattern's pruning outcome) and
// avoids iterator-invalidation risk; covered by regression tests.
//
// Fail-closed cleanup:
// Close() is called exactly once via an RAII scope guard covering
// every exit path after a successful Init() — normal completion AND
// every exception path (EnumeratorError, UniverseMismatchError,
// AdaptiveThresholdTieUnresolvedError, or any other). The original
// scientific exception always continues propagating; a secondary
// failure from Close() itself during exception unwinding is swallowed
// (never allowed to replace the original exception or terminate the
// program), while a Close() failure during NORMAL completion still
// propagates normally, since it is then the only error present.

#ifndef STABLEGRAPH_CORE_SEARCH_DRIVER_HPP_
#define STABLEGRAPH_CORE_SEARCH_DRIVER_HPP_

#include <cstdint>
#include <vector>

#include "stablegraph/core/enumerator.hpp"
#include "stablegraph/core/interest_measure.hpp"
#include "stablegraph/core/pattern_cache.hpp"
#include "stablegraph/core/pruning.hpp"

namespace stablegraph::core {

class SearchDriver {
public:
    // universe: the scientific universe size N (zero-projection Extent
    // is Extent::CreateFull(universe); initial measure value = N, per
    // the configured InterestMeasure's own measure-specific rule;
    // SearchDriver does not hard-wire this to any
    // specific measure's semantics; it only constructs the zero-
    // projection record with delta == universe via PatternCache's own
    // generic API, matching whatever the configured measure expects for
    // its own top-pattern convention).
    //
    // measure: the InterestMeasure implementation to use (e.g. a
    // DeltaMeasure-backed adapter). SearchDriver does not own this
    // reference and never inspects its concrete type.
    //
    // adaptive_policy: optional (nullptr means "not configured";
    // AdaptiveThresholdPolicy is applied only if
    // configured). SearchDriver does not own this pointer.
    SearchDriver(PatternCache& cache,
                 IEnumerator& enumerator,
                 IInterestMeasure& measure,
                 std::uint64_t universe,
                 std::uint64_t hard_threshold,
                 AdaptiveThresholdPolicy* adaptive_policy = nullptr);

    // Runs the full projection loop to completion (Enumerator
    // end-of-stream). Throws (propagates, fail-closed) on any
    // EnumeratorError, UniverseMismatchError, or
    // AdaptiveThresholdTieUnresolvedError encountered — never catches
    // and continues, never returns a partial result as if valid.
    // Close() is called exactly once on every exit path after a
    // successful Init() — see the fail-closed cleanup note above.
    void Run();

    // Bounded diagnostic accessor: the live PatternCache population
    // at the moment Run() returned (or as far as it got, if an
    // exception is later thrown mid-run and the caller inspects state
    // via a debugger/test — not a substitute for a successful Run()).
    // This is explicitly NOT a Result and performs
    // NO partial-order reconstruction — both are out of
    // the scope of this component.
    const std::vector<PatternCache::Record*>& LiveRecordsSnapshot() const noexcept { return live_; }

    std::uint64_t CurrentHardThreshold() const noexcept { return hard_threshold_; }

private:
    PatternCache& cache_;
    IEnumerator& enumerator_;
    IInterestMeasure& measure_;
    std::uint64_t universe_;
    std::uint64_t hard_threshold_;
    AdaptiveThresholdPolicy* adaptive_policy_;
    std::vector<PatternCache::Record*> live_;
};

}  // namespace stablegraph::core

#endif  // STABLEGRAPH_CORE_SEARCH_DRIVER_HPP_
