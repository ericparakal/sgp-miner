// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — Growth-grammar primitives.
//
// This file implements only the minimal REPRESENTATION and APPLICATION of
// the two legal one-step growth operations — it does
// NOT implement enumeration over all legal extensions of a graph
// (that is the enumerator's responsibility), and it does NOT
// implement canonical acceptance of any kind. Written from the
// growth-grammar specification.
//
// A. Vertex extension: add one new labelled vertex plus exactly one new
//    labelled edge incident to an existing vertex.
// B. Edge closing: add one new labelled edge between two existing,
//    previously non-adjacent vertices.
//
// Both are implemented by seeding a fresh GraphBuilder from the input
// graph's existing vertices/edges, then adding the extension through
// the SAME fail-closed validation path GraphBuilder already provides
// (self-loop/parallel-edge/endpoint checks) — no separate, duplicated
// validation logic exists in this file.

#ifndef STABLEGRAPH_TRACK_A_GROWTH_GRAMMAR_HPP_
#define STABLEGRAPH_TRACK_A_GROWTH_GRAMMAR_HPP_

#include "stablegraph/track_a/graph.hpp"

namespace stablegraph::track_a {

// Add one new labelled vertex plus exactly one new labelled edge
// incident to `existing_vertex` (category A).
struct VertexExtension {
    VertexId existing_vertex;
    LabelId new_vertex_label;
    LabelId new_edge_label;
};

// Add one new labelled edge between two existing, previously
// non-adjacent vertices (category B).
struct EdgeClosing {
    VertexId a;
    VertexId b;
    LabelId new_edge_label;
};

// Returns a NEW Graph (graphs are immutable) equal to `g` plus the
// vertex extension. Throws GraphValidationError if `existing_vertex`
// is not a valid vertex of `g` (via the same endpoint check
// GraphBuilder::AddEdge already performs on the new edge).
Graph ApplyVertexExtension(const Graph& g, const VertexExtension& ext);

// Returns a NEW Graph equal to `g` plus the edge closing. Throws
// GraphValidationError if `a`/`b` are invalid, `a == b` (self-loop), or
// {a,b} are already adjacent in `g` (parallel edge) — via the same
// checks GraphBuilder::AddEdge already performs.
Graph ApplyEdgeClosing(const Graph& g, const EdgeClosing& closing);

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_GROWTH_GRAMMAR_HPP_
