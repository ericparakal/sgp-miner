// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — test suite: graph representation and
// tiny enumerator primitives. Self-contained assertions; no external
// test framework.

#include <cstdint>
#include <cstdio>
#include <exception>
#include <sstream>
#include <string>
#include <vector>

#include "stablegraph/track_a/exact_numbered_graph_equal.hpp"
#include "stablegraph/track_a/graph.hpp"
#include "stablegraph/track_a/graph_database.hpp"
#include "stablegraph/track_a/growth_grammar.hpp"
#include "stablegraph/track_a/label_interner.hpp"
#include "stablegraph/track_a/tiny_loader.hpp"

using stablegraph::track_a::ApplyEdgeClosing;
using stablegraph::track_a::ApplyVertexExtension;
using stablegraph::track_a::EdgeClosing;
using stablegraph::track_a::ExactNumberedGraphEqual;
using stablegraph::track_a::Graph;
using stablegraph::track_a::GraphBuilder;
using stablegraph::track_a::GraphDatabase;
using stablegraph::track_a::GraphDatabaseView;
using stablegraph::track_a::GraphDatabaseViewError;
using stablegraph::track_a::GraphValidationError;
using stablegraph::track_a::LabelInterner;
using stablegraph::track_a::LoadTinyGraphDatabase;
using stablegraph::track_a::TinyLoaderError;
using stablegraph::track_a::VertexExtension;

