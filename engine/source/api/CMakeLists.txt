# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
# SGP-Miner public library: the only interface for applications and bindings.
add_library(sgpminer STATIC src/sgpminer.cpp src/fca_services.cpp src/components.cpp)
target_include_directories(sgpminer PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_link_libraries(sgpminer PRIVATE stablegraph-core stablegraph-delta-measure stablegraph-track-a)

# Generic FCA layer: depends only on the public SGP-Miner API.
find_package(ZLIB REQUIRED)
add_library(sgpminer-fca STATIC src/fca.cpp src/interchange.cpp)
target_include_directories(sgpminer-fca PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src)
target_link_libraries(sgpminer-fca PUBLIC sgpminer PRIVATE ZLIB::ZLIB)
