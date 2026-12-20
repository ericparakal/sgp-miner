// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see canonicalizer.hpp for the contract this implements.
// Written from the canonicalizer specification.
//

#include "stablegraph/track_a/canonicalizer.hpp"

#include <algorithm>
#include <functional>
#include <map>
#include <set>

namespace stablegraph::track_a {

namespace {

using Cell = std::vector<VertexId>;
using Partition = std::vector<Cell>;  // ordered list of cells

// Sorted multiset of edge labels from vertex v to every vertex in `cell`,
// within graph g. Represented as a sorted vector for deterministic
// lexicographic comparison.
std::vector<LabelId> EdgeLabelsInto(const Graph& g, VertexId v, const Cell& cell) {
    std::set<VertexId> cell_set(cell.begin(), cell.end());
    std::vector<LabelId> labels;
    for (const Edge& e : g.Edges()) {
        VertexId other;
        if (e.a == v && cell_set.count(e.b)) other = e.b;
        else if (e.b == v && cell_set.count(e.a)) other = e.a;
        else continue;
        (void)other;
        labels.push_back(e.label);
    }
    std::sort(labels.begin(), labels.end());
    return labels;
}

// SIG(v) relative to the CURRENT partition: the sequence, one entry per
// current cell (in current cell order), of the sorted edge-label
// multiset from v into that cell.
using Signature = std::vector<std::vector<LabelId>>;

Signature ComputeSignature(const Graph& g, VertexId v, const Partition& partition) {
    Signature sig;
    sig.reserve(partition.size());
    for (const Cell& cell : partition) {
        sig.push_back(EdgeLabelsInto(g, v, cell));
    }
    return sig;
}

// One full equitable-refinement round + repeat until stable. Splits are
// computed against a partition SNAPSHOT at the start of each round (all
// signatures computed first, then all splits applied together), then
// the round repeats until no cell splits.
Partition RefineToStable(const Graph& g, Partition partition) {
    bool changed = true;
    while (changed) {
        changed = false;
        Partition next;
        next.reserve(partition.size());
        for (const Cell& cell : partition) {
            if (cell.size() <= 1) {
                next.push_back(cell);
                continue;
            }
            // Compute signatures for every vertex in this cell against
            // the CURRENT (pre-round) partition.
            std::map<Signature, Cell> groups;  // std::map sorts keys, giving deterministic Signature order directly
            for (VertexId v : cell) {
                groups[ComputeSignature(g, v, partition)].push_back(v);
            }
            if (groups.size() > 1) changed = true;
            for (auto& kv : groups) {
                next.push_back(std::move(kv.second));
            }
        }
        partition = std::move(next);
    }
    return partition;
}

bool IsDiscrete(const Partition& p) {
    for (const Cell& c : p) {
        if (c.size() > 1) return false;
    }
    return true;
}

// Finds the index of the first non-singleton cell.
std::size_t FirstNonSingletonCell(const Partition& p) {
    for (std::size_t i = 0; i < p.size(); ++i) {
        if (p[i].size() > 1) return i;
    }
    return p.size();  // not found (discrete)
}

Code BuildCode(const Graph& g, const Labeling& pos_to_vertex) {
    const std::uint32_t n = static_cast<std::uint32_t>(pos_to_vertex.size());
    Code code;
    code.vertex_labels.reserve(n);
    for (VertexId v : pos_to_vertex) {
        code.vertex_labels.push_back(g.VertexLabels()[v]);
    }
    // vertex_to_position lookup
    std::vector<std::uint32_t> vertex_to_pos(g.VertexCount());
    for (std::uint32_t i = 0; i < n; ++i) vertex_to_pos[pos_to_vertex[i]] = i;

    // Adjacency lookup: build a small map (a,b)->label for O(1)-ish lookup.
    std::map<std::pair<VertexId, VertexId>, LabelId> adj;
    for (const Edge& e : g.Edges()) {
        VertexId lo = std::min(e.a, e.b), hi = std::max(e.a, e.b);
        adj[{lo, hi}] = e.label;
    }

    code.adjacency.reserve(static_cast<std::size_t>(n) * (n - 1) / 2);
    for (std::uint32_t i = 0; i < n; ++i) {
        for (std::uint32_t j = i + 1; j < n; ++j) {
            VertexId vi = pos_to_vertex[i], vj = pos_to_vertex[j];
            VertexId lo = std::min(vi, vj), hi = std::max(vi, vj);
            auto it = adj.find({lo, hi});
            if (it != adj.end()) {
                code.adjacency.push_back(static_cast<std::int64_t>(it->second));
            } else {
                code.adjacency.push_back(-1);  // NO_EDGE, strictly below every real label
            }
        }
    }
    return code;
}

// Exhaustive individualization-refinement search: appends every leaf
// (Labeling, Code) pair to `leaves`. No pruning.
void SearchLeaves(const Graph& g, Partition partition, std::vector<std::pair<Labeling, Code>>& leaves) {
    partition = RefineToStable(g, std::move(partition));
    if (IsDiscrete(partition)) {
        Labeling pos_to_vertex;
        pos_to_vertex.reserve(partition.size());
        for (const Cell& c : partition) pos_to_vertex.push_back(c[0]);
        Code code = BuildCode(g, pos_to_vertex);
        leaves.emplace_back(std::move(pos_to_vertex), std::move(code));
        return;
    }
    const std::size_t idx = FirstNonSingletonCell(partition);
    const Cell chosen = partition[idx];  // copy: we will mutate `partition` per branch
    for (VertexId v : chosen) {
        Partition branch = partition;
        Cell remainder;
        remainder.reserve(chosen.size() - 1);
        for (VertexId u : chosen) {
            if (u != v) remainder.push_back(u);
        }
        // Replace cell at idx with [ {v}, remainder ] — individualized
        // singleton first, remainder second.
        branch.erase(branch.begin() + static_cast<std::ptrdiff_t>(idx));
        branch.insert(branch.begin() + static_cast<std::ptrdiff_t>(idx), Cell{v});
        if (!remainder.empty()) {
            branch.insert(branch.begin() + static_cast<std::ptrdiff_t>(idx) + 1, remainder);
        }
        SearchLeaves(g, std::move(branch), leaves);
    }
}

}  // namespace

CanonicalizeResult Canonicalize(const Graph& g) {
    const std::uint32_t n = g.VertexCount();

    // Initial partition: group vertices by vertex label, cells ordered
    // by ascending label value (a fixed, structural total order — never
    // vertex id/insertion order).
    std::map<LabelId, Cell> by_label;
    for (VertexId v = 0; v < n; ++v) {
        by_label[g.VertexLabels()[v]].push_back(v);
    }
    Partition initial;
    initial.reserve(by_label.size());
    for (auto& kv : by_label) initial.push_back(std::move(kv.second));

    std::vector<std::pair<Labeling, Code>> leaves;
    if (n == 0) {
        CanonicalizeResult result;
        result.form.n = 0;
        result.canonical_graph = g;  // empty graph, trivially canonical
        return result;
    }
    SearchLeaves(g, std::move(initial), leaves);

    // canonical_form = (n, MAXIMUM code across all leaves).
    std::size_t best_idx = 0;
    for (std::size_t i = 1; i < leaves.size(); ++i) {
        if (leaves[best_idx].second < leaves[i].second) best_idx = i;
    }
    const Code& max_code = leaves[best_idx].second;

    CanonicalizeResult result;
    result.form.n = n;
    result.form.max_code = max_code;
    for (auto& leaf : leaves) {
        if (leaf.second == max_code) {
            result.max_labelings.push_back(leaf.first);
        }
    }

    // Build the canonical representative Graph from the (any) first
    // max-code labeling — every max-code leaf produces the identical
    // Graph by construction (same code).
    const Labeling& ref = result.max_labelings.front();
    GraphBuilder builder;
    for (LabelId lbl : max_code.vertex_labels) builder.AddVertex(lbl);
    std::size_t adj_idx = 0;
    for (std::uint32_t i = 0; i < n; ++i) {
        for (std::uint32_t j = i + 1; j < n; ++j) {
            std::int64_t lbl = max_code.adjacency[adj_idx++];
            if (lbl >= 0) {
                builder.AddEdge(i, j, static_cast<LabelId>(lbl));
            }
        }
    }
    (void)ref;
    result.canonical_graph = builder.Build();
    return result;
}

std::vector<std::vector<VertexId>> AutomorphismGroup(const CanonicalizeResult& result) {
    const std::uint32_t n = result.form.n;
    if (n == 0 || result.max_labelings.empty()) return {};

    const Labeling& L0 = result.max_labelings.front();
    // vertex_to_position under L0
    std::vector<VertexId> L0_inv(n);
    for (std::uint32_t pos = 0; pos < n; ++pos) L0_inv[L0[pos]] = pos;

    // Raw set: sigma_i(v) = L_i[ L0_inv[v] ] for each max labeling L_i.
    std::set<std::vector<VertexId>> raw;
    for (const Labeling& Li : result.max_labelings) {
        std::vector<VertexId> sigma(n);
        for (VertexId v = 0; v < n; ++v) {
            sigma[v] = Li[L0_inv[v]];
        }
        raw.insert(std::move(sigma));
    }

    // Explicit closure under composition and inverse (defensive — not
    // merely assumed already closed).
    auto Compose = [n](const std::vector<VertexId>& a, const std::vector<VertexId>& b) {
        std::vector<VertexId> c(n);
        for (std::uint32_t v = 0; v < n; ++v) c[v] = a[b[v]];
        return c;
    };
    auto Invert = [n](const std::vector<VertexId>& a) {
        std::vector<VertexId> inv(n);
        for (std::uint32_t v = 0; v < n; ++v) inv[a[v]] = v;
        return inv;
    };

    std::set<std::vector<VertexId>> group(raw.begin(), raw.end());
    bool changed = true;
    while (changed) {
        changed = false;
        std::vector<std::vector<VertexId>> current(group.begin(), group.end());
        for (const auto& a : current) {
            auto inv = Invert(a);
            if (group.insert(inv).second) changed = true;
            for (const auto& b : current) {
                auto c = Compose(a, b);
                if (group.insert(c).second) changed = true;
            }
        }
    }

    return std::vector<std::vector<VertexId>>(group.begin(), group.end());
}

std::vector<VertexId> VertexOrbits(std::uint32_t n, const std::vector<std::vector<VertexId>>& group) {
    std::vector<VertexId> orbit_of(n);
    for (VertexId v = 0; v < n; ++v) orbit_of[v] = v;  // each vertex its own orbit initially

    // Union by group action: for each generator, union v with sigma(v).
    std::vector<VertexId> parent(n);
    for (VertexId v = 0; v < n; ++v) parent[v] = v;
    std::function<VertexId(VertexId)> find = [&](VertexId v) -> VertexId {
        while (parent[v] != v) { parent[v] = parent[parent[v]]; v = parent[v]; }
        return v;
    };
    auto Union = [&](VertexId a, VertexId b) {
        a = find(a); b = find(b);
        if (a != b) parent[std::max(a, b)] = std::min(a, b);
    };
    for (const auto& sigma : group) {
        for (VertexId v = 0; v < n; ++v) Union(v, sigma[v]);
    }
    for (VertexId v = 0; v < n; ++v) orbit_of[v] = find(v);
    return orbit_of;
}

std::vector<std::size_t> EdgeOrbits(const Graph& g, const std::vector<std::vector<VertexId>>& group) {
    const auto& edges = g.Edges();
    std::vector<std::size_t> rep(edges.size());
    for (std::size_t i = 0; i < edges.size(); ++i) rep[i] = i;

    auto EdgeKey = [](VertexId a, VertexId b, LabelId label) {
        return std::make_tuple(std::min(a, b), std::max(a, b), label);
    };
    std::map<std::tuple<VertexId, VertexId, LabelId>, std::size_t> index;
    for (std::size_t i = 0; i < edges.size(); ++i) {
        index[EdgeKey(edges[i].a, edges[i].b, edges[i].label)] = i;
    }

    std::vector<std::size_t> parent(edges.size());
    for (std::size_t i = 0; i < edges.size(); ++i) parent[i] = i;
    std::function<std::size_t(std::size_t)> find = [&](std::size_t v) -> std::size_t {
        while (parent[v] != v) { parent[v] = parent[parent[v]]; v = parent[v]; }
        return v;
    };
    auto Union = [&](std::size_t a, std::size_t b) {
        a = find(a); b = find(b);
        if (a != b) parent[std::max(a, b)] = std::min(a, b);
    };

    for (const auto& sigma : group) {
        for (std::size_t i = 0; i < edges.size(); ++i) {
            VertexId na = sigma[edges[i].a];
            VertexId nb = sigma[edges[i].b];
            auto key = EdgeKey(na, nb, edges[i].label);
            auto it = index.find(key);
            if (it != index.end()) {
                Union(i, it->second);
            }
        }
    }
    for (std::size_t i = 0; i < edges.size(); ++i) rep[i] = find(i);
    return rep;
}

}  // namespace stablegraph::track_a
