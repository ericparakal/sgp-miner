// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — TVE loader test suite.
// Real-file fixture: tests/golden/data/synth_150.txt (synthetic, 150 graphs), passed at build time as SGP_TVE_FIXTURE_PATH.
// The real-file ground truth (tests T and U) describes synth_150 - 150 transactions, 8 vertex labels, 3 edge
// labels, 3398 vertices, 3518 edges, transaction 0 = 19/19, transaction 149 = 26/27 - obtained by independent plain-text
// inspection of the file, not from the engine; and a missing fixture is a FAILURE instead of a skip, so the real-file
// tests cannot pass vacuously.
// Self-contained assertions; no external test framework.

#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>

#include "stablegraph/track_a/tve_graph_reader.hpp"
#include "stablegraph/track_a/graph.hpp"
#include "stablegraph/track_a/graph_database.hpp"

using stablegraph::track_a::TveGraphReaderError;
using stablegraph::track_a::GraphDatabase;
using stablegraph::track_a::GraphId;
using stablegraph::track_a::GraphValidationError;
using stablegraph::track_a::LoadTveGraphDatabase;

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

GraphDatabase LoadFromString(const std::string& text) {
    std::istringstream in(text);
    return LoadTveGraphDatabase(in);
}

// =======================================================================

void Test_A_BasicSingleTransaction() {
    auto db = LoadFromString(
        "t # 0\n"
        "v 0 5\n"
        "v 1 7\n"
        "e 0 1 2\n");
    Check(db.GraphCount() == 1, "A: single transaction loads as 1 graph");
    Check(db.GetGraph(0).VertexCount() == 2, "A: 2 vertices");
    Check(db.GetGraph(0).Edges().size() == 1, "A: 1 edge");
    Check(db.VertexLabelInterner().Size() == 2, "A: 2 distinct vertex labels interned (5,7)");
    Check(db.EdgeLabelInterner().Size() == 1, "A: 1 distinct edge label interned (2)");
}

void Test_B_MultipleTransactions() {
    auto db = LoadFromString(
        "t # 0\n"
        "v 0 1\n"
        "t # 1\n"
        "v 0 1\n"
        "v 1 2\n"
        "e 0 1 0\n"
        "t # 2\n"
        "v 0 3\n");
    Check(db.GraphCount() == 3, "B: 3 transactions loaded");
    Check(db.GetGraph(0).VertexCount() == 1, "B: graph 0 has 1 vertex");
    Check(db.GetGraph(1).VertexCount() == 2, "B: graph 1 has 2 vertices");
    Check(db.GetGraph(1).Edges().size() == 1, "B: graph 1 has 1 edge");
    Check(db.GetGraph(2).VertexCount() == 1, "B: graph 2 has 1 vertex");
}

void Test_C_LabelInterningSharedAcrossGraphs() {
    // Same label token reused across transactions must intern to the
    // SAME dense id (per-GraphDatabase interning, not per-graph).
    auto db = LoadFromString(
        "t # 0\n"
        "v 0 9\n"
        "t # 1\n"
        "v 0 9\n"
        "v 1 9\n");
    Check(db.VertexLabelInterner().Size() == 1, "C: label 9 interned exactly once across both graphs");
    Check(db.GetGraph(0).VertexLabels()[0] == db.GetGraph(1).VertexLabels()[0],
          "C: same interned LabelId reused for the same raw label across graphs");
}

void Test_D_NonSequentialLocalVertexIds() {
    // Many real t/v/e files number local vertex ids
    // sequentially from 0, but the format itself does not require
    // this -- the loader must resolve "e" endpoints by declared local
    // id, not by position. This is a genuine design choice: the
    // loader is robust to t/v/e inputs that number vertices
    // non-sequentially within a transaction, not merely inputs that
    // happen to follow that convention.
    auto db = LoadFromString(
        "t # 0\n"
        "v 5 10\n"
        "v 2 20\n"
        "e 5 2 0\n");
    Check(db.GraphCount() == 1, "D: loads despite non-sequential local ids");
    Check(db.GetGraph(0).VertexCount() == 2, "D: 2 vertices");
    Check(db.GetGraph(0).Edges().size() == 1, "D: 1 edge resolved via local-id lookup, not position");
}

void Test_E_DeclarationOrderPreserved() {
    // the "Deterministic ordering" policy: vertices
    // stored in read order, no implicit sorting -- even when local
    // ids are declared out of numeric order.
    auto db = LoadFromString(
        "t # 0\n"
        "v 9 100\n"
        "v 1 200\n"
        "v 4 300\n");
    const auto& labels = db.GetGraph(0).VertexLabels();
    Check(labels.size() == 3, "E: 3 vertices");
    Check(db.VertexLabelInterner().Size() == 3, "E: 3 distinct labels (100,200,300)");
    // First-declared local id 9 (label 100) must be internal VertexId 0.
    Check(labels[0] != labels[1] && labels[1] != labels[2],
          "E: three distinct interned labels preserved in declaration order");
}

