// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — canonicalization memoization cache test suite
// (performance optimization). Same self-contained
// assertion approach as the other suites.

#include <cstdio>

#include "stablegraph/track_a/canonicalization_cache.hpp"
#include "stablegraph/track_a/canonicalizer.hpp"
#include "stablegraph/track_a/graph.hpp"

using namespace stablegraph::track_a;

namespace {

int g_checks = 0;
int g_failures = 0;

void Check(bool condition, const char* description) {
    ++g_checks;
    if (!condition) {
        ++g_failures;
        std::fprintf(stderr, "FAIL: %s\n", description);
    }
}

bool SameResult(const CanonicalizeResult& a, const CanonicalizeResult& b) {
    return a.form == b.form && a.max_labelings == b.max_labelings;
}

Graph MakeTriangle(LabelId la, LabelId lb, LabelId lc) {
    GraphBuilder b;
    VertexId v0 = b.AddVertex(la), v1 = b.AddVertex(lb), v2 = b.AddVertex(lc);
    b.AddEdge(v0, v1, 0);
    b.AddEdge(v1, v2, 0);
    b.AddEdge(v2, v0, 0);
    return b.Build();
}

Graph MakePath(LabelId la, LabelId lb) {
    GraphBuilder b;
    VertexId v0 = b.AddVertex(la), v1 = b.AddVertex(lb);
    b.AddEdge(v0, v1, 0);
    return b.Build();
}

void Test_A_CacheMissEqualsDirectResult() {
    CanonicalizationCache cache;
    Graph g = MakeTriangle(1, 2, 3);
    CanonicalizeResult direct = Canonicalize(g);       // real, unmodified, called directly
    CanonicalizeResult via_cache = cache.GetOrCompute(g);  // first call: guaranteed miss
    Check(cache.Misses() == 1 && cache.Hits() == 0, "A: first call is a miss");
    Check(SameResult(direct, via_cache), "A: cache-miss result equals direct Canonicalize() result exactly");
}

void Test_B_CacheHitEqualsOriginalResult() {
    CanonicalizationCache cache;
    Graph g = MakeTriangle(4, 5, 6);
    CanonicalizeResult first = cache.GetOrCompute(g);   // miss
    CanonicalizeResult second = cache.GetOrCompute(g);  // hit
    Check(cache.Hits() == 1, "B: second identical call is a hit");
    Check(SameResult(first, second), "B: cache-hit result equals the original (cache-miss) result exactly");
}

void Test_C_RepeatedIdenticalInputsHitCache() {
    CanonicalizationCache cache;
    Graph g = MakePath(7, 8);
    for (int i = 0; i < 10; ++i) cache.GetOrCompute(g);
    Check(cache.TotalCalls() == 10, "C: 10 calls recorded");
    Check(cache.Misses() == 1, "C: exactly 1 miss across 10 identical calls");
    Check(cache.Hits() == 9, "C: exactly 9 hits across 10 identical calls");
    Check(cache.UniqueEntries() == 1, "C: exactly 1 unique cache entry for 1 distinct input");
}

void Test_D_DifferentInputsDoNotCollide() {
    CanonicalizationCache cache;
    Graph g1 = MakePath(1, 2);
    Graph g2 = MakePath(1, 3);   // different label -> different structure
    Graph g3 = MakeTriangle(1, 2, 3);  // different vertex/edge count
    CanonicalizeResult r1 = cache.GetOrCompute(g1);
    CanonicalizeResult r2 = cache.GetOrCompute(g2);
    CanonicalizeResult r3 = cache.GetOrCompute(g3);
    Check(cache.UniqueEntries() == 3, "D: 3 distinct inputs produce 3 distinct cache entries");
    Check(cache.Misses() == 3 && cache.Hits() == 0, "D: no false hits across genuinely different inputs");
    Check(!SameResult(r1, r2), "D: different inputs (g1 vs g2) produce different results, not a collision");
    Check(!SameResult(r1, r3), "D: different inputs (g1 vs g3) produce different results, not a collision");
}

void Test_E_KeySerializationIsExactNotHashCollapsed() {
    // Two structurally different graphs with superficially similar
    // label sequences must not share a cache key.
    Graph a = MakePath(1, 23);   // labels "1,23,"
    Graph b = MakePath(12, 3);   // labels "12,3," -- different structure, could
                                 // collide under a naive delimiter-free key
    CanonicalizationCache cache;
    cache.GetOrCompute(a);
    cache.GetOrCompute(b);
    Check(cache.UniqueEntries() == 2, "E: delimiter-sensitive key correctly distinguishes '1,23,' from '12,3,'");
}

void Test_F_DeterminismUnchangedByCaching() {
    CanonicalizationCache cache_a;
    CanonicalizationCache cache_b;
    Graph g1 = MakeTriangle(9, 9, 9);  // fully symmetric: exercises automorphism/branching path
    Graph g2 = MakeTriangle(9, 9, 9);  // separately constructed, structurally identical
    CanonicalizeResult r1 = cache_a.GetOrCompute(g1);
    CanonicalizeResult r2 = cache_b.GetOrCompute(g2);
    Check(SameResult(r1, r2), "F: two independent caches agree on a structurally identical input");
    CanonicalizeResult r1_again = cache_a.GetOrCompute(g1);  // hit this time
    Check(SameResult(r1, r1_again), "F: repeated query (miss then hit) is deterministic");
}

void Test_G_ResetClearsCacheAndStats() {
    CanonicalizationCache cache;
    cache.GetOrCompute(MakePath(1, 2));
    cache.GetOrCompute(MakePath(1, 2));
    Check(cache.TotalCalls() == 2 && cache.Hits() == 1, "G: pre-reset state as expected");
    cache.Reset();
    Check(cache.TotalCalls() == 0 && cache.Hits() == 0 && cache.UniqueEntries() == 0,
          "G: Reset() clears all statistics and entries");
    cache.GetOrCompute(MakePath(1, 2));
    Check(cache.Misses() == 1, "G: post-reset call is correctly a miss, not a stale hit");
}

void Test_H_ApproximateBytesIsPositiveAndGrows() {
    CanonicalizationCache cache;
    std::size_t before = cache.ApproximateBytes();
    cache.GetOrCompute(MakeTriangle(1, 2, 3));
    std::size_t after_one = cache.ApproximateBytes();
    cache.GetOrCompute(MakePath(4, 5));
    std::size_t after_two = cache.ApproximateBytes();
    Check(before == 0, "H: empty cache reports zero approximate bytes");
    Check(after_one > before, "H: one entry increases the approximate byte estimate");
    Check(after_two > after_one, "H: a second distinct entry increases it further");
}

}  // namespace

int main() {
    Test_A_CacheMissEqualsDirectResult();
    Test_B_CacheHitEqualsOriginalResult();
    Test_C_RepeatedIdenticalInputsHitCache();
    Test_D_DifferentInputsDoNotCollide();
    Test_E_KeySerializationIsExactNotHashCollapsed();
    Test_F_DeterminismUnchangedByCaching();
    Test_G_ResetClearsCacheAndStats();
    Test_H_ApproximateBytesIsPositiveAndGrows();

    std::printf("test_canonicalization_cache: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