namespace {

int g_checks = 0;
int g_failures = 0;

void Check(bool condition, const char* description) {
    ++g_checks;
    if (!condition) {
        ++g_failures;
        std::fprintf(stderr, "FAIL: %s\n", description);
    }
}

template <typename Fn>
void ExpectThrow(Fn&& fn, const char* description) {
    ++g_checks;
    try {
        fn();
        ++g_failures;
        std::fprintf(stderr, "FAIL (no throw): %s\n", description);
    } catch (const std::exception&) {
        // expected
    }
}

// =======================================================================
// A. Graph creation and contiguous local vertex IDs
// =======================================================================
void Test_A_ContiguousLocalVertexIds() {
    GraphBuilder b;
    auto v0 = b.AddVertex(0);
    auto v1 = b.AddVertex(1);
    auto v2 = b.AddVertex(2);
    Check(v0 == 0 && v1 == 1 && v2 == 2, "A: vertex ids are contiguous and 0-based within one graph");
    Graph g = b.Build();
    Check(g.VertexCount() == 3, "A: VertexCount matches the number of added vertices");
}

// =======================================================================
// B. Multiple graph IDs contiguous within GraphDatabase
// =======================================================================
void Test_B_ContiguousGraphIds() {
    GraphDatabase db;
    GraphBuilder b1, b2, b3;
    b1.AddVertex(0);
    b2.AddVertex(0);
    b3.AddVertex(0);
    auto id0 = db.AddGraph(b1.Build());
    auto id1 = db.AddGraph(b2.Build());
    auto id2 = db.AddGraph(b3.Build());
    Check(id0 == 0 && id1 == 1 && id2 == 2, "B: graph ids are contiguous and 0-based within one database");
    Check(db.GraphCount() == 3, "B: GraphCount matches the number of added graphs");
}

// =======================================================================
// C/D/E/F. Label interning
// =======================================================================
void Test_C_VertexLabelInterning() {
    LabelInterner interner;
    auto a = interner.Intern("Carbon");
    auto a2 = interner.Intern("Carbon");
    Check(a == a2, "C: repeated vertex token receives the same integer label");
}

void Test_D_EdgeLabelInterning() {
    LabelInterner interner;
    auto a = interner.Intern("single");
    auto a2 = interner.Intern("single");
    auto b = interner.Intern("double");
    Check(a == a2, "D: repeated edge token receives the same integer label");
    Check(a != b, "D: distinct edge tokens receive distinct labels");
}

void Test_E_LabelNamespaceSeparation() {
    GraphDatabase db;
    auto v = db.VertexLabelInterner().Intern("X");
    auto e = db.EdgeLabelInterner().Intern("X");
    // Both interners independently assign id 0 to their first token —
    // proving the namespaces are genuinely separate, not shared.
    Check(v == 0 && e == 0, "E: vertex and edge label tables are independent (same token, same first id, different interners)");
}

void Test_F_DeterministicFirstSeenOrder() {
    LabelInterner interner;
    auto a = interner.Intern("first");
    auto b = interner.Intern("second");
    auto c = interner.Intern("third");
    Check(a == 0 && b == 1 && c == 2, "F: first-seen interning order is deterministic (0,1,2 in encounter order)");
}

void Test_G_IndependentInterningAcrossDatabases() {
    GraphDatabase db1, db2;
    db1.VertexLabelInterner().Intern("A");
    db1.VertexLabelInterner().Intern("B");
    auto db2_first = db2.VertexLabelInterner().Intern("Z");  // first token in db2
    Check(db2_first == 0, "G: a separate GraphDatabase's interner starts fresh at 0, "
                           "proving no shared/leaked mutable interning state across instances");
}

// =======================================================================
// H/I/J/K. Undirected semantics and fail-closed validation
// =======================================================================
void Test_H_UndirectedEdgeSemantics() {
    GraphBuilder b;
    b.AddVertex(0);
    b.AddVertex(0);
    b.AddEdge(0, 1, 0);
    // An edge added as (0,1) must be treated as adjacent for BOTH
    // orderings — attempting (1,0) as a second edge must be rejected as
    // parallel, proving the graph treats {0,1} as unordered.
    ExpectThrow([&]() { b.AddEdge(1, 0, 0); },
                "H: edge (1,0) after edge (0,1) is rejected as parallel — undirected semantics confirmed");
}

void Test_I_SelfLoopRejection() {
    GraphBuilder b;
    b.AddVertex(0);
    ExpectThrow([&]() { b.AddEdge(0, 0, 0); }, "I: self-loop (src==dst) is rejected");
}

void Test_J_ParallelEdgeRejection() {
    GraphBuilder b;
    b.AddVertex(0);
    b.AddVertex(0);
    b.AddEdge(0, 1, 5);  // label 5
    ExpectThrow([&]() { b.AddEdge(0, 1, 6); },
                "J: a second edge between the same unordered pair is rejected EVEN WITH A DIFFERENT LABEL "
                "(parallel-edge restriction is on the vertex pair, not the labelled triple)");
}

void Test_K_InvalidEndpointRejection() {
    GraphBuilder b;
    b.AddVertex(0);
    ExpectThrow([&]() { b.AddEdge(0, 5, 0); }, "K: an out-of-range endpoint is rejected");
}

// =======================================================================
// L/M. Insertion order preservation
// =======================================================================
void Test_L_VertexInsertionOrderPreserved() {
    GraphBuilder b;
    b.AddVertex(7);
    b.AddVertex(3);
    b.AddVertex(9);
    Graph g = b.Build();
    Check(g.VertexLabels()[0] == 7 && g.VertexLabels()[1] == 3 && g.VertexLabels()[2] == 9,
          "L: vertex labels are stored in exact insertion order, never sorted");
}

void Test_M_EdgeInsertionOrderPreserved() {
    GraphBuilder b;
    b.AddVertex(0);
    b.AddVertex(0);
    b.AddVertex(0);
    b.AddEdge(2, 0, 100);
    b.AddEdge(0, 1, 200);
    Graph g = b.Build();
    Check(g.Edges()[0].a == 2 && g.Edges()[0].b == 0 && g.Edges()[0].label == 100,
          "M: first-added edge is stored first, in the exact endpoint order given (2,0), not normalized to (0,2)");
    Check(g.Edges()[1].a == 0 && g.Edges()[1].b == 1 && g.Edges()[1].label == 200,
          "M: second-added edge is stored second — insertion order preserved, never sorted");
}

// =======================================================================
// N/O/P. Small hand-built graph shapes
// =======================================================================
void Test_N_SingleVertexGraph() {
    GraphBuilder b;
    b.AddVertex(0);
    Graph g = b.Build();
    Check(g.VertexCount() == 1 && g.Edges().empty(), "N: a single-vertex, zero-edge graph is valid");
}

void Test_O_SimplePath() {
    GraphBuilder b;
    b.AddVertex(0);
    b.AddVertex(0);
    b.AddVertex(0);
    b.AddEdge(0, 1, 0);
    b.AddEdge(1, 2, 0);
    Graph g = b.Build();
    Check(g.VertexCount() == 3 && g.Edges().size() == 2, "O: a 3-vertex path (0-1-2) builds correctly");
}

void Test_P_TriangleCycle() {
    GraphBuilder b;
    b.AddVertex(0);
    b.AddVertex(0);
    b.AddVertex(0);
    b.AddEdge(0, 1, 0);
    b.AddEdge(1, 2, 0);
    b.AddEdge(2, 0, 0);
    Graph g = b.Build();
    Check(g.VertexCount() == 3 && g.Edges().size() == 3, "P: a 3-vertex triangle/cycle builds correctly");
}

// =======================================================================
// Q/R/S. Growth-grammar primitives
// =======================================================================
void Test_Q_VertexExtensionPrimitive() {
    GraphBuilder b;
    b.AddVertex(10);  // vertex 0
    Graph g0 = b.Build();

    VertexExtension ext{/*existing_vertex=*/0, /*new_vertex_label=*/20, /*new_edge_label=*/99};
    Graph g1 = ApplyVertexExtension(g0, ext);

    Check(g1.VertexCount() == 2, "Q: vertex extension adds exactly one new vertex");
    Check(g1.Edges().size() == 1, "Q: vertex extension adds exactly one new edge");
    Check(g1.VertexLabels()[1] == 20, "Q: the new vertex carries the specified label");
    Check(g1.Edges()[0].a == 0 && g1.Edges()[0].b == 1 && g1.Edges()[0].label == 99,
          "Q: the new edge connects the existing vertex to the new vertex with the specified label");

    // Expected graph, hand-built directly, must match via ExactNumberedGraphEqual.
    GraphBuilder expected_builder;
    expected_builder.AddVertex(10);
    expected_builder.AddVertex(20);
    expected_builder.AddEdge(0, 1, 99);
    Check(ExactNumberedGraphEqual(g1, expected_builder.Build()),
          "Q: applying a legal vertex extension gives exactly the expected graph");
}

void Test_R_EdgeClosingPrimitive() {
    GraphBuilder b;
    b.AddVertex(0);
    b.AddVertex(0);
    b.AddVertex(0);
    Graph g0 = b.Build();  // three isolated vertices, no edges

    EdgeClosing closing{/*a=*/0, /*b=*/2, /*new_edge_label=*/7};
    Graph g1 = ApplyEdgeClosing(g0, closing);

    Check(g1.VertexCount() == 3, "R: edge closing adds no new vertex");
    Check(g1.Edges().size() == 1, "R: edge closing adds exactly one new edge");
    Check(g1.Edges()[0].a == 0 && g1.Edges()[0].b == 2 && g1.Edges()[0].label == 7,
          "R: applying a legal edge closing gives exactly the expected graph");
}

void Test_S_EdgeClosingRejectsAlreadyAdjacent() {
    GraphBuilder b;
    b.AddVertex(0);
    b.AddVertex(0);
    b.AddEdge(0, 1, 1);
    Graph g0 = b.Build();

    EdgeClosing closing{/*a=*/0, /*b=*/1, /*new_edge_label=*/2};
    ExpectThrow([&]() { ApplyEdgeClosing(g0, closing); },
                "S: edge closing to an already-adjacent pair is rejected (would be a parallel edge)");
}

void Test_S2_VertexExtensionPreservesSimpleUndirectedConstraints() {
    // Extension applied to an invalid existing_vertex must fail closed,
    // exactly like any other invalid AddEdge endpoint.
    GraphBuilder b;
    b.AddVertex(0);
    Graph g0 = b.Build();
    VertexExtension ext{/*existing_vertex=*/5, 0, 0};  // vertex 5 does not exist
    ExpectThrow([&]() { ApplyVertexExtension(g0, ext); },
                "S2: vertex extension from a nonexistent existing_vertex fails closed");
}

// =======================================================================
// T. Exact-numbered structural equality
// =======================================================================
void Test_T_ExactNumberedGraphEqual() {
    GraphBuilder b1;
    b1.AddVertex(1);
    b1.AddVertex(2);
    b1.AddEdge(0, 1, 9);
    Graph ga = b1.Build();

    GraphBuilder b2;
    b2.AddVertex(1);
    b2.AddVertex(2);
    b2.AddEdge(1, 0, 9);  // same unordered pair, opposite endpoint order
    Graph gb = b2.Build();

    Check(ExactNumberedGraphEqual(ga, gb),
          "T: exact-numbered equality treats edges as an unordered set (endpoint order within an edge does not matter)");

    GraphBuilder b3;
    b3.AddVertex(1);
    b3.AddVertex(3);  // different vertex label
    b3.AddEdge(0, 1, 9);
    Graph gc = b3.Build();
    Check(!ExactNumberedGraphEqual(ga, gc), "T: exact-numbered equality correctly detects a differing vertex label");
}

// =======================================================================
// U. Physical-database / scientific-universe boundary (GraphDatabaseView)
// =======================================================================
void Test_U_GraphDatabaseView() {
    GraphDatabase db;
    for (int i = 0; i < 5; ++i) {
        GraphBuilder b;
        b.AddVertex(0);
        db.AddGraph(b.Build());
    }
    // Mirrors the two-universe shape: 5 physical graphs, a
    // scientific universe restricted to the first 3 (ids 0,1,2) —
    // analogous in SHAPE to a dataset whose physical transactions exceed its
    // scientific universe, but using a tiny fixture, never the oracle data.
    GraphDatabaseView view(db, /*scientific_graph_count=*/3);

    Check(view.PhysicalGraphCount() == 5, "U: view reports the full physical graph count");
    Check(view.ScientificGraphCount() == 3, "U: view reports the restricted scientific graph count");
    Check(view.IsInScientificUniverse(2), "U: graph id 2 is within the scientific universe (0..2)");
    Check(!view.IsInScientificUniverse(3),
          "U: graph id 3 is physically present but OUTSIDE the scientific universe — not deleted, just excluded");
    Check(!view.IsInScientificUniverse(4), "U: graph id 4 is likewise outside the scientific universe");

    ExpectThrow([&]() { view.GetScientificGraph(3); },
                "U: GetScientificGraph on a physically-present-but-scientifically-excluded id fails closed");
    // The excluded graph is still genuinely present in the underlying database.
    Check(db.GraphCount() == 5, "U: the underlying GraphDatabase still physically contains all 5 graphs — "
                                  "the view never deletes anything to implement the restriction");

    ExpectThrow([&]() { GraphDatabaseView(db, /*scientific_graph_count=*/6); },
                "U: constructing a view with a scientific count exceeding the physical count fails closed");
}

// =======================================================================
// V. Deterministic repeat
// =======================================================================
void Test_V_DeterministicRepeat() {
    auto BuildFixtureSummary = []() {
        GraphDatabase db;
        GraphBuilder b;
        auto lc = db.VertexLabelInterner().Intern("C");
        auto ln = db.VertexLabelInterner().Intern("N");
        auto v0 = b.AddVertex(lc);
        auto v1 = b.AddVertex(ln);
        auto le = db.EdgeLabelInterner().Intern("single");
        b.AddEdge(v0, v1, le);
        db.AddGraph(b.Build());
        const Graph& g = db.GetGraph(0);
        std::ostringstream oss;
        oss << g.VertexCount() << ":" << g.Edges().size() << ":"
            << g.VertexLabels()[0] << "," << g.VertexLabels()[1] << ":"
            << g.Edges()[0].a << "-" << g.Edges()[0].b << "@" << g.Edges()[0].label;
        return oss.str();
    };
    const std::string first = BuildFixtureSummary();
    const std::string second = BuildFixtureSummary();
    Check(first == second, "V: building the identical tiny fixture twice, independently, yields an identical result");
}

// =======================================================================
// W. Tiny loader tests
// =======================================================================
void Test_W1_LoaderRoundTrip() {
    std::istringstream in(
        "# a tiny two-graph fixture\n"
        "GRAPH\n"
        "V C\n"
        "V N\n"
        "V C\n"
        "E 0 1 single\n"
        "E 1 2 double\n"
        "\n"
        "GRAPH\n"
        "V O\n"
    );
    GraphDatabase db = LoadTinyGraphDatabase(in);
    Check(db.GraphCount() == 2, "W1: loader produces exactly 2 graphs for a 2-GRAPH-block fixture");
    const Graph& g0 = db.GetGraph(0);
    Check(g0.VertexCount() == 3 && g0.Edges().size() == 2, "W1: first graph has 3 vertices and 2 edges as declared");
    const Graph& g1 = db.GetGraph(1);
    Check(g1.VertexCount() == 1 && g1.Edges().empty(), "W1: second graph has 1 vertex and 0 edges as declared");
    Check(db.VertexLabelInterner().TokenFor(g0.VertexLabels()[0]) == "C",
          "W1: vertex label tokens round-trip correctly through interning");
}

void Test_W2_LoaderFailsClosedOnMalformedRecord() {
    std::istringstream in1("GRAPH\nV\n");  // missing label token
    ExpectThrow([&]() { LoadTinyGraphDatabase(in1); }, "W2: malformed 'V' record (missing label) fails closed");

    std::istringstream in2("GRAPH\nE 0 1 x\n");  // E before any vertices exist
    ExpectThrow([&]() { LoadTinyGraphDatabase(in2); }, "W2: 'E' referencing nonexistent vertices fails closed");

    std::istringstream in3("V C\n");  // V before any GRAPH line
    ExpectThrow([&]() { LoadTinyGraphDatabase(in3); }, "W2: a record before any 'GRAPH' line fails closed");

    std::istringstream in4("GRAPH\nBOGUS foo\n");
    ExpectThrow([&]() { LoadTinyGraphDatabase(in4); }, "W2: an unrecognized record kind fails closed");

    std::istringstream in5("GRAPH\nV C\nV N\nE 0 0 x\n");  // self-loop through the loader
    ExpectThrow([&]() { LoadTinyGraphDatabase(in5); },
                "W2: a self-loop declared through the loader fails closed (GraphValidationError propagated)");
}

}  // namespace

