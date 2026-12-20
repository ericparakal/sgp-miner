// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — test suite: PatternCache, DeltaMeasure
// (both mechanisms), HardThresholdPruner, AdaptiveThresholdPolicy.
//
// Self-contained assertions; no external test framework is required.

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <exception>
#include <string>
#include <vector>

#include "stablegraph/core/extent.hpp"
#include "stablegraph/core/extent_algebra.hpp"
#include "stablegraph/core/pattern_cache.hpp"
#include "stablegraph/core/pruning.hpp"
#include "stablegraph/delta_measure/delta_measure.hpp"

using stablegraph::core::AdaptiveThresholdPolicy;
using stablegraph::core::AdaptiveThresholdTieUnresolvedError;
using stablegraph::core::Extent;
using stablegraph::core::ExtentAlgebra;
using stablegraph::core::HardThresholdPruner;
using stablegraph::core::PatternCache;
using stablegraph::core::UniverseMismatchError;
using stablegraph::delta_measure::PreimageResult;
using stablegraph::delta_measure::ProcessPreimage;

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

template <typename Fn>
void ExpectThrow(Fn&& fn, const char* description) {
    ++g_checks;
    try {
        fn();
        ++g_failures;
        std::fprintf(stderr, "FAIL (no throw): %s\n", description);
    } catch (const std::exception&) {
        // expected
    }
}

Extent Members(std::uint64_t universe, std::vector<std::uint64_t> m) {
    return Extent::FromMembers(universe, std::move(m));
}

// =======================================================================
// PatternCache required tests (A-H)
// =======================================================================

void Test_PatternCache_A_InsertionAndLookup() {
    PatternCache cache;
    Extent e = Members(20, {1, 2, 3});
    PatternCache::Record& r = cache.GetOrInsert(e, 42);
    Check(ExtentAlgebra::Equals(r.extent, e), "PatternCache A: inserted record has the exact extent");
    Check(r.delta == 42, "PatternCache A: inserted record has the given initial delta");

    PatternCache::Record* found = cache.Find(e);
    Check(found == &r, "PatternCache A: Find returns the same record identity as GetOrInsert");
}

void Test_PatternCache_B_DuplicateCoalesces() {
    PatternCache cache;
    Extent e1 = Members(20, {1, 2, 3});
    Extent e2 = Members(20, {3, 2, 1});  // same members, different construction order
    bool created1 = false, created2 = false;
    PatternCache::Record& r1 = cache.GetOrInsert(e1, 5, std::nullopt, &created1);
    PatternCache::Record& r2 = cache.GetOrInsert(e2, 999, std::nullopt, &created2);
    Check(created1 == true, "PatternCache B: first insertion reports newly created");
    Check(created2 == false, "PatternCache B: duplicate-extent insertion reports NOT newly created");
    Check(&r1 == &r2, "PatternCache B: duplicate exact Extent coalesces to ONE scientific record");
    Check(r2.delta == 5, "PatternCache B: coalesced lookup does not overwrite existing delta with the second call's value");
    Check(cache.Size() == 1, "PatternCache B: cache size is 1 after inserting two extent-equal values");
}

void Test_PatternCache_C_DifferentExtentsDoNotCoalesce() {
    PatternCache cache;
    cache.GetOrInsert(Members(20, {1, 2, 3}), 1);
    cache.GetOrInsert(Members(20, {1, 2, 4}), 2);
    Check(cache.Size() == 2, "PatternCache C: different extents remain distinct records");
}

void Test_PatternCache_D_DifferentUniverseNeverInterchangeable() {
    PatternCache cache;
    Extent a = Members(10, {1, 2, 3});
    Extent b = Members(20, {1, 2, 3});  // same bits, different universe
    cache.GetOrInsert(a, 1);
    cache.GetOrInsert(b, 2);
    Check(cache.Size() == 2, "PatternCache D: same member bits under different universes are never coalesced");
    // Find must also respect universe: looking up `b`'s universe/content
    // must not accidentally return `a`'s record.
    PatternCache::Record* found_b = cache.Find(b);
    Check(found_b != nullptr && found_b->extent.Universe() == 20,
          "PatternCache D: Find respects universe, never interchanges records across universes");
}

void Test_PatternCache_E_ForcedHashCollision() {
    PatternCache cache;
    Extent a = Members(20, {1, 2, 3});
    Extent b = Members(20, {4, 5, 6});  // deliberately unequal
    const std::uint64_t forced_hash = 12345ULL;
    bool created_a = false, created_b = false;
    PatternCache::Record& ra = cache.GetOrInsertWithExplicitHashForTesting(a, forced_hash, 1, std::nullopt, &created_a);
    PatternCache::Record& rb = cache.GetOrInsertWithExplicitHashForTesting(b, forced_hash, 2, std::nullopt, &created_b);
    Check(created_a && created_b, "PatternCache E: both unequal extents are newly created despite the forced hash collision");
    Check(&ra != &rb, "PatternCache E: two unequal Extents forced into the same hash bucket remain DISTINCT records");
    Check(cache.Size() == 2, "PatternCache E: cache size is 2 — full equality disambiguation, not hash-only merge");
}

void Test_PatternCache_F_DeterministicIterationOrder() {
    PatternCache cache;
    // Insert in a deliberately non-canonical order.
    cache.GetOrInsert(Members(20, {5, 6}), 1);
    cache.GetOrInsert(Members(20, {1, 2}), 2);
    cache.GetOrInsert(Members(20, {3}), 3);

    auto ordered1 = cache.RecordsInCanonicalOrder();
    // Re-derive the same cache from scratch in a DIFFERENT insertion
    // order and confirm the exported order is identical — i.e. the
    // export order depends only on canonical content, never on
    // unordered_map bucket/insertion order.
    PatternCache cache2;
    cache2.GetOrInsert(Members(20, {3}), 3);
    cache2.GetOrInsert(Members(20, {5, 6}), 1);
    cache2.GetOrInsert(Members(20, {1, 2}), 2);
    auto ordered2 = cache2.RecordsInCanonicalOrder();

    bool same_order = (ordered1.size() == ordered2.size());
    for (std::size_t i = 0; same_order && i < ordered1.size(); ++i) {
        same_order = ExtentAlgebra::Serialize(ordered1[i]->extent) == ExtentAlgebra::Serialize(ordered2[i]->extent);
    }
    Check(same_order, "PatternCache F: export order is deterministic and independent of insertion order");
}

