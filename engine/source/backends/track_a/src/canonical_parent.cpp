// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see canonical_parent.hpp for the contract this implements.
// Written from the canonical-parent specification.

#include "stablegraph/track_a/canonical_parent.hpp"

#include <algorithm>
#include <queue>
#include <set>
#include <stdexcept>
#include <vector>

namespace stablegraph::track_a {

namespace {

// Builds a small adjacency-list view for BFS connectivity checks,
// optionally excluding one edge index.
std::vector<std::vector<VertexId>> BuildAdjacency(const Graph& g, std::size_t exclude_edge_idx) {
    std::vector<std::vector<VertexId>> adj(g.VertexCount());
    const auto& edges = g.Edges();
    for (std::size_t i = 0; i < edges.size(); ++i) {
        if (i == exclude_edge_idx) continue;
        adj[edges[i].a].push_back(edges[i].b);
        adj[edges[i].b].push_back(edges[i].a);
    }
    return adj;
}

bool IsConnected(const std::vector<std::vector<VertexId>>& adj) {
    if (adj.empty()) return true;
    std::vector<bool> visited(adj.size(), false);
    std::queue<VertexId> q;
    q.push(0);
    visited[0] = true;
    std::size_t count = 1;
    while (!q.empty()) {
        VertexId v = q.front(); q.pop();
        for (VertexId u : adj[v]) {
            if (!visited[u]) { visited[u] = true; ++count; q.push(u); }
        }
    }
    return count == adj.size();
}

Graph RemoveEdgeOnly(const Graph& g, std::size_t edge_idx) {
    GraphBuilder b;
    for (LabelId lbl : g.VertexLabels()) b.AddVertex(lbl);
    const auto& edges = g.Edges();
    for (std::size_t i = 0; i < edges.size(); ++i) {
        if (i == edge_idx) continue;
        b.AddEdge(edges[i].a, edges[i].b, edges[i].label);
    }
    return b.Build();
}

// Removes edge_idx AND vertex `isolated_vertex` (assumed to become
// degree-0 once the edge is removed), renumbering remaining vertices
// contiguously while preserving their relative order.
Graph RemoveEdgeAndVertex(const Graph& g, std::size_t edge_idx, VertexId isolated_vertex) {
    GraphBuilder b;
    std::vector<VertexId> old_to_new(g.VertexCount(), 0);
    VertexId next = 0;
    for (VertexId v = 0; v < g.VertexCount(); ++v) {
        if (v == isolated_vertex) continue;
        old_to_new[v] = next++;
        b.AddVertex(g.VertexLabels()[v]);
    }
    const auto& edges = g.Edges();
    for (std::size_t i = 0; i < edges.size(); ++i) {
        if (i == edge_idx) continue;
        b.AddEdge(old_to_new[edges[i].a], old_to_new[edges[i].b], edges[i].label);
    }
    return b.Build();
}

// Total order T: |V| ascending, then |E| ascending, then canonical
// CODE lexicographically ascending.
bool LessUnderT(const CanonicalizeResult& a, const CanonicalizeResult& b) {
    if (a.form.n != b.form.n) return a.form.n < b.form.n;
    const std::size_t ea = a.canonical_graph.Edges().size();
    const std::size_t eb = b.canonical_graph.Edges().size();
    if (ea != eb) return ea < eb;
    return a.form.max_code < b.form.max_code;
}

}  // namespace

std::uint32_t Degree(const Graph& g, VertexId v) {
    std::uint32_t d = 0;
    for (const Edge& e : g.Edges()) {
        if (e.a == v || e.b == v) ++d;
    }
    return d;
}

bool IsBridge(const Graph& g, std::size_t edge_idx) {
    return !IsConnected(BuildAdjacency(g, edge_idx));
}

CanonicalizeResult CanonicalParentClass(const Graph& p, CanonicalizationCache& cache) {
    std::vector<CanonicalizeResult> candidates;

    const auto& edges = p.Edges();
    for (std::size_t idx = 0; idx < edges.size(); ++idx) {
        const bool bridge = IsBridge(p, idx);
        const VertexId a = edges[idx].a;
        const VertexId b = edges[idx].b;
        const std::uint32_t deg_a = Degree(p, a);
        const std::uint32_t deg_b = Degree(p, b);

        if (!bridge) {
            candidates.push_back(cache.GetOrCompute(RemoveEdgeOnly(p, idx)));
            continue;
        }

        const bool a_pendant = (deg_a == 1);
        const bool b_pendant = (deg_b == 1);
        if (!a_pendant && !b_pendant) {
            continue;  // internal non-pendant bridge: not legal
        }
        if (a_pendant && b_pendant) {
            candidates.push_back(cache.GetOrCompute(RemoveEdgeAndVertex(p, idx, b)));  // keep a
            candidates.push_back(cache.GetOrCompute(RemoveEdgeAndVertex(p, idx, a)));  // keep b
        } else if (a_pendant) {
            candidates.push_back(cache.GetOrCompute(RemoveEdgeAndVertex(p, idx, a)));  // keep b
        } else {
            candidates.push_back(cache.GetOrCompute(RemoveEdgeAndVertex(p, idx, b)));  // keep a
        }
    }

    if (candidates.empty()) {
        throw std::logic_error(
            "CanonicalParentClass: no legal removable edge found for a non-root connected pattern — "
            "this should not occur for a valid v0.1 pattern; refusing to guess a parent.");
    }

    std::size_t best_idx = 0;
    for (std::size_t i = 1; i < candidates.size(); ++i) {
        if (LessUnderT(candidates[i], candidates[best_idx])) {
            best_idx = i;
        }
    }
    return candidates[best_idx];
}

}  // namespace stablegraph::track_a
