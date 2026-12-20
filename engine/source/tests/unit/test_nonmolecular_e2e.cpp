// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Architecture test: a small NON-molecular dataset (knowledge-graph style) through the generic engine.
// A toy adapter encodes directed triples (subject, relation, object) faithfully in the undirected Graph Contract v1:
// each relation becomes a vertex labelled with the relation name, joined to its subject by an edge "subj" and to
// its object by an edge "obj". No chemistry, no domain knowledge in the engine.
#include <algorithm>
#include <cstdio>
#include <map>
#include <set>
#include <tuple>
#include "sgpminer/sgpminer.hpp"
using namespace sgpminer;
namespace {
int g_fail = 0, g_pass = 0;
void Check(bool ok, const char* what) { if (ok) ++g_pass; else { ++g_fail; std::printf("FAIL: %s\n", what); } }
struct Triple { std::string s_type, relation, o_type; int s, o; };
LabeledGraph Adapt(const std::vector<std::string>& entity_types, const std::vector<std::tuple<int, std::string, int>>& triples) {
    LabeledGraph g;
    g.vertex_labels = entity_types;
    for (const auto& [s, r, o] : triples) {
        const std::uint32_t rv = static_cast<std::uint32_t>(g.vertex_labels.size());
        g.vertex_labels.push_back("rel:" + r);
        g.edges.push_back({static_cast<std::uint32_t>(s), rv, "subj"});
        g.edges.push_back({rv, static_cast<std::uint32_t>(o), "obj"});
    }
    return g;
}
std::vector<LabeledGraph> Dataset() {   // 24 small "research group" graphs, deterministic
    std::vector<LabeledGraph> d;
    for (int i = 0; i < 24; ++i) {
        std::vector<std::string> ents{"Person", "Person", "Paper", "Org", "Venue"};
        std::vector<std::tuple<int, std::string, int>> t{{0, "authorOf", 2}, {0, "worksAt", 3}};
        if (i % 2 == 0) t.push_back({1, "authorOf", 2});
        if (i % 3 == 0) t.push_back({2, "publishedIn", 4});
        if (i % 4 == 0) t.push_back({1, "worksAt", 3});
        if (i % 5 == 0) { ents.push_back("Paper"); t.push_back({2, "cites", 5}); }
        if (i % 6 == 0) t.push_back({1, "advises", 0});
        d.push_back(Adapt(ents, t));
    }
    return d;
}
bool OccurrenceValid(const GraphPattern& gp, const Occurrence& o, const LabeledGraph& host) {
    std::set<std::uint32_t> used(o.host_vertex.begin(), o.host_vertex.end());
    if (used.size() != o.host_vertex.size() || o.host_vertex.size() != gp.vertex_labels.size()) return false;   // injective
    for (std::size_t v = 0; v < o.host_vertex.size(); ++v)
        if (o.host_vertex[v] >= host.vertex_labels.size() || host.vertex_labels[o.host_vertex[v]] != gp.vertex_labels[v]) return false;
    std::map<std::pair<std::uint32_t, std::uint32_t>, std::string> he;
    for (const auto& e : host.edges) he[{std::min(e.a, e.b), std::max(e.a, e.b)}] = e.label;
    for (const auto& e : gp.edges) {
        const std::uint32_t a = o.host_vertex[e.a], b = o.host_vertex[e.b];
        auto it = he.find({std::min(a, b), std::max(a, b)});
        if (it == he.end() || it->second != e.label) return false;
    }
    return true;
}
}  // namespace
int main() {
    const auto data = Dataset();
    Config cfg; cfg.min_support = 4; cfg.delta_threshold = 2; cfg.collect_occurrences = true;
    cfg.provenance = {{"dataset", "toy-knowledge-graph"}, {"adapter", "triples-as-relation-nodes v1"}};
    const Result r = Mine(data, cfg);
    Check(!r.patterns.empty() && !r.arcs.empty() && !r.graph_patterns.empty(), "patterns, arcs and graph patterns produced");
    bool supports = true;
    for (const auto& p : r.patterns) supports = supports && p.support == p.extent.size() && p.delta >= cfg.delta_threshold;
    Check(supports, "supports equal extent sizes; every retained Delta >= threshold");
    bool occ_ok = true, extent_ok = true;
    for (const auto& gp : r.graph_patterns) {
        std::set<std::uint64_t> graphs;
        for (const auto& o : gp.occurrences) { graphs.insert(o.graph); occ_ok = occ_ok && OccurrenceValid(gp, o, data[o.graph]); }
        extent_ok = extent_ok && std::vector<std::uint64_t>(graphs.begin(), graphs.end()) == gp.extent;
    }
    Check(occ_ok, "every occurrence is an injective, label- and edge-preserving map pattern vertex -> host vertex");
    Check(extent_ok, "each graph pattern's extent equals the set of host graphs with an occurrence");
    bool arcs_ok = true;
    for (const auto& a : r.arcs) {
        const auto& G = r.patterns[a.general].extent; const auto& S = r.patterns[a.specific].extent;
        arcs_ok = arcs_ok && S.size() < G.size() && std::includes(G.begin(), G.end(), S.begin(), S.end());
    }
    Check(arcs_ok, "every arc goes from a larger to a strictly contained extent");
    Check(r.record.provenance == cfg.provenance, "provenance stored and returned unchanged");
    Config again = cfg; again.provenance = {{"dataset", "synthetic"}};   // provenance must not change behaviour
    const Result r2 = Mine(data, again);
    bool same = r2.patterns.size() == r.patterns.size();
    for (std::size_t i = 0; same && i < r.patterns.size(); ++i) same = r.patterns[i].extent == r2.patterns[i].extent && r.patterns[i].delta == r2.patterns[i].delta;
    Check(same, "provenance values (even a dataset name) do not change the result");
    // Pattern identity independent of dataset order.
    auto reversed = data; std::reverse(reversed.begin(), reversed.end());
    const Result rr = Mine(reversed, cfg);
    std::map<std::string, std::vector<std::uint64_t>> m;
    for (const auto& gp : rr.graph_patterns) m[gp.id] = gp.extent;
    bool ids_ok = true; std::size_t common = 0;
    for (const auto& gp : r.graph_patterns) {
        auto it = m.find(gp.id); if (it == m.end()) continue; ++common;
        std::vector<std::uint64_t> back; for (auto x : it->second) back.push_back(data.size() - 1 - x);
        std::sort(back.begin(), back.end()); ids_ok = ids_ok && back == gp.extent;
    }
    Check(ids_ok && common > 0, "same IDs denote the same graphs in a reordered dataset");
    std::printf("non-molecular e2e: %zu graphs, %zu graph patterns, %zu retained patterns, %zu arcs; %d passed, %d failed\n",
                data.size(), r.graph_patterns.size(), r.patterns.size(), r.arcs.size(), g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