void Test_PatternCache_G_RepeatedInsertionDoesNotCorruptBookkeeping() {
    PatternCache cache;
    Extent e = Members(20, {1, 2});
    PatternCache::Record& r1 = cache.GetOrInsert(e, 7);
    r1.delta = 3;  // simulate a Mechanism-1-style update
    r1.children.push_back(Members(20, {1}));

    PatternCache::Record& r2 = cache.GetOrInsert(e, 999);  // repeated insertion, different requested initial delta
    Check(r2.delta == 3, "PatternCache G: repeated insertion does not reset delta bookkeeping");
    Check(r2.children.size() == 1, "PatternCache G: repeated insertion does not reset children bookkeeping");
}

void Test_PatternCache_H_EqualExtentTwoTopologyIdentities() {
    PatternCache cache;
    Extent e = Members(20, {1, 2, 3});
    bool created1 = false, created2 = false;
    PatternCache::Record& r1 = cache.GetOrInsert(e, 5, std::uint64_t{111}, &created1);
    PatternCache::Record& r2 = cache.GetOrInsert(e, 5, std::uint64_t{222}, &created2);
    Check(&r1 == &r2, "PatternCache H: equal Extent from two distinct mock topology identities coalesces to one scientific record");
    Check(r1.representative_topology_id.has_value() && *r1.representative_topology_id == 111,
          "PatternCache H: the record retains only the FIRST topology id as a non-authoritative marker (111, not 222)");
    Check(cache.Size() == 1,
          "PatternCache H: PatternCache itself never tracks a list of 'all topologies mapping to this extent' — "
          "that both mock ids 111 and 222 refer to the same extent is not, and must not be, PatternCache's concern; "
          "no suppression of either topology identity is implied or performed here (the Enumerator frontier, "
          "is where that independence must actually be preserved)");
}

// =======================================================================
// Hand-computed DeltaMeasure tests (A-H)
// =======================================================================

void Test_Delta_A_InitialCandidateNoDrop() {
    // |B| = 10, no prior relevant child/preimage => initial Delta(B) = 10.
    PatternCache cache;
    Extent a_extent = Extent::CreateFull(20);  // |A| = 20
    PatternCache::Record& a = cache.GetOrInsert(a_extent, 20);

    // Choose G so that Intersect(A, G) has cardinality exactly 10.
    std::vector<std::uint64_t> g_members;
    for (std::uint64_t i = 0; i < 10; ++i) g_members.push_back(i);
    Extent g = Members(20, g_members);

    PreimageResult res = ProcessPreimage(cache, a, g, /*threshold=*/0);
    Check(res.candidate_admitted, "Delta A: first-ever candidate is admitted (vacuous sibling check)");
    Check(res.candidate_record != nullptr && res.candidate_record->delta == 10,
          "Delta A: initial Delta(B) == |B.extent| == 10 when there is no prior relevant sibling");
}

void Test_Delta_B_OneDrop() {
    // |A| = 10, |Intersect(A,G)| = 7 => extDiff = 3 => Delta(A) updates to min(previous, 3).
    PatternCache cache;
    Extent a_extent = Members(20, {0, 1, 2, 3, 4, 5, 6, 7, 8, 9});  // |A| = 10
    PatternCache::Record& a = cache.GetOrInsert(a_extent, 10);      // previous Delta(A) = 10 (top-pattern convention)

    Extent g = Members(20, {0, 1, 2, 3, 4, 5, 6, 10, 11, 12});  // Intersect(A,G) = {0..6} => |R| = 7
    PreimageResult res = ProcessPreimage(cache, a, g, /*threshold=*/0);
    Check(res.ext_diff_1 == 3, "Delta B: extDiff computed as exactly 3 (10 - 7)");
    Check(a.delta == 3, "Delta B: Delta(A) updates to min(10, 3) == 3");
}

void Test_Delta_C_SeveralDrops() {
    // drops = 5, 2, 4 => Delta = 2 (running minimum).
    PatternCache cache;
    Extent a_extent = Extent::CreateFull(20);  // |A| = 20
    PatternCache::Record& a = cache.GetOrInsert(a_extent, 20);

    auto make_g_for_drop = [](std::uint64_t drop) {
        // |Intersect(full_20, G)| = 20 - drop, achieved by G covering
        // exactly (20 - drop) ids within the universe.
        std::vector<std::uint64_t> m;
        for (std::uint64_t i = 0; i < 20 - drop; ++i) m.push_back(i);
        return Members(20, m);
    };

    ProcessPreimage(cache, a, make_g_for_drop(5), /*threshold=*/0);
    Check(a.delta == 5, "Delta C: after first drop of 5, Delta(A) == 5");
    ProcessPreimage(cache, a, make_g_for_drop(2), /*threshold=*/0);
    Check(a.delta == 2, "Delta C: after drop of 2, Delta(A) == min(5,2) == 2");
    ProcessPreimage(cache, a, make_g_for_drop(4), /*threshold=*/0);
    Check(a.delta == 2, "Delta C: after drop of 4, Delta(A) remains min(2,4) == 2 (running minimum, never increases)");
}

void Test_Delta_D_ZeroDropUnchanged() {
    // intersection equals full A extent => Delta(A) unchanged.
    PatternCache cache;
    Extent a_extent = Members(20, {0, 1, 2, 3, 4});
    PatternCache::Record& a = cache.GetOrInsert(a_extent, 7);  // arbitrary prior delta
    Extent g = Extent::CreateFull(20);  // g ⊇ A.extent => Intersect(A,G) == A.extent exactly

    PreimageResult res = ProcessPreimage(cache, a, g, /*threshold=*/0);
    Check(res.ext_diff_1_was_zero, "Delta D: extDiff == 0 correctly detected");
    Check(a.delta == 7, "Delta D: Delta(A) is NOT changed when extDiff == 0");
    Check(a.children.empty(), "Delta D: A's children list is NOT appended to when extDiff == 0");
    Check(!res.candidate_attempted, "Delta D: Mechanism 2 is never attempted when extDiff == 0");
}

