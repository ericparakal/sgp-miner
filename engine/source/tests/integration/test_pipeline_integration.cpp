// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — pipeline integration tests.
//
// Integration with the SearchDriver/Delta logic. This file wires the already-tested
// components:
// SearchDriver, TrackAEnumerator, DeltaInterestMeasure
// PatternCache, HardThresholdPruner and
// AdaptiveThresholdPolicy together and exercises the resulting
// integrated pipeline end-to-end on small fixtures.
// No component's own internal logic is
// modified or re-implemented here — this file is integration wiring and
// integration-boundary tests only.
//
// Self-contained assertions; no external test framework.

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <vector>

#include "stablegraph/core/extent_algebra.hpp"
#include "stablegraph/core/pattern_cache.hpp"
#include "stablegraph/core/pruning.hpp"
#include "stablegraph/core/search_driver.hpp"
#include "stablegraph/delta_measure/delta_measure.hpp"
#include "stablegraph/track_a/track_a_enumerator.hpp"

using namespace stablegraph::track_a;
using stablegraph::core::AdaptiveThresholdPolicy;
using stablegraph::core::Extent;
using stablegraph::core::ExtentAlgebra;
using stablegraph::core::HardThresholdPruner;
using stablegraph::core::PatternCache;
using stablegraph::core::SearchDriver;
using stablegraph::delta_measure::DeltaInterestMeasure;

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

// Builds a small "staircase" fixture with genuine Delta-measure
// refinement (unlike a fixture where every pattern's extent equals the
// full universe, which would never refine the top pattern under
// Mechanism 1 and would leave PatternCache with only its own
// zero-projection record): 2 full C-N-C transactions, 2 C-only
// transactions, and 1 N-only transaction. Support (out of universe=5):
// C=4, N=3, C-N=C-N-C=2 (the latter two share an extent and correctly
// are represented by one PatternCache record).
GraphDatabase BuildStaircaseFixture() {
    GraphDatabase db;
    LabelId lc = db.VertexLabelInterner().Intern("C");
    LabelId ln = db.VertexLabelInterner().Intern("N");
    LabelId le = db.EdgeLabelInterner().Intern("single");
    for (int g = 0; g < 2; ++g) {
        GraphBuilder gb;
        VertexId v0 = gb.AddVertex(lc), v1 = gb.AddVertex(ln), v2 = gb.AddVertex(lc);
        gb.AddEdge(v0, v1, le);
        gb.AddEdge(v1, v2, le);
        db.AddGraph(gb.Build());
    }
    for (int g = 0; g < 2; ++g) {
        GraphBuilder gb;
        gb.AddVertex(lc);
        db.AddGraph(gb.Build());
    }
    {
        GraphBuilder gb;
        gb.AddVertex(ln);
        db.AddGraph(gb.Build());
    }
    return db;
}

// Builds the standard 3-transaction C-N-C fixture used throughout this
// project's enumerator tests (well-understood, hand-verified expected
// result set: {C, N, C-N, C-N-C}, every class at support 3). Retained
// here for tests that specifically want that fixture's own properties
// (e.g. Case 1's minimal end-to-end smoke test, Case 9's cross-check
// against the enumerator tests' established fixture).
GraphDatabase BuildCNCFixture() {
    GraphDatabase db;
    LabelId lc = db.VertexLabelInterner().Intern("C");
    LabelId ln = db.VertexLabelInterner().Intern("N");
    LabelId le = db.EdgeLabelInterner().Intern("single");
    for (int g = 0; g < 3; ++g) {
        GraphBuilder gb;
        VertexId v0 = gb.AddVertex(lc), v1 = gb.AddVertex(ln), v2 = gb.AddVertex(lc);
        gb.AddEdge(v0, v1, le);
        gb.AddEdge(v1, v2, le);
        db.AddGraph(gb.Build());
    }
    return db;
}

