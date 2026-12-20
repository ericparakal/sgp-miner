// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — test suite: SearchDriver with a mock
// Enumerator. Self-contained assertions; no external test framework.

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <exception>
#include <string>
#include <vector>

#include "mock_enumerator.hpp"
#include "stablegraph/core/extent.hpp"
#include "stablegraph/core/extent_algebra.hpp"
#include "stablegraph/core/interest_measure.hpp"
#include "stablegraph/core/pattern_cache.hpp"
#include "stablegraph/core/pruning.hpp"
#include "stablegraph/core/search_driver.hpp"
#include "stablegraph/delta_measure/delta_measure.hpp"

using stablegraph::core::AdaptiveThresholdPolicy;
using stablegraph::core::EnumeratorError;
using stablegraph::core::Extent;
using stablegraph::core::ExtentAlgebra;
using stablegraph::core::HardThresholdPruner;
using stablegraph::core::IInterestMeasure;
using stablegraph::core::InterestOutcome;
using stablegraph::core::PatternCache;
using stablegraph::core::SearchDriver;
using stablegraph::delta_measure::DeltaInterestMeasure;

// =======================================================================
// Test-only mock InterestMeasure: proves SearchDriver genuinely
// depends on the abstract
// IInterestMeasure port, not on any concrete measure — SearchDriver
// compiles and runs correctly against THIS mock with zero knowledge
// that DeltaMeasure exists.
// =======================================================================
namespace {

class MockInterestMeasure : public IInterestMeasure {
public:
    explicit MockInterestMeasure(std::vector<InterestOutcome> scripted_outcomes)
        : scripted_outcomes_(std::move(scripted_outcomes)) {}

    InterestOutcome Process(PatternCache& /*cache*/,
                             PatternCache::Record& /*parent*/,
                             const Extent& /*reported_extent*/,
                             std::uint64_t /*threshold*/) override {
        ++process_call_count_;
        if (cursor_ >= scripted_outcomes_.size()) {
            return InterestOutcome{};  // default: not useful, nothing admitted
        }
        return scripted_outcomes_[cursor_++];
    }

    int ProcessCallCount() const noexcept { return process_call_count_; }

private:
    std::vector<InterestOutcome> scripted_outcomes_;
    std::size_t cursor_ = 0;
    int process_call_count_ = 0;
};

}  // namespace
using stablegraph::core::UniverseMismatchError;
using stablegraph::core::UsageDecision;
using stablegraph::test_support::MockEnumerator;
using stablegraph::test_support::ScriptedStep;

namespace {

int g_checks = 0;
int g_failures = 0;

void Check(bool condition, const char* description) {
    ++g_checks;
    if (!condition) {
        ++g_failures;
        std::fprintf(stderr, "FAIL: %s\n", description);
    }
}

template <typename Fn>
void ExpectThrow(Fn&& fn, const char* description) {
    ++g_checks;
    try {
        fn();
        ++g_failures;
        std::fprintf(stderr, "FAIL (no throw): %s\n", description);
    } catch (const std::exception&) {
        // expected
    }
}

Extent Members(std::uint64_t universe, std::vector<std::uint64_t> m) {
    return Extent::FromMembers(universe, std::move(m));
}

constexpr std::uint64_t kUniverse = 20;

// =======================================================================
// A. Initialization
// =======================================================================
void Test_A_Initialization() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    MockEnumerator mock({});  // empty script -> immediate end-of-stream
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();

    Check(mock.InitCallCount() == 1, "A: Init() called exactly once");
    Check(mock.CloseCallCount() == 1, "A: Close() called exactly once");

    const auto& live = driver.LiveRecordsSnapshot();
    Check(live.size() == 1, "A: exactly one live record (the top pattern) after zero-work run");
    Check(live[0]->extent.Universe() == kUniverse, "A: top pattern extent has the full universe");
    Check(live[0]->extent.Cardinality() == kUniverse, "A: top pattern extent is the FULL universe (all N ids)");
    Check(live[0]->delta == kUniverse, "A: top pattern's initial Delta == N, per DeltaMeasure's measure-specific rule");
}

