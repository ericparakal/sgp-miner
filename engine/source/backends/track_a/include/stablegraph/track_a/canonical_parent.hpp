// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — Canonical-parent rule R.
//
// Implementation of the canonical-
// parent rule, written from the canonical-parent specification.
//
// For a non-root connected pattern P: enumerate legal removable edges
// (pendant edges, or non-bridge edges — an internal non-pendant bridge
// is never legal), form each candidate parent, canonicalize every
// candidate, group by canonical_form (each group = one parent
// isomorphism class), and select the MINIMUM class under total order T
// (|V| ascending, then |E| ascending, then canonical CODE ascending).
// R(P) is that parent ISOMORPHISM CLASS — never a specific edge, a
// specific numbering, or a first-found route.
//
// Documented bounded implementation decision for a genuinely degenerate
// case the general rule does not fully disambiguate: a 2-vertex, 1-edge pattern's
// single edge is pendant at BOTH endpoints simultaneously (removing it
// isolates both vertices at once, not one "leaf" as the general pendant
// case assumes). For this specific case, TWO candidate parents are
// generated — one one-vertex pattern per choice of which endpoint
// survives — and the normal total-order-T selection then picks between
// them exactly as for any other pair of candidate parents. This does
// not invent a tie-break among otherwise-equivalent removals: the two
// candidates here are genuinely potentially different one-vertex
// patterns (different vertex labels), not an arbitrary choice among
// equivalent options.

#ifndef STABLEGRAPH_TRACK_A_CANONICAL_PARENT_HPP_
#define STABLEGRAPH_TRACK_A_CANONICAL_PARENT_HPP_

#include <vector>

#include "stablegraph/track_a/canonicalization_cache.hpp"
#include "stablegraph/track_a/canonicalizer.hpp"
#include "stablegraph/track_a/graph.hpp"

namespace stablegraph::track_a {

// True iff removing edge index `edge_idx` from `g` would disconnect
// the graph (a bridge). Implemented by direct removal + connectivity
// check — O(V+E) per edge, appropriate for the small graphs this function
// targets; no performance claim is made.
bool IsBridge(const Graph& g, std::size_t edge_idx);

// The degree of vertex v in g (number of incident edges).
std::uint32_t Degree(const Graph& g, VertexId v);

// Computes R(P): the selected canonical PARENT ISOMORPHISM CLASS,
// represented by its CanonicalizeResult (form + canonical_graph).
// Requires P to be non-root (VertexCount() >= 2) and connected.
// If P has no legal removable edge at all (should not occur for a
// valid, connected, non-root pattern, but checked defensively),
// throws std::logic_error rather than silently returning an empty result.
// `cache`: routes every Canonicalize() call through the caller-owned
// CanonicalizationCache (performance optimization only — a cache miss
// calls the unmodified Canonicalize() exactly as before; the selected
// parent class is never affected).
CanonicalizeResult CanonicalParentClass(const Graph& p, CanonicalizationCache& cache);

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_CANONICAL_PARENT_HPP_