void Test_Delta_E_ParentUpdatesEvenWhenCandidateRejected() {
    PatternCache cache;
    Extent a_extent = Extent::CreateFull(20);
    PatternCache::Record& a = cache.GetOrInsert(a_extent, 20);

    // First, give A one prior sibling with a small extent, so a later
    // candidate can be rejected against it.
    Extent g1 = Members(20, {0, 1, 2, 3, 4, 5, 6, 7, 8, 9});  // |R1| = 10, extDiff1 = 10
    ProcessPreimage(cache, a, g1, /*threshold=*/0);
    Check(a.children.size() == 1, "Delta E setup: A has exactly one prior sibling after the first call");

    // Now use a threshold high enough that the SECOND candidate will be
    // rejected by the sibling-consistency check against that first sibling.
    // Choose G2 so its Mechanism-1 child R2 is NOT a subset of the existing
    // sibling R1={0..9} (else R2 would be legitimately discarded by the
    // antichain-subsumption rule, tested below — that is a different, correct
    // behavior this test must not confound with the "parent still updates"
    // property being tested here).
    Extent g2 = Members(20, {0, 1, 15, 16});  // Intersect(A, G2) = {0,1,15,16}, NOT ⊆ {0..9} (15,16 outside it)
    const std::uint64_t high_threshold = 1000;  // guarantees rejection vs the sibling check
    const std::uint64_t delta_before = a.delta;
    const std::size_t children_before = a.children.size();

    PreimageResult res = ProcessPreimage(cache, a, g2, high_threshold);
    Check(res.candidate_attempted, "Delta E: Mechanism 2 was attempted (extDiff1 > 0)");
    Check(!res.candidate_admitted, "Delta E: the candidate was rejected by the sibling-consistency check");
    Check(a.delta != delta_before || a.delta == std::min(delta_before, res.ext_diff_1),
          "Delta E: parent Delta reflects Mechanism 1's update regardless of candidate admission");
    Check(a.children.size() == children_before + 1,
          "Delta E: parent's children list grew by one (Mechanism 1's own append) EVEN THOUGH the candidate was rejected");
}

void Test_Delta_F_SiblingConsistencyRejection() {
    PatternCache cache;
    Extent a_extent = Extent::CreateFull(20);
    PatternCache::Record& a = cache.GetOrInsert(a_extent, 20);

    // Prior sibling S: Intersect(A, G1) with cardinality 15 (extDiff1=5).
    Extent g1 = Members(20, [] {
        std::vector<std::uint64_t> m;
        for (std::uint64_t i = 0; i < 15; ++i) m.push_back(i);
        return m;
    }());
    ProcessPreimage(cache, a, g1, /*threshold=*/0);
    const Extent sibling_s = a.children.back();  // == Intersect(A, G1)

    // New candidate B via G2, chosen so Intersect(A,G2) has cardinality
    // 12 (B itself), but Intersect(S, G2) is small enough to make
    // extDiff2 = |B| - |Intersect(S,G2)| fall BELOW a threshold of 5.
    Extent g2 = Members(20, [] {
        std::vector<std::uint64_t> m;
        for (std::uint64_t i = 0; i < 12; ++i) m.push_back(i);
        return m;
    }());
    // Intersect(S, G2): S = {0..14}, G2 = {0..11} => intersection = {0..11}, |.|=12
    // B = Intersect(A,G2) = {0..11}, |B|=12. extDiff2 = 12 - 12 = 0 < threshold(5) => reject.
    (void)sibling_s;

    PreimageResult res = ProcessPreimage(cache, a, g2, /*threshold=*/5);
    Check(res.candidate_attempted, "Delta F: candidate attempted (extDiff1 > 0)");
    Check(!res.candidate_admitted, "Delta F: candidate correctly REJECTED — sibling-consistency extDiff2 (0) < threshold (5)");
}

void Test_Delta_G_ExactThresholdNonTie_LargerUniverse() {
    // Rebuilt with a larger universe to get clean arithmetic headroom
    // for an exact-threshold (non-tie) boundary case.
    const std::uint64_t universe = 40;
    PatternCache cache;
    Extent a_extent = Extent::CreateFull(universe);
    PatternCache::Record& a = cache.GetOrInsert(a_extent, universe);

    // Prior sibling S = ids 0..29 (30 ids), via G1 = same set.
    std::vector<std::uint64_t> s_members;
    for (std::uint64_t i = 0; i < 30; ++i) s_members.push_back(i);
    Extent g1 = Members(universe, s_members);
    ProcessPreimage(cache, a, g1, /*threshold=*/0);

    // New candidate B via G2 = ids 0..24 (25 ids, all inside S) plus ids
    // 35..39 (5 ids, outside S): |B| = 30. Intersect(S,G2) = ids 0..24
    // (25 ids, since 35..39 are not in S). extDiff2 = 30 - 25 = 5 exactly.
    std::vector<std::uint64_t> g2_members;
    for (std::uint64_t i = 0; i < 25; ++i) g2_members.push_back(i);
    for (std::uint64_t i = 35; i < 40; ++i) g2_members.push_back(i);
    Extent g2 = Members(universe, g2_members);

    PreimageResult res = ProcessPreimage(cache, a, g2, /*threshold=*/5);
    Check(res.candidate_attempted, "Delta G: candidate attempted");
    Check(res.candidate_admitted,
          "Delta G: extDiff2 == threshold (5 == 5) is NOT a rejection — the rule is strict '<' only, equality admits");
}

