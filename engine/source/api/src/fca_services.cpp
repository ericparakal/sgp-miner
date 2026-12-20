// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Generic services for the FCA layer: pattern containment and exact intents.
// Domain-neutral: works on Graph Contract v1 labelled graphs only.
#include <algorithm>
#include <chrono>
#include <map>
#include <set>

#include "sgpminer/sgpminer.hpp"
#include "components.hpp"
#include "internal.hpp"
#include "sha256.hpp"
#include "stablegraph/core/extent.hpp"
#include "stablegraph/core/enumerator.hpp"
#include "stablegraph/track_a/canonicalizer.hpp"
#include "stablegraph/track_a/graph_database.hpp"
#include "stablegraph/track_a/track_a_enumerator.hpp"

namespace sgpminer {
namespace {
using namespace stablegraph;

// ---- Containment (backtracking subgraph isomorphism) ----
struct Adj {
    std::vector<std::map<std::uint32_t, std::string>> nbr;  // neighbour -> edge label
    explicit Adj(const LabeledGraph& g) : nbr(g.vertex_labels.size()) {
        for (const auto& e : g.edges) {
            if (e.a >= nbr.size() || e.b >= nbr.size() || e.a == e.b) throw Error("ContainsPattern: invalid graph");
            nbr[e.a][e.b] = e.label;
            nbr[e.b][e.a] = e.label;
        }
    }
};

// Backtracking over pattern vertices in `order`; calls `found` for every complete injective label- and
// edge-preserving map. `found` returns false to stop the search.
template <class F>
bool Search(const LabeledGraph& p, const Adj& pa, const LabeledGraph& h, const Adj& ha, const std::vector<std::uint32_t>& order,
            std::size_t k, std::vector<std::int64_t>& map, std::vector<char>& used, F&& found) {
    if (k == order.size()) return found(map);
    const std::uint32_t u = order[k];
    for (std::uint32_t x = 0; x < h.vertex_labels.size(); ++x) {
        if (used[x] || h.vertex_labels[x] != p.vertex_labels[u] || ha.nbr[x].size() < pa.nbr[u].size()) continue;
        bool ok = true;
        for (const auto& [w, label] : pa.nbr[u]) {
            if (map[w] < 0) continue;
            auto it = ha.nbr[x].find(static_cast<std::uint32_t>(map[w]));
            if (it == ha.nbr[x].end() || it->second != label) { ok = false; break; }
        }
        if (!ok) continue;
        map[u] = x; used[x] = 1;
        const bool go_on = Search(p, pa, h, ha, order, k + 1, map, used, found);
        map[u] = -1; used[x] = 0;
        if (!go_on) return false;
    }
    return true;
}

// Pattern vertices ordered so that each (after the first of its component) is adjacent to an earlier one.
std::vector<std::uint32_t> ConnectedOrder(const Adj& pa, std::size_t n) {
    std::vector<std::uint32_t> order;
    std::vector<char> seen(n, 0);
    for (std::uint32_t s0 = 0; s0 < n; ++s0) {
        if (seen[s0]) continue;
        std::vector<std::uint32_t> queue{s0}; seen[s0] = 1;
        for (std::size_t q = 0; q < queue.size(); ++q) {
            order.push_back(queue[q]);
            for (const auto& [w, l] : pa.nbr[queue[q]]) if (!seen[w]) { seen[w] = 1; queue.push_back(w); }
        }
    }
    return order;
}

bool Subset(const core::Extent& e, const core::Extent& t) {   // e ⊆ t
    const auto& we = e.RawWordsForAlgebraUseOnly();
    const auto& wt = t.RawWordsForAlgebraUseOnly();
    for (std::size_t i = 0; i < we.size(); ++i) if (we[i] & ~wt[i]) return false;
    return true;
}
}  // namespace

bool ContainsPattern(const LabeledGraph& pattern, const LabeledGraph& host) {
    return !FindOccurrences(pattern, host, 1).empty();
}

std::vector<Occurrence> FindOccurrences(const LabeledGraph& pattern, const LabeledGraph& host, std::size_t limit) {
    std::vector<Occurrence> out;
    const std::size_t n = pattern.vertex_labels.size();
    if (!host.vertex_sources.empty() && host.vertex_sources.size() != host.vertex_labels.size())
        throw Error("FindOccurrences: host vertex_sources must be empty or have one entry per vertex");
    if (n == 0) { out.push_back({}); return out; }
    if (n > host.vertex_labels.size() || pattern.edges.size() > host.edges.size()) return out;
    const Adj pa(pattern), ha(host);
    const std::vector<std::uint32_t> order = ConnectedOrder(pa, n);
    std::vector<std::int64_t> map(n, -1);
    std::vector<char> used(host.vertex_labels.size(), 0);
    Search(pattern, pa, host, ha, order, 0, map, used, [&](const std::vector<std::int64_t>& m) {
        Occurrence o;
        for (std::size_t v = 0; v < n; ++v) o.host_vertex.push_back(static_cast<std::uint32_t>(m[v]));
        if (!host.vertex_sources.empty()) for (std::uint32_t hv : o.host_vertex) o.host_source.push_back(host.vertex_sources[hv]);
        out.push_back(std::move(o));
        return limit == 0 || out.size() < limit;
    });
    return out;
}

std::vector<std::size_t> MaximalElements(const std::vector<LabeledGraph>& patterns) {
    std::vector<std::string> ids;
    for (const auto& p : patterns) ids.push_back(PatternId(p));
    std::vector<std::size_t> out;
    for (std::size_t i = 0; i < patterns.size(); ++i) {
        bool maximal = true;
        for (std::size_t j = 0; j < patterns.size() && maximal; ++j) {
            if (i == j || ids[i] == ids[j]) continue;
            if (patterns[j].vertex_labels.size() < patterns[i].vertex_labels.size()) continue;
            if (patterns[j].edges.size() < patterns[i].edges.size()) continue;
            if (ContainsPattern(patterns[i], patterns[j])) maximal = false;
        }
        if (maximal) out.push_back(i);
    }
    return out;
}

EnumerationResult EnumerateFrequent(const std::vector<LabeledGraph>& graphs, const Config& config,
                                    const ExpansionPredicate& expand, const OutputFilter& output,
                                    const std::function<void(const GraphPattern&)>& sink) {
    const auto t0 = std::chrono::steady_clock::now();
    const std::string scheme_token = config.label_scheme.token();
    if (expand.caller_defined && !expand.caller_declares_hereditary_failure)
        throw Error("EnumerateFrequent: a caller-defined expansion predicate must declare hereditary failure");
    const detail::UniversePlan plan = detail::PlanUniverse(config, graphs.size());
    std::vector<const LabeledGraph*> ordered;
    for (std::size_t oi = 0; oi < plan.order.size(); ++oi) ordered.push_back(&graphs[plan.order[oi]]);
    detail::ValidateComponents(config);                                            // component seam (one factory)
    std::unique_ptr<detail::MiningBackend> backend = detail::MakeBackend(config);
    const std::uint64_t objects = plan.objects;
    const bool all_transactions = config.support_universe == SupportUniverse::kAllTransactions;
    backend->Load(ordered, config, all_transactions ? graphs.size() : objects);
    core::IEnumerator& en = backend->Enumerator();

    // Targets are given in input-graph indices; translate to internal indices.
    std::vector<std::uint64_t> to_internal(graphs.size(), 0);
    for (std::size_t i = 0; i < plan.order.size(); ++i) to_internal[plan.order[i]] = i;
    std::vector<core::Extent> targets;
    for (const auto& t : expand.extent_contains_any) {
        std::vector<std::uint64_t> m;
        for (auto x : t) { if (x >= graphs.size()) throw Error("EnumerateFrequent: target extent index out of range");
                           const std::uint64_t k = to_internal[x]; if (k < objects) m.push_back(k); }
        std::sort(m.begin(), m.end());
        targets.push_back(core::Extent::FromMembers(objects, m));
    }

    EnumerationResult out;
    out.exactness_conditional = static_cast<bool>(expand.caller_defined);
    en.Init();
    core::UsageDecision decision = core::UsageDecision::Expand;
    while (true) {
        core::PatternReport r = en.Next(decision);
        if (r.end_of_stream) break;
        // Scientific extent: members in 0..objects-1. Support: the count in the configured support universe — all input
        // graphs under SupportUniverse::kAllTransactions, the object universe otherwise. The enumerator's report extent
        // is taken over exactly that support universe (the view), so its size is the configured support.
        const std::vector<std::uint64_t> support_members = r.extent.Members();
        std::vector<std::uint64_t> internal_members, members;
        for (std::uint64_t x : support_members) if (x < objects) { internal_members.push_back(x); members.push_back(plan.order[x]); }
        std::sort(members.begin(), members.end());
        const LabeledGraph engine_graph = backend->PatternGraph(r.handle.OpaqueTokenForEnumeratorUseOnly());
        PatternInfo info{&members, static_cast<std::uint64_t>(support_members.size()),
                         static_cast<std::uint32_t>(engine_graph.vertex_labels.size()),
                         static_cast<std::uint32_t>(engine_graph.edges.size())};
        bool keep = true;
        if (expand.support_at_least && info.support < expand.support_at_least) keep = false;
        if (keep && expand.max_vertices && info.vertices > expand.max_vertices) keep = false;
        if (keep && !targets.empty()) {
            const core::Extent t = core::Extent::FromMembers(objects, internal_members);
            bool any = false;
            for (const auto& e : targets) if (Subset(e, t)) { any = true; break; }
            keep = any;
        }
        if (keep && expand.caller_defined) keep = expand.caller_defined(info);
        decision = keep ? core::UsageDecision::Expand : core::UsageDecision::Reject;
        if (!keep) { ++out.pruned; continue; }
        ++out.enumerated;
        bool pass = true;
        if (output.min_support && info.support < output.min_support) pass = false;
        if (output.max_support && info.support > output.max_support) pass = false;
        if (output.min_vertices && info.vertices < output.min_vertices) pass = false;
        if (output.max_vertices && info.vertices > output.max_vertices) pass = false;
        if (pass && output.caller_defined) pass = output.caller_defined(info);
        if (!pass) continue;
        ++out.output;
        LabeledGraph lg;
        lg = engine_graph;
        GraphPattern gp;
        const LabeledGraph c = detail::CanonicalLabeled(lg);   // same function as the pattern identity
        gp.canonical = CanonicalSerialization(lg);
        gp.id = std::string(kPatternIdVersion) + "." + scheme_token + "." + detail::Sha256Hex(gp.canonical);
        gp.vertex_labels = c.vertex_labels;
        gp.edges = c.edges;
        gp.extent = members;
        if (sink) sink(gp); else out.patterns.push_back(std::move(gp));
    }
    out.record.config = config;
    out.record.object_universe = plan.universe;
    out.record.input_graphs = graphs.size();
    out.record.objects = objects;
    out.record.label_scheme_token = scheme_token;
    out.record.label_scheme_definition = config.label_scheme.definition();
    out.record.provenance = config.provenance;
    out.record.wall_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    out.record.diagnostics = {{"enumerated", double(out.enumerated)}, {"output", double(out.output)}, {"pruned", double(out.pruned)},
                              {"exactness_conditional", out.exactness_conditional ? 1.0 : 0.0}};
    if (out.exactness_conditional) out.record.provenance["sgpminer.expansion_predicate"] = "caller-defined; hereditary failure declared by caller, not platform-proved";
    return out;
}

IntentResult ComputeIntents(const std::vector<LabeledGraph>& graphs, const Result& mined) {
    const auto t0 = std::chrono::steady_clock::now();
    const Config& config = mined.record.config;   // single source of truth
    const std::uint64_t objects = mined.record.objects;
    ExpansionPredicate expand;   // built-in predicate: extent contains at least one retained extent
    for (const auto& p : mined.patterns) expand.extent_contains_any.push_back(p.extent);
    IntentResult out;
    out.intents.assign(mined.patterns.size(), {});
    if (mined.patterns.empty()) { out.record = mined.record; return out; }
    EnumerationResult er = EnumerateFrequent(graphs, config, expand, OutputFilter{});
    std::vector<core::Extent> retained;
    for (auto x : mined.record.object_universe) if (x >= graphs.size()) throw Error("ComputeIntents: an object universe member is not an input graph");   // an index outside the input graphs is refused
    std::vector<std::uint64_t> pos(graphs.size(), 0);
    for (std::size_t i = 0; i < mined.record.object_universe.size(); ++i) pos[mined.record.object_universe[i]] = i;
    auto to_bits = [&](const std::vector<std::uint64_t>& ext) {
        std::vector<std::uint64_t> m; for (auto x : ext) m.push_back(pos[x]); std::sort(m.begin(), m.end());
        return core::Extent::FromMembers(objects, m); };
    for (const auto& p : mined.patterns) retained.push_back(to_bits(p.extent));
    for (std::size_t idx = 0; idx < er.patterns.size(); ++idx) {
        const core::Extent t = to_bits(er.patterns[idx].extent);
        for (std::size_t i = 0; i < retained.size(); ++i) if (Subset(retained[i], t)) out.intents[i].push_back(idx);
    }
    out.graph_patterns = std::move(er.patterns);
    out.record = mined.record;
    out.record.wall_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    out.record.diagnostics = {{"intent_pass_graphs_kept", double(out.graph_patterns.size())}};
    return out;
}

bool SameRunConfiguration(const Config& a, const Config& b) {
    return a.objects == b.objects && a.object_universe == b.object_universe && a.backend == b.backend && a.measure == b.measure &&
           a.min_support == b.min_support && a.delta_threshold == b.delta_threshold && a.max_pattern_number == b.max_pattern_number &&
           a.adjust_threshold == b.adjust_threshold && a.max_graph_size == b.max_graph_size &&
           a.include_single_vertex == b.include_single_vertex && a.support_universe == b.support_universe &&
           a.tie_rule == b.tie_rule && a.label_scheme.token() == b.label_scheme.token() && a.object_id_scheme == b.object_id_scheme;
}

IntentResult ComputeIntents(const std::vector<LabeledGraph>& graphs, const Config& config, const Result& mined) {
    if (!SameRunConfiguration(config, mined.record.config))
        throw Error("ComputeIntents: the supplied configuration differs from the run configuration (the run configuration is the single source of truth)");
    return ComputeIntents(graphs, mined);
}

}  // namespace sgpminer
