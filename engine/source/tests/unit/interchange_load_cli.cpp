// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Tiny loader used by the interchange semantic-compatibility test: exit 0 if the file loads, 1 with the message otherwise.
#include <cstdio>
#include <string>
#include "sgpminer/fca.hpp"
int main(int argc, char** argv) {
    const std::string kind = argc > 2 ? argv[2] : "mining-result";
    try {
        if (kind == "concept-set") { auto s = sgpminer::fca::LoadConceptSet(argv[1]); std::printf("ok concepts=%zu\n", s.concepts.size()); }
        else { auto r = sgpminer::LoadResult(argv[1]); std::printf("ok patterns=%zu\n", r.result.patterns.size()); }
        return 0;
    } catch (const std::exception& e) {
        std::printf("%s\n", e.what());
        return 1;
    }
}
