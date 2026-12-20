// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — build/link check.
//
// This test contains NO scientific logic. Its only purpose is to prove
// that stablegraph-core, stablegraph-delta-measure, and
// stablegraph-track-a compile and link together into a single
// executable, the reproducible clean build foundation.

#include <cstdio>

#include "stablegraph/core/placeholder.hpp"
#include "stablegraph/delta_measure/placeholder.hpp"
#include "stablegraph/track_a/placeholder.hpp"

int main() {
    int total = stablegraph::core::stage0_placeholder_marker()
              + stablegraph::delta_measure::stage0_placeholder_marker()
              + stablegraph::track_a::stage0_placeholder_marker();

    if (total != 0) {
        std::fprintf(stderr, "build_link_check: unexpected value\n");
        return 1;
    }
    std::printf("build_link_check: OK (build graph links; no scientific logic tested)\n");
    return 0;
}
