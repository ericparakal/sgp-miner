// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Tests for the single-vertex switch, the tie rule at the cut, same-step adaptive
// eviction, and the covering relation.
#include <algorithm>
#include <cstdio>
#include <random>
#include <set>
#include <vector>
#include "mock_enumerator.hpp"
#include "stablegraph/core/partial_order.hpp"
#include "stablegraph/core/pattern_cache.hpp"
#include "stablegraph/core/pruning.hpp"
#include "stablegraph/core/search_driver.hpp"
#include "stablegraph/delta_measure/delta_measure.hpp"
#include "stablegraph/track_a/graph.hpp"
#include "stablegraph/track_a/graph_database.hpp"
#include "stablegraph/track_a/track_a_enumerator.hpp"
using namespace stablegraph;
using stablegraph::test_support::MockEnumerator;
using stablegraph::test_support::ScriptedStep;
namespace {
int g_fail = 0, g_pass = 0;
void Check(bool ok, const char* what) { if (ok) ++g_pass; else { ++g_fail; std::printf("FAIL: %s\n", what); } }

// Covering relation against a brute-force reference on random extent families.
void TestCoveringRelation() {
    std::mt19937 rng(7);
    bool all = true;
    for (int t = 0; t < 200; ++t) {
        const std::uint64_t n = 3 + rng() % 8; const int k = 1 + rng() % 12;
        std::set<std::vector<std::uint64_t>> uniq;
        for (int i = 0; i < k; ++i) { std::vector<std::uint64_t> m; for (std::uint64_t x = 0; x < n; ++x) if (rng() & 1) m.push_back(x); uniq.insert(m); }
        std::vector<core::Extent> ex; std::vector<std::set<std::uint64_t>> sets;
        for (auto& m : uniq) { ex.push_back(core::Extent::FromMembers(n, m)); sets.emplace_back(m.begin(), m.end()); }
        auto strict = [&](std::size_t a, std::size_t b) { return sets[a].size() < sets[b].size() &&
            std::includes(sets[b].begin(), sets[b].end(), sets[a].begin(), sets[a].end()); };
        std::set<std::pair<std::size_t, std::size_t>> expect;
        for (std::size_t g = 0; g < ex.size(); ++g) for (std::size_t s = 0; s < ex.size(); ++s) {
            if (!strict(s, g)) continue;
            bool between = false; for (std::size_t c = 0; c < ex.size(); ++c) if (strict(s, c) && strict(c, g)) between = true;
            if (!between) expect.insert({g, s});
        }
        auto got = core::ComputeCoveringRelation(ex);
        if (std::set<std::pair<std::size_t, std::size_t>>(got.begin(), got.end()) != expect || got.size() != expect.size()) all = false;
    }
    Check(all, "covering relation equals the brute-force definition on 200 random families");
}

// Tie rule at the cut.
void TestTieRule() {
    core::AdaptiveThresholdPolicy strict(0, 1, core::TieRule::kFailClosed);
    bool threw = false; try { strict.MaybeRaise({10, 10}); } catch (const core::AdaptiveThresholdTieUnresolvedError&) { threw = true; }
    Check(threw, "Tie rule default: a tie at the cut fails closed");
    core::AdaptiveThresholdPolicy evict_all(0, 2, core::TieRule::kEvictAllTied);
    Check(evict_all.MaybeRaise({9, 7, 7, 3}) == 8, "Tie rule evict-all: every pattern tied at the cut is evicted (threshold = cut + 1)");
    core::AdaptiveThresholdPolicy notie(0, 1, core::TieRule::kEvictAllTied);
    Check(notie.MaybeRaise({13, 7}) == 8, "Tie rule evict-all: without a tie the result equals the default rule");
}

// A raised threshold evicts in the same step.
void TestSameStepEviction() {
    const std::uint64_t u = 20;
    std::vector<ScriptedStep> script = {{core::Extent::FromMembers(u, {0,1,2,3,4,5,6,7,8,9,10,11,12}), 1, std::nullopt}};
    MockEnumerator mock(script);
    core::PatternCache cache; delta_measure::DeltaInterestMeasure measure;
    core::AdaptiveThresholdPolicy policy(0, 1);
    core::SearchDriver driver(cache, mock, measure, u, 0, &policy);
    driver.Run();
    Check(driver.CurrentHardThreshold() == 8, "Same-step eviction: threshold raised to 8");
    Check(driver.LiveRecordsSnapshot().size() == 1, "Same-step eviction: the record below the raised threshold is evicted in the same step");
}

// Excluding single-vertex items removes exactly those reports and nothing else.
void TestSingleVertexSwitch() {
    track_a::GraphDatabase db;
    const int labels[4][4] = {{0,1,1,2},{0,1,2,2},{1,1,0,2},{0,0,1,2}};
    for (int g = 0; g < 4; ++g) {
        track_a::GraphBuilder b; for (int v = 0; v < 4; ++v) b.AddVertex((track_a::LabelId)labels[g][v]);
        b.AddEdge(0, 1, 0); b.AddEdge(1, 2, 0); b.AddEdge(2, 3, 1); if (g % 2) b.AddEdge(0, 2, 0);
        db.AddGraph(b.Build());
    }
    track_a::GraphDatabaseView view(db, 4);
    auto collect = [&](bool include, std::size_t& singles) {
        track_a::TrackAEnumerator en(view, 2, -1); en.SetReportSingleVertex(include); en.Init();
        std::multiset<std::vector<std::uint64_t>> out; singles = 0;
        while (true) { auto r = en.Next(core::UsageDecision::Expand); if (r.end_of_stream) break;
            const auto& g = en.NodeForTesting(r.handle.OpaqueTokenForEnumeratorUseOnly()).canon.canonical_graph;
            if (g.VertexLabels().size() == 1) { ++singles; continue; }
            out.insert(r.extent.Members()); }
        return out; };
    std::size_t s_in = 0, s_ex = 0;
    auto with = collect(true, s_in), without = collect(false, s_ex);
    Check(s_in > 0 && s_ex == 0, "Single-vertex switch: exclude mode reports no single-vertex graph; include mode does");
    Check(with == without, "Single-vertex switch: all multi-vertex reports are identical in both modes");
}
}  // namespace
int main() {
    TestCoveringRelation(); TestTieRule(); TestSameStepEviction(); TestSingleVertexSwitch();
    std::printf("switches_and_partial_order: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