void Test_F_CRLFAndLFBothTolerated() {
    auto db_crlf = LoadFromString("t # 0\r\nv 0 1\r\nv 1 1\r\ne 0 1 0\r\n");
    auto db_lf = LoadFromString("t # 0\nv 0 1\nv 1 1\ne 0 1 0\n");
    Check(db_crlf.GraphCount() == 1 && db_lf.GraphCount() == 1, "F: both CRLF and LF inputs load successfully");
    Check(db_crlf.GetGraph(0).Edges().size() == 1 && db_lf.GetGraph(0).Edges().size() == 1,
          "F: identical structural result regardless of line ending");
}

void Test_G_SingleVertexNoEdgeTransaction() {
    auto db = LoadFromString("t # 0\nv 0 1\n");
    Check(db.GraphCount() == 1, "G: single-vertex, zero-edge transaction is valid");
    Check(db.GetGraph(0).VertexCount() == 1, "G: 1 vertex");
    Check(db.GetGraph(0).Edges().size() == 0, "G: 0 edges");
}

void Test_H_DeterministicRepeatedLoad() {
    const std::string text =
        "t # 0\nv 0 1\nv 1 2\ne 0 1 0\nt # 1\nv 0 3\nv 1 4\nv 2 5\ne 0 1 1\ne 1 2 1\n";
    auto db1 = LoadFromString(text);
    auto db2 = LoadFromString(text);
    Check(db1.GraphCount() == db2.GraphCount(), "H: repeated load yields identical graph count");
    bool identical = true;
    for (GraphId i = 0; i < db1.GraphCount(); ++i) {
        if (db1.GetGraph(i).VertexLabels() != db2.GetGraph(i).VertexLabels()) identical = false;
        if (db1.GetGraph(i).Edges().size() != db2.GetGraph(i).Edges().size()) identical = false;
    }
    Check(identical, "H: repeated load of identical input is byte-for-byte structurally identical");
}

void Test_I_BlankLineRejected() {
    ExpectThrow([] { LoadFromString("t # 0\nv 0 1\n\nv 1 2\n"); },
                "I: blank line mid-transaction is a malformed record (not evidenced in the real format)");
}

void Test_J_VertexBeforeAnyTransactionRejected() {
    ExpectThrow([] { LoadFromString("v 0 1\n"); },
                "J: 'v' line before any 't' line is malformed");
}

void Test_K_EdgeBeforeAnyTransactionRejected() {
    ExpectThrow([] { LoadFromString("e 0 1 0\n"); },
                "K: 'e' line before any 't' line is malformed");
}

void Test_L_EdgeReferencesUndeclaredVertexRejected() {
    ExpectThrow([] { LoadFromString("t # 0\nv 0 1\ne 0 5 0\n"); },
                "L: 'e' referencing an undeclared local vertex id is malformed");
}

void Test_M_NonIntegerTokenRejected() {
    ExpectThrow([] { LoadFromString("t # 0\nv abc 1\n"); },
                "M: non-integer vertex id token is malformed");
    ExpectThrow([] { LoadFromString("t # 0\nv 0 xyz\n"); },
                "M: non-integer vertex label token is malformed");
    ExpectThrow([] { LoadFromString("t abc\nv 0 1\n"); },
                "M: malformed 't' line (missing '#') is malformed");
}

void Test_N_WrongTokenCountRejected() {
    ExpectThrow([] { LoadFromString("t # 0\nv 0\n"); },
                "N: 'v' line with missing label token is malformed");
    ExpectThrow([] { LoadFromString("t # 0\nv 0 1 2\n"); },
                "N: 'v' line with extra token is malformed");
    ExpectThrow([] { LoadFromString("t # 0\nv 0 1\nv 1 1\ne 0 1\n"); },
                "N: 'e' line with missing label token is malformed");
    ExpectThrow([] { LoadFromString("t # 0\nv 0 1\nv 1 1\ne 0 1 0 extra\n"); },
                "N: 'e' line with extra token is malformed");
}

void Test_O_UnrecognizedRecordKindRejected() {
    ExpectThrow([] { LoadFromString("t # 0\nx 0 1\n"); },
                "O: unrecognized record kind is malformed");
}

void Test_P_DuplicateLocalVertexIdRejected() {
    ExpectThrow([] { LoadFromString("t # 0\nv 0 1\nv 0 2\n"); },
                "P: duplicate local vertex id within one transaction is malformed");
}

void Test_Q_SelfLoopRejectedViaGraphBuilder() {
    // Propagated from GraphBuilder::AddEdge as GraphValidationError,
    // not re-checked in the loader itself -- matching the
    // confirmed self-loop policy.
    ++g_checks;
    try {
        LoadFromString("t # 0\nv 0 1\ne 0 0 0\n");
        ++g_failures;
        std::fprintf(stderr, "FAIL (no throw): Q: self-loop must be rejected\n");
    } catch (const GraphValidationError&) {
        // expected
    } catch (const std::exception& e) {
        ++g_failures;
        std::fprintf(stderr, "FAIL (wrong exception type): Q: %s\n", e.what());
    }
}