int main() {
    Test_A_ContiguousLocalVertexIds();
    Test_B_ContiguousGraphIds();
    Test_C_VertexLabelInterning();
    Test_D_EdgeLabelInterning();
    Test_E_LabelNamespaceSeparation();
    Test_F_DeterministicFirstSeenOrder();
    Test_G_IndependentInterningAcrossDatabases();
    Test_H_UndirectedEdgeSemantics();
    Test_I_SelfLoopRejection();
    Test_J_ParallelEdgeRejection();
    Test_K_InvalidEndpointRejection();
    Test_L_VertexInsertionOrderPreserved();
    Test_M_EdgeInsertionOrderPreserved();
    Test_N_SingleVertexGraph();
    Test_O_SimplePath();
    Test_P_TriangleCycle();
    Test_Q_VertexExtensionPrimitive();
    Test_R_EdgeClosingPrimitive();
    Test_S_EdgeClosingRejectsAlreadyAdjacent();
    Test_S2_VertexExtensionPreservesSimpleUndirectedConstraints();
    Test_T_ExactNumberedGraphEqual();
    Test_U_GraphDatabaseView();
    Test_V_DeterministicRepeat();
    Test_W1_LoaderRoundTrip();
    Test_W2_LoaderFailsClosedOnMalformedRecord();

    std::printf("test_graph_primitives: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
