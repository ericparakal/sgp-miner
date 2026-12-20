# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
# StableGraph Engine — top-level build file
#
# Builds the engine libraries, the command-line tool, the Python binding and the tests.
#
# Builds only this project's own source.

cmake_minimum_required(VERSION 3.20)
project(StableGraphEngine LANGUAGES CXX)

# C++ standard baseline: C++20, chosen as the more
# conservative/portable target.
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

enable_testing()

add_subdirectory(core)
add_subdirectory(measures/delta_measure)
add_subdirectory(backends/track_a)
add_subdirectory(api)
add_subdirectory(apps/stablegraph_run)
add_subdirectory(tests)
add_subdirectory(python)
