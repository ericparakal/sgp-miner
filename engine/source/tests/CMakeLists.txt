# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
# StableGraph Engine — test wiring.
#
# The first tests are infrastructure checks:
#   1. Does the build graph actually link together end to end?
#   2. Do the reference oracle files match their recorded SHA-256 hashes?
#   3. Does the reference input contain any
#      parallel edges or self-loops, and is the scientific universe
#      exactly ids 0..338?
#
# The algorithm tests (ExtentAlgebra, DeltaMeasure,
# PatternCache, SearchDriver, enumerator) follow below.

add_executable(build_link_check unit/test_build_links.cpp)
target_link_libraries(build_link_check
    PRIVATE stablegraph-core
            stablegraph-delta-measure
            stablegraph-track-a
)
add_test(NAME build_link_check COMMAND build_link_check)

# Extent / ExtentAlgebra test suite.
add_executable(extent_algebra_check unit/test_extent_algebra.cpp)
target_link_libraries(extent_algebra_check PRIVATE stablegraph-core)
add_test(NAME extent_algebra_check COMMAND extent_algebra_check)

# PatternCache, DeltaMeasure (both mechanisms),
# HardThresholdPruner, AdaptiveThresholdPolicy.
add_executable(pattern_cache_delta_pruning_check unit/test_pattern_cache_delta_pruning.cpp)
target_link_libraries(pattern_cache_delta_pruning_check
    PRIVATE stablegraph-core
            stablegraph-delta-measure
)
add_test(NAME pattern_cache_delta_pruning_check COMMAND pattern_cache_delta_pruning_check)

# SearchDriver with a mock Enumerator.
add_executable(search_driver_check unit/test_search_driver.cpp)
target_include_directories(search_driver_check PRIVATE unit)
target_link_libraries(search_driver_check
    PRIVATE stablegraph-core
            stablegraph-delta-measure
)
add_test(NAME search_driver_check COMMAND search_driver_check)

# Graph representation and tiny enumerator primitives.
add_executable(graph_primitives_check unit/test_graph_primitives.cpp)
target_link_libraries(graph_primitives_check
    PRIVATE stablegraph-track-a
)
add_test(NAME graph_primitives_check COMMAND graph_primitives_check)

# Production canonicalizer, canonical-parent rule,
# full canonical-child accumulation, and TrackAEnumerator.
#
#
# TEST-ONLY independent brute-force differential oracle: built as its
# OWN dedicated target here in tests/, never as part of the production
# stablegraph-track-a library. The oracle's source
# file remains at its original location
# (backends/track_a/src/brute_force_oracle.cpp) — only its build
# target lives in test infrastructure, preserving
# the already-stated test-only boundary: production
# stablegraph-track-a has no dependency on this target, and no
# production source includes brute_force_oracle.hpp.
add_library(stablegraph-track-a-test-oracle STATIC
    ${CMAKE_CURRENT_SOURCE_DIR}/../backends/track_a/src/brute_force_oracle.cpp
)
target_link_libraries(stablegraph-track-a-test-oracle
    PUBLIC stablegraph-track-a
)

add_executable(track_a_enumerator_check unit/test_track_a_enumerator.cpp)
target_link_libraries(track_a_enumerator_check
    PRIVATE stablegraph-track-a
            stablegraph-track-a-test-oracle
            stablegraph-core
)
add_test(NAME track_a_enumerator_check COMMAND track_a_enumerator_check)

add_test(
    NAME two_universe_qualification
    COMMAND ${CMAKE_COMMAND} -E env python3
            ${CMAKE_CURRENT_SOURCE_DIR}/unit/test_two_universe_qualification.py
)

add_test(
    NAME repository_hygiene
    COMMAND ${CMAKE_COMMAND} -E env python3
            ${CMAKE_CURRENT_SOURCE_DIR}/unit/test_repository_hygiene.py
)

# TVE production loader (a separate, new format
# from the tiny-fixture loader). The real-file
# fixture is the synthetic synth_150; its absolute path is baked in at
# build time.
add_executable(tve_graph_reader_check unit/test_tve_graph_reader.cpp)
target_link_libraries(tve_graph_reader_check
    PRIVATE stablegraph-track-a
)
target_compile_definitions(tve_graph_reader_check PRIVATE
    SGP_TVE_FIXTURE_PATH="${CMAKE_CURRENT_SOURCE_DIR}/golden/data/synth_150.txt"
)
add_test(NAME tve_graph_reader_check COMMAND tve_graph_reader_check)

