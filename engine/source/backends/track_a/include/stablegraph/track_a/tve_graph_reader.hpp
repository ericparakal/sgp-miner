// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — reader for the generic "t/v/e" labelled-graph transaction format.
//
// The t/v/e format is a plain, domain-neutral text format for a sequence of labelled graphs (used, for example, by
// many graph datasets). Nothing in this reader is specific to chemistry or to any dataset; labels are opaque
// integer tokens.
// This is a separate, new format and implementation from the
// tiny-fixture loader (tiny_loader.hpp) — the two formats do not
// overlap — but it follows the same established design pattern (fail-
// closed on any malformed record via a dedicated exception type,
// deterministic per-GraphDatabase label interning, no implicit
// sorting) and reuses GraphBuilder's own self-loop /
// parallel-edge / endpoint-range validation rather than duplicating
// it.
//
// FORMAT:
//   "t # <id>"        starts a new transaction/graph. <id> is a
//                      non-negative integer, read but NOT required to
//                      equal its sequential position in the file —
//                      only the READ ORDER determines the graph's
//                      position in the returned GraphDatabase, per
//                      the "Deterministic ordering"
//                      policy (no implicit sorting).
//   "v <id> <label>"   adds a vertex to the CURRENT transaction. <id>
//                      is a non-negative integer LOCAL to this
//                      transaction, used only to resolve later "e"
//                      lines within the same transaction — it is NOT
//                      required to be sequential-from-zero.
//                      <label> is a non-negative integer, interned via
//                      the database's vertex-label table.
//   "e <src> <dst> <label>"
//                      adds an undirected edge between two
//                      already-declared local vertex ids of the
//                      CURRENT transaction. <label> is interned via
//                      the database's edge-label table. Self-loops
//                      and parallel edges are rejected (propagated
//                      from GraphBuilder::AddEdge as
//                      GraphValidationError), matching the
//                      confirmed policy.
//   CRLF line endings are tolerated; LF
//   is tolerated too.
//   Every other case is a malformed record and is rejected immediately
//   (fail-closed; never silently skipped, guessed, or padded):
//     - a blank line (not accepted as
//       a valid separator);
//     - a "v" or "e" line before any "t" line;
//     - an "e" line whose src/dst does not name an already-declared
//       local vertex id of the current transaction;
//     - a non-integer or missing token where an integer is expected;
//     - wrong token count on any "t"/"v"/"e" line;
//     - any line not starting with "t", "v", or "e".
//
// This loader reads EXACTLY however many physical transactions the
// input file contains — it
// does NOT restrict, skip, or truncate to the separately-configured
// scientific universe (a subset of the loaded ids). That restriction is
// applied on top, by the caller, via the existing GraphDatabaseView
// mechanism — never inside this loader — keeping loading and the
// scientific universe as separate concerns.
//
// This loader does not itself run any scientific
// computation; it only produces the GraphDatabase representation.

#ifndef STABLEGRAPH_TRACK_A_TVE_GRAPH_READER_HPP_
#define STABLEGRAPH_TRACK_A_TVE_GRAPH_READER_HPP_

#include <istream>
#include <stdexcept>
#include <string>

#include "stablegraph/track_a/graph_database.hpp"

namespace stablegraph::track_a {

class TveGraphReaderError : public std::runtime_error {
public:
    explicit TveGraphReaderError(const std::string& what) : std::runtime_error(what) {}
};

// Reads the generic t/v/e labelled-graph format described above
// from `in` and returns a newly constructed GraphDatabase containing
// every physical transaction present, in read order. Throws
// TveGraphReaderError on the first malformed record, or
// GraphValidationError (propagated from GraphBuilder::AddEdge) on a
// self-loop, parallel edge, or out-of-range endpoint — either way, no
// partial or invalid database is ever returned.
GraphDatabase LoadTveGraphDatabase(std::istream& in);

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_TVE_GRAPH_READER_HPP_
