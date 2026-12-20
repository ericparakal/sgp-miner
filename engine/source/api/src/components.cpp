// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Component seam: the engine components behind one factory. No general plug-in framework.
#include "components.hpp"

#include <optional>

#include "stablegraph/delta_measure/delta_measure.hpp"
#include "stablegraph/track_a/frontier.hpp"
#include "stablegraph/track_a/graph_database.hpp"
#include "stablegraph/track_a/track_a_enumerator.hpp"

namespace sgpminer {
const char* Name(EnumerationBackend b) { return b == EnumerationBackend::kTrackA ? "track_a" : "unsupported"; }
const char* Name(InterestMeasure m) { return m == InterestMeasure::kDeltaStability ? "delta_stability" : "unsupported"; }
}  // namespace sgpminer

namespace sgpminer::detail {
namespace {
using namespace stablegraph;

class TrackABackend : public MiningBackend {
public:
    void Load(const std::vector<const LabeledGraph*>& graphs, const Config& config, std::uint64_t support_universe_size) override {
        for (std::size_t gi = 0; gi < graphs.size(); ++gi) {
            const LabeledGraph& lg = *graphs[gi];
            if (!lg.vertex_sources.empty() && lg.vertex_sources.size() != lg.vertex_labels.size())
                throw Error("input graph " + std::to_string(gi) + ": vertex_sources must be empty or have one entry per vertex");
            try {
                track_a::GraphBuilder b;
                for (const std::string& t : lg.vertex_labels) b.AddVertex(db_.VertexLabelInterner().Intern(t));
                for (const auto& e : lg.edges) b.AddEdge(e.a, e.b, db_.EdgeLabelInterner().Intern(e.label));
                db_.AddGraph(b.Build());
            } catch (const Error&) {
                throw;
            } catch (const std::exception& ex) {
                throw Error("invalid input graph " + std::to_string(gi) + ": " + ex.what());
            }
        }
        view_.emplace(db_, support_universe_size);
        enumerator_.emplace(*view_, config.min_support, config.max_graph_size);
        enumerator_->SetReportSingleVertex(config.include_single_vertex);
    }
    core::IEnumerator& Enumerator() override { return *enumerator_; }
    LabeledGraph PatternGraph(std::uint64_t token) const override {
        const track_a::Graph& g = enumerator_->NodeForTesting(token).canon.canonical_graph;
        LabeledGraph lg;
        for (auto l : g.VertexLabels()) lg.vertex_labels.push_back(db_.VertexLabelInterner().TokenFor(l));
        for (const auto& e : g.Edges()) lg.edges.push_back({e.a, e.b, db_.EdgeLabelInterner().TokenFor(e.label)});
        return lg;
    }
    std::vector<Occurrence> Occurrences(std::uint64_t token, const std::vector<std::uint32_t>& sgp_to_engine,
                                        std::uint64_t objects) const override {
        std::vector<Occurrence> out;
        const auto& store = enumerator_->NodeForTesting(token).embeddings;
        for (std::size_t i = 0; i < store.size(); ++i) {
            const std::uint64_t host = store.graph_id(i);
            if (host >= objects) continue;
            const auto* engine_map = store.mapping(i);
            Occurrence o;
            o.graph = host;
            for (std::uint32_t q : sgp_to_engine) o.host_vertex.push_back(engine_map[q]);
            out.push_back(std::move(o));
        }
        return out;
    }
    std::map<std::string, double> Diagnostics() const override {
        const auto& c = enumerator_->Counters();
        const auto& cc = enumerator_->CanonicalizationCacheForTesting();
        return {{"expansions", double(c.expansions)}, {"raw_extensions", double(c.raw_extensions)},
                {"host_edges_filtered_by_edge_type", double(c.raw_extensions_edge_filtered)},
                {"descriptors", double(c.descriptors)},
                {"descriptors_pruned_before_canonicalization", double(c.descriptors_pruned_before_canon)},
                {"canonical_form_requests", double(cc.TotalCalls())}, {"canonicalizations_performed", double(cc.Misses())},
                {"distinct_candidate_graphs", double(cc.UniqueEntries())}, {"canonical_parent_tests", double(c.parent_tests)},
                {"frequent_children", double(c.children_frequent)}, {"occurrences_stored", double(c.occurrences_stored)}};
    }

private:
    track_a::GraphDatabase db_;
    std::optional<track_a::GraphDatabaseView> view_;
    std::optional<track_a::TrackAEnumerator> enumerator_;
};
}  // namespace

void ValidateComponents(const Config& config) {
    if (config.backend != EnumerationBackend::kTrackA) throw Error("unsupported enumeration backend");
    if (config.measure != InterestMeasure::kDeltaStability) throw Error("unsupported interest measure");
}

std::unique_ptr<MiningBackend> MakeBackend(const Config& config) {
    ValidateComponents(config);
    switch (config.backend) {
        case EnumerationBackend::kTrackA: return std::make_unique<TrackABackend>();
    }
    throw Error("unsupported enumeration backend");
}

std::unique_ptr<stablegraph::core::IInterestMeasure> MakeMeasure(const Config& config) {
    switch (config.measure) {
        case InterestMeasure::kDeltaStability: return std::make_unique<delta_measure::DeltaInterestMeasure>();
    }
    throw Error("unsupported interest measure");
}

}  // namespace sgpminer::detail
