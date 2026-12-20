// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
#include <array>
// Diagnostic (analysis only): print the exact report stream (order + extents) of the
// the enumeration backend enumerator, always Expand, on fixed random databases; built separately against
// the and the memoized libraries and the outputs compared byte-for-byte.
#include <cstdio>
#include <random>
#include <set>
#include "stablegraph/track_a/graph.hpp"
#include "stablegraph/track_a/graph_database.hpp"
#include "stablegraph/track_a/track_a_enumerator.hpp"
using namespace stablegraph::track_a;
int main() {
    std::mt19937 rng(424242);
    for (int t = 0; t < 300; ++t) {
        const int ng = 2 + rng() % 5; GraphDatabase gdb;
        for (int gi = 0; gi < ng; ++gi) {
            const int nv = 2 + rng() % 6; GraphBuilder b; std::set<std::pair<int,int>> used;
            for (int v = 0; v < nv; ++v) b.AddVertex((LabelId)(rng() % 3));
            for (int v = 1; v < nv; ++v) { int u = rng() % v; used.insert({u, v}); b.AddEdge(u, v, (LabelId)(rng() % 2)); }
            for (int x = 0; x < 3; ++x) { int a = rng() % nv, c = rng() % nv; if (a == c) continue; if (a > c) std::swap(a, c);
                if (used.insert({a, c}).second) b.AddEdge(a, c, (LabelId)(rng() % 2)); }
            gdb.AddGraph(b.Build());
        }
        GraphDatabaseView view(gdb, ng); TrackAEnumerator en(view, 1 + rng() % ng, -1); en.Init();
        std::printf("T%d", t);
        while (true) { auto r = en.Next(stablegraph::core::UsageDecision::Expand); if (r.end_of_stream) break;
            std::printf(" {"); for (auto id : r.extent.Members()) std::printf("%llu,", (unsigned long long)id); std::printf("}"); }
        std::printf("\n");
    }
}
