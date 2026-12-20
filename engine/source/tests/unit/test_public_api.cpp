// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Tests of the public SGP-Miner API (sgpminer/sgpminer.hpp) using nothing but that header.
// Fixture: tests/golden/data/synth_150.txt (synthetic, 150 graphs); objects 149 of 150. The counts 1175/3638, 542/1265, 1200/3727 and the top-pattern delta 15 are REGRESSION EXPECTATIONS generated
// by the engine on this fixture, not independent scientific truth. Properties checked are unchanged.
#include <cstdio>
#include "sgpminer/sgpminer.hpp"
namespace {
int g_fail = 0, g_pass = 0;
void Check(bool ok, const char* what) { if (ok) ++g_pass; else { ++g_fail; std::printf("FAIL: %s\n", what); } }
}
int main(int argc, char** argv) {
    const auto graphs = sgpminer::ReadGraphFile(argv[1]);
    Check(graphs.size() == 150, "ReadGraphFile reads all 150 graphs");

    sgpminer::Config sci; sci.objects = 149;
    const auto r = sgpminer::Mine(graphs, sci);
    Check(r.patterns.size() == 1175 && r.arcs.size() == 3638, "scientific mode, 149 objects: 1175 patterns / 3638 arcs");
    Check(r.patterns.front().extent.size() == 149 && r.patterns.front().delta == 15, "top pattern: full extent, delta 15");
    Check(r.record.objects == 149 && r.record.input_graphs == 150 && r.record.final_threshold == 5, "run record");

    sgpminer::Config alt = sci; alt.include_single_vertex = false; alt.support_universe = sgpminer::SupportUniverse::kAllTransactions; alt.tie_rule = sgpminer::TieRule::kEvictAllTied;
    const auto h = sgpminer::Mine(graphs, alt);
    Check(h.patterns.size() == 542 && h.arcs.size() == 1265, "three alternative settings set explicitly: 542 patterns / 1265 arcs");

    sgpminer::Config all; // objects = 0 -> all input graphs
    const auto a = sgpminer::Mine(graphs, all);
    Check(a.patterns.size() == 1200 && a.arcs.size() == 3727 && a.record.objects == 150, "objects 0 = all graphs: 1200 / 3727");

    // In-memory graphs give the same result as the file (labels are opaque tokens).
    std::vector<sgpminer::LabeledGraph> copy(graphs.begin(), graphs.end());
    const auto r2 = sgpminer::Mine(copy, sci);
    bool same = r2.patterns.size() == r.patterns.size() && r2.arcs.size() == r.arcs.size();
    for (std::size_t i = 0; same && i < r.patterns.size(); ++i)
        same = r.patterns[i].extent == r2.patterns[i].extent && r.patterns[i].delta == r2.patterns[i].delta;
    for (std::size_t i = 0; same && i < r.arcs.size(); ++i)
        same = r.arcs[i].general == r2.arcs[i].general && r.arcs[i].specific == r2.arcs[i].specific;
    Check(same, "in-memory graphs reproduce the file-based result exactly");

    bool threw = false;
    try { sgpminer::Config bad; bad.objects = 1000; sgpminer::Mine(graphs, bad); } catch (const sgpminer::Error&) { threw = true; }
    Check(threw, "objects larger than the input is rejected");
    threw = false;
    try {
        sgpminer::LabeledGraph g; g.vertex_labels = {"C"}; g.edges = {{0, 0, "1"}};
        sgpminer::Mine({g}, sgpminer::Config{});
    } catch (const sgpminer::Error&) { threw = true; }
    Check(threw, "invalid input graph (self-loop) is rejected");
    threw = false;
    try { sgpminer::Config t = sci; t.max_pattern_number = 100; sgpminer::Mine(graphs, t); } catch (const sgpminer::TieUnresolvedError&) { threw = true; }
    Check(threw, "fail-closed tie rule raises TieUnresolvedError");

    std::printf("public_api: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