// =======================================================================
// B. First Enumerator call: no decision applied to nonexistent prior pattern
// =======================================================================
void Test_B_FirstCallConvention() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0, 1, 2}), 1, std::nullopt},
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();

    Check(mock.NextCallCount() == 2, "B: Next() called twice (one report + end-of-stream)");
    Check(mock.UsageDecisionsReceived().size() == 2, "B: two usageDecision values recorded");
    Check(mock.UsageDecisionsReceived()[0] == UsageDecision::Expand,
          "B: the FIRST Next() call receives Expand by convention (no real prior decision exists)");
}

// =======================================================================
// C. Simple useful/no-op encounter -> next decision = Expand
// =======================================================================
void Test_C_NoOpUsefulEncounter() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    // A report whose extent equals the full universe: Intersect(top, G) == top exactly -> extDiff==0 (no-op useful).
    std::vector<ScriptedStep> script = {
        {Extent::CreateFull(kUniverse), 1, std::nullopt},
        {Members(kUniverse, {0}), 2, std::nullopt},  // second step just to observe the decision passed in
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();

    Check(mock.UsageDecisionsReceived()[1] == UsageDecision::Expand,
          "C: no-op extent match (extDiff==0) is useful -> next call receives Expand");
}

// =======================================================================
// D. Simple admitted-child encounter -> next decision = Expand
// =======================================================================
void Test_D_AdmittedChildEncounter() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0, 1, 2, 3, 4}), 1, std::nullopt},  // strict reduction, admitted (no prior siblings)
        {Members(kUniverse, {5}), 2, std::nullopt},
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();

    Check(mock.UsageDecisionsReceived()[1] == UsageDecision::Expand,
          "D: genuinely admitted new child is useful -> next call receives Expand");
    Check(driver.LiveRecordsSnapshot().size() >= 2, "D: the admitted child is present in the live population");
}

// =======================================================================
// E. Entirely useless encounter -> next decision = Reject
// =======================================================================
void Test_E_UselessEncounter() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    // threshold=1000 is unreachable by anything in a 20-object universe,
    // so BOTH top and its newly admitted child are pruned after step 1,
    // leaving the live population genuinely empty. Any report processed
    // against an empty live population is vacuously useless.
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0, 1}), 1, std::nullopt},   // prunes everything (threshold 1000)
        {Members(kUniverse, {2, 3}), 2, std::nullopt},   // processed against an EMPTY live population -> useless
        {Members(kUniverse, {4}), 3, std::nullopt},
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/1000);
    driver.Run();

    Check(driver.LiveRecordsSnapshot().empty(), "E: live population is empty after the first high-threshold prune");
    Check(mock.UsageDecisionsReceived()[2] == UsageDecision::Reject,
          "E: a report processed against an EMPTY live population is useless -> next call receives Reject");
}

// =======================================================================
// F. Decision timing: decision from report k passed only to Next() call k+1
// =======================================================================
void Test_F_DecisionTiming() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    std::vector<ScriptedStep> script = {
        {Extent::CreateFull(kUniverse), 1, std::nullopt},              // useful (no-op)
        {Members(kUniverse, {0, 1, 2, 3, 4}), 2, std::nullopt},        // admitted -> useful
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();

    const auto& decisions = mock.UsageDecisionsReceived();
    Check(decisions.size() == 3, "F: three Next() calls total (two reports + end-of-stream)");
    Check(decisions[0] == UsageDecision::Expand, "F: call 1 (no real prior report) receives Expand by convention");
    Check(decisions[1] == UsageDecision::Expand, "F: call 2 receives the decision computed FROM report 1 (useful->Expand)");
    Check(decisions[2] == UsageDecision::Expand, "F: call 3 (end-of-stream request) receives the decision computed FROM report 2");
}

