// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see graph_database.hpp for the contract this implements.
// Written from the GraphDatabase specification.

#include "stablegraph/track_a/graph_database.hpp"

namespace stablegraph::track_a {

GraphId GraphDatabase::AddGraph(Graph g) {
    const GraphId id = static_cast<GraphId>(graphs_.size());
    graphs_.push_back(std::move(g));
    return id;
}

const Graph& GraphDatabase::GetGraph(GraphId id) const {
    return graphs_.at(id);  // throws std::out_of_range if invalid
}

}  // namespace stablegraph::track_a