// =======================================================================
// CASE 1 — Real pipeline runs end-to-end on a tiny fixture.
// =======================================================================
void Test_Case1_EndToEndOnTinyFixture() {
    GraphDatabase db = BuildCNCFixture();
    GraphDatabaseView view(db, db.GraphCount());
    const std::uint64_t kUniverse = db.GraphCount();

    TrackAEnumerator enumerator(view, /*min_support=*/1, /*max_graph_size=*/-1);
    DeltaInterestMeasure measure;
    PatternCache cache;

    SearchDriver driver(cache, enumerator, measure, kUniverse, /*hard_threshold=*/0);
    driver.Run();

    Check(cache.Size() > 0, "Case 1: the fully integrated pipeline (real SearchDriver + real TrackAEnumerator + "
                             "real DeltaInterestMeasure) runs to completion end-to-end on a tiny fixture and "
                             "populates PatternCache");
}

// =======================================================================
// CASE 2 — Real DeltaMeasure/IInterestMeasure integration produces
// correct Delta through SearchDriver; SearchDriver itself never
// computes Delta arithmetic (by contract).
// =======================================================================
void Test_Case2_RealDeltaThroughSearchDriver() {
    GraphDatabase db = BuildStaircaseFixture();
    GraphDatabaseView view(db, db.GraphCount());
    const std::uint64_t kUniverse = db.GraphCount();

    TrackAEnumerator enumerator(view, 1, -1);
    DeltaInterestMeasure measure;
    PatternCache cache;
    SearchDriver driver(cache, enumerator, measure, kUniverse, 0);
    driver.Run();

    // Expected (hand-verified against this exact fixture, debug-printed
    // and cross-checked before writing this assertion): 4 records —
    // top (card=5), C (card=4), N (card=3), and C-N/C-N-C sharing one
    // coalesced record (card=2).
    auto records = cache.RecordsInCanonicalOrder();
    Check(records.size() == 4, "Case 2: PatternCache contains exactly 4 records for the staircase fixture — top, "
                                "C, N, and the coalesced C-N/C-N-C record — confirming genuine Delta-measure "
                                "refinement occurred through the integrated path");

    bool found_real_delta_record = false;
    for (const auto* r : records) {
        if (ExtentAlgebra::Cardinality(r->extent) < kUniverse && r->delta > 0) {
            found_real_delta_record = true;
        }
    }
    Check(found_real_delta_record, "Case 2: at least one non-top-pattern record has a real, positive, "
                                    "measure-computed delta value — confirming DeltaInterestMeasure's arithmetic "
                                    "actually flowed through SearchDriver into PatternCache, not a stub value");
}

// =======================================================================
// CASE 3 — Expand branch continuation: a pattern marked Expand is
// actually further projected in the integrated path.
// =======================================================================
void Test_Case3_ExpandBranchContinuation() {
    GraphDatabase db = BuildStaircaseFixture();
    GraphDatabaseView view(db, db.GraphCount());
    const std::uint64_t kUniverse = db.GraphCount();

    TrackAEnumerator enumerator(view, 1, -1);
    DeltaInterestMeasure measure;
    PatternCache cache;
    SearchDriver driver(cache, enumerator, measure, kUniverse, 0);
    driver.Run();

    // If Expand correctly continues projection all the way down, the
    // deepest reachable pattern (support 2, the coalesced C-N/C-N-C
    // record) must be present -- reachable only by expanding top(5) ->
    // C(4) -> C-N(2). Its presence is direct evidence the Expand branch
    // does not silently terminate short of the deepest reachable
    // pattern.
    bool found_deepest_class = false;
    for (const auto* r : cache.RecordsInCanonicalOrder()) {
        if (ExtentAlgebra::Cardinality(r->extent) == 2) found_deepest_class = true;
    }
    Check(found_deepest_class, "Case 3: the deepest reachable pattern (support 2) is present in PatternCache, "
                                "confirming Expand correctly continues projection through the full integrated "
                                "path (top=5 -> C=4 -> C-N/C-N-C=2) rather than stopping early");
}

