// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see frontier.hpp for the contract this implements. Written
// written from the specification of the full canonical-
// child accumulation rule.
//

#include "stablegraph/track_a/frontier.hpp"

#include <algorithm>
#include <map>
#include <memory>
#include <tuple>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <set>

#include "stablegraph/track_a/canonical_parent.hpp"
#include "stablegraph/track_a/growth_grammar.hpp"

namespace stablegraph::track_a {

using stablegraph::core::Extent;

namespace {

Extent ExtentFromGraphIds(std::size_t universe, const std::set<GraphId>& ids) {
    std::vector<std::uint64_t> members;
    members.reserve(ids.size());
    for (GraphId g : ids) members.push_back(static_cast<std::uint64_t>(g));
    return Extent::FromMembers(universe, std::move(members));
}

}  // namespace

std::vector<TrackAFrontierNode> BuildRoots(const GraphDatabaseView& view, std::uint64_t min_support,
                                            CanonicalizationCache& cache) {
    std::set<LabelId> labels_seen;
    for (GraphId gid = 0; gid < view.ScientificGraphCount(); ++gid) {
        const Graph& g = view.GetScientificGraph(gid);
        for (LabelId lbl : g.VertexLabels()) labels_seen.insert(lbl);
    }

    std::vector<TrackAFrontierNode> roots;
    for (LabelId lbl : labels_seen) {  // std::set iterates ascending -> deterministic
        GraphBuilder b;
        b.AddVertex(lbl);
        Graph topology = b.Build();

        TrackAFrontierNode node;
        node.canon = cache.GetOrCompute(topology);

        std::set<GraphId> support_graphs;
        for (GraphId gid = 0; gid < view.ScientificGraphCount(); ++gid) {
            const Graph& g = view.GetScientificGraph(gid);
            for (VertexId v = 0; v < g.VertexCount(); ++v) {
                if (g.VertexLabels()[v] == lbl) {
                    node.embeddings.push_back(Embedding{gid, {v}});
                    support_graphs.insert(gid);
                }
            }
        }
        node.support = support_graphs.size();
        if (node.support < min_support) continue;
        node.extent = ExtentFromGraphIds(view.ScientificGraphCount(), support_graphs);
        roots.push_back(std::move(node));
    }
    return roots;
}

std::vector<RawChildOccurrence> GenerateRawExtensions(const TrackAFrontierNode& parent,
                                                       const GraphDatabaseView& view,
                                                       std::int64_t max_graph_size) {
    std::vector<RawChildOccurrence> result;
    const Graph& parent_topology = parent.canon.canonical_graph;
    const bool allow_vertex_extension =
        (max_graph_size == -1) || (static_cast<std::int64_t>(parent_topology.VertexCount()) < max_graph_size);

    for (const Embedding& emb : parent.embeddings) {
        const Graph& host = view.GetScientificGraph(emb.graph_id);

        if (allow_vertex_extension) {
            for (VertexId p = 0; p < parent_topology.VertexCount(); ++p) {
                VertexId host_p = emb.pattern_to_host[p];
                for (const Edge& he : host.Edges()) {
                    VertexId neighbor;
                    if (he.a == host_p) neighbor = he.b;
                    else if (he.b == host_p) neighbor = he.a;
                    else continue;

                    bool used = false;
                    for (VertexId used_v : emb.pattern_to_host) {
                        if (used_v == neighbor) { used = true; break; }
                    }
                    if (used) continue;

                    VertexExtension ext{p, host.VertexLabels()[neighbor], he.label};
                    Graph raw_topology = ApplyVertexExtension(parent_topology, ext);
                    Embedding raw_emb = emb;
                    raw_emb.pattern_to_host.push_back(neighbor);
                    result.push_back({std::move(raw_topology), std::move(raw_emb)});
                }
            }
        }

        for (VertexId p = 0; p < parent_topology.VertexCount(); ++p) {
            for (VertexId q = p + 1; q < parent_topology.VertexCount(); ++q) {
                bool adjacent = false;
                for (const Edge& pe : parent_topology.Edges()) {
                    if ((pe.a == p && pe.b == q) || (pe.a == q && pe.b == p)) { adjacent = true; break; }
                }
                if (adjacent) continue;

                VertexId host_p = emb.pattern_to_host[p];
                VertexId host_q = emb.pattern_to_host[q];
                LabelId label = 0;
                bool found = false;
                for (const Edge& he : host.Edges()) {
                    if ((he.a == host_p && he.b == host_q) || (he.a == host_q && he.b == host_p)) {
                        label = he.label;
                        found = true;
                        break;
                    }
                }
                if (!found) continue;

                EdgeClosing closing{p, q, label};
                Graph raw_topology = ApplyEdgeClosing(parent_topology, closing);
                result.push_back({std::move(raw_topology), emb});
            }
        }
    }
    return result;
}

// (Order-preserving deduplication lives in EmbeddingStore::DeduplicateExact.)

FrequentEdgeTypes ComputeFrequentEdgeTypes(const GraphDatabaseView& view, std::uint64_t min_support) {
    std::map<std::tuple<LabelId, LabelId, LabelId>, std::uint64_t> type_support;
    for (GraphId gid = 0; gid < view.ScientificGraphCount(); ++gid) {
        const Graph& g = view.GetScientificGraph(gid);
        std::set<std::tuple<LabelId, LabelId, LabelId>> seen;
        for (const Edge& e : g.Edges()) {
            const LabelId a = g.VertexLabels()[e.a], b = g.VertexLabels()[e.b];
            seen.insert(a <= b ? std::make_tuple(a, b, e.label) : std::make_tuple(b, a, e.label));
        }
        for (const auto& t : seen) ++type_support[t];
    }
    FrequentEdgeTypes result;
    for (const auto& [t, sup] : type_support) if (sup >= min_support) result.insert(t);
    return result;
}

std::vector<TrackAFrontierNode> AccumulateChildren(const TrackAFrontierNode& parent,
                                                    const GraphDatabaseView& view,
                                                    std::uint64_t min_support,
                                                    std::int64_t max_graph_size,
                                                    CanonicalizationCache& cache) {
    return AccumulateChildren(parent, view, min_support, max_graph_size, cache, nullptr, nullptr);
}

std::vector<TrackAFrontierNode> AccumulateChildren(const TrackAFrontierNode& parent,
                                                    const GraphDatabaseView& view,
                                                    std::uint64_t min_support,
                                                    std::int64_t max_graph_size,
                                                    CanonicalizationCache& cache,
                                                    const FrequentEdgeTypes* frequent_edge_types_in,
                                                    ExpansionCounters* counters_in) {
    ExpansionCounters local_counters;   // caller-owned counters; never global
    ExpansionCounters& counters = counters_in ? *counters_in : local_counters;
    // Optimisation: same raw extensions, visited in the
    // same order as GenerateRawExtensions; identical results. Each distinct extension
    // descriptor (vertex extension p/vertex label/edge label, or closing p/q/edge label)
    // yields the same raw topology for every embedding, so its canonical form, acceptance
    // and canonical labeling are computed once. Host adjacency replaces full edge
    // scans. Acceptance is memoized per child canonical form.
    struct Group {
        CanonicalizeResult canon;
        EmbeddingStore embeddings;
    };
    std::vector<Group> groups;

    const Graph& pt = parent.canon.canonical_graph;
    const VertexId n = static_cast<VertexId>(pt.VertexCount());
    const bool allow_vertex_extension =
        (max_graph_size == -1) || (static_cast<std::int64_t>(n) < max_graph_size);
    std::vector<std::vector<char>> padj(n, std::vector<char>(n, 0));
    for (const Edge& e : pt.Edges()) { padj[e.a][e.b] = 1; padj[e.b][e.a] = 1; }

    using FormKey = std::pair<std::uint32_t, Code>;
    using DescKey = std::tuple<int, VertexId, LabelId, LabelId>;
    struct Slot { bool accept = false; std::size_t group = 0; Labeling labeling; };
    std::vector<std::unique_ptr<Slot>> slot_of_desc;  // indexed by descriptor, replaces an ordered map
    std::map<FormKey, bool> accept_memo;
    std::map<FormKey, std::size_t> group_of_form;

    auto resolve = [&](std::size_t desc, auto&& make_raw) -> const Slot& {
        if (slot_of_desc[desc]) return *slot_of_desc[desc];
        Graph raw = make_raw();
        const CanonicalizeResult& cref = cache.GetOrCompute(raw);
        const FormKey fk{cref.form.n, cref.form.max_code};
        bool accept;
        auto am = accept_memo.find(fk);
        if (am == accept_memo.end()) {
            CanonicalizeResult R = CanonicalParentClass(raw, cache);
            ++counters.parent_tests;
            accept = (R.form == parent.canon.form);
            accept_memo.emplace(fk, accept);
        } else {
            accept = am->second;
        }
        Slot slot;
        slot.accept = accept;
        if (accept) {
            slot.labeling = cref.max_labelings.front();
            auto g = group_of_form.find(fk);
            if (g == group_of_form.end()) {
                Group grp;
                grp.canon = cref;
                groups.push_back(std::move(grp));
                slot.group = groups.size() - 1;
                group_of_form.emplace(fk, slot.group);
            } else {
                slot.group = g->second;
            }
        }
        slot_of_desc[desc] = std::make_unique<Slot>(std::move(slot));
        return *slot_of_desc[desc];
    };

    // ---- Optimisation: rare edge-type pre-filter ----------------------------------------
    // An edge type is (smaller endpoint label, larger endpoint label, edge label). Every
    // embedding of a pattern maps each pattern edge onto a host edge of the same type, so a
    // pattern containing an edge type whose support is below min_support is itself below
    // min_support. Extensions adding such an edge can therefore never yield a frequent child
    // and are skipped (exact; support counted over the same scientific universe).
    using EdgeType = std::tuple<LabelId, LabelId, LabelId>;
    auto edge_type = [](LabelId a, LabelId b, LabelId e) {
        return a <= b ? EdgeType{a, b, e} : EdgeType{b, a, e};
    };
    FrequentEdgeTypes local_types;
    if (frequent_edge_types_in == nullptr) {
        local_types = ComputeFrequentEdgeTypes(view, min_support);
        frequent_edge_types_in = &local_types;
    }
    const FrequentEdgeTypes& frequent_edge_types = *frequent_edge_types_in;

    std::unordered_map<GraphId, std::vector<std::vector<std::pair<VertexId, LabelId>>>> host_adjacency;
    auto adjacency_of = [&](GraphId gid, const Graph& host) -> const std::vector<std::vector<std::pair<VertexId, LabelId>>>& {
        auto it = host_adjacency.find(gid);
        if (it != host_adjacency.end()) return it->second;
        std::vector<std::vector<std::pair<VertexId, LabelId>>> adj(host.VertexCount());
        for (const Edge& he : host.Edges()) {   // host edge order preserved per vertex
            // Edges of infrequent type are left out of the adjacency (see above).
            if (!frequent_edge_types.count(edge_type(host.VertexLabels()[he.a], host.VertexLabels()[he.b], he.label))) { ++counters.raw_extensions_edge_filtered; continue; }
            adj[he.a].push_back({he.b, he.label});
            adj[he.b].push_back({he.a, he.label});
        }
        return host_adjacency.emplace(gid, std::move(adj)).first->second;
    };

    auto emit = [&](const Slot& slot, GraphId gid, const std::vector<VertexId>& raw_map) {
        std::vector<VertexId> canonical_mapping(raw_map.size());
        for (std::size_t pos = 0; pos < raw_map.size(); ++pos) canonical_mapping[pos] = raw_map[slot.labeling[pos]];
        groups[slot.group].embeddings.push_back(gid, canonical_mapping.data(), static_cast<std::uint32_t>(canonical_mapping.size()));
    };

    // ---- Pass 1: record every raw extension occurrence, in the original visit order --------
    struct PendingOcc { std::size_t desc; std::size_t emb_index; VertexId neighbor; bool vertex_ext; };
    std::vector<PendingOcc> pending;
    struct DescKeyHash {
        std::size_t operator()(const DescKey& k) const noexcept {
            const auto& [a, b, c, d] = k;
            std::uint64_t h = static_cast<std::uint64_t>(a) * 0x9e3779b97f4a7c15ULL;
            h ^= static_cast<std::uint64_t>(b) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
            h ^= static_cast<std::uint64_t>(c) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
            h ^= static_cast<std::uint64_t>(d) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
            return static_cast<std::size_t>(h);
        }
    };
    std::unordered_map<DescKey, std::size_t, DescKeyHash> desc_index;  // lookup only; order kept in descs
    std::vector<DescKey> descs;
    std::vector<std::vector<GraphId>> desc_graphs;
    auto desc_of = [&](const DescKey& k) {
        auto it = desc_index.find(k);
        if (it != desc_index.end()) return it->second;
        descs.push_back(k); desc_graphs.emplace_back();
        return desc_index.emplace(k, descs.size() - 1).first->second;
    };
    for (std::size_t ei = 0; ei < parent.embeddings.size(); ++ei) {
        const GraphId emb_gid = parent.embeddings.graph_id(ei);
        const VertexId* emb_map = parent.embeddings.mapping(ei);  // direct access, no copy
        const Graph& host = view.GetScientificGraph(emb_gid);
        const auto& adj = adjacency_of(emb_gid, host);
        if (allow_vertex_extension) {
            for (VertexId p = 0; p < n; ++p) {
                const VertexId host_p = emb_map[p];
                for (const auto& [neighbor, edge_label] : adj[host_p]) {
                    if (std::find(emb_map, emb_map + n, neighbor) != emb_map + n) continue;
                    const LabelId vlabel = host.VertexLabels()[neighbor];
                    const std::size_t d = desc_of(DescKey{0, p, vlabel, edge_label});
                    desc_graphs[d].push_back(emb_gid);
                    pending.push_back({d, ei, neighbor, true});
                }
            }
        }
        for (VertexId p = 0; p < n; ++p) {
            for (VertexId q = p + 1; q < n; ++q) {
                if (padj[p][q]) continue;
                const VertexId host_p = emb_map[p], host_q = emb_map[q];
                bool found = false; LabelId label = 0;
                for (const auto& [nb, el] : adj[host_p]) if (nb == host_q) { label = el; found = true; break; }
                if (!found) continue;
                const std::size_t d = desc_of(DescKey{1, p, static_cast<LabelId>(q), label});
                desc_graphs[d].push_back(emb_gid);
                pending.push_back({d, ei, 0, false});
            }
        }
    }

    // ---- Optimisation: support upper bound before canonicalization -------------------
    // Each descriptor has one raw topology. Descriptors are bucketed by an isomorphism
    // invariant of that topology (vertex count, edge count, sorted vertex labels, sorted edge
    // types, sorted degree sequence). All descriptors of one canonical child class have
    // isomorphic raw topologies, hence the same invariant, hence lie in one bucket; the class
    // support is therefore at most the number of distinct graphs over its bucket. A bucket
    // below min_support contains only infrequent classes, so its descriptors are skipped
    // before any canonical-form or canonical-parent computation (exact).
    std::vector<Graph> raw_topologies;
    raw_topologies.reserve(descs.size());
    std::map<std::vector<std::uint64_t>, std::vector<std::size_t>> buckets;
    for (std::size_t d = 0; d < descs.size(); ++d) {
        const auto& [kind, a, b, c] = descs[d];
        raw_topologies.push_back(kind == 0 ? ApplyVertexExtension(pt, VertexExtension{a, b, c})
                                           : ApplyEdgeClosing(pt, EdgeClosing{a, static_cast<VertexId>(b), c}));
        const Graph& g = raw_topologies.back();
        std::vector<std::uint64_t> inv{g.VertexCount(), g.Edges().size()};
        std::vector<std::uint64_t> labels(g.VertexLabels().begin(), g.VertexLabels().end());
        std::sort(labels.begin(), labels.end());
        std::vector<std::uint64_t> degree(g.VertexCount(), 0);
        std::vector<std::uint64_t> types;
        for (const Edge& e : g.Edges()) {
            ++degree[e.a]; ++degree[e.b];
            const auto [x, y, z] = edge_type(g.VertexLabels()[e.a], g.VertexLabels()[e.b], e.label);
            types.push_back((static_cast<std::uint64_t>(x) << 42) ^ (static_cast<std::uint64_t>(y) << 21) ^ z);
        }
        std::sort(types.begin(), types.end());
        std::sort(degree.begin(), degree.end());
        inv.insert(inv.end(), labels.begin(), labels.end());
        inv.push_back(~0ULL); inv.insert(inv.end(), types.begin(), types.end());
        inv.push_back(~0ULL); inv.insert(inv.end(), degree.begin(), degree.end());
        buckets[inv].push_back(d);
    }
    std::vector<std::uint32_t> graph_stamp(view.ScientificGraphCount(), 0);
    std::uint32_t stamp_generation = 0;
    std::vector<char> desc_live(descs.size(), 0);
    slot_of_desc.resize(descs.size());
    counters.expansions += 1;
    counters.raw_extensions += pending.size();
    counters.descriptors += descs.size();
    for (const auto& [inv, members] : buckets) {
        // Distinct-graph count with generation stamps instead of an ordered set.
        ++stamp_generation;
        std::uint64_t distinct = 0;
        for (std::size_t d : members)
            for (GraphId g : desc_graphs[d])
                if (graph_stamp[g] != stamp_generation) { graph_stamp[g] = stamp_generation; ++distinct; }
        if (distinct >= min_support) for (std::size_t d : members) desc_live[d] = 1;
        else counters.descriptors_pruned_before_canon += members.size();
    }

    // ---- Pass 2: exact processing of the surviving occurrences, in the original order ------
    std::vector<VertexId> raw_map;
    for (const PendingOcc& occ : pending) {
        if (!desc_live[occ.desc]) continue;
        const GraphId emb_gid = parent.embeddings.graph_id(occ.emb_index);
        const VertexId* emb_map = parent.embeddings.mapping(occ.emb_index);
        const std::size_t d = occ.desc;
        const Slot& slot = resolve(d, [&] { return raw_topologies[d]; });
        if (!slot.accept) continue;
        raw_map.assign(emb_map, emb_map + n);
        if (occ.vertex_ext) raw_map.push_back(occ.neighbor);
        emit(slot, emb_gid, raw_map);
    }

    std::vector<TrackAFrontierNode> result;
    for (Group& grp : groups) {
        grp.embeddings.DeduplicateExact();  // same order-preserving exact rule, on compact storage
        grp.embeddings.shrink_to_fit();
        // Distinct supporting graphs via stamps; sorted before building the extent.
        ++stamp_generation;
        std::vector<GraphId> support_list;
        for (std::size_t i = 0; i < grp.embeddings.size(); ++i) {
            const GraphId g = grp.embeddings.graph_id(i);
            if (graph_stamp[g] != stamp_generation) { graph_stamp[g] = stamp_generation; support_list.push_back(g); }
        }
        std::sort(support_list.begin(), support_list.end());
        const std::set<GraphId> support_graphs(support_list.begin(), support_list.end());
        const std::uint64_t support = support_graphs.size();
        if (support < min_support) continue;

        TrackAFrontierNode node;
        node.canon = std::move(grp.canon);
        node.embeddings = std::move(grp.embeddings);
        node.support = support;
        ++counters.children_frequent;
        counters.occurrences_stored += node.embeddings.size();
        node.extent = ExtentFromGraphIds(view.ScientificGraphCount(), support_graphs);
        result.push_back(std::move(node));
    }

    // Deterministic emission order for this parent's accepted children,
    // based solely on structural canonical-form data (n, then max code)
    // — never insertion/unordered-container order.
    std::sort(result.begin(), result.end(), [](const TrackAFrontierNode& a, const TrackAFrontierNode& b) {
        if (a.canon.form.n != b.canon.form.n) return a.canon.form.n < b.canon.form.n;
        return a.canon.form.max_code < b.canon.form.max_code;
    });
    return result;
}

}  // namespace stablegraph::track_a