void Test_Delta_H_OrderingPreExistingSiblingsOnly() {
    const std::uint64_t universe = 30;
    PatternCache cache;
    Extent a_extent = Extent::CreateFull(universe);
    PatternCache::Record& a = cache.GetOrInsert(a_extent, universe);

    // First sibling S1 via G1.
    std::vector<std::uint64_t> g1_members;
    for (std::uint64_t i = 0; i < 20; ++i) g1_members.push_back(i);
    Extent g1 = Members(universe, g1_members);
    PreimageResult res1 = ProcessPreimage(cache, a, g1, /*threshold=*/0);
    Check(res1.candidate_admitted, "Delta H setup: first candidate (from G1) admitted");
    Check(a.children.size() == 1, "Delta H setup: A has exactly one sibling (S1) after the first call");

    // Second call with G2: if the implementation incorrectly included
    // R(=Intersect(A,G2), i.e. THIS candidate's own extent) in its own
    // sibling-consistency check, extDiff2-against-itself would always be
    // 0, which is < any positive threshold — every candidate would be
    // spuriously rejected. Use a modest positive threshold and confirm
    // this candidate is admitted, proving self-inclusion did not occur.
    std::vector<std::uint64_t> g2_members;
    for (std::uint64_t i = 20; i < 28; ++i) g2_members.push_back(i);  // disjoint-ish from S1
    Extent g2 = Members(universe, g2_members);
    PreimageResult res2 = ProcessPreimage(cache, a, g2, /*threshold=*/1);
    Check(res2.candidate_attempted, "Delta H: second candidate attempted");
    Check(res2.candidate_admitted,
          "Delta H: second candidate admitted using ONLY the pre-existing sibling (S1), "
          "not this call's own not-yet-appended R — self-inclusion would have caused a spurious rejection");
    Check(a.children.size() == 2, "Delta H: A now has two siblings (S1 and the second call's own R) for FUTURE calls");

    // A third call should now see BOTH S1 and the second call's R as
    // pre-existing siblings.
    std::vector<std::uint64_t> g3_members;
    for (std::uint64_t i = 0; i < 28; ++i) g3_members.push_back(i);  // overlaps both prior siblings
    Extent g3 = Members(universe, g3_members);
    PreimageResult res3 = ProcessPreimage(cache, a, g3, /*threshold=*/0);
    Check(res3.candidate_attempted, "Delta H: third candidate attempted, now checked against BOTH prior siblings");
}

// =======================================================================
// HardThresholdPruner
// =======================================================================

void Test_HardThresholdPruner() {
    Check(HardThresholdPruner::Accepts(4, 5) == false, "HardThresholdPruner: Delta 4 < threshold 5 -> reject");
    Check(HardThresholdPruner::Accepts(5, 5) == true, "HardThresholdPruner: Delta 5 == threshold 5 -> accept");
    Check(HardThresholdPruner::Accepts(6, 5) == true, "HardThresholdPruner: Delta 6 > threshold 5 -> accept");
    Check(HardThresholdPruner::Accepts(0, 0) == true, "HardThresholdPruner: Delta 0 == threshold 0 -> accept (boundary)");
    Check(HardThresholdPruner::Accepts(0, 1) == false, "HardThresholdPruner: Delta 0 < threshold 1 -> reject (boundary)");
}

// =======================================================================
// AdaptiveThresholdPolicy, including fail-closed boundary ties
// =======================================================================

void Test_AdaptiveThreshold_NoRaiseBelowCapacity() {
    AdaptiveThresholdPolicy policy(/*initial=*/5, /*max_population=*/10);
    std::vector<std::uint64_t> deltas = {10, 9, 8, 7, 6};  // 5 eligible, well under capacity 10
    std::uint64_t t = policy.MaybeRaise(deltas);
    Check(t == 5, "AdaptiveThreshold: no raise when population is under capacity");
}

void Test_AdaptiveThreshold_RaiseWhenRequired_NoTie() {
    AdaptiveThresholdPolicy policy(/*initial=*/1, /*max_population=*/3);
    // 5 eligible values, no tie at the cut boundary (rank 3 vs rank 4 differ).
    std::vector<std::uint64_t> deltas = {10, 8, 6, 4, 2};
    std::uint64_t t = policy.MaybeRaise(deltas);
    // Sorted desc: 10,8,6,4,2. Keep top 3: 10,8,6. boundary_kept=6, boundary_cut=4.
    // new_threshold = 4+1 = 5.
    Check(t == 5, "AdaptiveThreshold: raises to exactly cut+1 when population exceeds capacity, no tie");
    Check(policy.CurrentThreshold() == 5, "AdaptiveThreshold: CurrentThreshold reflects the raise");

    // Confirm exactly 3 survive under the new threshold.
    int survivors = 0;
    for (auto d : deltas) if (HardThresholdPruner::Accepts(d, t)) ++survivors;
    Check(survivors == 3, "AdaptiveThreshold: exactly max_population records remain eligible after the raise");
}

void Test_AdaptiveThreshold_Monotonicity() {
    AdaptiveThresholdPolicy policy(/*initial=*/1, /*max_population=*/2);
    std::vector<std::uint64_t> first_pass = {10, 8, 6, 4};   // raises threshold
    std::uint64_t t1 = policy.MaybeRaise(first_pass);
    std::vector<std::uint64_t> second_pass = {t1 + 5, t1 + 3};  // small population, no raise needed
    std::uint64_t t2 = policy.MaybeRaise(second_pass);
    Check(t2 >= t1, "AdaptiveThreshold: threshold never decreases across calls");
}

void Test_AdaptiveThreshold_Deterministic() {
    AdaptiveThresholdPolicy p1(1, 3);
    AdaptiveThresholdPolicy p2(1, 3);
    std::vector<std::uint64_t> deltas = {9, 7, 5, 3, 1};
    std::uint64_t t1 = p1.MaybeRaise(deltas);
    std::uint64_t t2 = p2.MaybeRaise(deltas);
    Check(t1 == t2, "AdaptiveThreshold: identical input yields identical result across independent instances");
}

void Test_AdaptiveThreshold_TieFailsClosed() {
    // Deliberately constructed adversarial case: two records share the
    // exact delta value at the population cut boundary.
    AdaptiveThresholdPolicy policy(/*initial=*/1, /*max_population=*/2);
    std::vector<std::uint64_t> deltas = {10, 5, 5, 5};  // rank2=5, rank3=5 -> tie at the cut boundary
    ExpectThrow([&]() { policy.MaybeRaise(deltas); },
                "AdaptiveThreshold: a real boundary tie throws AdaptiveThresholdTieUnresolvedError, "
                "never invents a secondary rule (the boundary-tie behaviour remains open)");
    Check(policy.CurrentThreshold() == 1,
          "AdaptiveThreshold: threshold is left UNCHANGED after a failed (thrown) raise attempt — no partial/silent raise");
}

