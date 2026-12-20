// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Constrained enumeration predicates, occurrences in any graph,
// Fixture: tests/golden/data/synth_300.txt (synthetic, 300 graphs); objects N-1 = 299; the all-transactions case uses
// 200 objects and support bounds 60 / 50..120. This test has no frozen numeric expectations: every check compares the engine
// with brute force or with itself.
// vertex provenance, maximal elements and maximal common subgraphs, against brute force where possible.
#include <algorithm>
#include <cstdio>
#include <functional>
#include <map>
#include <random>
#include <set>
#include "sgpminer/sgpminer.hpp"
using namespace sgpminer;
namespace {
int g_fail = 0, g_pass = 0;
void Check(bool ok, const char* what) { if (ok) ++g_pass; else { ++g_fail; std::printf("FAIL: %s\n", what); } }
using IdMap = std::map<std::string, std::vector<std::uint64_t>>;
IdMap ToMap(const std::vector<GraphPattern>& v) { IdMap m; for (const auto& g : v) m[g.id] = g.extent; return m; }
LabeledGraph Random(std::mt19937& rng, int n, int extra, int vl, int el, bool connected) {
    LabeledGraph g; std::set<std::pair<int,int>> used;
    for (int v = 0; v < n; ++v) g.vertex_labels.push_back(std::string(1, char('A' + rng() % vl)));
    for (int v = 1; v < n; ++v) { if (!connected && rng() % 4 == 0) continue; int u = rng() % v; used.insert({u, v}); g.edges.push_back({(uint32_t)u, (uint32_t)v, std::to_string(rng() % el)}); }
    for (int x = 0; x < extra; ++x) { int a = rng() % n, b = rng() % n; if (a == b) continue; if (a > b) std::swap(a, b);
        if (used.insert({a, b}).second) g.edges.push_back({(uint32_t)a, (uint32_t)b, std::to_string(rng() % el)}); }
    return g;
}
// All injective label/edge-preserving maps, by brute force.
std::set<std::vector<uint32_t>> BruteMaps(const LabeledGraph& p, const LabeledGraph& h) {
    std::set<std::vector<uint32_t>> out;
    const std::size_t n = p.vertex_labels.size(), m = h.vertex_labels.size();
    std::map<std::pair<uint32_t,uint32_t>, std::string> he;
    for (const auto& e : h.edges) he[{std::min(e.a, e.b), std::max(e.a, e.b)}] = e.label;
    std::vector<uint32_t> map(n); std::vector<char> used(m, 0);
    std::function<void(std::size_t)> rec = [&](std::size_t k) {
        if (k == n) {
            for (const auto& e : p.edges) { auto it = he.find({std::min(map[e.a], map[e.b]), std::max(map[e.a], map[e.b])}); if (it == he.end() || it->second != e.label) return; }
            out.insert(map); return;
        }
        for (uint32_t x = 0; x < m; ++x) if (!used[x] && h.vertex_labels[x] == p.vertex_labels[k]) { used[x] = 1; map[k] = x; rec(k + 1); used[x] = 0; }
    };
    if (n <= m) rec(0);
    return out;
}
bool BruteContains(const LabeledGraph& p, const LabeledGraph& h) { return !BruteMaps(p, h).empty(); }
std::vector<LabeledGraph> Db(std::mt19937& rng, int ng) {
    std::vector<LabeledGraph> d; for (int i = 0; i < ng; ++i) d.push_back(Random(rng, 2 + rng() % 4, rng() % 2, 2, 2, true)); return d;
}
// All connected subgraphs of h (single vertices, and connected edge subsets with their endpoints).
std::vector<LabeledGraph> ConnectedSubgraphs(const LabeledGraph& h) {
    std::vector<LabeledGraph> out;
    for (const auto& l : h.vertex_labels) { LabeledGraph s; s.vertex_labels = {l}; out.push_back(s); }
    const std::size_t m = h.edges.size();
    for (std::uint32_t mask = 1; mask < (1u << m); ++mask) {
        std::vector<int> vid(h.vertex_labels.size(), -1); LabeledGraph s;
        for (std::size_t e = 0; e < m; ++e) if (mask & (1u << e)) for (uint32_t v : {h.edges[e].a, h.edges[e].b}) if (vid[v] < 0) { vid[v] = (int)s.vertex_labels.size(); s.vertex_labels.push_back(h.vertex_labels[v]); }
        for (std::size_t e = 0; e < m; ++e) if (mask & (1u << e)) s.edges.push_back({(uint32_t)vid[h.edges[e].a], (uint32_t)vid[h.edges[e].b], h.edges[e].label});
        // connectivity check
        std::vector<int> comp(s.vertex_labels.size()); for (std::size_t i = 0; i < comp.size(); ++i) comp[i] = (int)i;
        std::function<int(int)> f = [&](int x) { return comp[x] == x ? x : comp[x] = f(comp[x]); };
        for (const auto& e : s.edges) comp[f(e.a)] = f(e.b);
        bool conn = true; for (std::size_t i = 0; i < comp.size(); ++i) conn = conn && f((int)i) == f(0);
        if (conn) out.push_back(s);
    }
    return out;
}
}  // namespace

