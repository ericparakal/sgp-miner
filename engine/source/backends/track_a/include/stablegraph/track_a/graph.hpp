// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — Graph, Edge, GraphBuilder.
//
// Implementation of the graph representation
// and the simple-undirected-graph
// restrictions (no self-loops, no parallel edges).
// This file implements that loader behaviour, not a re-derivation of it.
// Written from the graph
// specification of this
// project.
//
// A Graph is immutable once built: GraphBuilder performs fail-closed
// validation (self-loop rejection, parallel-edge rejection, endpoint
// validation) incrementally as vertices/edges are added, then Build()
// produces a frozen Graph snapshot. Vertex and edge insertion order is
// preserved exactly — no silent sorting anywhere in this file.
//
// Vertex IDs are contiguous and local to one graph (0..VertexCount()-1).
// This file does not assign GraphId at all — that is GraphDatabase's
// own bookkeeping concern (see graph_database.hpp), kept deliberately
// separate so a Graph never has to "know" which database it lives in.

#ifndef STABLEGRAPH_TRACK_A_GRAPH_HPP_
#define STABLEGRAPH_TRACK_A_GRAPH_HPP_

#include <cstdint>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

#include "stablegraph/track_a/label_interner.hpp"

namespace stablegraph::track_a {

using VertexId = std::uint32_t;

// Thrown by GraphBuilder on any fail-closed validation failure:
// self-loop, parallel edge, or an out-of-range endpoint. Never silently
// dropped, clamped, or auto-corrected.
class GraphValidationError : public std::runtime_error {
public:
    explicit GraphValidationError(const std::string& what) : std::runtime_error(what) {}
};

// Undirected edge. `a` and `b` are stored exactly as given at
// construction (insertion order of the two endpoints is NOT
// normalized) — adjacency/parallel-edge checks treat {a,b} as an
// unordered pair internally, but this struct's own fields are not
// reordered, so a test asserting on Edges()[i].a/.b sees exactly what
// was passed to AddEdge.
struct Edge {
    VertexId a;
    VertexId b;
    LabelId label;
};

// An immutable, already-validated graph. Construct only via
// GraphBuilder::Build().
class Graph {
public:
    Graph() = default;  // empty graph (0 vertices, 0 edges) — a valid, degenerate case

    VertexId VertexCount() const noexcept { return static_cast<VertexId>(vertex_labels_.size()); }

    // Vertex labels in insertion (construction) order — index i is
    // VertexId i's label.
    const std::vector<LabelId>& VertexLabels() const noexcept { return vertex_labels_; }

    // Edges in insertion (construction) order. Never silently sorted.
    const std::vector<Edge>& Edges() const noexcept { return edges_; }

private:
    friend class GraphBuilder;
    std::vector<LabelId> vertex_labels_;
    std::vector<Edge> edges_;
};

// Builds ONE Graph incrementally, validating every edge as it is added
// (fail-closed): rejects a self-loop (a==b), rejects a second edge
// between the same unordered vertex pair regardless of label (a
// parallel edge is not permitted merely because it carries a different
// label — the restriction is on the vertex PAIR, not the
// label-annotated triple), and rejects an out-of-range endpoint.
class GraphBuilder {
public:
    GraphBuilder() = default;

    // Adds a new vertex with the given (already-interned) label,
    // returning its newly assigned, contiguous VertexId
    // (0, 1, 2, ... in the order vertices are added).
    VertexId AddVertex(LabelId label);

    // Adds an undirected edge between two already-added vertices.
    // Throws GraphValidationError if: a or b is not a valid vertex id
    // for this graph so far; a == b (self-loop); or {a,b} already has
    // an edge (parallel edge, regardless of label).
    void AddEdge(VertexId a, VertexId b, LabelId label);

    // Finalizes and returns the built Graph. The builder itself may be
    // reused afterward (its own state is left as-is; typical usage
    // constructs one builder per graph).
    Graph Build() const;

private:
    std::vector<LabelId> vertex_labels_;
    std::vector<Edge> edges_;
    // Internal-only adjacency check (never exposed, never affects the
    // observable Edges() order) — a set of order-normalized (min,max)
    // pairs already connected, used solely to detect parallel edges.
    std::set<std::pair<VertexId, VertexId>> adjacency_pairs_;

    bool HasEdgeBetween(VertexId a, VertexId b) const;
};

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_GRAPH_HPP_
