// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Persistent pattern identifiers (SGP1): SHA-256 vectors, invariance, injectivity, dataset independence, round trip.
#include <algorithm>
#include <cstdio>
#include <map>
#include <numeric>
#include <random>
#include <set>
#include "sgpminer/sgpminer.hpp"
#include "sha256.hpp"
using namespace sgpminer;
namespace {
int g_fail = 0, g_pass = 0;
void Check(bool ok, const char* what) { if (ok) ++g_pass; else { ++g_fail; std::printf("FAIL: %s\n", what); } }
LabeledGraph RandomConnected(std::mt19937& rng, int n, const std::vector<std::string>& vl, const std::vector<std::string>& el, int extra) {
    LabeledGraph g; std::set<std::pair<int,int>> used;
    for (int v = 0; v < n; ++v) g.vertex_labels.push_back(vl[rng() % vl.size()]);
    for (int v = 1; v < n; ++v) { int u = rng() % v; used.insert({u, v}); g.edges.push_back({(uint32_t)u, (uint32_t)v, el[rng() % el.size()]}); }
    for (int x = 0; x < extra; ++x) { int a = rng() % n, b = rng() % n; if (a == b) continue; if (a > b) std::swap(a, b);
        if (used.insert({a, b}).second) g.edges.push_back({(uint32_t)a, (uint32_t)b, el[rng() % el.size()]}); }
    return g;
}
LabeledGraph Permute(const LabeledGraph& g, std::mt19937& rng) {
    std::vector<uint32_t> p(g.vertex_labels.size()); std::iota(p.begin(), p.end(), 0); std::shuffle(p.begin(), p.end(), rng);
    LabeledGraph h; h.vertex_labels.resize(p.size());
    for (size_t v = 0; v < p.size(); ++v) h.vertex_labels[p[v]] = g.vertex_labels[v];
    for (const auto& e : g.edges) { uint32_t a = p[e.a], b = p[e.b]; if (rng() & 1) std::swap(a, b); h.edges.push_back({a, b, e.label}); }
    std::shuffle(h.edges.begin(), h.edges.end(), rng);
    return h;
}
bool Isomorphic(const LabeledGraph& a, const LabeledGraph& b) {   // brute force, small graphs only
    const size_t n = a.vertex_labels.size();
    if (n != b.vertex_labels.size() || a.edges.size() != b.edges.size()) return false;
    std::map<std::pair<uint32_t,uint32_t>, std::string> eb;
    for (const auto& e : b.edges) eb[{std::min(e.a, e.b), std::max(e.a, e.b)}] = e.label;
    std::vector<uint32_t> p(n); std::iota(p.begin(), p.end(), 0);
    do {
        bool ok = true;
        for (size_t v = 0; v < n && ok; ++v) ok = a.vertex_labels[v] == b.vertex_labels[p[v]];
        for (const auto& e : a.edges) { if (!ok) break; auto it = eb.find({std::min(p[e.a], p[e.b]), std::max(p[e.a], p[e.b])}); ok = it != eb.end() && it->second == e.label; }
        if (ok) return true;
    } while (std::next_permutation(p.begin(), p.end()));
    return false;
}
}  // namespace
int main(int argc, char** argv) {
    Check(detail::Sha256Hex("") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "SHA-256 of empty string");
    Check(detail::Sha256Hex("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "SHA-256 of 'abc'");
    Check(detail::Sha256Hex("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq") ==
          "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1", "SHA-256 of the 448-bit test message");

    std::mt19937 rng(20260922);
    const std::vector<std::string> vl{"C", "N", "O", "Cl", "10", "9", "a|b", "x:y"}, el{"1", "2", "ar", "12"};
    bool invariant = true;
    for (int t = 0; t < 2000; ++t) {
        LabeledGraph g = RandomConnected(rng, 3 + rng() % 8, vl, el, rng() % 5);
        if (PatternId(g) != PatternId(Permute(g, rng))) { invariant = false; break; }
    }
    Check(invariant, "ID invariant under vertex renumbering, edge order and edge direction (2000 random graphs)");

    bool exact = true; int pairs = 0;
    const std::vector<std::string> vs{"C", "N"}, es{"1", "2"};
    std::vector<LabeledGraph> small;
    for (int t = 0; t < 150; ++t) small.push_back(RandomConnected(rng, 2 + rng() % 5, vs, es, rng() % 3));
    for (int t = 0; t < 50; ++t) small.push_back(Permute(small[rng() % small.size()], rng));
    for (size_t i = 0; i < small.size() && exact; ++i)
        for (size_t j = i + 1; j < small.size(); ++j) {
            ++pairs;
            if ((PatternId(small[i]) == PatternId(small[j])) != Isomorphic(small[i], small[j])) { exact = false; break; }
        }
    Check(exact && pairs > 19000, "ID equal exactly when graphs are isomorphic (brute force, all pairs of 200 small graphs)");

    // Dataset independence: reversing the dataset changes label first-seen order and object numbering.
    auto graphs = ReadGraphFile(argv[1]);
    auto reversed = graphs; std::reverse(reversed.begin(), reversed.end());
    Config cfg;  // objects 0 = all graphs
    const Result a = Mine(graphs, cfg), b = Mine(reversed, cfg);
    const std::uint64_t N = graphs.size();
    std::map<std::string, std::vector<std::uint64_t>> bmap;
    for (const auto& gp : b.graph_patterns) bmap[gp.id] = gp.extent;
    bool mapped = true; std::size_t common = 0; std::set<std::string> ids;
    for (const auto& gp : a.graph_patterns) {
        ids.insert(gp.id);
        auto it = bmap.find(gp.id); if (it == bmap.end()) continue;
        ++common;
        std::vector<std::uint64_t> rev; for (auto x : it->second) rev.push_back(N - 1 - x);
        std::sort(rev.begin(), rev.end());
        if (rev != gp.extent) mapped = false;
    }
    Check(mapped && common > 0, "same ID in a reordered dataset denotes the same graph (extents correspond exactly)");
    std::printf("  dataset independence: %zu IDs in common (of %zu and %zu)\n", common, a.graph_patterns.size(), b.graph_patterns.size());
    Check(ids.size() == a.graph_patterns.size(), "all graph patterns of a run have distinct IDs");
    bool roundtrip = true;
    for (const auto& gp : a.graph_patterns) {
        LabeledGraph g; g.vertex_labels = gp.vertex_labels; g.edges = gp.edges;
        if (PatternId(g) != gp.id || CanonicalSerialization(g) != gp.canonical) { roundtrip = false; break; }
    }
    Check(roundtrip, "stored canonical graph reproduces its own ID and serialization");
    std::printf("pattern_ids: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