// =======================================================================
// G. Multiple live records: useful to one, useless to others -> overall Expand
// =======================================================================
void Test_G_MultipleLiveRecordsMixedUsefulness() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    // Two independent top-level-like live patterns via two disjoint
    // early reductions, both admitted (vacuous sibling checks against
    // an empty top.children each time is not directly repeatable for a
    // SECOND independent live parent using only the top pattern — so
    // instead use two DIFFERENT parents by pre-seeding the cache and
    // driving through SearchDriver's normal top-pattern flow, then a
    // report crafted so it is useful to one of the two live patterns
    // and useless to the other.
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0, 1, 2, 3, 4, 5, 6, 7, 8, 9}), 1, std::nullopt},  // admitted: live patterns now {top, childA}
        {Members(kUniverse, {10, 11}), 2, std::nullopt},  // useful to top (extDiff>0, likely admitted), useless to childA (disjoint ids)
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();

    Check(mock.UsageDecisionsReceived()[2] == UsageDecision::Expand,
          "G: useful to at least one live pattern (top) -> overall decision is Expand, "
          "even though useless to the other (childA, disjoint ids)");
}

// =======================================================================
// H. Candidate rejection vs Enumerator decision
// =======================================================================
void Test_H_CandidateRejectedButPatternStillUseful() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    std::vector<ScriptedStep> script = {
        // Step 1: create a sibling for top with a small extent.
        {Members(kUniverse, {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14}), 1, std::nullopt},  // |R1|=15
        // Step 2: a report whose candidate-vs-sibling check will be
        // rejected (Mechanism 2), but whose no-op match against ANOTHER
        // live pattern (top itself, if still live and matched exactly)
        // makes the OVERALL step still useful. Use the full universe so
        // it is a no-op match against `top` (always useful) while ALSO
        // being processed against the sibling from step 1 (irrelevant
        // to top's own no-op usefulness).
        {Extent::CreateFull(kUniverse), 2, std::nullopt},
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();

    Check(mock.UsageDecisionsReceived()[2] == UsageDecision::Expand,
          "H: a candidate/pattern's own outcome does not solely determine the step decision — "
          "usefulness is decided per live pattern, and this step is useful via top's own no-op match "
          "regardless of any other pattern's admission/rejection outcome this same step");
}

// =======================================================================
// I. Hard-threshold pruning applied at the specified point
// =======================================================================
void Test_I_HardThresholdPruning() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0, 1, 2, 3, 4}), 1, std::nullopt},  // extDiff=15 on top; threshold 5 -> top survives (15>=5)
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/5);
    driver.Run();
    bool top_survives = false;
    for (auto* r : driver.LiveRecordsSnapshot()) {
        if (r->extent.Cardinality() == kUniverse) top_survives = true;
    }
    Check(top_survives, "I: top survives when its delta (15) still meets the threshold (5)");

    // Now a case where top's delta drops BELOW threshold and it is pruned.
    PatternCache cache2;
    DeltaInterestMeasure measure2;
    std::vector<ScriptedStep> script2 = {
        {Members(kUniverse, {0, 1, 2}), 1, std::nullopt},  // extDiff = 17
    };
    MockEnumerator mock2(script2);
    SearchDriver driver2(cache2, mock2, measure2, kUniverse, /*hard_threshold=*/18);  // 17 < 18 -> pruned
    driver2.Run();
    bool top_survives2 = false;
    for (auto* r : driver2.LiveRecordsSnapshot()) {
        if (r->extent.Cardinality() == kUniverse) top_survives2 = true;
    }
    Check(!top_survives2, "I: top is pruned once its delta (17) drops below the threshold (18)");
}

// =======================================================================
// J. AdaptiveThresholdPolicy configured but non-triggering
// =======================================================================
void Test_J_AdaptiveConfiguredNonTriggering() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    AdaptiveThresholdPolicy policy(/*initial=*/0, /*max_population=*/1000);  // capacity never exceeded
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0, 1, 2, 3, 4}), 1, std::nullopt},
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0, &policy);
    driver.Run();
    Check(driver.CurrentHardThreshold() == 0, "J: AdaptiveThresholdPolicy configured but never triggers -> threshold unchanged (deterministic no-change path)");
}