# canonicalization memoization cache (performance
# optimization only; canonicalizer.cpp itself is unmodified).
add_executable(canonicalization_cache_check unit/test_canonicalization_cache.cpp)
target_link_libraries(canonicalization_cache_check
    PRIVATE stablegraph-track-a
)
add_test(NAME canonicalization_cache_check COMMAND canonicalization_cache_check)

# Single-vertex switch, tie rule, same-step adaptive eviction and the covering relation.
add_executable(switches_and_partial_order_check unit/test_switches_and_partial_order.cpp)
target_include_directories(switches_and_partial_order_check PRIVATE unit)
target_link_libraries(switches_and_partial_order_check
    PRIVATE stablegraph-core stablegraph-delta-measure stablegraph-track-a)
add_test(NAME switches_and_partial_order_check COMMAND switches_and_partial_order_check)

# ---------------------------------------------------------------------------
# Golden-results framework (SGP-Miner results on synthetic data).
# ctest -L core : every build; ctest -L extended : before a release.
# Runtime/memory are benchmark measurements, not golden values.
# ---------------------------------------------------------------------------
get_property(_existing_tests DIRECTORY PROPERTY TESTS)
foreach(_t IN LISTS _existing_tests)
    set_tests_properties(${_t} PROPERTIES LABELS core)
endforeach()
set(GOLDEN_DIR ${CMAKE_CURRENT_SOURCE_DIR}/golden)
add_executable(golden_dump_occurrences golden/dump_occurrences.cpp)
target_link_libraries(golden_dump_occurrences PRIVATE stablegraph-core stablegraph-track-a)
add_executable(golden_dump_stream golden/dump_stream.cpp)
target_link_libraries(golden_dump_stream PRIVATE stablegraph-core stablegraph-track-a)
foreach(_h delta enum pipeline)
    add_executable(golden_harness_${_h} golden/harness/harness_${_h}.cpp)
    target_link_libraries(golden_harness_${_h} PRIVATE stablegraph-core stablegraph-delta-measure stablegraph-track-a)
endforeach()
# Two core cases with the three alternative settings given explicitly (synthetic data, graph-pattern IDs checked);
# the six default-settings cases are in the extended suite.
set(GOLDEN_CORE_CASES alt_bench_synth_150 alt_bench_synth_300)
set(GOLDEN_EXTENDED_CASES sci_bench_synth_150 sci_bench_synth_300 sci_bench_synth_600
    sci_bench_tree_300 sci_bench_ring_300 sci_bench_sym_200)
foreach(_c IN LISTS GOLDEN_CORE_CASES)
    add_test(NAME golden_${_c} COMMAND python3 ${GOLDEN_DIR}/golden_check.py run $<TARGET_FILE:stablegraph_run> ${_c})
    set_tests_properties(golden_${_c} PROPERTIES LABELS core TIMEOUT 600)
endforeach()
foreach(_c IN LISTS GOLDEN_EXTENDED_CASES)
    add_test(NAME golden_${_c} COMMAND python3 ${GOLDEN_DIR}/golden_check.py run $<TARGET_FILE:stablegraph_run> ${_c})
    set_tests_properties(golden_${_c} PROPERTIES LABELS extended TIMEOUT 1200)
endforeach()
add_test(NAME golden_output_errors COMMAND python3 ${GOLDEN_DIR}/output_error_check.py $<TARGET_FILE:stablegraph_run>)
set_tests_properties(golden_output_errors PROPERTIES LABELS core SKIP_RETURN_CODE 77)
add_test(NAME golden_occurrences_random COMMAND python3 ${GOLDEN_DIR}/occurrence_check.py
         $<TARGET_FILE:golden_dump_occurrences> ${GOLDEN_DIR}/occurrences/random_200.txt random)
