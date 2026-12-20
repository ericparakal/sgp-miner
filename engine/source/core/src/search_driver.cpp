// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// See search_driver.hpp for the contract, the documented
// specified ordering, the IInterestMeasure dependency and the RAII
// Close() cleanup this implements.
//
//

#include "stablegraph/core/search_driver.hpp"

#include <algorithm>
#include <exception>

namespace stablegraph::core {

namespace {

// RAII guard ensuring Close() is called exactly once on every exit path
// after a successful Init() — see search_driver.hpp's fail-closed
// cleanup note for the exact swallow-during-unwind semantics.
class CloseGuard {
public:
    explicit CloseGuard(IEnumerator& enumerator)
        : enumerator_(enumerator), uncaught_at_construction_(std::uncaught_exceptions()) {}

    ~CloseGuard() {
        if (closed_) return;
        closed_ = true;
        const bool unwinding = std::uncaught_exceptions() > uncaught_at_construction_;
        if (unwinding) {
            // An original scientific exception is already propagating.
            // A secondary failure from Close() itself must never replace
            // that exception or terminate the program (which throwing
            // out of a destructor during unwinding would do) — swallow
            // it here. This does NOT convert the failed run into a
            // success: the original exception still propagates normally
            // once this destructor returns.
            try {
                enumerator_.Close();
            } catch (...) {
                // Intentionally swallowed — see comment above.
            }
        } else {
            // Normal completion: a Close() failure here is the only
            // error present and must propagate normally.
            enumerator_.Close();
        }
    }

    CloseGuard(const CloseGuard&) = delete;
    CloseGuard& operator=(const CloseGuard&) = delete;

private:
    IEnumerator& enumerator_;
    int uncaught_at_construction_;
    bool closed_ = false;
};

}  // namespace

SearchDriver::SearchDriver(PatternCache& cache,
                            IEnumerator& enumerator,
                            IInterestMeasure& measure,
                            std::uint64_t universe,
                            std::uint64_t hard_threshold,
                            AdaptiveThresholdPolicy* adaptive_policy)
    : cache_(cache),
      enumerator_(enumerator),
      measure_(measure),
      universe_(universe),
      hard_threshold_(hard_threshold),
      adaptive_policy_(adaptive_policy) {}

void SearchDriver::Run() {
    enumerator_.Init();

    // Close() is now guaranteed exactly once from here on, on every exit
    // path (normal return or any exception) — see CloseGuard above. If
    // Init() itself throws, no session was established and this guard
    // is never constructed, so Close() is correctly never called for
    // that case, per the interface's own contract.
    CloseGuard close_guard(enumerator_);

    // Zero projection: Extent = full scientific universe; initial
    // measure value = N (the "zero projection" rule —
    // measure-specific to whichever InterestMeasure is configured, not
    // a generic SearchDriver constant).
    PatternCache::Record& top = cache_.GetOrInsert(Extent::CreateFull(universe_), universe_);
    live_.clear();
    live_.push_back(&top);

    // First-call convention: Expand (as specified — the usefulness
    // flag starts true).
    UsageDecision last_decision = UsageDecision::Expand;
    bool any_report = false;

    while (true) {
        PatternReport report = enumerator_.Next(last_decision);
        if (report.end_of_stream) {
            break;
        }
        any_report = true;

        // Snapshot the live population BEFORE this step's processing.
        // Candidates admitted during this step are collected separately
        // (newly_admitted) and never processed as parents against this
        // same report — as the specified ordering requires.
        const std::vector<PatternCache::Record*> live_snapshot = live_;

        bool useful_this_step = false;
        std::vector<PatternCache::Record*> newly_admitted;

        for (PatternCache::Record* parent : live_snapshot) {
            InterestOutcome outcome = measure_.Process(cache_, *parent, report.extent, hard_threshold_);

            // Useful = no-op match OR a genuinely admitted new child —
            // set here, BEFORE any pruning check, so a pattern that was
            // useful but later pruned still counts toward this step's
            // Expand decision (usefulness is set in the per-pattern step
            // itself, before the separate, later
            // pruning check).
            if (outcome.no_op_match || outcome.candidate_admitted) {
                useful_this_step = true;
            }
            if (outcome.candidate_admitted && outcome.candidate_record != nullptr) {
                newly_admitted.push_back(outcome.candidate_record);
            }
        }

        // HardThresholdPruner applied unconditionally
        // 10) to the FULL population for this step: the pre-existing
        // survivors AND this step's new admissions alike (see the
        // header comment for why new admissions must be included too).
        // Single pass, not interleaved per-pattern — a documented,
        // bounded implementation choice: scientifically equivalent,
        // since no pattern's measure value in this step depends on
        // another live pattern's pruning outcome, and this avoids
        // iterator-invalidation risk entirely.
        std::vector<PatternCache::Record*> candidates_for_pruning = live_snapshot;
        for (PatternCache::Record* r : newly_admitted) {
            if (std::find(candidates_for_pruning.begin(), candidates_for_pruning.end(), r) ==
                candidates_for_pruning.end()) {
                candidates_for_pruning.push_back(r);
            }
        }
        std::vector<PatternCache::Record*> survivors;
        survivors.reserve(candidates_for_pruning.size());
        for (PatternCache::Record* p : candidates_for_pruning) {
            if (HardThresholdPruner::Accepts(p->delta, hard_threshold_)) {
                survivors.push_back(p);
            }
        }
        live_ = std::move(survivors);

        // AdaptiveThresholdPolicy, only if configured. Throws
        // AdaptiveThresholdTieUnresolvedError on a real unresolved
        // boundary tie — propagated here, not caught: fail closed, no
        // invented tie-break, exactly per the tested
        // fail-closed behavior. (Close() still fires exactly once via
        // CloseGuard as this exception unwinds through Run().)
        if (adaptive_policy_ != nullptr) {
            std::vector<std::uint64_t> deltas;
            deltas.reserve(live_.size());
            for (PatternCache::Record* p : live_) {
                deltas.push_back(p->delta);
            }
            const std::uint64_t previous_threshold = hard_threshold_;
            hard_threshold_ = adaptive_policy_->MaybeRaise(deltas);
            // A raised threshold takes effect in
            // the same step; records below it are evicted now, not at the next step.
            if (hard_threshold_ != previous_threshold) {
                std::vector<PatternCache::Record*> kept;
                kept.reserve(live_.size());
                for (PatternCache::Record* p : live_) {
                    if (HardThresholdPruner::Accepts(p->delta, hard_threshold_)) kept.push_back(p);
                }
                live_ = std::move(kept);
            }
        }

        // Decision computed AFTER this step's full work completes;
        // applied to the NEXT Enumerator.Next() call, never this one
        // (the decision-timing rule).
        last_decision = useful_this_step ? UsageDecision::Expand : UsageDecision::Reject;
    }

    // No report at all: the pruning step above never ran, so the top
    // pattern gets the same HardThresholdPruner test here (the requested
    // threshold applies whether or not the enumerator reported anything).
    if (!any_report) {
        std::vector<PatternCache::Record*> kept;
        for (PatternCache::Record* p : live_) {
            if (HardThresholdPruner::Accepts(p->delta, hard_threshold_)) kept.push_back(p);
        }
        live_ = std::move(kept);
    }

    // Normal completion: CloseGuard's destructor calls Close() exactly
    // once as Run() returns.
}

}  // namespace stablegraph::core
