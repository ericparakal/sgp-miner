// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Occurrence-reconstruction check (analysis only): for every pattern the enumerator reports
// (always Expand), print its canonical topology and EVERY stored occurrence mapping
// (graph id + full pattern-vertex -> host-vertex mapping). Built against the reference
// and against the compact-storage build; the outputs must be byte-identical.
#include <cstdio>
#include <fstream>
#include <random>
#include <set>
#include <string>
#include "stablegraph/track_a/tve_graph_reader.hpp"
#include "stablegraph/track_a/graph.hpp"
#include "stablegraph/track_a/graph_database.hpp"
#include "stablegraph/track_a/track_a_enumerator.hpp"
using namespace stablegraph::track_a;
static void Dump(const GraphDatabase& db, std::uint64_t objects, std::uint64_t minsup, FILE* out) {
    GraphDatabaseView view(db, objects); TrackAEnumerator en(view, minsup, -1); en.Init();
    while (true) {
        auto r = en.Next(stablegraph::core::UsageDecision::Expand); if (r.end_of_stream) break;
        const auto& node = en.NodeForTesting(r.handle.OpaqueTokenForEnumeratorUseOnly());
        const Graph& g = node.canon.canonical_graph;
        std::fprintf(out, "P n=%zu m=%zu occ=%zu\n", (size_t)g.VertexCount(), (size_t)g.Edges().size(), (size_t)node.embeddings.size());
        for (const Embedding& e : node.embeddings) {
            std::fprintf(out, " %u:", (unsigned)e.graph_id);
            for (VertexId v : e.pattern_to_host) std::fprintf(out, " %u", (unsigned)v);
            std::fprintf(out, "\n");
        }
    }
}
int main(int argc, char** argv) {
    std::string mode = argv[1];
    if (mode == "file") {
        std::ifstream in(argv[2]); GraphDatabase db = LoadTveGraphDatabase(in);
        Dump(db, std::stoull(argv[3]), std::stoull(argv[4]), stdout);
    } else {  // random databases
        std::mt19937 rng(777);
        for (int t = 0; t < 200; ++t) {
            const int ng = 2 + rng() % 5; GraphDatabase gdb;
            for (int gi = 0; gi < ng; ++gi) {
                const int nv = 2 + rng() % 6; GraphBuilder b; std::set<std::pair<int,int>> used;
                for (int v = 0; v < nv; ++v) b.AddVertex((LabelId)(rng() % 3));
                for (int v = 1; v < nv; ++v) { int u = rng() % v; used.insert({u, v}); b.AddEdge(u, v, (LabelId)(rng() % 2)); }
                for (int x = 0; x < 3; ++x) { int a = rng() % nv, c = rng() % nv; if (a == c) continue; if (a > c) std::swap(a, c);
                    if (used.insert({a, c}).second) b.AddEdge(a, c, (LabelId)(rng() % 2)); }
                gdb.AddGraph(b.Build());
            }
            std::printf("T%d\n", t); Dump(gdb, ng, 1 + rng() % ng, stdout);
        }
    }
}
