// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see graph.hpp for the contract this implements. Written
// from the graph specification.

#include "stablegraph/track_a/graph.hpp"

#include <algorithm>
#include <sstream>

namespace stablegraph::track_a {

VertexId GraphBuilder::AddVertex(LabelId label) {
    const VertexId id = static_cast<VertexId>(vertex_labels_.size());
    vertex_labels_.push_back(label);
    return id;
}

bool GraphBuilder::HasEdgeBetween(VertexId a, VertexId b) const {
    const auto key = (a < b) ? std::make_pair(a, b) : std::make_pair(b, a);
    return adjacency_pairs_.find(key) != adjacency_pairs_.end();
}

void GraphBuilder::AddEdge(VertexId a, VertexId b, LabelId label) {
    const VertexId n = static_cast<VertexId>(vertex_labels_.size());
    if (a >= n || b >= n) {
        std::ostringstream oss;
        oss << "GraphBuilder::AddEdge: invalid endpoint (a=" << a << ", b=" << b
            << ", vertex count=" << n << ")";
        throw GraphValidationError(oss.str());
    }
    if (a == b) {
        std::ostringstream oss;
        oss << "GraphBuilder::AddEdge: self-loop rejected (vertex " << a << ")";
        throw GraphValidationError(oss.str());
    }
    if (HasEdgeBetween(a, b)) {
        std::ostringstream oss;
        oss << "GraphBuilder::AddEdge: parallel edge rejected between vertices " << a << " and " << b
            << " (a second edge between the same unordered pair is never permitted, "
            << "regardless of label)";
        throw GraphValidationError(oss.str());
    }

    edges_.push_back(Edge{a, b, label});
    const auto key = (a < b) ? std::make_pair(a, b) : std::make_pair(b, a);
    adjacency_pairs_.insert(key);
}

Graph GraphBuilder::Build() const {
    Graph g;
    g.vertex_labels_ = vertex_labels_;
    g.edges_ = edges_;
    return g;
}

}  // namespace stablegraph::track_a
