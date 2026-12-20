// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — ExactNumberedGraphEqual.
//
// Deliberately named to avoid any confusion with future
// canonical isomorphism identity (the canonicalizer's design):
// this is ONLY exact same-numbering
// structural equality, useful for unit tests that check "applying this
// extension produces the expected graph" — NOT a graph-isomorphism
// check, NOT a canonical form, and NEVER to be treated as scientific
// graph identity. No hash of any kind is used here or implied to be
// identity.
//
// Vertex labels must match exactly, in the same VertexId order (this IS
// numbering-sensitive, by design and by name). Edges are compared as an
// unordered SET of {min(a,b), max(a,b), label} triples — i.e. this
// helper does NOT additionally require edge INSERTION order to match;
// that is a separate, independently tested property of Graph::Edges()
// itself (graph primitives test suite, insertion-order preservation), not
// conflated with structural equality here.

#ifndef STABLEGRAPH_TRACK_A_EXACT_NUMBERED_GRAPH_EQUAL_HPP_
#define STABLEGRAPH_TRACK_A_EXACT_NUMBERED_GRAPH_EQUAL_HPP_

#include <algorithm>
#include <set>
#include <tuple>
#include <vector>

#include "stablegraph/track_a/graph.hpp"

namespace stablegraph::track_a {

inline bool ExactNumberedGraphEqual(const Graph& a, const Graph& b) {
    if (a.VertexLabels() != b.VertexLabels()) {
        return false;
    }
    auto EdgeSet = [](const Graph& g) {
        std::set<std::tuple<VertexId, VertexId, LabelId>> s;
        for (const Edge& e : g.Edges()) {
            const VertexId lo = std::min(e.a, e.b);
            const VertexId hi = std::max(e.a, e.b);
            s.insert({lo, hi, e.label});
        }
        return s;
    };
    return EdgeSet(a) == EdgeSet(b);
}

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_EXACT_NUMBERED_GRAPH_EQUAL_HPP_
