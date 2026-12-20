// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Explicit object universe. An arbitrary universe must equal the reordered prefix-form construction, after mapping
// indices; identities must agree; invalid universes must be rejected.
#include <algorithm>
#include <cstdio>
#include <functional>
#include <map>
#include <numeric>
#include <random>
#include <set>
#include <vector>
#include "sgpminer/fca.hpp"
using namespace sgpminer;
namespace {
int g_fail = 0, g_pass = 0;
void Check(bool ok, const char* what) { if (ok) ++g_pass; else { ++g_fail; std::printf("FAIL: %s\n", what); } }
LabeledGraph Random(std::mt19937& rng, int n, int extra, int vl, int el) {
    LabeledGraph g;
    std::set<std::pair<int, int>> used;
    for (int v = 0; v < n; ++v) g.vertex_labels.push_back(std::string(1, char('A' + rng() % vl)));
    for (int v = 1; v < n; ++v) { int u = rng() % v; used.insert({u, v}); g.edges.push_back({(uint32_t)u, (uint32_t)v, std::to_string(rng() % el)}); }
    for (int x = 0; x < extra; ++x) {
        int a = rng() % n, b = rng() % n;
        if (a == b) continue;
        if (a > b) std::swap(a, b);
        if (used.insert({a, b}).second) g.edges.push_back({(uint32_t)a, (uint32_t)b, std::to_string(rng() % el)});
    }
    return g;
}
bool Throws(const std::function<void()>& f) { try { f(); } catch (const Error&) { return true; } return false; }

// The prefix-form construction: put the universe first (ascending), then the rest, and mine with objects = |U|.
Result PrefixEquivalent(const std::vector<LabeledGraph>& graphs, const std::vector<std::uint64_t>& universe, Config c,
                        std::vector<std::uint64_t>* internal_to_input) {
    std::vector<std::uint64_t> order(universe);
    std::sort(order.begin(), order.end());
    std::vector<char> in_u(graphs.size(), 0);
    for (auto x : order) in_u[x] = 1;
    for (std::uint64_t i = 0; i < graphs.size(); ++i) if (!in_u[i]) order.push_back(i);
    std::vector<LabeledGraph> reordered;
    for (auto x : order) reordered.push_back(graphs[x]);
    c.object_universe.clear();
    c.objects = universe.size();
    *internal_to_input = order;
    return Mine(reordered, c);
}
std::vector<std::uint64_t> MapBack(const std::vector<std::uint64_t>& v, const std::vector<std::uint64_t>& to_input) {
    std::vector<std::uint64_t> out;
    for (auto x : v) out.push_back(to_input[x]);
    std::sort(out.begin(), out.end());
    return out;
}
// Compares the scientific content of an explicit-universe run with the mapped prefix-form run.
bool SameAfterMapping(const Result& explicit_run, const Result& prefix_run, const std::vector<std::uint64_t>& to_input) {
    if (explicit_run.patterns.size() != prefix_run.patterns.size() || explicit_run.arcs.size() != prefix_run.arcs.size()) return false;
    std::map<std::vector<std::uint64_t>, std::uint64_t> a, b;
    for (const auto& p : explicit_run.patterns) a[p.extent] = p.delta;
    for (const auto& p : prefix_run.patterns) b[MapBack(p.extent, to_input)] = p.delta;
    if (a != b) return false;
    std::set<std::pair<std::vector<std::uint64_t>, std::vector<std::uint64_t>>> ea, eb;
    for (const auto& arc : explicit_run.arcs) ea.insert({explicit_run.patterns[arc.general].extent, explicit_run.patterns[arc.specific].extent});
    for (const auto& arc : prefix_run.arcs)
        eb.insert({MapBack(prefix_run.patterns[arc.general].extent, to_input), MapBack(prefix_run.patterns[arc.specific].extent, to_input)});
    if (ea != eb) return false;
    std::map<std::string, std::vector<std::uint64_t>> ga, gb;
    for (const auto& gp : explicit_run.graph_patterns) ga[gp.id] = gp.extent;
    for (const auto& gp : prefix_run.graph_patterns) gb[gp.id] = MapBack(gp.extent, to_input);
    return ga == gb;
}
}  // namespace

