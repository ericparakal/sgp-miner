# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
# stablegraph-track-a
#
# graph representation and tiny primitives — GraphDatabase,
# Graph/GraphBuilder, per-database label interning, GraphDatabaseView,
# growth-grammar primitives (VertexExtension/EdgeClosing), a minimal
# tiny-fixture loader. See label_interner.hpp/.cpp, graph.hpp/.cpp,
# graph_database.hpp/.cpp, growth_grammar.hpp/.cpp, tiny_loader.hpp/.cpp.
#
# production canonicalizer, canonical-parent rule R, full
# canonical-child accumulation, embedding representation, root
# construction, and the production TrackAEnumerator (real Expand/Reject
# branch rejection; SupportsBranchRejection() == true) are now
# implemented — see canonicalizer.hpp/.cpp, canonical_parent.hpp/.cpp,
# embedding.hpp/.cpp, frontier.hpp/.cpp, track_a_enumerator.hpp/.cpp.
# A test-only, independent brute-force differential oracle
# (brute_force_oracle.hpp/.cpp) exists for correctness comparison only
# — never used in production and never linked outside tests.
#
# Not part of this backend: SearchDriver/
# Delta integration (in core/ and measures/).
#
# production transaction-database
# loader — a separate, new format/implementation from the
# tiny-fixture loader; see tve_graph_reader.hpp/.cpp.
#
# This target builds only this project's own source.

add_library(stablegraph-track-a STATIC
    src/placeholder.cpp
    src/label_interner.cpp
    src/graph.cpp
    src/graph_database.cpp
    src/growth_grammar.cpp
    src/tiny_loader.cpp
    src/tve_graph_reader.cpp
    src/embedding.cpp
    src/canonicalizer.cpp
    src/canonicalization_cache.cpp
    src/canonical_parent.cpp
    src/frontier.cpp
    src/track_a_enumerator.cpp
)

target_include_directories(stablegraph-track-a PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)

target_link_libraries(stablegraph-track-a PUBLIC stablegraph-core)
