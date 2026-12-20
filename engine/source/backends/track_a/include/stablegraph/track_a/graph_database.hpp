// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — GraphDatabase, GraphDatabaseView.
//
// Implementation of the GraphDatabase
// model, written from the GraphDatabase
// specification.
//
// GraphDatabase: an ordered sequence of Graph objects (graph input
// order preserved, never silently sorted), with its own two
// independent LabelInterner instances (vertex labels, edge labels —
// separate namespaces) scoped entirely to this
// one GraphDatabase instance. GraphId is simply the graph's index in
// this sequence (contiguous, 0-based, database-local) — a Graph itself
// never stores or knows its own GraphId.
//
// GraphDatabaseView: the minimal abstraction keeping the
// two-universe concept (physical transaction count vs. scientific
// universe) cleanly separate at the graph-database level, exactly as
// Extent already keeps it separate at the pattern-scientific level.
// A view never physically deletes or copies graphs out of the
// underlying GraphDatabase — it only restricts which GraphIds are
// considered part of the scientific universe for callers that ask.
// This file does not load any dataset or oracle data — it is
// generic infrastructure, exercised only by tiny hand-built fixtures
// in the test suite.

#ifndef STABLEGRAPH_TRACK_A_GRAPH_DATABASE_HPP_
#define STABLEGRAPH_TRACK_A_GRAPH_DATABASE_HPP_

#include <cstdint>
#include <stdexcept>
#include <string>
#include <vector>

#include "stablegraph/track_a/graph.hpp"
#include "stablegraph/track_a/label_interner.hpp"

namespace stablegraph::track_a {

using GraphId = std::uint32_t;

class GraphDatabase {
public:
    GraphDatabase() = default;
    GraphDatabase(const GraphDatabase&) = delete;
    GraphDatabase& operator=(const GraphDatabase&) = delete;
    GraphDatabase(GraphDatabase&&) = default;
    GraphDatabase& operator=(GraphDatabase&&) = default;

    // Each GraphDatabase owns its own interners — never shared or
    // leaked across instances (no global mutable label registry
    // anywhere in this implementation).
    LabelInterner& VertexLabelInterner() noexcept { return vertex_labels_; }
    LabelInterner& EdgeLabelInterner() noexcept { return edge_labels_; }
    const LabelInterner& VertexLabelInterner() const noexcept { return vertex_labels_; }
    const LabelInterner& EdgeLabelInterner() const noexcept { return edge_labels_; }

    // Appends `g` and returns its newly assigned, contiguous GraphId
    // (graphs_.size() before the append) — graph input order is always
    // preserved, never reordered.
    GraphId AddGraph(Graph g);

    // Throws std::out_of_range if `id` is not a valid, already-added
    // graph — fail-closed, no silent default.
    const Graph& GetGraph(GraphId id) const;

    std::size_t GraphCount() const noexcept { return graphs_.size(); }

private:
    LabelInterner vertex_labels_;
    LabelInterner edge_labels_;
    std::vector<Graph> graphs_;
};

// Thrown when a GraphDatabaseView is asked about a GraphId outside its
// configured scientific-universe range.
class GraphDatabaseViewError : public std::runtime_error {
public:
    explicit GraphDatabaseViewError(const std::string& what) : std::runtime_error(what) {}
};

// A minimal, read-only restriction of a GraphDatabase to a contiguous
// scientific-universe GraphId range [0, scientific_graph_count) —
// mirroring Extent's own universe-restriction pattern at the
// pattern-scientific level (the two-universe
// concept). The underlying GraphDatabase is never mutated, and no graph
// is ever physically removed to implement this restriction: a graph at
// an id >= scientific_graph_count remains fully present in the
// underlying GraphDatabase and is simply never returned as "in scope"
// by this view.
class GraphDatabaseView {
public:
    GraphDatabaseView(const GraphDatabase& db, std::size_t scientific_graph_count)
        : db_(db), scientific_graph_count_(scientific_graph_count) {
        if (scientific_graph_count_ > db_.GraphCount()) {
            throw GraphDatabaseViewError(
                "GraphDatabaseView: scientific_graph_count exceeds the physical graph count "
                "of the underlying GraphDatabase — the scientific universe can only be a "
                "restriction of what physically exists, never larger than it");
        }
    }

    std::size_t ScientificGraphCount() const noexcept { return scientific_graph_count_; }
    std::size_t PhysicalGraphCount() const noexcept { return db_.GraphCount(); }

    // True iff `id` is within the scientific universe's restricted
    // range — distinct from merely being a valid physical GraphId.
    bool IsInScientificUniverse(GraphId id) const noexcept {
        return id < scientific_graph_count_;
    }

    // Returns the graph at `id`, but ONLY if it is within the
    // scientific universe range — throws GraphDatabaseViewError
    // otherwise (fail-closed: a caller working through the view can
    // never accidentally read a physically-present-but-scientifically-
    // excluded graph, e.g. a final transaction that lies outside
    // a frozen scientific universe).
    const Graph& GetScientificGraph(GraphId id) const {
        if (!IsInScientificUniverse(id)) {
            throw GraphDatabaseViewError(
                "GraphDatabaseView::GetScientificGraph: id is outside the scientific universe range");
        }
        return db_.GetGraph(id);
    }

private:
    const GraphDatabase& db_;
    std::size_t scientific_graph_count_;
};

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_GRAPH_DATABASE_HPP_
