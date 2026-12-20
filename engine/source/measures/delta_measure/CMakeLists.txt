# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
# stablegraph-delta-measure
#
# the exact, two-mechanism Δ-measure semantics
# are implemented — see delta_measure.hpp/.cpp.

add_library(stablegraph-delta-measure STATIC
    src/placeholder.cpp
    src/delta_measure.cpp
)

target_include_directories(stablegraph-delta-measure PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)

target_link_libraries(stablegraph-delta-measure PUBLIC stablegraph-core)
