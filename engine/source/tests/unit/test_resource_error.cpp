// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Resource exhaustion is reported as ResourceError, never as invalid input. Run under a memory limit (see CMake).
#include <cstdio>
#include "sgpminer/sgpminer.hpp"
int main(int, char** argv) {
    const auto g = sgpminer::ReadGraphFile(argv[1]);
    try { sgpminer::CanonicalSerialization(g[9]); std::printf("completed (no resource exhaustion under this limit)\n"); return 2; }
    catch (const sgpminer::ResourceError& e) { std::printf("PASS: ResourceError: %.80s\n", e.what()); return 0; }
    catch (const sgpminer::Error& e) { std::printf("FAIL: reported as a different error: %s\n", e.what()); return 1; }
}
