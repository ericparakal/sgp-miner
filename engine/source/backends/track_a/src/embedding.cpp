// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
#include <unordered_set>
// see embedding.hpp for the contract this implements.
// Written from the embedding specification.

#include "stablegraph/track_a/embedding.hpp"

#include <algorithm>
#include <set>

namespace stablegraph::track_a {

namespace {

// Finds the label of the edge between host vertices a and b, if any.
// Linear scan — fine for the small pattern graphs it serves.
bool HostEdgeLabel(const Graph& host, VertexId a, VertexId b, LabelId* out_label) {
    for (const Edge& e : host.Edges()) {
        if ((e.a == a && e.b == b) || (e.a == b && e.b == a)) {
            *out_label = e.label;
            return true;
        }
    }
    return false;
}

}  // namespace

bool IsInjective(const std::vector<VertexId>& mapping) {
    std::set<VertexId> seen(mapping.begin(), mapping.end());
    return seen.size() == mapping.size();
}

bool IsValidEmbedding(const Graph& pattern, const Graph& host, const std::vector<VertexId>& mapping) {
    if (mapping.size() != pattern.VertexCount()) return false;
    for (VertexId host_v : mapping) {
        if (host_v >= host.VertexCount()) return false;
    }
    if (!IsInjective(mapping)) return false;

    for (VertexId p = 0; p < pattern.VertexCount(); ++p) {
        if (host.VertexLabels()[mapping[p]] != pattern.VertexLabels()[p]) return false;
    }
    for (const Edge& pe : pattern.Edges()) {
        LabelId host_label;
        if (!HostEdgeLabel(host, mapping[pe.a], mapping[pe.b], &host_label)) return false;
        if (host_label != pe.label) return false;
    }
    return true;
}

void DeduplicateExact(std::vector<Embedding>& embeddings) {
    std::vector<Embedding> result;
    result.reserve(embeddings.size());
    for (const Embedding& e : embeddings) {
        bool found = false;
        for (const Embedding& r : result) {
            if (r == e) { found = true; break; }
        }
        if (!found) result.push_back(e);
    }
    embeddings = std::move(result);
}

void EmbeddingStore::DeduplicateExact() {
    struct Key { const EmbeddingStore* s; std::size_t i; };
    const std::uint32_t w = width_;
    auto hash = [this, w](std::size_t i) {
        std::size_t h = std::hash<std::uint64_t>{}(static_cast<std::uint64_t>(graph_ids_[i]));
        const VertexId* m = mapping(i);
        for (std::uint32_t p = 0; p < w; ++p) h ^= std::hash<std::uint64_t>{}(m[p]) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
        return h;
    };
    auto equal = [this, w](std::size_t a, std::size_t b) {
        if (graph_ids_[a] != graph_ids_[b]) return false;
        const VertexId* x = mapping(a); const VertexId* y = mapping(b);
        for (std::uint32_t p = 0; p < w; ++p) if (x[p] != y[p]) return false;
        return true;
    };
    std::unordered_set<std::size_t, decltype(hash), decltype(equal)> seen(size() * 2 + 1, hash, equal);
    std::vector<GraphId> ids; std::vector<VertexId> flat;
    ids.reserve(size()); flat.reserve(flat_.size());
    for (std::size_t i = 0; i < size(); ++i) {
        if (!seen.insert(i).second) continue;
        ids.push_back(graph_ids_[i]);
        flat.insert(flat.end(), mapping(i), mapping(i) + w);
    }
    graph_ids_ = std::move(ids);
    flat_ = std::move(flat);
}

}  // namespace stablegraph::track_a