set_tests_properties(golden_occurrences_random PROPERTIES LABELS core)
add_test(NAME golden_stream_random COMMAND python3 ${GOLDEN_DIR}/stream_check.py
         $<TARGET_FILE:golden_dump_stream> ${GOLDEN_DIR}/stream/stream_reference.txt)
set_tests_properties(golden_stream_random PROPERTIES LABELS core)
foreach(_h delta enum)
    add_test(NAME golden_bruteforce_${_h} COMMAND python3 ${GOLDEN_DIR}/harness_check.py $<TARGET_FILE:golden_harness_${_h}>)
    set_tests_properties(golden_bruteforce_${_h} PROPERTIES LABELS core TIMEOUT 1200)
endforeach()
add_test(NAME golden_bruteforce_pipeline COMMAND python3 ${GOLDEN_DIR}/harness_check.py $<TARGET_FILE:golden_harness_pipeline>)
set_tests_properties(golden_bruteforce_pipeline PROPERTIES LABELS extended TIMEOUT 1800)

# Public API (library boundary): uses only sgpminer/sgpminer.hpp.
add_executable(public_api_check unit/test_public_api.cpp)
target_link_libraries(public_api_check PRIVATE sgpminer)
add_test(NAME public_api_check COMMAND public_api_check ${CMAKE_CURRENT_SOURCE_DIR}/golden/data/synth_150.txt)
set_tests_properties(public_api_check PROPERTIES LABELS core)

# Persistent pattern identifiers.
add_executable(pattern_ids_check unit/test_pattern_ids.cpp)
target_include_directories(pattern_ids_check PRIVATE ${CMAKE_SOURCE_DIR}/api/src)
target_link_libraries(pattern_ids_check PRIVATE sgpminer)
add_test(NAME pattern_ids_check COMMAND pattern_ids_check ${CMAKE_CURRENT_SOURCE_DIR}/golden/data/synth_300.txt)
set_tests_properties(pattern_ids_check PROPERTIES LABELS core TIMEOUT 600)

# Label schemes.
add_executable(label_schemes_check unit/test_label_schemes.cpp)
target_link_libraries(label_schemes_check PRIVATE sgpminer)
add_test(NAME label_schemes_check COMMAND label_schemes_check ${CMAKE_CURRENT_SOURCE_DIR}/golden/data/synth_150.txt)
set_tests_properties(label_schemes_check PROPERTIES LABELS core TIMEOUT 600)

# Domain-neutrality hardening: non-molecular end-to-end test and architectural guards.
add_executable(nonmolecular_e2e_check unit/test_nonmolecular_e2e.cpp)
target_link_libraries(nonmolecular_e2e_check PRIVATE sgpminer)
add_test(NAME nonmolecular_e2e_check COMMAND nonmolecular_e2e_check)
set_tests_properties(nonmolecular_e2e_check PROPERTIES LABELS core)
add_test(NAME architecture_guard
         COMMAND python3 ${CMAKE_CURRENT_SOURCE_DIR}/architecture/architecture_guard.py ${CMAKE_SOURCE_DIR}
                 $<TARGET_FILE:stablegraph_run> $<TARGET_FILE:public_api_check>)
set_tests_properties(architecture_guard PROPERTIES LABELS core)

# FCA services: containment and exact intents (generic services).
add_executable(fca_services_check unit/test_fca_services.cpp)
target_link_libraries(fca_services_check PRIVATE sgpminer stablegraph-track-a-test-oracle stablegraph-core stablegraph-track-a)
add_test(NAME fca_services_check COMMAND fca_services_check ${CMAKE_CURRENT_SOURCE_DIR}/golden/data/sym_200.txt)
set_tests_properties(fca_services_check PROPERTIES LABELS core TIMEOUT 900)

# FCA: constrained enumeration, occurrences in any graph, vertex provenance, maximal common subgraphs.
add_executable(occurrence_services_check unit/test_occurrence_services.cpp)
target_link_libraries(occurrence_services_check PRIVATE sgpminer)
add_test(NAME occurrence_services_check COMMAND occurrence_services_check ${CMAKE_CURRENT_SOURCE_DIR}/golden/data/synth_300.txt)
set_tests_properties(occurrence_services_check PROPERTIES LABELS core TIMEOUT 1200)