int main(int argc, char** argv) {
    std::mt19937 rng(2026091);
    const auto chem = ReadGraphFile(argv[1]);

    // ---- random databases: arbitrary universes, both support universes, both modes ----
    bool equal = true, ids_equal = true;
    int cases = 0, non_prefix = 0;
    for (int t = 0; t < 120 && equal; ++t) {
        const int n = 4 + rng() % 5;
        std::vector<LabeledGraph> db;
        for (int i = 0; i < n; ++i) db.push_back(Random(rng, 2 + rng() % 4, rng() % 2, 2, 2));
        std::vector<std::uint64_t> all(n);
        std::iota(all.begin(), all.end(), 0);
        std::shuffle(all.begin(), all.end(), rng);
        const std::size_t take = 2 + rng() % (n - 1);
        std::vector<std::uint64_t> universe(all.begin(), all.begin() + static_cast<std::ptrdiff_t>(take));
        Config c;
        c.min_support = 1 + rng() % 2;
        c.delta_threshold = 1;
        if (t % 3 == 0) { c.include_single_vertex = false; c.support_universe = SupportUniverse::kAllTransactions; c.tie_rule = TieRule::kEvictAllTied; }
        c.object_universe = universe;
        const Result ex = Mine(db, c);
        std::vector<std::uint64_t> to_input;
        const Result prefix_run = PrefixEquivalent(db, universe, c, &to_input);
        if (!SameAfterMapping(ex, prefix_run, to_input)) equal = false;
        std::vector<std::uint64_t> sorted_universe = universe;
        std::sort(sorted_universe.begin(), sorted_universe.end());
        if (ex.record.object_universe != sorted_universe || ex.record.objects != take) equal = false;
        bool prefix = true;
        for (std::size_t k = 0; k < sorted_universe.size(); ++k) prefix = prefix && sorted_universe[k] == k;
        if (!prefix) ++non_prefix;
        // FCA identities: the same concepts and Instance IDs on both sides
        fca::ConceptSet sa = fca::FromRun(db, ex);
        fca::AddCompleteIntents(sa, db);
        std::vector<LabeledGraph> reordered;
        for (auto x : to_input) reordered.push_back(db[x]);
        fca::ConceptSet sb = fca::FromRun(reordered, prefix_run);
        fca::AddCompleteIntents(sb, reordered);
        std::set<std::string> ia, ib;
        for (const auto& k : sa.concepts) ia.insert(k.instance_id);
        for (const auto& k : sb.concepts) ib.insert(k.instance_id);
        if (ia != ib || sa.object_universe_id != sb.object_universe_id) ids_equal = false;
        ++cases;
    }
    Check(equal, "explicit universe equals the reordered prefix-form construction (random databases, both modes)");
    Check(ids_equal, "FCA identities agree between the explicit-universe run and the prefix-form construction");
    std::printf("  random cases: %d (%d with a non-prefix universe)\n", cases, non_prefix);

    // ---- a non-prefix universe with gaps, scientific and all-transactions ----
    for (int mode = 0; mode < 2; ++mode) {
        std::vector<std::uint64_t> universe;
        for (std::uint64_t i = 5; i < 200; i += 3) universe.push_back(i);   // 65 objects, gaps, not a prefix
        Config c;
        c.object_universe = universe;
        if (mode) { c.include_single_vertex = false; c.support_universe = SupportUniverse::kAllTransactions; c.tie_rule = TieRule::kEvictAllTied; }
        c.object_universe = universe;
        const Result ex = Mine(chem, c);
        std::vector<std::uint64_t> to_input;
        const Result prefix_run = PrefixEquivalent(chem, universe, c, &to_input);
        Check(SameAfterMapping(ex, prefix_run, to_input) && !ex.patterns.empty(),
              mode ? "Non-prefix universe, all-transactions support: explicit universe equals the prefix-form construction"
                   : "Non-prefix universe, scientific support: explicit universe equals the prefix-form construction");
        bool inside = true;
        for (const auto& p : ex.patterns)
            for (std::uint64_t x : p.extent) inside = inside && std::find(universe.begin(), universe.end(), x) != universe.end();
        Check(inside, mode ? "all-transactions: every extent member is an object of the declared universe"
                           : "scientific: every extent member is an object of the declared universe");
    }

    // ---- a prefix universe must behave exactly like the prefix form ----
    {
        Config a, b;
        a.objects = 100;
        b.object_universe.resize(100);
        std::iota(b.object_universe.begin(), b.object_universe.end(), 0);
        const Result ra = Mine(chem, a), rb = Mine(chem, b);
        bool same = ra.patterns.size() == rb.patterns.size() && ra.arcs.size() == rb.arcs.size() &&
                    ra.record.object_universe == rb.record.object_universe;
        for (std::size_t i = 0; same && i < ra.patterns.size(); ++i)
            same = ra.patterns[i].extent == rb.patterns[i].extent && ra.patterns[i].delta == rb.patterns[i].delta;
        Check(same, "a prefix universe declared explicitly equals the prefix 'first N' form");
    }

    // ---- rejections ----
    Config bad;
    bad.objects = 10;
    bad.object_universe = {0, 1};
    Check(Throws([&] { Mine(chem, bad); }), "objects and object_universe together are rejected");
    Check(Throws([&] { Config c; c.object_universe = {0, 1, 1}; Mine(chem, c); }), "a duplicate index is rejected");
    Check(Throws([&] { Config c; c.object_universe = {0, 999999}; Mine(chem, c); }), "an out-of-range index is rejected");
    Check(Throws([&] { Config c; c.objects = 100000; Mine(chem, c); }), "too many objects is rejected");

    std::printf("interchange_universe: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