int main(int argc, char** argv) {
    std::mt19937 rng(424242);
    const auto chem = ReadGraphFile(argv[1]);
    Check(chem.size() == 300, "fixture has 300 graphs (synth_300)");

    // ---- 1. Built-in expansion predicates: pruned enumeration == unpruned enumeration filtered by the predicate ----
    bool pred_ok = true, filter_ok = true; int dbs = 0;
    auto run_checks = [&](const std::vector<LabeledGraph>& db, const Config& c, const std::vector<std::vector<std::uint64_t>>& targets) {
        const EnumerationResult all = EnumerateFrequent(db, c);
        const IdMap U = ToMap(all.patterns);
        std::map<std::string, uint32_t> nv; for (const auto& g : all.patterns) nv[g.id] = (uint32_t)g.vertex_labels.size();
        auto contains_any = [&](const std::vector<std::uint64_t>& ext) {
            for (const auto& t : targets) if (std::includes(ext.begin(), ext.end(), t.begin(), t.end())) return true; return false; };
        for (int k = 0; k < 4; ++k) {
            ExpansionPredicate e; std::function<bool(const std::string&, const std::vector<std::uint64_t>&)> want;
            const std::uint64_t a = c.min_support + rng() % 3; const uint32_t n = 1 + rng() % 4;
            if (k == 0) { e.support_at_least = a; want = [&](const std::string&, const std::vector<std::uint64_t>& x) { return x.size() >= a; }; }
            if (k == 1) { e.max_vertices = n; want = [&](const std::string& id, const std::vector<std::uint64_t>&) { return nv[id] <= n; }; }
            if (k == 2) { e.extent_contains_any = targets; want = [&](const std::string&, const std::vector<std::uint64_t>& x) { return contains_any(x); }; }
            if (k == 3) { e.support_at_least = a; e.max_vertices = n; e.extent_contains_any = targets;
                          want = [&](const std::string& id, const std::vector<std::uint64_t>& x) { return x.size() >= a && nv[id] <= n && contains_any(x); }; }
            IdMap expected; for (const auto& [id, x] : U) if (want(id, x)) expected[id] = x;
            const EnumerationResult r = EnumerateFrequent(db, c, e);
            if (ToMap(r.patterns) != expected || r.exactness_conditional) pred_ok = false;
        }
        OutputFilter f; f.min_support = c.min_support + 1; f.max_support = c.min_support + 3; f.max_vertices = 3;
        IdMap expected; for (const auto& [id, x] : U) if (x.size() >= f.min_support && x.size() <= f.max_support && nv[id] <= 3) expected[id] = x;
        const EnumerationResult r = EnumerateFrequent(db, c, {}, f);
        if (ToMap(r.patterns) != expected || r.enumerated != U.size()) filter_ok = false;
    };
    for (int t = 0; t < 120 && pred_ok; ++t) {
        auto db = Db(rng, 3 + rng() % 5);
        Config c; c.min_support = 1 + rng() % 2; c.delta_threshold = 1; if (t % 3 == 0) { c.include_single_vertex = false; c.support_universe = SupportUniverse::kAllTransactions; c.tie_rule = TieRule::kEvictAllTied; }
        const Result mined = Mine(db, c);
        std::vector<std::vector<std::uint64_t>> targets; for (const auto& p : mined.patterns) targets.push_back(p.extent);
        run_checks(db, c, targets); ++dbs;
    }
    {
        Config c; c.objects = 299; const Result mined = Mine(chem, c);
        std::vector<std::vector<std::uint64_t>> targets; for (std::size_t i = 0; i < mined.patterns.size(); i += 7) targets.push_back(mined.patterns[i].extent);
        run_checks(chem, c, targets);
    }
    Check(pred_ok, "built-in expansion predicates (support >= a, max vertices, extent contains a target, combined) are exact");
    Check(filter_ok, "output filters equal filtering the unpruned enumeration and never prune");
    std::printf("  predicate check: %d random databases + synth_300\n", dbs);

    // ---- 2. The support interval must not be used for pruning; caller predicates are only conditionally exact ----
    {
        Config c; c.objects = 299;
        const IdMap U = ToMap(EnumerateFrequent(chem, c).patterns);
        const std::uint64_t b = 60;
        IdMap expected; for (const auto& [id, x] : U) if (x.size() <= b) expected[id] = x;
        ExpansionPredicate wrong; wrong.caller_defined = [&](const PatternInfo& i) { return i.support <= b; };
        wrong.caller_declares_hereditary_failure = true;   // a false declaration: support <= b does not fail hereditarily
        const EnumerationResult r = EnumerateFrequent(chem, c, wrong);
        const IdMap got = ToMap(r.patterns);
        Check(got.size() < expected.size(), "an interval bound used as a pruning predicate loses patterns (demonstration)");
        Check(r.exactness_conditional && r.record.provenance.count("sgpminer.expansion_predicate"), "caller-defined predicate marks results as conditionally exact");
        OutputFilter correct; correct.max_support = b;
        Check(ToMap(EnumerateFrequent(chem, c, {}, correct).patterns) == expected, "the same bound as an output filter is exact");
        std::printf("  interval demonstration: filter %zu patterns, wrong pruning %zu patterns\n", expected.size(), got.size());
        bool threw = false; ExpansionPredicate undeclared; undeclared.caller_defined = [](const PatternInfo&) { return true; };
        try { EnumerateFrequent(chem, c, undeclared); } catch (const Error&) { threw = true; }
        Check(threw, "a caller-defined expansion predicate without a declaration is rejected");
    }

    // ---- 3. Occurrences in any graph ----
    bool occ_ok = true;
    for (int t = 0; t < 2000 && occ_ok; ++t) {
        LabeledGraph p = Random(rng, 1 + rng() % 4, rng() % 2, 2, 2, true), h = Random(rng, 3 + rng() % 5, rng() % 4, 2, 2, false);
        std::set<std::vector<uint32_t>> got; for (const auto& o : FindOccurrences(p, h)) got.insert(o.host_vertex);
        occ_ok = got == BruteMaps(p, h) && FindOccurrences(p, h).size() == got.size();
    }
    Check(occ_ok, "FindOccurrences returns exactly the brute-force set of occurrence mappings (2000 random pairs)");
    {
        Config c; c.objects = 299; c.collect_occurrences = true;
        const Result r = Mine(chem, c);
        bool same = true; std::size_t compared = 0;
        for (std::size_t k = 0; k < r.graph_patterns.size() && same; k += 10) {
            const auto& gp = r.graph_patterns[k];
            LabeledGraph p; p.vertex_labels = gp.vertex_labels; p.edges = gp.edges;
            std::map<std::uint64_t, std::set<std::vector<uint32_t>>> engine;
            for (const auto& o : gp.occurrences) engine[o.graph].insert(o.host_vertex);
            for (std::uint64_t h : gp.extent) {
                std::set<std::vector<uint32_t>> found; for (const auto& o : FindOccurrences(p, chem[h])) found.insert(o.host_vertex);
                compared += found.size(); if (found != engine[h]) { same = false; break; }
            }
        }
        Check(same, "FindOccurrences agrees with the engine's stored occurrences on synth_300");
        std::printf("  occurrence agreement with the engine: %zu mappings compared\n", compared);
    }

    // ---- 4. Vertex provenance ----
    {
        std::vector<LabeledGraph> with = chem;
        for (std::size_t i = 0; i < with.size(); ++i) for (std::size_t v = 0; v < with[i].vertex_labels.size(); ++v) with[i].vertex_sources.push_back("g" + std::to_string(i) + ":v" + std::to_string(v));
        Config c; c.objects = 299; c.collect_occurrences = true;
        const Result a = Mine(chem, c), b = Mine(with, c);
        bool ids = a.graph_patterns.size() == b.graph_patterns.size(), src = true;
        for (std::size_t i = 0; ids && i < a.graph_patterns.size(); ++i) ids = a.graph_patterns[i].id == b.graph_patterns[i].id && a.patterns.size() == b.patterns.size();
        for (std::size_t i = 0; src && i < b.graph_patterns.size(); i += 25)
            for (const auto& o : b.graph_patterns[i].occurrences)
                for (std::size_t v = 0; v < o.host_vertex.size(); ++v)
                    src = src && o.host_source.at(v) == "g" + std::to_string(o.graph) + ":v" + std::to_string(o.host_vertex[v]);
        Check(ids, "vertex provenance does not change results or pattern IDs");
        Check(src, "vertex provenance is returned unchanged with mined occurrences");
        LabeledGraph p = with[0]; p.vertex_sources.clear();
        bool fo = true; for (const auto& o : FindOccurrences(p, with[0], 3)) for (std::size_t v = 0; v < o.host_vertex.size(); ++v) fo = fo && o.host_source[v] == with[0].vertex_sources[o.host_vertex[v]];
        AttributedGraph ag; ag.vertex_attributes = {{{"label", "C"}}, {{"label", "N"}}}; ag.vertex_sources = {"atom-7", "atom-9"};
        const LabeledGraph lg = ApplyLabelScheme(ag, LabelScheme::Raw());
        Check(fo && lg.vertex_sources == ag.vertex_sources, "provenance returned by FindOccurrences and copied by label schemes");
        bool threw = false; std::vector<LabeledGraph> bad{with[0]}; bad[0].vertex_sources.pop_back();
        try { Mine(bad, Config{}); } catch (const Error&) { threw = true; }
        Check(threw, "vertex_sources of the wrong length are rejected");
    }

    // ---- 5. MaximalElements and maximal common subgraphs against brute force ----
    bool max_ok = true, p1_ok = true, proj_ok = true; int concepts_big = 0, concepts_small = 0;
    for (int t = 0; t < 150; ++t) {
        auto db = Db(rng, 3 + rng() % 4);
        Config c; c.min_support = 1 + rng() % 3; c.delta_threshold = 1;
        if (t % 3 == 0) c.include_single_vertex = false;
        const Result mined = Mine(db, c);
        const IntentResult ir = ComputeIntents(db, c, mined);
        for (std::size_t i = 0; i < mined.patterns.size(); ++i) {
            const auto& E = mined.patterns[i].extent;
            if (E.empty()) continue;
            std::vector<LabeledGraph> B;
            for (std::size_t j : ir.intents[i]) { LabeledGraph g; g.vertex_labels = ir.graph_patterns[j].vertex_labels; g.edges = ir.graph_patterns[j].edges; B.push_back(g); }
            std::set<std::string> maxB; for (std::size_t k : MaximalElements(B)) maxB.insert(PatternId(B[k]));
            // brute-force maximal elements of B
            std::set<std::string> bruteMaxB;
            for (std::size_t x = 0; x < B.size(); ++x) { bool m = true; for (std::size_t y = 0; y < B.size() && m; ++y) if (PatternId(B[x]) != PatternId(B[y]) && BruteContains(B[x], B[y])) m = false; if (m) bruteMaxB.insert(PatternId(B[x])); }
            if (maxB != bruteMaxB) max_ok = false;
            // brute force: common connected subgraphs of the extent, under the declared policies
            std::map<std::string, LabeledGraph> common;
            for (const auto& s : ConnectedSubgraphs(db[E[0]])) {
                bool all = true; for (auto o : E) all = all && BruteContains(s, db[o]);
                if (!all) continue;
                if (!c.include_single_vertex && s.vertex_labels.size() == 1) continue;
                std::size_t sup = 0; for (const auto& g : db) sup += BruteContains(s, g);
                if (sup < c.min_support) continue;   // frequency projection (only binds when |E| < min_support)
                common[PatternId(s)] = s;
            }
            std::set<std::string> bruteMax;
            for (const auto& [ix, x] : common) { bool m = true; for (const auto& [iy, y] : common) if (ix != iy && BruteContains(x, y)) { m = false; break; } if (m) bruteMax.insert(ix); }
            if (E.size() >= c.min_support) { ++concepts_big; if (maxB != bruteMax) p1_ok = false; }
            else { ++concepts_small; if (maxB != bruteMax) proj_ok = false; }
        }
    }
    Check(max_ok, "MaximalElements equals brute-force maximal elements");
    Check(p1_ok, "maximal common subgraphs: for |E| >= min support, max(B) = maximal common connected subgraphs of E (declared policies)");
    Check(proj_ok, "projection case: for |E| < min support, max(B) = maximal frequent common connected subgraphs");
    std::printf("  maximal common subgraphs: %d concepts with |E| >= min support, %d with |E| < min support\n", concepts_big, concepts_small);

    // ---- 6. Support under the all-transactions support universe (graphs.size() > objects) ----
    {
        auto true_support = [](const GraphPattern& gp, const std::vector<LabeledGraph>& db) {
            LabeledGraph p; p.vertex_labels = gp.vertex_labels; p.edges = gp.edges;
            std::uint64_t n = 0; for (const auto& g : db) n += ContainsPattern(p, g); return n;
        };
        bool sal_ok = true, filt_ok = true, freq_ok = true; std::size_t differing = 0, checked = 0;
        auto run = [&](const std::vector<LabeledGraph>& db, const Config& c, std::uint64_t a, std::uint64_t lo, std::uint64_t hi) {
            const EnumerationResult all = EnumerateFrequent(db, c);
            std::map<std::string, std::uint64_t> ts; IdMap U = ToMap(all.patterns);
            for (const auto& gp : all.patterns) {
                ts[gp.id] = true_support(gp, db); ++checked;
                if (ts[gp.id] != gp.extent.size()) ++differing;
                if (ts[gp.id] < c.min_support) freq_ok = false;
            }
            ExpansionPredicate e; e.support_at_least = a;
            IdMap want; for (const auto& [id, x] : U) if (ts[id] >= a) want[id] = x;
            if (ToMap(EnumerateFrequent(db, c, e).patterns) != want) sal_ok = false;
            OutputFilter f; f.min_support = lo; f.max_support = hi;
            IdMap wantf; for (const auto& [id, x] : U) if (ts[id] >= lo && ts[id] <= hi) wantf[id] = x;
            if (ToMap(EnumerateFrequent(db, c, {}, f).patterns) != wantf) filt_ok = false;
        };
        for (int t = 0; t < 80; ++t) {
            const int n = 5 + rng() % 4;
            auto db = Db(rng, n);
            Config c; c.min_support = 1 + rng() % 2; c.objects = n - 2; c.include_single_vertex = false; c.support_universe = SupportUniverse::kAllTransactions; c.tie_rule = TieRule::kEvictAllTied;
            run(db, c, c.min_support + 1 + rng() % 2, c.min_support + 1, c.min_support + 3);
        }
        Config hc; hc.objects = 200; hc.include_single_vertex = false; hc.support_universe = SupportUniverse::kAllTransactions; hc.tie_rule = TieRule::kEvictAllTied;
        run(chem, hc, 60, 50, 120);
        Check(freq_ok, "all-transactions mode: every enumerated pattern is frequent in the full support universe");
        Check(sal_ok, "all-transactions mode: support_at_least(a) uses the true all-transactions support");
        Check(filt_ok, "all-transactions mode: min/max-support output filters use the true all-transactions support");
        Check(differing > 0, "the test exercises patterns whose support differs from their scientific extent size");
        std::printf("  all-transactions support: %zu patterns checked, %zu with support != scientific extent size\n", checked, differing);
    }

    std::printf("occurrence_services: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