// =======================================================================
// K. Adaptive threshold unambiguous synthetic raising path
// =======================================================================
void Test_K_AdaptiveRaisesUnambiguously() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    // max_population=1 forces a raise once more than one live pattern
    // exists. G chosen so top's delta (7) and the admitted child's own
    // delta (13, vacuous init = |child.extent|) are DIFFERENT —
    // deliberately no tie at the raise boundary.
    AdaptiveThresholdPolicy policy(/*initial=*/0, /*max_population=*/1);
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12}), 1, std::nullopt},  // |G|=13 -> top delta=min(20,7)=7; child delta=13
        {Extent::CreateFull(kUniverse), 2, std::nullopt},  // no-op step: triggers a second HardThresholdPruner pass at the now-raised threshold (8)
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0, &policy);
    driver.Run();

    // After step 1: threshold raised to 8 (no tie); the
    // delta=7 record is evicted in the same step.
    // After step 2 (a no-op full-universe report, useful to both but
    // changing neither delta): HardThresholdPruner now evicts the
    // delta=7 record at the already-raised threshold of 8, leaving
    // exactly the delta=13 record live — demonstrating the raise
    // actually takes effect, not merely that the threshold value changed.
    Check(driver.CurrentHardThreshold() == 8,
          "K: no-tie synthetic population (deltas 7 and 13, capacity 1) raises threshold to exactly cut+1 == 8");
    Check(driver.LiveRecordsSnapshot().size() == 1,
          "K: after a further step, the raised threshold (8) evicts the delta=7 record — exactly 1 survivor remains");
}

// =======================================================================
// L. AdaptiveThreshold unresolved boundary tie fails closed
// =======================================================================
void Test_L_AdaptiveTieFailsClosed() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    AdaptiveThresholdPolicy policy(/*initial=*/0, /*max_population=*/1);
    // Construct two live records with the SAME delta after one step, and
    // capacity 1 -> guaranteed tie at the raise boundary.
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0, 1, 2, 3, 4, 5, 6, 7, 8, 9}), 1, std::nullopt},  // top delta -> min(20,10)=10; child delta=10 (vacuous init)
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0, &policy);
    ExpectThrow([&]() { driver.Run(); },
                "L: a real unresolved AdaptiveThreshold boundary tie propagates (fails closed), not caught-and-continued");
}

// =======================================================================
// M. Equal Extent / distinct mock topology — mandatory test
// =======================================================================
void Test_M_EqualExtentDistinctTopology() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    // Two DIFFERENT mock topology identities (opaque tokens 111 and 222)
    // producing EXACTLY EQUAL extents.
    Extent shared = Members(kUniverse, {0, 1, 2, 3, 4});
    std::vector<ScriptedStep> script = {
        {shared, 111, std::nullopt},
        {shared, 222, std::nullopt},
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();

    // PatternCache: only ONE global scientific record for that extent.
    int matching_records = 0;
    for (auto* r : driver.LiveRecordsSnapshot()) {
        if (ExtentAlgebra::Equals(r->extent, shared)) matching_records++;
    }
    Check(matching_records == 1, "M: exactly ONE live record for the shared extent (the repeated report created no second record)");

    // BOTH mock Enumerator events were independently processed: the mock
    // logged two Next() calls for the two scripted reports (plus one for
    // end-of-stream) — the SECOND equal-extent event was not skipped.
    Check(mock.NextCallCount() == 3, "M: both mock topology events (111 and 222) were independently delivered via Next() — "
                                      "PatternCache equality never suppressed the second Enumerator event");

    // Both independently received SearchDriver feedback for their own
    // projection step (three total decisions: one per report processed
    // plus the end-of-stream call).
    Check(mock.UsageDecisionsReceived().size() == 3,
          "M: both topology events independently received their own SearchDriver usageDecision");
    // Feedback timing (test F): element k of UsageDecisionsReceived() is the
    // decision delivered to Next() call k+1, computed FROM report k. Element 1
    // is the feedback on the FIRST report (topology 111); the repeated report's
    // (topology 222) feedback is element 2, delivered on the end-of-stream call.
    // The indexed checks run only when the size check above passed (Check() records a failure and returns), so a
    // regression that records fewer decisions is reported as a failure and never indexes past the vector.
    const bool decisions_complete = mock.UsageDecisionsReceived().size() == 3;
    Check(decisions_complete && mock.UsageDecisionsReceived()[1] == UsageDecision::Expand,
          "M: the FIRST event (topology 111) is useful (it is admitted) -> Expand");
    Check(decisions_complete && mock.UsageDecisionsReceived()[2] == UsageDecision::Expand,
          "M: the SECOND equal-extent event (topology 222) is still evaluated on its own merits — "
          "here useful (a no-op match on the existing equal-extent record) — "
          "not silently marked Reject merely because PatternCache already has an equal-extent record");
}

