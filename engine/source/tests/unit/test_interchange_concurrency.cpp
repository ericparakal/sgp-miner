// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Run-scoped diagnostics and concurrent runs. Independent runs must not share mutable state: their scientific
// results and their diagnostics must equal those of the same runs executed one after another.
#include <atomic>
#include <cstdio>
#include <map>
#include <random>
#include <string>
#include <thread>
#include <vector>
#include "sgpminer/fca.hpp"
using namespace sgpminer;
namespace {
int g_fail = 0, g_pass = 0;
void Check(bool ok, const char* what) { if (ok) ++g_pass; else { ++g_fail; std::printf("FAIL: %s\n", what); } }
bool SameScience(const Result& a, const Result& b) {
    if (a.patterns.size() != b.patterns.size() || a.arcs.size() != b.arcs.size() ||
        a.graph_patterns.size() != b.graph_patterns.size() || a.record.final_threshold != b.record.final_threshold) return false;
    for (std::size_t i = 0; i < a.patterns.size(); ++i)
        if (a.patterns[i].extent != b.patterns[i].extent || a.patterns[i].delta != b.patterns[i].delta) return false;
    for (std::size_t i = 0; i < a.arcs.size(); ++i)
        if (a.arcs[i].general != b.arcs[i].general || a.arcs[i].specific != b.arcs[i].specific) return false;
    for (std::size_t i = 0; i < a.graph_patterns.size(); ++i)
        if (a.graph_patterns[i].id != b.graph_patterns[i].id || a.graph_patterns[i].extent != b.graph_patterns[i].extent) return false;
    return true;
}
}  // namespace

int main(int argc, char** argv) {
    const auto chem = ReadGraphFile(argv[1]);

    // Four different runs: two configurations on the full fixture and two on a subset, so the diagnostics differ between them.
    std::vector<LabeledGraph> small(chem.begin(), chem.begin() + 120);
    std::vector<std::pair<const std::vector<LabeledGraph>*, Config>> jobs;
    { Config c; c.objects = 200; jobs.push_back({&chem, c}); }
    { Config c; c.objects = 200; c.include_single_vertex = false; c.support_universe = SupportUniverse::kAllTransactions; c.tie_rule = TieRule::kEvictAllTied; jobs.push_back({&chem, c}); }
    { Config c; c.objects = 100; c.min_support = 12; jobs.push_back({&small, c}); }
    { Config c; c.object_universe.clear(); for (std::uint64_t i = 0; i < 120; i += 2) c.object_universe.push_back(i);
      c.min_support = 10; jobs.push_back({&small, c}); }

    // Sequential reference.
    std::vector<Result> sequential;
    for (const auto& [graphs, cfg] : jobs) sequential.push_back(Mine(*graphs, cfg));

    // The same four runs, concurrently.
    std::vector<Result> concurrent(jobs.size());
    std::vector<std::thread> threads;
    for (std::size_t i = 0; i < jobs.size(); ++i)
        threads.emplace_back([&, i] { concurrent[i] = Mine(*jobs[i].first, jobs[i].second); });
    for (auto& t : threads) t.join();

    bool science = true, diagnostics = true;
    for (std::size_t i = 0; i < jobs.size(); ++i) {
        if (!SameScience(sequential[i], concurrent[i])) science = false;
        if (sequential[i].record.diagnostics != concurrent[i].record.diagnostics) diagnostics = false;
    }
    Check(science, "four concurrent runs give the same scientific results as the same runs executed sequentially");
    Check(diagnostics, "each concurrent run reports exactly the diagnostics of that run executed alone");

    // The runs must really differ, otherwise the check above would be vacuous.
    bool differ = false;
    for (std::size_t i = 1; i < sequential.size(); ++i)
        differ = differ || sequential[i].record.diagnostics.at("raw_extensions") != sequential[0].record.diagnostics.at("raw_extensions");
    Check(differ, "the runs used for the check have genuinely different diagnostics");

    // Repeated runs in one process must not accumulate counters (a shared counter would grow).
    Config c;
    c.objects = 100;
    const Result r1 = Mine(chem, c), r2 = Mine(chem, c), r3 = Mine(chem, c);
    Check(r1.record.diagnostics == r2.record.diagnostics && r2.record.diagnostics == r3.record.diagnostics,
          "repeated runs in one process report identical diagnostics (no accumulation)");

    // Many short concurrent runs on independent data, as a stress check.
    std::atomic<int> mismatches{0};
    std::vector<std::thread> pool;
    for (int t = 0; t < 8; ++t) {
        pool.emplace_back([&, t] {
            std::mt19937 rng(1000 + t);
            std::vector<LabeledGraph> db;
            for (int i = 0; i < 6; ++i) {
                LabeledGraph g;
                const int n = 3 + rng() % 4;
                for (int v = 0; v < n; ++v) g.vertex_labels.push_back(std::string(1, char('A' + rng() % 2)));
                for (int v = 1; v < n; ++v) g.edges.push_back({(std::uint32_t)(rng() % v), (std::uint32_t)v, std::to_string(rng() % 2)});
                db.push_back(std::move(g));
            }
            Config cc;
            cc.min_support = 2;
            cc.delta_threshold = 1;
            const Result a = Mine(db, cc);
            for (int k = 0; k < 3; ++k) {
                const Result b = Mine(db, cc);
                if (!SameScience(a, b) || a.record.diagnostics != b.record.diagnostics) ++mismatches;
            }
        });
    }
    for (auto& t : pool) t.join();
    Check(mismatches == 0, "repeated concurrent runs on independent data are stable in results and diagnostics");

    std::printf("interchange_concurrency: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