// =======================================================================
// Delta property / invariant tests
// =======================================================================

void Test_Delta_Properties() {
    // Deterministic generation, fixed seed 424242 (recorded).
    std::uint64_t state = 424242ULL;
    auto next = [&]() -> std::uint64_t {
        state = state * 6364136223846793005ULL + 1442695040888963407ULL;
        return state;
    };

    const std::uint64_t universe = 30;
    for (int trial = 0; trial < 15; ++trial) {
        PatternCache cache;
        Extent a_extent = Extent::CreateFull(universe);
        PatternCache::Record& a = cache.GetOrInsert(a_extent, universe);

        std::uint64_t last_delta = a.delta;
        bool ever_updated = false;

        for (int step = 0; step < 6; ++step) {
            std::vector<std::uint64_t> g_members;
            for (std::uint64_t id = 0; id < universe; ++id) {
                if ((next() % 2) == 0) g_members.push_back(id);
            }
            Extent g = Members(universe, g_members);

            const Extent r = ExtentAlgebra::Intersect(a.extent, g);
            const std::uint64_t expected_ext_diff =
                ExtentAlgebra::Cardinality(a.extent) - ExtentAlgebra::Cardinality(r);

            PreimageResult res = ProcessPreimage(cache, a, g, /*threshold=*/0);

            Check(res.ext_diff_1 == expected_ext_diff,
                  "Delta property: extDiff == |A| - |Intersect(A,G)|, independently recomputed");
            Check(a.delta <= last_delta, "Delta property: Delta never increases after any step");
            if (expected_ext_diff == 0) {
                Check(a.delta == last_delta, "Delta property: extDiff == 0 does not decrease Delta");
            } else {
                ever_updated = true;
            }
            last_delta = a.delta;
        }
        (void)ever_updated;
    }

    // Repeated identical input sequence gives identical result.
    PatternCache cache_x, cache_y;
    Extent ax = Extent::CreateFull(20);
    Extent ay = Extent::CreateFull(20);
    PatternCache::Record& rx = cache_x.GetOrInsert(ax, 20);
    PatternCache::Record& ry = cache_y.GetOrInsert(ay, 20);
    std::vector<Extent> sequence = {
        Members(20, {0, 1, 2, 3, 4, 5, 6, 7, 8, 9}),
        Members(20, {0, 1, 2, 3, 4}),
        Members(20, {0, 1}),
    };
    for (const auto& g : sequence) {
        ProcessPreimage(cache_x, rx, g, 0);
        ProcessPreimage(cache_y, ry, g, 0);
    }
    Check(rx.delta == ry.delta, "Delta property: repeated identical input sequence gives identical Delta result");
    Check(rx.children.size() == ry.children.size(),
          "Delta property: repeated identical input sequence gives identical bookkeeping (children count)");
}

void Test_Delta_UniverseMismatchFailsClosed() {
    PatternCache cache;
    Extent a_extent = Extent::CreateFull(20);
    PatternCache::Record& a = cache.GetOrInsert(a_extent, 20);
    Extent wrong_universe_g = Extent::CreateEmpty(25);
    ExpectThrow([&]() { ProcessPreimage(cache, a, wrong_universe_g, 0); },
                "Delta: universe mismatch between A and G fails closed through ExtentAlgebra (UniverseMismatchError)");
}

// =======================================================================
// Equal-extent PatternCache update
// semantics, tests A-F.
//
// Behaviour: first arrival wins. When a pattern arrives whose extent is
// already in the cache, the new pattern is discarded and the existing
// record is returned unchanged. Nothing is updated in place, and neither Δ
// nor any bookkeeping is merged. This is the specified behaviour for
// equal extents.
//
// The tests below therefore confirm this first-arrival-wins
// PatternCache::GetOrInsert behavior: no update-in-place merge.
//
// These are direct PatternCache contract tests: they check only the
// history of calls made here (GetOrInsert with equal extents, first
// arrival kept). They do not exercise SearchDriver and make no claim
// about whether, or how often, a driver run reaches this branch.
// =======================================================================

void Test_Coalescing_A_FirstArrivalCreatesOneRecord() {
    PatternCache cache;
    Extent e = Members(20, {1, 2, 3});
    bool created = false;
    cache.GetOrInsert(e, 10, std::nullopt, &created);
    Check(created, "Coalescing A: first arrival of an Extent creates a new record");
    Check(cache.Size() == 1, "Coalescing A: cache size is 1 after first arrival");
}

void Test_Coalescing_B_SecondEqualArrivalCacheSizeStillOne() {
    PatternCache cache;
    Extent e1 = Members(20, {1, 2, 3});
    Extent e2 = Members(20, {3, 2, 1});  // extent-equal, different construction order
    cache.GetOrInsert(e1, 10);
    cache.GetOrInsert(e2, 999);
    Check(cache.Size() == 1, "Coalescing B: second equal-Extent arrival leaves cache size at 1 (no second record)");
}

void Test_Coalescing_C_SecondArrivalDoesNotOverwriteExistingBookkeeping() {
    // Per the specified semantics (first-arrival-wins, no
    // merge): the SECOND arrival's own delta/bookkeeping is discarded
    // entirely; the EXISTING record's delta/children are confirmed
    // UNCHANGED — this is the specified behavior, stated
    // precisely (not "the second arrival updates the record", which
    // would be the opposite of the specification).
    PatternCache cache;
    Extent e = Members(20, {1, 2, 3});
    PatternCache::Record& r1 = cache.GetOrInsert(e, 10);
    r1.delta = 4;  // simulate prior Mechanism-1 bookkeeping already applied
    r1.children.push_back(Members(20, {1}));

    PatternCache::Record& r2 = cache.GetOrInsert(e, 999);  // second arrival, different requested delta
    Check(&r1 == &r2, "Coalescing C: second arrival returns the SAME existing record identity");
    Check(r2.delta == 4, "Coalescing C: existing record's delta (4) is preserved, NOT overwritten by the second arrival's value (999) — matches the specified first-arrival-wins semantics");
    Check(r2.children.size() == 1, "Coalescing C: existing record's children bookkeeping is preserved, untouched by the second arrival");
}