// =======================================================================
// N. End-of-stream: clean termination
// =======================================================================
void Test_N_EndOfStreamTermination() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0}), 1, std::nullopt},
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();
    Check(mock.CloseCallCount() == 1, "N: Close() called exactly once on clean end-of-stream termination");
}

// =======================================================================
// O. Enumerator error fails closed
// =======================================================================
void Test_O_EnumeratorErrorFailsClosed() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0, 1}), 1, std::nullopt},
        {Extent::CreateEmpty(kUniverse), 2, std::string("scripted enumerator failure")},
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    ExpectThrow([&]() { driver.Run(); }, "O: a typed Enumerator failure propagates (fails closed), no partial result treated as valid");
}

// =======================================================================
// P. Universe mismatch fails closed
// =======================================================================
void Test_P_UniverseMismatchFailsClosed() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    std::vector<ScriptedStep> script = {
        {Extent::CreateEmpty(kUniverse + 1), 1, std::nullopt},  // wrong universe relative to the driver's configured universe
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    ExpectThrow([&]() { driver.Run(); },
                "P: universe mismatch between the live top pattern and a reported extent fails closed via ExtentAlgebra, no silent normalization");
}

// =======================================================================
// Q. Deterministic repeat
// =======================================================================
void Test_Q_DeterministicRepeat() {
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0, 1, 2, 3, 4, 5, 6, 7, 8, 9}), 1, std::nullopt},
        {Members(kUniverse, {0, 1, 2, 3, 4}), 2, std::nullopt},
        {Members(kUniverse, {5, 6, 7}), 3, std::nullopt},
    };

    PatternCache cache_x;
    DeltaInterestMeasure measure_x;
    MockEnumerator mock_x(script);
    SearchDriver driver_x(cache_x, mock_x, measure_x, kUniverse, /*hard_threshold=*/0);
    driver_x.Run();

    PatternCache cache_y;
    DeltaInterestMeasure measure_y;
    MockEnumerator mock_y(script);
    SearchDriver driver_y(cache_y, mock_y, measure_y, kUniverse, /*hard_threshold=*/0);
    driver_y.Run();

    Check(driver_x.LiveRecordsSnapshot().size() == driver_y.LiveRecordsSnapshot().size(),
          "Q: identical scripted sequence yields identical final live-population size");
    Check(mock_x.UsageDecisionsReceived() == mock_y.UsageDecisionsReceived(),
          "Q: identical scripted sequence yields an identical Expand/Reject decision sequence");

    // Compare final scientific state via canonical serialization sets.
    std::vector<std::string> ser_x, ser_y;
    for (auto* r : driver_x.LiveRecordsSnapshot()) ser_x.push_back(ExtentAlgebra::Serialize(r->extent));
    for (auto* r : driver_y.LiveRecordsSnapshot()) ser_y.push_back(ExtentAlgebra::Serialize(r->extent));
    std::sort(ser_x.begin(), ser_x.end());
    std::sort(ser_y.begin(), ser_y.end());
    Check(ser_x == ser_y, "Q: identical scripted sequence yields an identical final scientific state (extent set)");
}

// =======================================================================
// R. Interface-boundary tests
// =======================================================================

