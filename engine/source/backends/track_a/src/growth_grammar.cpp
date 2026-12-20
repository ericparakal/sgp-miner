// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see growth_grammar.hpp for the contract this implements.
// Written from the growth-grammar specification.

#include "stablegraph/track_a/growth_grammar.hpp"

namespace stablegraph::track_a {

namespace {

// Seeds a fresh GraphBuilder with `g`'s existing vertices and edges, in
// their exact original order — preserving the deterministic-
// ordering requirement for the unchanged portion of the graph.
GraphBuilder SeedBuilderFrom(const Graph& g) {
    GraphBuilder builder;
    for (LabelId label : g.VertexLabels()) {
        builder.AddVertex(label);
    }
    for (const Edge& e : g.Edges()) {
        builder.AddEdge(e.a, e.b, e.label);
    }
    return builder;
}

}  // namespace

Graph ApplyVertexExtension(const Graph& g, const VertexExtension& ext) {
    GraphBuilder builder = SeedBuilderFrom(g);
    const VertexId new_vertex = builder.AddVertex(ext.new_vertex_label);
    // AddEdge performs the fail-closed endpoint check for
    // ext.existing_vertex (and, degenerately, self-loop/parallel checks
    // that can never fire here since new_vertex was just created and is
    // adjacent to nothing yet — but reusing the same path means no
    // separate validation logic exists for this case).
    builder.AddEdge(ext.existing_vertex, new_vertex, ext.new_edge_label);
    return builder.Build();
}

Graph ApplyEdgeClosing(const Graph& g, const EdgeClosing& closing) {
    GraphBuilder builder = SeedBuilderFrom(g);
    // AddEdge performs the fail-closed self-loop/parallel-edge/endpoint
    // checks — exactly the checks an edge-closing operation must honor.
    builder.AddEdge(closing.a, closing.b, closing.new_edge_label);
    return builder.Build();
}

}  // namespace stablegraph::track_a