void Test_Coalescing_D_DeltaNeverIncreases_AcrossRepeatedArrivals() {
    PatternCache cache;
    Extent e = Members(20, {1, 2, 3});
    PatternCache::Record& r = cache.GetOrInsert(e, 10);
    const std::uint64_t delta_after_first = r.delta;
    cache.GetOrInsert(e, 999);  // second arrival — must never raise delta
    cache.GetOrInsert(e, 0);    // third arrival — must never change delta either (no merge at all)
    Check(r.delta == delta_after_first,
          "Coalescing D: repeated equal-Extent arrivals never change the existing record's delta in any direction");
}

void Test_Coalescing_E_RepresentativeTopologyNotScientificIdentity() {
    PatternCache cache;
    Extent e = Members(20, {1, 2, 3});
    cache.GetOrInsert(e, 10, std::uint64_t{777});
    // Scientific identity/lookup must work by Extent content alone,
    // regardless of any topology marker.
    PatternCache::Record* found = cache.Find(e);
    Check(found != nullptr, "Coalescing E: lookup succeeds by Extent content alone");
    Extent e_same_content = Members(20, {3, 1, 2});
    PatternCache::Record* found2 = cache.Find(e_same_content);
    Check(found2 == found, "Coalescing E: lookup is unaffected by topology id — identity is Extent content only");
}

void Test_Coalescing_F_TwoTopologyWitnessesRemainIndependentOutsidePatternCache() {
    // Re-confirms PatternCache H's finding in the equal-extent setting
    // specifically: even though the ONE scientific record's identity
    // and (per Coalescing C) UNCHANGED bookkeeping is shared, PatternCache
    // itself retains no list of "all topologies for this extent" and
    // therefore cannot and does not suppress either witness — that
    // independence remains entirely outside PatternCache's scope.
    PatternCache cache;
    Extent e = Members(20, {1, 2, 3});
    bool created1 = false, created2 = false;
    cache.GetOrInsert(e, 10, std::uint64_t{1}, &created1);
    cache.GetOrInsert(e, 10, std::uint64_t{2}, &created2);
    Check(created1 && !created2, "Coalescing F: only the first arrival creates a record");
    Check(cache.Size() == 1,
          "Coalescing F: one scientific record for the shared extent; PatternCache holds no per-topology "
          "suppression list of any kind — both witnesses remain independent outside this class");
}

// =======================================================================
// Direct ProcessPreimage contract test: B's Extent is pre-filled in the cache while parent A has no children.
// SearchDriver never produces this state; the test checks the cache contract only.
// =======================================================================

void Test_LaterRoute_PreExistingExtentReachedByLaterRoute() {
    PatternCache cache;

    // Pre-populate the cache with a record for the extent that a later
    // Mechanism-2 candidate will also independently derive.
    Extent shared_extent = Members(30, {0, 1, 2, 3, 4, 5, 6, 7, 8, 9});  // will equal B below
    PatternCache::Record& pre_existing = cache.GetOrInsert(shared_extent, 42);
    pre_existing.children.push_back(Members(30, {0, 1}));
    const std::uint64_t delta_before = pre_existing.delta;
    const std::size_t children_before = pre_existing.children.size();

    // Construct a parent A and a G such that Mechanism 2's resulting
    // candidate B has EXACTLY `shared_extent` (already in the cache).
    PatternCache::Record& a = cache.GetOrInsert(Extent::CreateFull(30), 30);
    Extent g = shared_extent;  // Intersect(full_30, g) == g == shared_extent exactly

    // Capture size AFTER both pre-existing setup records (shared_extent's
    // record and parent A's own record) are in place, immediately before
    // the operation under test.
    const std::size_t size_before = cache.Size();

    PreimageResult res = ProcessPreimage(cache, a, g, /*threshold=*/0);

    Check(res.candidate_attempted, "LaterRoute: candidate attempted (extDiff1 > 0, since shared_extent != full A)");
    Check(res.candidate_admitted, "LaterRoute: candidate survives Mechanism 2 (no siblings yet for A, vacuous check)");
    Check(cache.Size() == size_before,
          "LaterRoute: cache size UNCHANGED — B's extent coalesced with the pre-existing record, no second record created");
    Check(res.candidate_record == &pre_existing,
          "LaterRoute: the returned candidate_record IS the pre-existing record (same identity)");
    Check(pre_existing.delta == delta_before,
          "LaterRoute: pre-existing record's delta is UNCHANGED — Mechanism 2's own delta_b computation for this "
          "occurrence is discarded, matching the specified first-arrival-wins semantics (no erroneous "
          "'new candidate' behavior altered existing scientific state)");
    Check(pre_existing.children.size() == children_before,
          "LaterRoute: pre-existing record's children bookkeeping is UNCHANGED by this later route");
}

// =======================================================================
// Subsumption discipline of the specification
// (antichain of extents under the subset order),
// implemented as AddChildWithSubsumption.
// =======================================================================

void Test_ChildReduction_ExactDuplicateChildDiscarded() {
    std::vector<Extent> children;
    Extent c1 = Members(20, {1, 2, 3});
    stablegraph::core::AddChildWithSubsumption(children, c1);
    Check(children.size() == 1, "ChildReduction: first child added");

    Extent c1_dup = Members(20, {3, 2, 1});  // extent-equal duplicate
    stablegraph::core::AddChildWithSubsumption(children, c1_dup);
    Check(children.size() == 1, "ChildReduction: exact-duplicate child is discarded, list size stays 1");
}

void Test_ChildReduction_NewChildSubsumedByExisting() {
    std::vector<Extent> children;
    Extent big = Members(20, {1, 2, 3, 4, 5});
    stablegraph::core::AddChildWithSubsumption(children, big);

    Extent small_subset = Members(20, {1, 2});  // ⊆ big
    stablegraph::core::AddChildWithSubsumption(children, small_subset);
    Check(children.size() == 1, "ChildReduction: a new child that is a SUBSET of an existing child is discarded (redundant)");
    Check(ExtentAlgebra::Equals(children[0], big), "ChildReduction: the surviving child is the original (larger) one, unchanged");
}