// R1. SearchDriver operates through a mock InterestMeasure — proves
// genuine abstraction, not merely that DeltaMeasure happens to work.
void Test_R1_SearchDriverWithMockInterestMeasure() {
    PatternCache cache;
    // Script: step 1 -> useful (no-op); step 2 -> useless (nothing set).
    std::vector<InterestOutcome> outcomes;
    InterestOutcome useful;
    useful.no_op_match = true;
    outcomes.push_back(useful);
    outcomes.push_back(InterestOutcome{});  // useless

    MockInterestMeasure measure(outcomes);
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0}), 1, std::nullopt},
        {Members(kUniverse, {1}), 2, std::nullopt},
        {Members(kUniverse, {2}), 3, std::nullopt},
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();

    Check(measure.ProcessCallCount() == 3,
          "R1: SearchDriver calls IInterestMeasure::Process once per (live pattern, report) pair via the abstract port — "
          "here 3 calls, one per scripted report, with a single live pattern (top) throughout");
    Check(mock.UsageDecisionsReceived()[1] == UsageDecision::Expand,
          "R1: a mock-scripted 'useful' outcome correctly drives SearchDriver to Expand — proving the abstraction is genuine, "
          "not merely that DeltaMeasure's specific semantics happen to work");
    Check(mock.UsageDecisionsReceived()[2] == UsageDecision::Reject,
          "R1: a mock-scripted 'not useful' outcome correctly drives SearchDriver to Reject");
}

// R2. DeltaInterestMeasure genuinely satisfies IInterestMeasure (compile-
// time polymorphism, exercised at runtime through a base-class reference
// — not merely "it happens to have a matching method name").
void Test_R2_DeltaInterestMeasureSatisfiesPort() {
    DeltaInterestMeasure concrete;
    IInterestMeasure& as_port = concrete;  // upcast through the abstract port

    PatternCache cache;
    PatternCache::Record& top = cache.GetOrInsert(Extent::CreateFull(kUniverse), kUniverse);
    InterestOutcome outcome = as_port.Process(cache, top, Extent::CreateFull(kUniverse), 0);
    Check(outcome.no_op_match, "R2: DeltaInterestMeasure, invoked purely through the abstract IInterestMeasure& port, "
                                "correctly reports a no-op match for Intersect(top,top)==top — the concrete measure "
                                "genuinely satisfies the port, not merely compiles alongside it");
}

// R3. SearchDriver + concrete DeltaInterestMeasure gives the expected
// behavior for a representative scenario (mirrors Test D).
void Test_R3_ConcreteDeltaMeasureBehaviorUnchanged() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0, 1, 2, 3, 4}), 1, std::nullopt},
        {Members(kUniverse, {5}), 2, std::nullopt},
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();
    Check(mock.UsageDecisionsReceived()[1] == UsageDecision::Expand,
          "R3: concrete DeltaInterestMeasure behavior through the port matches Test D "
          "for the same scenario (admitted child -> Expand)");
    Check(driver.LiveRecordsSnapshot().size() >= 2,
          "R3: the admitted child is present in the live population");
}

// =======================================================================
// S. Close() / exception-cleanup tests
// =======================================================================

void Test_S_A_NormalRunClosesExactlyOnce() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    std::vector<ScriptedStep> script = {{Members(kUniverse, {0}), 1, std::nullopt}};
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();
    Check(mock.CloseCallCount() == 1, "S-A: normal run -> Close() called exactly once");
}

void Test_S_B_EnumeratorErrorClosesExactlyOnce() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0}), 1, std::nullopt},
        {Extent::CreateEmpty(kUniverse), 2, std::string("scripted failure")},
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    ExpectThrow([&]() { driver.Run(); }, "S-B setup: EnumeratorError propagates");
    Check(mock.CloseCallCount() == 1, "S-B: EnumeratorError mid-run -> Close() called exactly once and the original error propagated");
}

void Test_S_C_UniverseMismatchClosesExactlyOnce() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    std::vector<ScriptedStep> script = {{Extent::CreateEmpty(kUniverse + 1), 1, std::nullopt}};
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0);
    ExpectThrow([&]() { driver.Run(); }, "S-C setup: UniverseMismatchError propagates");
    Check(mock.CloseCallCount() == 1, "S-C: UniverseMismatchError -> Close() called exactly once and the original error propagated");
}

