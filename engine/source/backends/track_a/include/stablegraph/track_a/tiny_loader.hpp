// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — Minimal generic tiny-fixture loader.
//
// Supports only what is necessary for the graph
// representation and tiny hand-built fixtures — not a general-purpose
// or molecule-specific format.
// Fails closed on any malformed record (never silently skips or
// guesses); never infers directedness (all edges are undirected, per
// the graph policy — this loader has no directed-edge
// concept at all); preserves deterministic token interpretation (label
// tokens are interned via the target GraphDatabase's own interners, in
// the exact order encountered).
//
// Format (line-oriented, deliberately simple):
//   Blank lines and lines starting with '#' are ignored.
//   "GRAPH" starts a new graph within the database.
//   "V <label-token>" adds a vertex with that label to the CURRENT
//     graph, in the order encountered (0-based local VertexId).
//   "E <src> <dst> <label-token>" adds an undirected edge between two
//     already-declared local vertex ids of the CURRENT graph.
// Any other line, or a V/E line appearing before any GRAPH line, or an
// E line with a non-integer/out-of-range endpoint, is a malformed
// record: TinyLoaderError is thrown immediately (fail-closed) — no
// partial database is silently accepted.
//
// This is a separate format and implementation of this project,
// written from its own
// specification.

#ifndef STABLEGRAPH_TRACK_A_TINY_LOADER_HPP_
#define STABLEGRAPH_TRACK_A_TINY_LOADER_HPP_

#include <istream>
#include <stdexcept>
#include <string>

#include "stablegraph/track_a/graph_database.hpp"

namespace stablegraph::track_a {

class TinyLoaderError : public std::runtime_error {
public:
    explicit TinyLoaderError(const std::string& what) : std::runtime_error(what) {}
};

// Reads the tiny fixture format described above from `in` and returns a
// newly constructed GraphDatabase. Throws TinyLoaderError on the first
// malformed record; throws GraphValidationError (propagated from
// GraphBuilder) if a declared edge would violate the simple-undirected-
// graph restriction (self-loop or parallel edge) — either way, no
// partial or invalid database is ever returned.
GraphDatabase LoadTinyGraphDatabase(std::istream& in);

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_TINY_LOADER_HPP_
