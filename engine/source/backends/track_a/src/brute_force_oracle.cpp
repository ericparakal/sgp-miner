// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see brute_force_oracle.hpp for the contract this
// implements. Independent of the production canonicalizer/traversal by
// design: isomorphism here is decided by exhaustive permutation trial,
// not individualization-refinement. Test-only; never used in
// production.

#include "stablegraph/track_a/brute_force_oracle.hpp"

#include <algorithm>
#include <map>
#include <queue>
#include <set>
#include <stdexcept>

namespace stablegraph::track_a::bruteforce {

bool AreIsomorphic(const Graph& a, const Graph& b) {
    if (a.VertexCount() != b.VertexCount()) return false;
    if (a.Edges().size() != b.Edges().size()) return false;
    const std::uint32_t n = a.VertexCount();

    std::map<std::pair<VertexId, VertexId>, LabelId> b_adj;
    for (const Edge& e : b.Edges()) {
        const VertexId lo = std::min(e.a, e.b), hi = std::max(e.a, e.b);
        b_adj[{lo, hi}] = e.label;
    }

    std::vector<VertexId> perm(n);
    for (VertexId i = 0; i < n; ++i) perm[i] = i;

    do {
        bool ok = true;
        for (VertexId i = 0; i < n && ok; ++i) {
            if (a.VertexLabels()[i] != b.VertexLabels()[perm[i]]) ok = false;
        }
        if (ok) {
            for (const Edge& e : a.Edges()) {
                const VertexId bi = perm[e.a], bj = perm[e.b];
                const VertexId lo = std::min(bi, bj), hi = std::max(bi, bj);
                auto it = b_adj.find({lo, hi});
                if (it == b_adj.end() || it->second != e.label) { ok = false; break; }
            }
        }
        if (ok) return true;
    } while (std::next_permutation(perm.begin(), perm.end()));
    return false;
}

namespace {

bool ConnectedOnSubset(const std::vector<VertexId>& vlist, const std::vector<Edge>& chosen) {
    std::map<VertexId, std::size_t> pos;
    for (std::size_t i = 0; i < vlist.size(); ++i) pos[vlist[i]] = i;
    std::vector<std::vector<std::size_t>> adj(vlist.size());
    for (const Edge& e : chosen) {
        adj[pos[e.a]].push_back(pos[e.b]);
        adj[pos[e.b]].push_back(pos[e.a]);
    }
    std::vector<bool> visited(vlist.size(), false);
    std::queue<std::size_t> q;
    q.push(0);
    visited[0] = true;
    std::size_t count = 1;
    while (!q.empty()) {
        std::size_t x = q.front(); q.pop();
        for (std::size_t nb : adj[x]) {
            if (!visited[nb]) { visited[nb] = true; ++count; q.push(nb); }
        }
    }
    return count == vlist.size();
}

}  // namespace

std::vector<BruteForceClass> EnumerateGroundTruth(const GraphDatabaseView& view,
                                                   std::uint32_t max_vertices,
                                                   std::uint64_t min_support) {
    struct RawOcc { Graph g; Embedding emb; };
    std::vector<RawOcc> raw;

    for (GraphId gid = 0; gid < view.ScientificGraphCount(); ++gid) {
        const Graph& host = view.GetScientificGraph(gid);

        // Size-1 base cases: every single vertex, independently.
        for (VertexId v = 0; v < host.VertexCount(); ++v) {
            GraphBuilder b;
            b.AddVertex(host.VertexLabels()[v]);
            raw.push_back({b.Build(), Embedding{gid, {v}}});
        }

        if (max_vertices < 2) continue;

        // Exhaustive connected EDGE-SUBSET enumeration: any non-empty
        // subset of edges whose induced vertex set (up to max_vertices)
        // forms a single connected component under exactly that edge
        // subset is a valid connected subgraph occurrence — matching
        // exactly what the growth grammar (VertexExtension/EdgeClosing)
        // can reach, by construction/induction, independent of Track
        // A's own traversal implementation.
        const std::size_t e_count = host.Edges().size();
        if (e_count > 24) throw std::invalid_argument("brute-force oracle: more than 24 edges in one graph is outside its safe range");
        for (std::uint64_t mask = 1; mask < (1ULL << e_count); ++mask) {
            std::vector<Edge> chosen;
            std::set<VertexId> vset;
            for (std::size_t i = 0; i < e_count; ++i) {
                if (mask & (1ULL << i)) {
                    const Edge& e = host.Edges()[i];
                    chosen.push_back(e);
                    vset.insert(e.a);
                    vset.insert(e.b);
                }
            }
            if (vset.size() > max_vertices) continue;
            std::vector<VertexId> vlist(vset.begin(), vset.end());
            if (!ConnectedOnSubset(vlist, chosen)) continue;

            std::map<VertexId, std::size_t> pos;
            for (std::size_t i = 0; i < vlist.size(); ++i) pos[vlist[i]] = i;
            GraphBuilder b;
            for (VertexId v : vlist) b.AddVertex(host.VertexLabels()[v]);
            for (const Edge& e : chosen) b.AddEdge(static_cast<VertexId>(pos[e.a]), static_cast<VertexId>(pos[e.b]), e.label);
            Graph g = b.Build();
            std::vector<VertexId> mapping(vlist.begin(), vlist.end());
            raw.push_back({std::move(g), Embedding{gid, std::move(mapping)}});
        }
    }

    std::vector<BruteForceClass> classes;
    for (RawOcc& occ : raw) {
        bool placed = false;
        for (BruteForceClass& cls : classes) {
            if (occ.g.VertexCount() == cls.representative.VertexCount() && AreIsomorphic(occ.g, cls.representative)) {
                cls.embeddings.push_back(occ.emb);
                placed = true;
                break;
            }
        }
        if (!placed) {
            BruteForceClass c;
            c.representative = occ.g;
            c.embeddings.push_back(occ.emb);
            classes.push_back(std::move(c));
        }
    }

    std::vector<BruteForceClass> result;
    for (BruteForceClass& cls : classes) {
        DeduplicateExact(cls.embeddings);
        std::set<GraphId> support_graphs;
        for (const Embedding& e : cls.embeddings) support_graphs.insert(e.graph_id);
        cls.support = support_graphs.size();
        if (cls.support < min_support) continue;
        result.push_back(std::move(cls));
    }
    return result;
}

}  // namespace stablegraph::track_a::bruteforce