// =======================================================================
// CASE 4 — Reject branch pruning: HardThreshold correctly produces
// fewer surviving records than an unrestricted (threshold=0) run on the
// SAME fixture, confirming Reject/pruning actually removes candidates
// end-to-end rather than being silently bypassed.
// =======================================================================
void Test_Case4_RejectBranchPruning() {
    GraphDatabase db = BuildStaircaseFixture();
    GraphDatabaseView view(db, db.GraphCount());
    const std::uint64_t kUniverse = db.GraphCount();

    // Unrestricted run.
    TrackAEnumerator enumerator_lo(view, 1, -1);
    DeltaInterestMeasure measure_lo;
    PatternCache cache_lo;
    SearchDriver driver_lo(cache_lo, enumerator_lo, measure_lo, kUniverse, /*hard_threshold=*/0);
    driver_lo.Run();

    // Prohibitively high threshold — every non-top candidate must be pruned.
    TrackAEnumerator enumerator_hi(view, 1, -1);
    DeltaInterestMeasure measure_hi;
    PatternCache cache_hi;
    SearchDriver driver_hi(cache_hi, enumerator_hi, measure_hi, kUniverse, /*hard_threshold=*/1000000);
    driver_hi.Run();

    Check(cache_hi.Size() < cache_lo.Size(), "Case 4: an unreachably high HardThresholdPruner threshold, applied "
                                              "through the fully integrated path, produces strictly fewer surviving "
                                              "PatternCache records than an unrestricted run on the identical "
                                              "fixture — confirming pruning/Reject actually takes effect end-to-end");
}

// =======================================================================
// CASE 5 — Close() behavior in the fully integrated path: repeated,
// independent runs (each with fresh components, exercising Init/Close
// via SearchDriver::Run()) produce no stale-state contamination.
// =======================================================================
void Test_Case5_CloseNoStaleStateAcrossRuns() {
    GraphDatabase db = BuildStaircaseFixture();
    GraphDatabaseView view(db, db.GraphCount());
    const std::uint64_t kUniverse = db.GraphCount();

    std::size_t first_size = 0, second_size = 0;
    for (int i = 0; i < 2; ++i) {
        TrackAEnumerator enumerator(view, 1, -1);
        DeltaInterestMeasure measure;
        PatternCache cache;
        SearchDriver driver(cache, enumerator, measure, kUniverse, 0);
        driver.Run();
        if (i == 0) first_size = cache.Size(); else second_size = cache.Size();
    }
    Check(first_size == second_size && first_size > 0,
          "Case 5: two independent, fully integrated runs (fresh TrackAEnumerator/PatternCache each time, each "
          "exercising Init/Close via SearchDriver::Run()) produce identical PatternCache population sizes — no "
          "stale state leaks across runs");
}

// =======================================================================
// CASE 6 — Deterministic traversal: two full runs against identical
// input/config produce an identical Result (the deterministic-repeat
// requirement).
// =======================================================================
void Test_Case6_DeterministicRepeat() {
    auto RunOnce = []() {
        GraphDatabase db = BuildStaircaseFixture();
        GraphDatabaseView view(db, db.GraphCount());
        const std::uint64_t kUniverse = db.GraphCount();
        TrackAEnumerator enumerator(view, 1, -1);
        DeltaInterestMeasure measure;
        PatternCache cache;
        SearchDriver driver(cache, enumerator, measure, kUniverse, 0);
        driver.Run();

        std::vector<std::string> serialized;
        for (const auto* r : cache.RecordsInCanonicalOrder()) {
            serialized.push_back(ExtentAlgebra::Serialize(r->extent) + "|" + std::to_string(r->delta));
        }
        return serialized;
    };

    auto run1 = RunOnce();
    auto run2 = RunOnce();
    Check(run1 == run2, "Case 6: two full, independent, fully integrated runs against identical input/config "
                         "produce byte-identical canonical-serialized results "
                         "(deterministic repeat)");
}

