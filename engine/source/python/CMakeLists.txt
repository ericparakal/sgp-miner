# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
# Python interface: thin CPython extension over the public C++ API, plus the pure-Python package.
find_package(Python3 COMPONENTS Interpreter Development.Module)
if(NOT Python3_Development.Module_FOUND)
    message(STATUS "Python development headers not found: Python interface not built")
    return()
endif()
# The static engine libraries are linked into a shared module and therefore need position-independent code.
set_target_properties(stablegraph-core stablegraph-delta-measure stablegraph-track-a sgpminer sgpminer-fca PROPERTIES POSITION_INDEPENDENT_CODE ON)
Python3_add_library(_sgpminer MODULE src/_sgpminer.cpp WITH_SOABI)
target_link_libraries(_sgpminer PRIVATE sgpminer-fca sgpminer)
set(SGP_PY_DIR ${CMAKE_BINARY_DIR}/python)
set_target_properties(_sgpminer PROPERTIES LIBRARY_OUTPUT_DIRECTORY ${SGP_PY_DIR}/sgpminer)
configure_file(${CMAKE_CURRENT_SOURCE_DIR}/sgpminer/__init__.py ${SGP_PY_DIR}/sgpminer/__init__.py COPYONLY)
configure_file(${CMAKE_CURRENT_SOURCE_DIR}/sgpminer/fca.py ${SGP_PY_DIR}/sgpminer/fca.py COPYONLY)
configure_file(${CMAKE_CURRENT_SOURCE_DIR}/sgpminer/orchestration.py ${SGP_PY_DIR}/sgpminer/orchestration.py COPYONLY)
configure_file(${CMAKE_CURRENT_SOURCE_DIR}/sgpminer/_publish.py ${SGP_PY_DIR}/sgpminer/_publish.py COPYONLY)
configure_file(${CMAKE_CURRENT_SOURCE_DIR}/sgpminer/_rules.py ${SGP_PY_DIR}/sgpminer/_rules.py COPYONLY)
configure_file(${CMAKE_CURRENT_SOURCE_DIR}/sgpminer/_load.py ${SGP_PY_DIR}/sgpminer/_load.py COPYONLY)
configure_file(${CMAKE_CURRENT_SOURCE_DIR}/sgpminer/_loadsplit.py ${SGP_PY_DIR}/sgpminer/_loadsplit.py COPYONLY)
add_test(NAME python_api_check
         COMMAND ${CMAKE_COMMAND} -E env PYTHONPATH=${SGP_PY_DIR}
                 SGP_FIXTURE=${CMAKE_SOURCE_DIR}/tests/golden/data/tree_300.txt
                 SGP_GOLDEN=${CMAKE_SOURCE_DIR}/tests/golden
                 ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_sgpminer.py -v)
set_tests_properties(python_api_check PROPERTIES LABELS core TIMEOUT 900)
