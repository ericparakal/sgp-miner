// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// SGP-Miner public API implementation: adapts the public types to the engine.
// The mining pipeline is unchanged; this file only moves the wiring formerly in the command-line tool
// behind the public API.
#include "sgpminer/sgpminer.hpp"

#include <algorithm>
#include <new>
#include <new>
#include <cctype>
#include <chrono>
#include <fstream>

#include "components.hpp"
#include "internal.hpp"
#include "sha256.hpp"
#include "stablegraph/core/partial_order.hpp"
#include "stablegraph/core/pattern_cache.hpp"
#include "stablegraph/core/pruning.hpp"
#include "stablegraph/core/search_driver.hpp"
#include "stablegraph/delta_measure/delta_measure.hpp"
#include "stablegraph/track_a/canonicalizer.hpp"
#include "stablegraph/track_a/tve_graph_reader.hpp"
#include "stablegraph/track_a/frontier.hpp"
#include "stablegraph/track_a/graph_database.hpp"
#include "stablegraph/track_a/track_a_enumerator.hpp"

namespace sgpminer {
namespace {
using namespace stablegraph;

// Support-universe "all transactions": support counted over every input graph; extents handed to the
// stability search are reduced to the scientific universe.
class ScientificUniverseReducer : public core::IEnumerator {
public:
    ScientificUniverseReducer(core::IEnumerator& inner, std::uint64_t universe) : inner_(inner), universe_(universe) {}
    void Init() override { inner_.Init(); }
    core::PatternReport Next(core::UsageDecision d) override {
        core::PatternReport r = inner_.Next(d);
        if (r.end_of_stream) return r;
        std::vector<std::uint64_t> kept;
        for (std::uint64_t x : r.extent.Members()) if (x < universe_) kept.push_back(x);
        r.extent = core::Extent::FromMembers(universe_, kept);
        return r;
    }
    void Materialize(const core::PatternHandle& h) override { inner_.Materialize(h); }
    void Close() override { inner_.Close(); }
    bool SupportsBranchRejection() const override { return inner_.SupportsBranchRejection(); }
private:
    core::IEnumerator& inner_;
    std::uint64_t universe_;
};
// Records every report handed to the stability step (handle token and extent), passing everything through unchanged.
class StreamRecorder : public core::IEnumerator {
public:
    explicit StreamRecorder(core::IEnumerator& inner) : inner_(inner) {}
    void Init() override { inner_.Init(); }
    core::PatternReport Next(core::UsageDecision d) override {
        core::PatternReport r = inner_.Next(d);
        if (!r.end_of_stream) records.push_back({r.handle.OpaqueTokenForEnumeratorUseOnly(), r.extent.Members()});
        return r;
    }
    void Materialize(const core::PatternHandle& h) override { inner_.Materialize(h); }
    void Close() override { inner_.Close(); }
    bool SupportsBranchRejection() const override { return inner_.SupportsBranchRejection(); }
    struct Rec { std::uint64_t token; std::vector<std::uint64_t> extent; };
    std::vector<Rec> records;
private:
    core::IEnumerator& inner_;
};

LabeledGraph ToLabeled(const track_a::Graph& g, const track_a::GraphDatabase& db) {
    LabeledGraph lg;
    for (auto l : g.VertexLabels()) lg.vertex_labels.push_back(db.VertexLabelInterner().TokenFor(l));
    for (const auto& e : g.Edges()) lg.edges.push_back({e.a, e.b, db.EdgeLabelInterner().TokenFor(e.label)});
    return lg;
}
}  // namespace

namespace detail {
UniversePlan PlanUniverse(const Config& config, std::size_t input_graphs) {
    UniversePlan p;
    if (!config.object_universe.empty()) {
        if (config.objects != 0) throw Error("configuration: set either objects or object_universe, not both");
        std::vector<std::uint64_t> u = config.object_universe;
        std::sort(u.begin(), u.end());
        if (std::adjacent_find(u.begin(), u.end()) != u.end()) throw Error("configuration: object_universe has duplicate indices");
        if (!u.empty() && u.back() >= input_graphs) throw Error("configuration: object_universe index out of range");
        p.universe = std::move(u);
    } else {
        const std::uint64_t n = config.objects == 0 ? input_graphs : config.objects;
        if (n > input_graphs) throw Error("objects exceeds the number of input graphs");
        for (std::uint64_t i = 0; i < n; ++i) p.universe.push_back(i);
    }
    p.objects = p.universe.size();
    p.order = p.universe;
    std::vector<char> in_universe(input_graphs, 0);
    for (auto x : p.universe) in_universe[x] = 1;
    for (std::uint64_t i = 0; i < input_graphs; ++i) if (!in_universe[i]) p.order.push_back(i);
    return p;
}

// The graph g in the dataset-independent canonical numbering: labels ranked by text (vertex and edge labels
// separately), the rank-labelled graph canonicalized by the engine's canonicalizer, then written back with texts.
LabeledGraph CanonicalLabeled(const LabeledGraph& g, std::vector<std::uint32_t>* position_to_input) {
    std::vector<std::string> vtok(g.vertex_labels), etok;
    for (const auto& e : g.edges) etok.push_back(e.label);
    std::sort(vtok.begin(), vtok.end()); vtok.erase(std::unique(vtok.begin(), vtok.end()), vtok.end());
    std::sort(etok.begin(), etok.end()); etok.erase(std::unique(etok.begin(), etok.end()), etok.end());
    auto rank = [](const std::vector<std::string>& v, const std::string& t) {
        return static_cast<track_a::LabelId>(std::lower_bound(v.begin(), v.end(), t) - v.begin());
    };
    track_a::Graph canon;
    track_a::Graph built;
    try {
        track_a::GraphBuilder b;
        for (const auto& t : g.vertex_labels) b.AddVertex(rank(vtok, t));
        for (const auto& e : g.edges) b.AddEdge(e.a, e.b, rank(etok, e.label));
        built = b.Build();
    } catch (const std::bad_alloc&) {
        throw ResourceError("pattern identity: resource exhaustion while building the graph");
    } catch (const std::exception& ex) {
        throw Error(std::string("pattern identity: invalid graph: ") + ex.what());
    }
    try {
        const track_a::CanonicalizeResult cr = track_a::Canonicalize(built);
        canon = cr.canonical_graph;
        if (position_to_input) {   // canonical position q corresponds to input vertex labeling[q]
            const auto& labeling = cr.max_labelings.front();
            position_to_input->assign(labeling.begin(), labeling.end());
        }
    } catch (const std::bad_alloc&) {
        throw ResourceError("pattern identity: resource exhaustion during canonicalization (the exhaustive canonical form is "
                            "intended for mined patterns, not for large symmetric host graphs)");
    } catch (const std::exception& ex) {
        throw Error(std::string("pattern identity: internal computation failure during canonicalization: ") + ex.what());
    }
    LabeledGraph out;
    for (auto r : canon.VertexLabels()) out.vertex_labels.push_back(vtok[r]);
    for (const auto& e : canon.Edges()) out.edges.push_back({e.a, e.b, etok[e.label]});
    return out;
}
}  // namespace detail
namespace {
using detail::CanonicalLabeled;
std::string Serialize(const LabeledGraph& c) {
    std::string s = std::string(kPatternIdVersion) + "|n=" + std::to_string(c.vertex_labels.size()) + "|m=" + std::to_string(c.edges.size()) + "|V:";
    for (const auto& t : c.vertex_labels) s += std::to_string(t.size()) + ":" + t;
    s += "|E:";
    for (const auto& e : c.edges) s += std::to_string(e.a) + "-" + std::to_string(e.b) + ":" + std::to_string(e.label.size()) + ":" + e.label + ";";
    return s;
}
}  // namespace

std::string CanonicalSerialization(const LabeledGraph& g) { return Serialize(CanonicalLabeled(g)); }

std::string PatternId(const LabeledGraph& g, const std::string& label_scheme_token) {
    return std::string(kPatternIdVersion) + "." + label_scheme_token + "." + detail::Sha256Hex(CanonicalSerialization(g));
}

ParsedPatternId ParsePatternId(const std::string& id) {
    const auto p1 = id.find('.'), p2 = id.rfind('.');
    if (p1 == std::string::npos || p2 == p1 || id.substr(0, p1) != kPatternIdVersion || id.size() - p2 - 1 != 64)
        throw Error("malformed pattern identifier: " + id);
    return {id.substr(0, p1), id.substr(p1 + 1, p2 - p1 - 1), id.substr(p2 + 1)};
}

namespace {
bool ValidSchemeName(const std::string& n) {
    if (n.empty()) return false;
    for (char c : n) if (!(std::isalnum(static_cast<unsigned char>(c)) || c == '_' || c == '-')) return false;
    return true;
}
std::string LabelFrom(const std::map<std::string, std::string>& attrs, const std::vector<std::string>& names, const char* what) {
    if (names.size() == 1) {
        auto it = attrs.find(names[0]);
        if (it == attrs.end()) throw Error(std::string("label scheme: ") + what + " attribute '" + names[0] + "' missing");
        return it->second;
    }
    std::string out;
    for (const auto& n : names) {
        auto it = attrs.find(n);
        if (it == attrs.end()) throw Error(std::string("label scheme: ") + what + " attribute '" + n + "' missing");
        out += std::to_string(it->second.size()) + ":" + it->second;
    }
    return out;
}
}  // namespace

std::string LabelScheme::definition() const {
    auto list = [](const std::vector<std::string>& v) {
        std::string s = "[";
        for (std::size_t i = 0; i < v.size(); ++i) s += (i ? "," : "") + std::to_string(v[i].size()) + ":" + v[i];
        return s + "]";
    };
    return "v=" + list(vertex_attributes) + ";e=" + list(edge_attributes);
}

std::string LabelScheme::token() const {
    if (!ValidSchemeName(name)) throw Error("label scheme: invalid name '" + name + "' (use letters, digits, '_' or '-')");
    if (vertex_attributes.empty()) throw Error("label scheme: at least one vertex attribute is required");
    const LabelScheme raw = Raw();
    if (name == "raw") {
        if (vertex_attributes != raw.vertex_attributes || edge_attributes != raw.edge_attributes)
            throw Error("label scheme: the name 'raw' is reserved for the built-in raw scheme");
        return "raw";
    }
    return name + "~" + detail::Sha256Hex(definition()).substr(0, 12);
}

LabeledGraph ApplyLabelScheme(const AttributedGraph& g, const LabelScheme& scheme) {
    (void)scheme.token();  // validates
    LabeledGraph out;
    for (const auto& va : g.vertex_attributes) out.vertex_labels.push_back(LabelFrom(va, scheme.vertex_attributes, "vertex"));
    for (const auto& e : g.edges) out.edges.push_back({e.a, e.b, scheme.edge_attributes.empty() ? std::string() : LabelFrom(e.attributes, scheme.edge_attributes, "edge")});
    out.vertex_sources = g.vertex_sources;   // vertex provenance passes through unchanged
    out.object_id = g.object_id;             // adapter-supplied stable object ID passes through unchanged
    return out;
}

Result Mine(const std::vector<AttributedGraph>& graphs, const Config& config) {
    std::vector<LabeledGraph> labelled;
    labelled.reserve(graphs.size());
    for (const auto& g : graphs) labelled.push_back(ApplyLabelScheme(g, config.label_scheme));
    return Mine(labelled, config);
}

std::vector<LabeledGraph> ReadGraphFile(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw Error("cannot open " + path);
    track_a::GraphDatabase db = [&] {
        try { return track_a::LoadTveGraphDatabase(in); }
        catch (const std::exception& e) { throw Error(std::string("invalid graph file: ") + e.what()); }
    }();
    std::vector<LabeledGraph> graphs(db.GraphCount());
    for (std::size_t i = 0; i < db.GraphCount(); ++i) {
        const track_a::Graph& g = db.GetGraph(i);
        for (auto l : g.VertexLabels()) graphs[i].vertex_labels.push_back(db.VertexLabelInterner().TokenFor(l));
        for (const auto& e : g.Edges()) graphs[i].edges.push_back({e.a, e.b, db.EdgeLabelInterner().TokenFor(e.label)});
    }
    return graphs;
}

Result Mine(const std::vector<LabeledGraph>& graphs, const Config& config) {
    if (config.max_pattern_number == 0) throw Error("max_pattern_number: 0 is not supported; use a positive pattern cap");
    const auto t0 = std::chrono::steady_clock::now();
    const std::string scheme_token = config.label_scheme.token();  // validates the scheme before any work
    // Labels are interned in order of appearance (vertices, then edges, graph by graph), exactly as the file loader does.
    const detail::UniversePlan plan = detail::PlanUniverse(config, graphs.size());
    std::vector<const LabeledGraph*> ordered;
    for (std::size_t oi = 0; oi < plan.order.size(); ++oi) ordered.push_back(&graphs[plan.order[oi]]);
    std::unique_ptr<detail::MiningBackend> backend = detail::MakeBackend(config);   // component seam (one factory)
    std::unique_ptr<core::IInterestMeasure> measure_ptr = detail::MakeMeasure(config);
    const std::uint64_t objects = plan.objects;
    const bool all_transactions = config.support_universe == SupportUniverse::kAllTransactions;

    backend->Load(ordered, config, all_transactions ? graphs.size() : objects);
    ScientificUniverseReducer reducer(backend->Enumerator(), objects);
    core::IEnumerator& inner_source = all_transactions ? static_cast<core::IEnumerator&>(reducer) : backend->Enumerator();
    StreamRecorder source(inner_source);

    core::PatternCache cache;
    core::IInterestMeasure& measure = *measure_ptr;
    core::AdaptiveThresholdPolicy policy(config.delta_threshold, config.max_pattern_number,
        config.tie_rule == TieRule::kEvictAllTied ? core::TieRule::kEvictAllTied : core::TieRule::kFailClosed);
    core::SearchDriver driver(cache, source, measure, objects, config.delta_threshold, config.adjust_threshold ? &policy : nullptr);
    try {
        driver.Run();
    } catch (const core::AdaptiveThresholdTieUnresolvedError& e) {
        throw TieUnresolvedError(e.what());
    }

    std::vector<core::PatternCache::Record*> records = driver.LiveRecordsSnapshot();
    std::sort(records.begin(), records.end(), [](const auto* a, const auto* b) {
        const auto x = a->extent.Members(), y = b->extent.Members();
        return x.size() != y.size() ? x.size() > y.size() : x < y; });
    std::vector<core::Extent> extents;
    Result result;
    for (const auto* r : records) {
        extents.push_back(r->extent);
        Pattern p;
        for (std::uint64_t x : r->extent.Members()) p.extent.push_back(plan.order[x]);
        std::sort(p.extent.begin(), p.extent.end());
        p.support = p.extent.size();
        p.delta = r->delta;
        result.patterns.push_back(std::move(p));
    }
    for (const auto& [g, s] : core::ComputeCoveringRelation(extents)) result.arcs.push_back({g, s});

    // Graph patterns passed to the stability step, with persistent identifiers.
    for (const auto& rec : source.records) {
        std::vector<std::uint32_t> sgp_to_engine;
        const LabeledGraph c = CanonicalLabeled(backend->PatternGraph(rec.token), &sgp_to_engine);
        GraphPattern gp;
        gp.canonical = Serialize(c);
        gp.id = std::string(kPatternIdVersion) + "." + scheme_token + "." + detail::Sha256Hex(gp.canonical);
        gp.vertex_labels = c.vertex_labels;
        gp.edges = c.edges;
        for (std::uint64_t x : rec.extent) gp.extent.push_back(plan.order[x]);
        std::sort(gp.extent.begin(), gp.extent.end());
        if (config.collect_occurrences) {
            // Engine occurrences are in the engine's canonical numbering; the backend translates positions for us.
            for (Occurrence o : backend->Occurrences(rec.token, sgp_to_engine, objects)) {
                o.graph = plan.order[o.graph];
                if (!graphs[o.graph].vertex_sources.empty())
                    for (std::uint32_t hv : o.host_vertex) o.host_source.push_back(graphs[o.graph].vertex_sources[hv]);
                gp.occurrences.push_back(std::move(o));
            }
        }
        result.graph_patterns.push_back(std::move(gp));
    }

    RunRecord& rec = result.record;
    rec.config = config;
    rec.object_universe = plan.universe;
    rec.input_graphs = graphs.size();
    rec.objects = objects;
    rec.final_threshold = driver.CurrentHardThreshold();
    rec.label_scheme_token = scheme_token;
    rec.label_scheme_definition = config.label_scheme.definition();
    rec.provenance = config.provenance;
    rec.wall_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    rec.diagnostics = backend->Diagnostics();
    return result;
}

}  // namespace sgpminer