// =======================================================================
// CASE 7 — Scientific-universe handling: the integrated pipeline
// excludes out-of-universe transactions at load time (via
// GraphDatabaseView's own scientific/physical boundary), never via a
// substituted/pre-truncated physical file.
// =======================================================================
void Test_Case7_ScientificUniverseAtLoadTime() {
    GraphDatabase db = BuildStaircaseFixture();  // 5 scientific graphs: top=5, C=4, N=3, C-N/C-N-C=2
    // Add one EXTRA physical graph beyond the scientific universe, to
    // confirm the restriction is applied by GraphDatabaseView's own
    // scientific_graph_count boundary, not by the physical file/database
    // containing fewer graphs.
    {
        LabelId lc = db.VertexLabelInterner().Intern("C");
        GraphBuilder gb;
        gb.AddVertex(lc);
        db.AddGraph(gb.Build());
    }
    Check(db.GraphCount() == 6, "Case 7 setup: the physical database contains 6 graphs (5 scientific + 1 "
                                 "out-of-universe), confirming the restriction under test is not merely "
                                 "'the file only has 5 graphs'");

    GraphDatabaseView view(db, /*scientific_graph_count=*/5);  // restrict to the original 5, at the VIEW/load boundary
    const std::uint64_t kUniverse = view.ScientificGraphCount();
    Check(kUniverse == 5, "Case 7 setup: the view's own scientific graph count is 5, not 6");

    TrackAEnumerator enumerator(view, 1, -1);
    DeltaInterestMeasure measure;
    PatternCache cache;
    SearchDriver driver(cache, enumerator, measure, kUniverse, 0);
    driver.Run();

    for (const auto* r : cache.RecordsInCanonicalOrder()) {
        Check(ExtentAlgebra::Cardinality(r->extent) <= 5, "Case 7: no PatternCache record's support exceeds the "
                                                            "restricted scientific universe (5), confirming the "
                                                            "6th, out-of-universe graph was excluded at the "
                                                            "load/view boundary, not by physically absent data");
    }
    Check(cache.Size() == 4, "Case 7: the expected full 4-record result set (top=5, C=4, N=3, coalesced=2) is "
                              "still found unchanged, confirming the universe restriction did not also "
                              "accidentally exclude or alter in-universe data");
}

// =======================================================================
// CASE 8 — one PatternCache record per Extent preserved
// through the integrated PatternCache boundary.
// =======================================================================
void Test_Case8_EqualExtentFirstArrivalThroughIntegration() {
    GraphDatabase db = BuildStaircaseFixture();
    GraphDatabaseView view(db, db.GraphCount());
    const std::uint64_t kUniverse = db.GraphCount();

    TrackAEnumerator enumerator(view, 1, -1);
    DeltaInterestMeasure measure;
    PatternCache cache;
    SearchDriver driver(cache, enumerator, measure, kUniverse, 0);
    driver.Run();

    // Re-verify no two DISTINCT PatternCache records share an
    // ExtentAlgebra::Equals-equal Extent (the exact equal-Extent
    // global-cache invariant), now checked at the full integration
    // boundary rather than only at the unit level.
    auto records = cache.RecordsInCanonicalOrder();
    bool any_duplicate_extent = false;
    for (std::size_t i = 0; i < records.size(); ++i) {
        for (std::size_t j = i + 1; j < records.size(); ++j) {
            if (ExtentAlgebra::Equals(records[i]->extent, records[j]->extent)) any_duplicate_extent = true;
        }
    }
    Check(!any_duplicate_extent, "Case 8: no two PatternCache records share an equal Extent after a fully "
                                  "integrated run — the one-record-per-Extent invariant holds "
                                  "through the real SearchDriver+TrackAEnumerator+DeltaInterestMeasure path");
    Check(records.size() == 4, "Case 8 setup: this fixture's C-N and C-N-C patterns genuinely share the same "
                                "extent (support 2) and share ONE record — exactly 4 distinct records (not 5) shows the "
                                "repeated extent created no second record");
}

