# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
# stablegraph-core — domain-neutral search core.
#
# Extent and ExtentAlgebra implemented.
# PatternCache and the pruning policies
# HardThresholdPruner / AdaptiveThresholdPolicy implemented
# — see pattern_cache.hpp/.cpp and pruning.hpp/.cpp.
# SearchDriver implemented against the
# Enumerator port (enumerator.hpp), the core-side InterestMeasure port
# (interest_measure.hpp, which keeps this target independent of any concrete
# measure target), and the opaque PatternHandle
# scaffolding (pattern_handle.hpp) — see search_driver.hpp/.cpp.
#
# stablegraph-core does NOT include or link stablegraph-delta-measure
# (or any concrete measure implementation) — confirmed by this target's
# own source list below and by direct standalone compilation with only
# this target's own include directory on the path. No production Enumerator
# backend is part of this target; only a test-only mock (tests/unit/).
#
# The enumeration backend / production Enumerator and the canonicalizer live in
# backends/track_a/; core/src/placeholder.cpp is a link-check placeholder only.

add_library(stablegraph-core STATIC
    src/placeholder.cpp
    src/extent.cpp
    src/extent_algebra.cpp
    src/pattern_cache.cpp
    src/pruning.cpp
    src/search_driver.cpp
    src/partial_order.cpp
)

target_include_directories(stablegraph-core PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)