# FCA: the generic FCA layer (uses only the public headers).
add_executable(fca_layer_check unit/test_fca_layer.cpp)
target_link_libraries(fca_layer_check PRIVATE sgpminer-fca)
add_test(NAME fca_layer_check COMMAND fca_layer_check ${CMAKE_CURRENT_SOURCE_DIR}/golden/data/sym_200.txt)
set_tests_properties(fca_layer_check PROPERTIES LABELS core TIMEOUT 1500)
add_executable(resource_error_check unit/test_resource_error.cpp)
target_link_libraries(resource_error_check PRIVATE sgpminer)
add_test(NAME resource_error_check COMMAND sh -c "ulimit -v 1000000 && $<TARGET_FILE:resource_error_check> ${CMAKE_CURRENT_SOURCE_DIR}/golden/data/resource_probe.txt")
set_tests_properties(resource_error_check PROPERTIES LABELS core TIMEOUT 300)
# versioned interchange.
# The scratch directory used by the interchange checks is created at configure time.
file(MAKE_DIRECTORY ${CMAKE_BINARY_DIR}/interchange_tmp)
add_executable(interchange_check unit/test_interchange.cpp)
target_link_libraries(interchange_check PRIVATE sgpminer-fca)
add_test(NAME interchange_check COMMAND interchange_check ${CMAKE_CURRENT_SOURCE_DIR}/golden/data/synth_300.txt ${CMAKE_BINARY_DIR}/interchange_tmp)
set_tests_properties(interchange_check PROPERTIES LABELS core TIMEOUT 900)

# explicit object universe.
add_executable(interchange_universe_check unit/test_interchange_universe.cpp)
target_link_libraries(interchange_universe_check PRIVATE sgpminer-fca)
add_test(NAME interchange_universe_check COMMAND interchange_universe_check ${CMAKE_CURRENT_SOURCE_DIR}/golden/data/synth_300.txt)
set_tests_properties(interchange_universe_check PROPERTIES LABELS core TIMEOUT 900)

# run-scoped diagnostics and concurrent runs.
find_package(Threads REQUIRED)
add_executable(interchange_concurrency_check unit/test_interchange_concurrency.cpp)
target_link_libraries(interchange_concurrency_check PRIVATE sgpminer-fca Threads::Threads)
add_test(NAME interchange_concurrency_check COMMAND interchange_concurrency_check ${CMAKE_CURRENT_SOURCE_DIR}/golden/data/synth_300.txt)
set_tests_properties(interchange_concurrency_check PROPERTIES LABELS core TIMEOUT 900)
# Guard: no process-global mutable diagnostic counter may reappear.
add_test(NAME interchange_no_global_counter
         COMMAND sh -c "! grep -rn 'GlobalExpansionCounters' ${CMAKE_SOURCE_DIR}/core ${CMAKE_SOURCE_DIR}/backends ${CMAKE_SOURCE_DIR}/measures ${CMAKE_SOURCE_DIR}/api")
set_tests_properties(interchange_no_global_counter PROPERTIES LABELS core)

# semantic-compatibility rejection (files rewritten and rehashed by the test).
add_executable(interchange_load_cli unit/interchange_load_cli.cpp)
target_link_libraries(interchange_load_cli PRIVATE sgpminer-fca)
add_test(NAME interchange_semantic_check
         COMMAND python3 ${CMAKE_CURRENT_SOURCE_DIR}/golden/interchange_semantic_check.py $<TARGET_FILE:interchange_load_cli> ${CMAKE_BINARY_DIR}/interchange_tmp/interchange_result.json)
set_tests_properties(interchange_semantic_check PROPERTIES LABELS core DEPENDS interchange_check TIMEOUT 300)

# backend / measure seam.
add_executable(interchange_seam_check unit/test_interchange_seam.cpp)
target_link_libraries(interchange_seam_check PRIVATE sgpminer-fca)
add_test(NAME interchange_seam_check COMMAND interchange_seam_check ${CMAKE_CURRENT_SOURCE_DIR}/golden/data/synth_300.txt ${CMAKE_BINARY_DIR}/interchange_tmp)
set_tests_properties(interchange_seam_check PROPERTIES LABELS core TIMEOUT 600)