void Test_S_D_AdaptiveTieClosesExactlyOnce() {
    PatternCache cache;
    DeltaInterestMeasure measure;
    AdaptiveThresholdPolicy policy(/*initial=*/0, /*max_population=*/1);
    std::vector<ScriptedStep> script = {
        {Members(kUniverse, {0, 1, 2, 3, 4, 5, 6, 7, 8, 9}), 1, std::nullopt},  // ties top(10) vs child(10)
    };
    MockEnumerator mock(script);
    SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/0, &policy);
    ExpectThrow([&]() { driver.Run(); }, "S-D setup: AdaptiveThresholdTieUnresolvedError propagates");
    Check(mock.CloseCallCount() == 1, "S-D: AdaptiveThresholdTieUnresolvedError -> Close() called exactly once and the original error propagated");
}

// =======================================================================
// T. No report at all: the requested threshold still applies to the top
// pattern (Delta == N): removed below the threshold, kept at it.
// =======================================================================
void Test_T_NoReportThresholdApplies() {
    {
        PatternCache cache;
        DeltaInterestMeasure measure;
        MockEnumerator mock({});
        SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/kUniverse + 1);
        driver.Run();
        Check(driver.LiveRecordsSnapshot().empty(), "T: no report, threshold N+1 -> the top pattern (Delta N) is not returned");
        Check(mock.CloseCallCount() == 1, "T: Close() called exactly once");
    }
    {
        PatternCache cache;
        DeltaInterestMeasure measure;
        MockEnumerator mock({});
        SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/kUniverse);
        driver.Run();
        Check(driver.LiveRecordsSnapshot().size() == 1 && driver.LiveRecordsSnapshot()[0]->delta == kUniverse,
              "T: no report, threshold N -> the top pattern (Delta N) is kept");
    }
    {
        PatternCache cache;
        DeltaInterestMeasure measure;
        AdaptiveThresholdPolicy policy(/*initial=*/kUniverse + 1, /*max_population=*/10);
        MockEnumerator mock({});
        SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/kUniverse + 1, &policy);
        driver.Run();
        Check(driver.LiveRecordsSnapshot().empty(), "T: no report, adaptive policy configured, threshold N+1 -> nothing returned");
    }
    {
        PatternCache cache;
        DeltaInterestMeasure measure;
        std::vector<ScriptedStep> script = {
            {Members(kUniverse, {0, 1, 2}), 1, std::nullopt},
        };
        MockEnumerator mock(script);
        SearchDriver driver(cache, mock, measure, kUniverse, /*hard_threshold=*/kUniverse + 1);
        driver.Run();
        Check(driver.LiveRecordsSnapshot().empty(), "T: one report, threshold N+1 -> pruned in the step, as before");
    }
}

}  // namespace

int main() {
    Test_A_Initialization();
    Test_B_FirstCallConvention();
    Test_C_NoOpUsefulEncounter();
    Test_D_AdmittedChildEncounter();
    Test_E_UselessEncounter();
    Test_F_DecisionTiming();
    Test_G_MultipleLiveRecordsMixedUsefulness();
    Test_H_CandidateRejectedButPatternStillUseful();
    Test_I_HardThresholdPruning();
    Test_J_AdaptiveConfiguredNonTriggering();
    Test_K_AdaptiveRaisesUnambiguously();
    Test_L_AdaptiveTieFailsClosed();
    Test_M_EqualExtentDistinctTopology();
    Test_N_EndOfStreamTermination();
    Test_O_EnumeratorErrorFailsClosed();
    Test_P_UniverseMismatchFailsClosed();
    Test_Q_DeterministicRepeat();

    Test_R1_SearchDriverWithMockInterestMeasure();
    Test_R2_DeltaInterestMeasureSatisfiesPort();
    Test_R3_ConcreteDeltaMeasureBehaviorUnchanged();

    Test_S_A_NormalRunClosesExactlyOnce();
    Test_S_B_EnumeratorErrorClosesExactlyOnce();
    Test_S_C_UniverseMismatchClosesExactlyOnce();
    Test_S_D_AdaptiveTieClosesExactlyOnce();

    Test_T_NoReportThresholdApplies();

    std::printf("test_search_driver: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
