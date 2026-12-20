// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
#include <array>
#include <functional>
// Level 3 diagnostic harness (analysis only; not part of the enumeration backend).
// With every pattern expanded (no branch cutting), the enumeration backend must report each
// frequent connected labelled subgraph class exactly once, with the correct
// extent. Checked against an independent brute force: all connected edge
// subsets (plus single vertices) of every database graph, isomorphism classes
// by exhaustive permutation, support = number of graphs containing the class.
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <map>
#include <numeric>
#include <random>
#include <set>
#include <vector>

#include "stablegraph/track_a/graph.hpp"
#include "stablegraph/track_a/graph_database.hpp"
#include "stablegraph/track_a/track_a_enumerator.hpp"

using namespace stablegraph::track_a;
using stablegraph::core::UsageDecision;

struct SmallGraph { std::vector<int> vl; std::vector<std::array<int, 3>> e; };

static std::vector<int> CanonCode(const std::vector<int>& vl, const std::vector<std::array<int, 3>>& edges) {
    const int n = (int)vl.size();
    std::vector<std::vector<int>> adj(n, std::vector<int>(n, -1));
    for (auto& ed : edges) { adj[ed[0]][ed[1]] = ed[2]; adj[ed[1]][ed[0]] = ed[2]; }
    std::vector<int> p(n); std::iota(p.begin(), p.end(), 0);
    std::vector<int> best;
    do {
        std::vector<int> code{n};
        for (int i = 0; i < n; ++i) code.push_back(vl[p[i]]);
        for (int i = 0; i < n; ++i) for (int j = i + 1; j < n; ++j) code.push_back(adj[p[i]][p[j]]);
        if (code > best) best = code;
    } while (std::next_permutation(p.begin(), p.end()));
    return best;
}

int main() {
    std::mt19937 rng(20260921);
    int trials = 0, fails = 0;
    long total_classes = 0;
    for (int t = 0; t < 400; ++t) {
        const int ng = 2 + rng() % 4;
        std::vector<SmallGraph> db(ng);
        GraphDatabase gdb;
        for (auto& g : db) {
            const int nv = 2 + rng() % 4;  // 2..5 vertices
            for (int v = 0; v < nv; ++v) g.vl.push_back(rng() % 3);
            std::set<std::pair<int, int>> used;
            for (int v = 1; v < nv; ++v) { int u = rng() % v; used.insert({u, v}); g.e.push_back({u, v, (int)(rng() % 2)}); }
            for (int x = 0; x < 2; ++x) {
                int a = rng() % nv, b = rng() % nv; if (a == b) continue;
                if (a > b) std::swap(a, b);
                if (used.count({a, b})) continue;
                used.insert({a, b}); g.e.push_back({a, b, (int)(rng() % 2)});
            }
            GraphBuilder b;
            for (int l : g.vl) b.AddVertex((LabelId)l);
            for (auto& ed : g.e) b.AddEdge(ed[0], ed[1], (LabelId)ed[2]);
            gdb.AddGraph(b.Build());
        }
        const std::uint64_t minsup = 1 + rng() % ng;

        // Brute force.
        std::map<std::vector<int>, std::set<int>> cls;
        for (int gi = 0; gi < ng; ++gi) {
            const auto& g = db[gi];
            for (int v = 0; v < (int)g.vl.size(); ++v) cls[CanonCode({g.vl[v]}, {})].insert(gi);
            const int m = (int)g.e.size();
            for (int mask = 1; mask < (1 << m); ++mask) {
                std::vector<int> vs; std::map<int, int> idx;
                std::vector<std::array<int, 3>> sub;
                for (int i = 0; i < m; ++i) if (mask >> i & 1) {
                    for (int k = 0; k < 2; ++k) if (!idx.count(g.e[i][k])) { idx[g.e[i][k]] = (int)vs.size(); vs.push_back(g.e[i][k]); }
                    sub.push_back({idx[g.e[i][0]], idx[g.e[i][1]], g.e[i][2]});
                }
                // connectivity check
                std::vector<int> comp(vs.size()); std::iota(comp.begin(), comp.end(), 0);
                std::function<int(int)> f = [&](int x) { return comp[x] == x ? x : comp[x] = f(comp[x]); };
                for (auto& s : sub) comp[f(s[0])] = f(s[1]);
                bool conn = true; for (int k = 0; k < (int)vs.size(); ++k) if (f(k) != f(0)) conn = false;
                if (!conn) continue;
                std::vector<int> vl; for (int x : vs) vl.push_back(g.vl[x]);
                cls[CanonCode(vl, sub)].insert(gi);
            }
        }
        std::multiset<std::vector<int>> expected;
        for (auto& [code, s] : cls) if (s.size() >= minsup) expected.insert(std::vector<int>(s.begin(), s.end()));

        // the enumeration backend, always Expand.
        GraphDatabaseView view(gdb, ng);
        TrackAEnumerator en(view, minsup, -1);
        en.Init();
        std::multiset<std::vector<int>> got;
        while (true) {
            auto r = en.Next(UsageDecision::Expand);
            if (r.end_of_stream) break;
            std::vector<int> ids; for (auto id : r.extent.Members()) ids.push_back((int)id);
            got.insert(ids);
        }
        ++trials; total_classes += (long)expected.size();
        if (got != expected) {
            if (++fails <= 3) std::printf("FAIL trial %d: trackA reports=%zu expected classes=%zu\n", t, got.size(), expected.size());
        }
    }
    std::printf("enumeration trials=%d  total expected frequent classes=%ld  failures=%d\n", trials, total_classes, fails);
    return fails == 0 ? 0 : 1;
}