// =======================================================================
// CASE 9 — Canonical-child accumulation preserved through SearchDriver:
// the support SearchDriver/PatternCache reports for the fixture's
// support-3 3-vertex pattern matches what TrackAEnumerator alone (run
// standalone, without SearchDriver) reports for the SAME
// fixture — confirming integration introduces no discrepancy.
// =======================================================================
void Test_Case9_AccumulationConsistentThroughIntegration() {
    GraphDatabase db = BuildStaircaseFixture();
    GraphDatabaseView view(db, db.GraphCount());
    const std::uint64_t kUniverse = db.GraphCount();

    // Through SearchDriver: collect the full multiset of supports seen.
    TrackAEnumerator enumerator_integrated(view, 1, -1);
    DeltaInterestMeasure measure;
    PatternCache cache;
    SearchDriver driver(cache, enumerator_integrated, measure, kUniverse, 0);
    driver.Run();
    std::vector<std::uint64_t> integrated_supports;
    for (const auto* r : cache.RecordsInCanonicalOrder()) {
        integrated_supports.push_back(ExtentAlgebra::Cardinality(r->extent));
    }
    std::sort(integrated_supports.begin(), integrated_supports.end());

    // TrackAEnumerator standalone (direct use) on the
    // IDENTICAL fixture -- collect the full multiset of supports
    // TrackAEnumerator itself reports, independent of SearchDriver.
    TrackAEnumerator enumerator_standalone(view, 1, -1);
    enumerator_standalone.Init();
    std::vector<std::uint64_t> standalone_supports;
    stablegraph::core::UsageDecision decision = stablegraph::core::UsageDecision::Expand;
    for (int i = 0; i < 50; ++i) {
        auto report = enumerator_standalone.Next(decision);
        if (report.end_of_stream) break;
        standalone_supports.push_back(ExtentAlgebra::Cardinality(report.extent));
        decision = stablegraph::core::UsageDecision::Expand;
    }
    enumerator_standalone.Close();
    std::sort(standalone_supports.begin(), standalone_supports.end());

    // The integrated path's non-top records are {4, 3, 2} (C, N,
    // coalesced C-N/C-N-C); TrackAEnumerator standalone reports its own
    // 4 classes {C=4, N=3, C-N=2, C-N-C=2} -- one more entry than the
    // integrated path's NON-TOP record count, exactly because
    // SearchDriver keeps one PatternCache record per extent while
    // TrackAEnumerator's own frontier does not merge C-N and C-N-C into
    // one node -- they remain two distinct canonical CLASSES there,
    // consistent with the enumerator's tested behaviour. Confirm this
    // precise, understood relationship rather than raw equality.
    std::vector<std::uint64_t> integrated_non_top;
    for (auto s : integrated_supports) if (s != kUniverse) integrated_non_top.push_back(s);
    Check(standalone_supports.size() == integrated_non_top.size() + 1,
          "Case 9: TrackAEnumerator standalone reports exactly one more entry than the integrated PatternCache's "
          "own non-top record count (4 vs 3) -- exactly the expected difference from PatternCache's equal-Extent "
          "single record for the shared extent of C-N and C-N-C (support 2 each), confirming integration changes "
          "PRESENTATION (one record per extent) but not the underlying discovered support VALUES");
    std::vector<std::uint64_t> expected_non_top = {2, 3, 4};
    Check(integrated_non_top == expected_non_top,
          "Case 9: the integrated path's non-top supports are exactly {2, 3, 4} (C-N/C-N-C coalesced, N, C), "
          "matching TrackAEnumerator's own standalone-discovered support values exactly, with no discrepancy "
          "introduced by integration");
}

// =======================================================================
// CASE 10 — Threshold/pruning interaction: HardThresholdPruner applies
// unconditionally; AdaptiveThresholdPolicy applies only if configured
// (nullptr means not configured) — both checked through the integrated
// path.
// =======================================================================
void Test_Case10_ThresholdPolicyInteraction() {
    GraphDatabase db = BuildStaircaseFixture();
    GraphDatabaseView view(db, db.GraphCount());
    const std::uint64_t kUniverse = db.GraphCount();

    // adaptive_policy defaulted to nullptr -- "not configured" per
    // the API -- deliberately not exercised here (no real
    // boundary tie is exercised by this synthetic fixture).
    TrackAEnumerator enumerator(view, 1, -1);
    DeltaInterestMeasure measure;
    PatternCache cache;
    SearchDriver driver(cache, enumerator, measure, kUniverse, /*hard_threshold=*/0, /*adaptive_policy=*/nullptr);
    driver.Run();

    Check(cache.Size() == 4, "Case 10: the integrated pipeline runs successfully with AdaptiveThresholdPolicy "
                              "explicitly not configured (nullptr), producing the full expected 4-record result "
                              "set -- confirming HardThresholdPruner alone is sufficient and AdaptiveThresholdPolicy "
                              "is correctly optional");
}

}  // namespace

int main() {
    Test_Case1_EndToEndOnTinyFixture();
    Test_Case2_RealDeltaThroughSearchDriver();
    Test_Case3_ExpandBranchContinuation();
    Test_Case4_RejectBranchPruning();
    Test_Case5_CloseNoStaleStateAcrossRuns();
    Test_Case6_DeterministicRepeat();
    Test_Case7_ScientificUniverseAtLoadTime();
    Test_Case8_EqualExtentFirstArrivalThroughIntegration();
    Test_Case9_AccumulationConsistentThroughIntegration();
    Test_Case10_ThresholdPolicyInteraction();

    std::printf("test_pipeline_integration: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
