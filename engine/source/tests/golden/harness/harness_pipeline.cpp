// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
#include <array>
#include <functional>
// Level 3 diagnostic harness (analysis only; not part of the enumeration backend).
// PIPELINE / BRANCH-CUTTING PROBE: full the enumeration backend pipeline (its own Expand/Reject)
// compared with the published-definition result computed WITHOUT branch cutting:
// items = extents of ALL frequent connected subgraph classes; result = closed
// extents with Delta >= theta. Also compares the enumeration backend with itself under a
// renaming of vertex labels (changes interning order, hence tree shape).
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
#include "stablegraph/core/pattern_cache.hpp"
#include "stablegraph/core/search_driver.hpp"
#include "stablegraph/delta_measure/delta_measure.hpp"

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


using Mask = std::uint32_t;
struct DB { int ng; std::vector<SmallGraph> g; };

static DB RandomDB(std::mt19937& rng) {
    DB d; d.ng = 3 + rng() % 4; d.g.resize(d.ng);
    for (auto& g : d.g) {
        const int nv = 3 + rng() % 3;
        for (int v = 0; v < nv; ++v) g.vl.push_back(rng() % 3);
        std::set<std::pair<int,int>> used;
        for (int v = 1; v < nv; ++v) { int u = rng() % v; used.insert({u, v}); g.e.push_back({u, v, (int)(rng() % 2)}); }
        for (int x = 0; x < 2; ++x) { int a = rng() % nv, b = rng() % nv; if (a == b) continue; if (a > b) std::swap(a, b);
            if (used.count({a, b})) continue; used.insert({a, b}); g.e.push_back({a, b, (int)(rng() % 2)}); }
    }
    return d;
}

static std::vector<Mask> FrequentItems(const DB& d, int minsup) {
    std::map<std::vector<int>, Mask> cls;
    for (int gi = 0; gi < d.ng; ++gi) {
        const auto& g = d.g[gi];
        for (int v = 0; v < (int)g.vl.size(); ++v) cls[CanonCode({g.vl[v]}, {})] |= (1u << gi);
        const int m = (int)g.e.size();
        for (int mask = 1; mask < (1 << m); ++mask) {
            std::vector<int> vs; std::map<int,int> idx; std::vector<std::array<int,3>> sub;
            for (int i = 0; i < m; ++i) if (mask >> i & 1) {
                for (int k = 0; k < 2; ++k) if (!idx.count(g.e[i][k])) { idx[g.e[i][k]] = (int)vs.size(); vs.push_back(g.e[i][k]); }
                sub.push_back({idx[g.e[i][0]], idx[g.e[i][1]], g.e[i][2]});
            }
            std::vector<int> comp(vs.size()); std::iota(comp.begin(), comp.end(), 0);
            std::function<int(int)> f = [&](int x) { return comp[x] == x ? x : comp[x] = f(comp[x]); };
            for (auto& s : sub) comp[f(s[0])] = f(s[1]);
            bool conn = true; for (int k = 0; k < (int)vs.size(); ++k) if (f(k) != f(0)) conn = false;
            if (!conn) continue;
            std::vector<int> vl; for (int x : vs) vl.push_back(g.vl[x]);
            cls[CanonCode(vl, sub)] |= (1u << gi);
        }
    }
    std::vector<Mask> items;
    for (auto& [c, m] : cls) if (__builtin_popcount(m) >= minsup) items.push_back(m);
    return items;
}

static std::map<Mask, std::uint64_t> Reference(int n, const std::vector<Mask>& items, std::uint64_t theta) {
    const Mask full = (1u << n) - 1u;
    std::set<Mask> closed{full};
    for (Mask it : items) { std::set<Mask> add; for (Mask c : closed) add.insert(c & it); closed.insert(add.begin(), add.end()); }
    std::map<Mask, std::uint64_t> out;
    for (Mask e : closed) {
        if (e == 0) continue;
        std::uint64_t best = 0;
        for (Mask c : closed) if (c != e && (c & e) == c) best = std::max<std::uint64_t>(best, __builtin_popcount(c));
        std::uint64_t dd = __builtin_popcount(e) - best;
        if (dd >= theta) out[e] = dd;
    }
    return out;
}


static long g_rejects = 0;
struct CountingEnum : stablegraph::core::IEnumerator {
    stablegraph::core::IEnumerator& in; bool first = true;
    explicit CountingEnum(stablegraph::core::IEnumerator& e) : in(e) {}
    void Init() override { first = true; in.Init(); }
    stablegraph::core::PatternReport Next(UsageDecision d) override {
        if (!first && d == UsageDecision::Reject) ++g_rejects; first = false; return in.Next(d); }
    void Materialize(const stablegraph::core::PatternHandle& h) override { in.Materialize(h); }
    void Close() override { in.Close(); }
    bool SupportsBranchRejection() const override { return true; }
};
static std::map<Mask, std::uint64_t> Pipeline(const DB& d, int minsup, std::uint64_t theta, const std::vector<int>& relabel) {
    GraphDatabase gdb;
    for (auto& g : d.g) {
        GraphBuilder b;
        for (int l : g.vl) b.AddVertex((LabelId)relabel[l]);
        for (auto& ed : g.e) b.AddEdge(ed[0], ed[1], (LabelId)ed[2]);
        gdb.AddGraph(b.Build());
    }
    GraphDatabaseView view(gdb, d.ng);
    TrackAEnumerator en(view, minsup, -1);
    stablegraph::core::PatternCache cache;
    stablegraph::delta_measure::DeltaInterestMeasure dm;
    CountingEnum ce(en);
    stablegraph::core::SearchDriver drv(cache, ce, dm, d.ng, theta, nullptr);
    drv.Run();
    std::map<Mask, std::uint64_t> out;
    for (auto* r : drv.LiveRecordsSnapshot()) { Mask m = 0; for (auto id : r->extent.Members()) m |= (1u << id); out[m] = r->delta; }
    return out;
}

int main() {
    std::mt19937 rng(20260921);
    int runs_with_reject = 0;
    int trials = 0, differ_from_reference = 0, relabel_dependent = 0, nontrivial = 0;
    for (int t = 0; t < 300; ++t) {
        DB d = RandomDB(rng);
        const int minsup = 1 + rng() % 2;
        const std::uint64_t theta = 1 + rng() % 2;
        auto ref = Reference(d.ng, FrequentItems(d, minsup), theta);
        long before = g_rejects;
        auto got = Pipeline(d, minsup, theta, {0, 1, 2});
        if (g_rejects > before) ++runs_with_reject;
        auto got2 = Pipeline(d, minsup, theta, {2, 0, 1});
        ++trials; if (ref.size() > 1) ++nontrivial;
        if (got != ref) {
            if (++differ_from_reference <= 3) {
                std::printf("DIFF trial %d theta=%llu minsup=%d\n  pipeline :", t, (unsigned long long)theta, minsup);
                for (auto& [m, dd] : got) std::printf(" %x:%llu", m, (unsigned long long)dd);
                std::printf("\n  reference:"); for (auto& [m, dd] : ref) std::printf(" %x:%llu", m, (unsigned long long)dd);
                std::printf("\n");
            }
        }
        if (got != got2) ++relabel_dependent;
    }
    std::printf("runs where Reject fired at least once=%d\n", runs_with_reject);
    std::printf("pipeline trials=%d (non-trivial=%d)  differ_from_no-cutting_reference=%d  label-renaming_dependent=%d\n",
                trials, nontrivial, differ_from_reference, relabel_dependent);
    return 0;
}