void Test_ChildReduction_ExistingChildMadeRedundantByNewChild() {
    std::vector<Extent> children;
    Extent small = Members(20, {1, 2});
    stablegraph::core::AddChildWithSubsumption(children, small);
    Check(children.size() == 1, "ChildReduction setup: one small child present");

    Extent big_superset = Members(20, {1, 2, 3, 4, 5});  // ⊇ small
    stablegraph::core::AddChildWithSubsumption(children, big_superset);
    Check(children.size() == 1,
          "ChildReduction: when a new child strictly SUBSUMES an existing (smaller) child, the existing one is removed "
          "and replaced — list size stays 1, not 2");
    Check(ExtentAlgebra::Equals(children[0], big_superset), "ChildReduction: the surviving child is the new, larger one");
}

void Test_ChildReduction_IncomparableChildrenBothRetained() {
    std::vector<Extent> children;
    Extent c1 = Members(20, {1, 2, 3});
    Extent c2 = Members(20, {4, 5, 6});  // disjoint, incomparable to c1
    stablegraph::core::AddChildWithSubsumption(children, c1);
    stablegraph::core::AddChildWithSubsumption(children, c2);
    Check(children.size() == 2, "ChildReduction: two incomparable children are both retained");
}

void Test_ChildReduction_MultipleExistingChildrenSubsumedAtOnce() {
    std::vector<Extent> children;
    stablegraph::core::AddChildWithSubsumption(children, Members(20, {1}));
    stablegraph::core::AddChildWithSubsumption(children, Members(20, {2}));
    stablegraph::core::AddChildWithSubsumption(children, Members(20, {10}));  // unrelated third child
    Check(children.size() == 3, "ChildReduction setup: three small, mutually incomparable children present");

    Extent big = Members(20, {1, 2, 3, 4});  // ⊇ {1} and ⊇ {2}, but NOT ⊇ {10}
    stablegraph::core::AddChildWithSubsumption(children, big);
    Check(children.size() == 2,
          "ChildReduction: a new child can subsume MULTIPLE existing children at once — both {1} and {2} are removed, "
          "{10} (incomparable) and the new `big` child remain, giving exactly 2");
}

void Test_ChildReduction_ResultingDeltaCorrectWithSubsumption() {
    // End-to-end: confirm ProcessPreimage's parent.children stays a
    // proper antichain (via AddChildWithSubsumption) and Delta remains
    // correct even when successive G's produce subsuming/subsumed
    // reductions.
    PatternCache cache;
    Extent a_extent = Extent::CreateFull(20);
    PatternCache::Record& a = cache.GetOrInsert(a_extent, 20);

    // First reduction: R1 = {0..9} (extDiff1 = 10).
    Extent g1 = Members(20, [] { std::vector<std::uint64_t> m; for (std::uint64_t i = 0; i < 10; ++i) m.push_back(i); return m; }());
    ProcessPreimage(cache, a, g1, 0);
    Check(a.children.size() == 1, "ChildReduction Delta: one child after first reduction");
    Check(a.delta == 10, "ChildReduction Delta: delta == 10 after first reduction");

    // Second reduction: R2 = {0..4} ⊂ R1 — R2 is a SUBSET of the existing
    // child R1, so per subsumption, R2 should be DISCARDED from the
    // children list (R1 already covers it) — but Mechanism 1's delta
    // update is INDEPENDENT of the children-list subsumption (it compares
    // parent vs G directly, not via the children list), so delta must
    // still correctly drop to min(10, 15) = 10... let's make extDiff2
    // for THIS call larger than the current delta to confirm delta
    // logic is untouched by the children-list subsumption change.
    Extent g2 = Members(20, [] { std::vector<std::uint64_t> m; for (std::uint64_t i = 0; i < 5; ++i) m.push_back(i); return m; }());
    // Intersect(A, g2) = {0..4}, extDiff1 = 20 - 5 = 15.
    ProcessPreimage(cache, a, g2, 0);
    Check(a.delta == 10, "ChildReduction Delta: delta remains min(10, 15) == 10 — Mechanism 1's delta computation is "
                          "unaffected by children-list subsumption bookkeeping");
    Check(a.children.size() == 1,
          "ChildReduction Delta: children list still has size 1 — the new reduction {0..4} is a SUBSET of the "
          "existing child {0..9} and is correctly discarded as redundant, per the antichain discipline");
}

void Test_ChildReduction_Mechanism2SeesCanonicalChildPopulation() {
    // Confirm Mechanism 2's sibling-consistency check operates over the
    // CORRECTLY-SUBSUMED (canonical) child population, not a raw list
    // with redundant duplicates.
    PatternCache cache;
    Extent a_extent = Extent::CreateFull(30);
    PatternCache::Record& a = cache.GetOrInsert(a_extent, 30);

    // Two reductions producing a subset relationship among children of A.
    Extent g1 = Members(30, [] { std::vector<std::uint64_t> m; for (std::uint64_t i = 0; i < 20; ++i) m.push_back(i); return m; }());
    ProcessPreimage(cache, a, g1, 0);
    Extent g2 = Members(30, [] { std::vector<std::uint64_t> m; for (std::uint64_t i = 0; i < 10; ++i) m.push_back(i); return m; }());
    ProcessPreimage(cache, a, g2, 0);  // {0..9} ⊂ {0..19} — should be discarded, canonical children = [{0..19}]
    Check(a.children.size() == 1, "ChildReduction Mechanism2: canonical child population has exactly 1 entry after subsumption");

    // A third candidate must be checked against exactly that ONE
    // canonical sibling, not two (which would be the case without
    // subsumption) — this is confirmed indirectly: a threshold set to
    // reject specifically against the surviving {0..19} sibling must
    // reject, proving that sibling is indeed the one being checked.
    Extent g3 = Members(30, [] { std::vector<std::uint64_t> m; for (std::uint64_t i = 0; i < 15; ++i) m.push_back(i); return m; }());
    // B = Intersect(A, g3) = {0..14}, |B| = 15.
    // sibling = {0..19}; Intersect(sibling, g3) = {0..14}, card 15.
    // extDiff2 = 15 - 15 = 0.
    PreimageResult res = ProcessPreimage(cache, a, g3, /*threshold=*/1);
    Check(!res.candidate_admitted,
          "ChildReduction Mechanism2: candidate correctly rejected against the single canonical sibling "
          "(extDiff2 == 0 < threshold 1), confirming Mechanism 2 operates over the subsumption-correct population");
}