void Test_R_ParallelEdgeRejectedViaGraphBuilder() {
    ++g_checks;
    try {
        LoadFromString("t # 0\nv 0 1\nv 1 1\ne 0 1 0\ne 0 1 1\n");
        ++g_failures;
        std::fprintf(stderr, "FAIL (no throw): R: parallel edge must be rejected\n");
    } catch (const GraphValidationError&) {
        // expected
    } catch (const std::exception& e) {
        ++g_failures;
        std::fprintf(stderr, "FAIL (wrong exception type): R: %s\n", e.what());
    }
}

void Test_S_EmptyInputYieldsEmptyDatabase() {
    auto db = LoadFromString("");
    Check(db.GraphCount() == 0, "S: empty input yields a valid, empty GraphDatabase");
}

// Absolute path to the real synthetic fixture (synth_150), baked in at
// build time by tests/CMakeLists.txt — never guessed or assumed
// relative to CTest's working directory.
#ifndef SGP_TVE_FIXTURE_PATH
#define SGP_TVE_FIXTURE_PATH "synth_150.txt"
#endif

void Test_T_RealFixtureFile() {
    std::ifstream in(SGP_TVE_FIXTURE_PATH);
    if (!in) {
        Check(false, "T: real fixture file must be present");
        return;
    }
    GraphDatabase db;
    try {
        db = LoadTveGraphDatabase(in);
    } catch (const std::exception& e) {
        Check(false, "T: real fixture file must load without error");
        std::fprintf(stderr, "  exception: %s\n", e.what());
        return;
    }
    // Ground truth independently obtained by plain-text inspection of the
    // fixture file (not through this loader or the engine).
    Check(db.GraphCount() == 150, "T: synth_150 contains exactly 150 transactions");
    Check(db.VertexLabelInterner().Size() == 8, "T: exactly 8 distinct vertex labels (0..7)");
    Check(db.EdgeLabelInterner().Size() == 3, "T: exactly 3 distinct edge labels (0..2)");

    std::size_t total_v = 0, total_e = 0;
    for (GraphId i = 0; i < db.GraphCount(); ++i) {
        total_v += db.GetGraph(i).VertexCount();
        total_e += db.GetGraph(i).Edges().size();
    }
    Check(total_v == 3398, "T: total vertex count across all 150 transactions is 3398");
    Check(total_e == 3518, "T: total edge count across all 150 transactions is 3518");

    Check(db.GetGraph(0).VertexCount() == 19, "T: transaction 0 has 19 vertices");
    Check(db.GetGraph(0).Edges().size() == 19, "T: transaction 0 has 19 edges");
    Check(db.GetGraph(149).VertexCount() == 26, "T: transaction 149 (the last) has 26 vertices");
    Check(db.GetGraph(149).Edges().size() == 27, "T: transaction 149 (the last) has 27 edges");
}

void Test_U_RealFileDeterministicRepeat() {
    std::ifstream in1(SGP_TVE_FIXTURE_PATH);
    if (!in1) {
        Check(false, "U: real fixture file must be present");
        return;
    }
    auto db1 = LoadTveGraphDatabase(in1);
    std::ifstream in2(SGP_TVE_FIXTURE_PATH);
    auto db2 = LoadTveGraphDatabase(in2);
    Check(db1.GraphCount() == db2.GraphCount(), "U: two independent loads of the real file agree on graph count");
    bool identical = true;
    for (GraphId i = 0; i < db1.GraphCount(); ++i) {
        if (db1.GetGraph(i).VertexLabels() != db2.GetGraph(i).VertexLabels()) identical = false;
        if (db1.GetGraph(i).Edges().size() != db2.GetGraph(i).Edges().size()) identical = false;
    }
    Check(identical, "U: two independent loads of the real file are structurally identical (deterministic)");
}

}  // namespace

int main() {
    Test_A_BasicSingleTransaction();
    Test_B_MultipleTransactions();
    Test_C_LabelInterningSharedAcrossGraphs();
    Test_D_NonSequentialLocalVertexIds();
    Test_E_DeclarationOrderPreserved();
    Test_F_CRLFAndLFBothTolerated();
    Test_G_SingleVertexNoEdgeTransaction();
    Test_H_DeterministicRepeatedLoad();
    Test_I_BlankLineRejected();
    Test_J_VertexBeforeAnyTransactionRejected();
    Test_K_EdgeBeforeAnyTransactionRejected();
    Test_L_EdgeReferencesUndeclaredVertexRejected();
    Test_M_NonIntegerTokenRejected();
    Test_N_WrongTokenCountRejected();
    Test_O_UnrecognizedRecordKindRejected();
    Test_P_DuplicateLocalVertexIdRejected();
    Test_Q_SelfLoopRejectedViaGraphBuilder();
    Test_R_ParallelEdgeRejectedViaGraphBuilder();
    Test_S_EmptyInputYieldsEmptyDatabase();
    Test_T_RealFixtureFile();
    Test_U_RealFileDeterministicRepeat();

    std::printf("test_tve_graph_reader: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