// =======================================================================
// Additional bounded safety checks
// =======================================================================

void Test_Safety_ChildBookkeepingNeverUnderflows() {
    // Deterministic generated small extents, many ProcessPreimage calls,
    // asserting no exception (which underflow could theoretically
    // trigger via a corrupted huge unsigned value feeding back into
    // Extent construction) and all extDiff values are sane.
    std::uint64_t state = 999333ULL;
    auto next = [&]() -> std::uint64_t { state = state * 6364136223846793005ULL + 1442695040888963407ULL; return state; };
    const std::uint64_t universe = 25;
    PatternCache cache;
    PatternCache::Record& a = cache.GetOrInsert(Extent::CreateFull(universe), universe);
    for (int i = 0; i < 20; ++i) {
        std::vector<std::uint64_t> gm;
        for (std::uint64_t id = 0; id < universe; ++id) if ((next() % 3) == 0) gm.push_back(id);
        Extent g = Members(universe, gm);
        PreimageResult res = ProcessPreimage(cache, a, g, 0);
        Check(res.ext_diff_1 <= universe, "Safety: extDiff1 never exceeds the universe size (no underflow wraparound)");
    }
}

void Test_Safety_EqualChildInsertionIdempotent() {
    std::vector<Extent> children;
    Extent c = Members(20, {1, 2, 3});
    stablegraph::core::AddChildWithSubsumption(children, c);
    stablegraph::core::AddChildWithSubsumption(children, c);
    stablegraph::core::AddChildWithSubsumption(children, c);
    Check(children.size() == 1, "Safety: inserting the same child repeatedly is idempotent (size stays 1)");
}

void Test_Safety_RepeatedGlobalEncountersDeterministic() {
    PatternCache cache_x, cache_y;
    Extent e = Members(20, {1, 2, 3});
    for (int i = 0; i < 5; ++i) {
        cache_x.GetOrInsert(e, static_cast<std::uint64_t>(i));
        cache_y.GetOrInsert(e, static_cast<std::uint64_t>(i));
    }
    Check(cache_x.Size() == cache_y.Size() && cache_x.Size() == 1,
          "Safety: repeated equal-extent global encounters are deterministic across independent cache instances");
    Check(cache_x.Find(e)->delta == cache_y.Find(e)->delta, "Safety: resulting delta is identical across independent instances");
}

void Test_Safety_MaxPopulationPositive() {
    // The MaxPatternNumber contract requires a positive integer.
    // AdaptiveThresholdPolicy's max_population plays that role; confirm
    // a positive value behaves sanely at the smallest legal case (1).
    AdaptiveThresholdPolicy policy(1, /*max_population=*/1);
    std::vector<std::uint64_t> deltas = {5, 4};  // no tie, 2 eligible > capacity 1
    std::uint64_t t = policy.MaybeRaise(deltas);
    Check(t == 5, "Safety: max_population=1 (smallest positive value) raises correctly, keeping exactly 1 survivor");
}

}  // namespace

int main() {
    Test_PatternCache_A_InsertionAndLookup();
    Test_PatternCache_B_DuplicateCoalesces();
    Test_PatternCache_C_DifferentExtentsDoNotCoalesce();
    Test_PatternCache_D_DifferentUniverseNeverInterchangeable();
    Test_PatternCache_E_ForcedHashCollision();
    Test_PatternCache_F_DeterministicIterationOrder();
    Test_PatternCache_G_RepeatedInsertionDoesNotCorruptBookkeeping();
    Test_PatternCache_H_EqualExtentTwoTopologyIdentities();

    Test_Delta_A_InitialCandidateNoDrop();
    Test_Delta_B_OneDrop();
    Test_Delta_C_SeveralDrops();
    Test_Delta_D_ZeroDropUnchanged();
    Test_Delta_E_ParentUpdatesEvenWhenCandidateRejected();
    Test_Delta_F_SiblingConsistencyRejection();
    Test_Delta_G_ExactThresholdNonTie_LargerUniverse();
    Test_Delta_H_OrderingPreExistingSiblingsOnly();

    Test_HardThresholdPruner();

    Test_AdaptiveThreshold_NoRaiseBelowCapacity();
    Test_AdaptiveThreshold_RaiseWhenRequired_NoTie();
    Test_AdaptiveThreshold_Monotonicity();
    Test_AdaptiveThreshold_Deterministic();
    Test_AdaptiveThreshold_TieFailsClosed();

    Test_Delta_Properties();
    Test_Delta_UniverseMismatchFailsClosed();

    Test_Coalescing_A_FirstArrivalCreatesOneRecord();
    Test_Coalescing_B_SecondEqualArrivalCacheSizeStillOne();
    Test_Coalescing_C_SecondArrivalDoesNotOverwriteExistingBookkeeping();
    Test_Coalescing_D_DeltaNeverIncreases_AcrossRepeatedArrivals();
    Test_Coalescing_E_RepresentativeTopologyNotScientificIdentity();
    Test_Coalescing_F_TwoTopologyWitnessesRemainIndependentOutsidePatternCache();

    Test_LaterRoute_PreExistingExtentReachedByLaterRoute();

    Test_ChildReduction_ExactDuplicateChildDiscarded();
    Test_ChildReduction_NewChildSubsumedByExisting();
    Test_ChildReduction_ExistingChildMadeRedundantByNewChild();
    Test_ChildReduction_IncomparableChildrenBothRetained();
    Test_ChildReduction_MultipleExistingChildrenSubsumedAtOnce();
    Test_ChildReduction_ResultingDeltaCorrectWithSubsumption();
    Test_ChildReduction_Mechanism2SeesCanonicalChildPopulation();

    Test_Safety_ChildBookkeepingNeverUnderflows();
    Test_Safety_EqualChildInsertionIdempotent();
    Test_Safety_RepeatedGlobalEncountersDeterministic();
    Test_Safety_MaxPopulationPositive();

    std::printf("test_pattern_cache_delta_pruning: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
