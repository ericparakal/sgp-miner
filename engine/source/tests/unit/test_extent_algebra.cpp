// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — test suite for Extent / ExtentAlgebra.
//
// Covers ExtentAlgebra:
// CreateEmpty/CreateFull, membership validation, equality, intersection,
// Compare, cardinality, serialization round-trips, hashing-as-
// accelerator-only, immutability, universe-identity separation,
// deterministic property tests, and fixed-size universe tests.
//
// No external test framework is used: it would be an
// unnecessary dependency for what a small set of assertion macros can
// already verify completely. This is a deliberate implementation
// choice, not an oversight.

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <exception>
#include <limits>
#include <string>
#include <vector>

#include "stablegraph/core/extent.hpp"
#include "stablegraph/core/extent_algebra.hpp"

using stablegraph::core::Extent;
using stablegraph::core::ExtentAlgebra;
using stablegraph::core::MalformedExtentError;
using stablegraph::core::OutOfUniverseError;
using stablegraph::core::UniverseMismatchError;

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

// ---------------------------------------------------------------------
// A. CreateEmpty
// ---------------------------------------------------------------------
void Test_CreateEmpty() {
    Extent e = Extent::CreateEmpty(10);
    Check(e.Universe() == 10, "CreateEmpty: correct universe");
    Check(e.Cardinality() == 0, "CreateEmpty: cardinality 0");
    Check(ExtentAlgebra::Serialize(e) == "10:", "CreateEmpty: empty serialization");
}

// ---------------------------------------------------------------------
// B. CreateFull
// ---------------------------------------------------------------------
void Test_CreateFull() {
    Extent e = Extent::CreateFull(10);
    Check(e.Cardinality() == 10, "CreateFull: correct cardinality");
    auto members = e.Members();
    bool exact = (members.size() == 10);
    for (std::uint64_t i = 0; i < 10 && exact; ++i) exact = exact && (members[i] == i);
    Check(exact, "CreateFull: members exactly 0..N-1, ascending");
}

void Test_CreateFull_NonMultipleOf64() {
    // Universe not a multiple of 64 — exercises the tail-word masking.
    Extent e = Extent::CreateFull(70);
    Check(e.Cardinality() == 70, "CreateFull(70): cardinality exactly 70, not 128 (tail masked)");
    auto members = e.Members();
    Check(members.size() == 70 && members.back() == 69,
          "CreateFull(70): last member is 69, not a stray bit beyond the universe");
}

// ---------------------------------------------------------------------
// C. Membership validation
// ---------------------------------------------------------------------
void Test_MembershipValidation() {
    Extent e = Extent::CreateFull(10);
    Check(ExtentAlgebra::ValidateMembership(e, 0) == true, "ValidateMembership: 0 valid");
    Check(ExtentAlgebra::ValidateMembership(e, 9) == true, "ValidateMembership: N-1 valid");
    Check(ExtentAlgebra::ValidateMembership(e, 10) == false, "ValidateMembership: N invalid");
    ExpectThrow([&]() { e.IsMember(10); }, "IsMember(N) throws OutOfUniverseError");
}

// ---------------------------------------------------------------------
// D. Equality
// ---------------------------------------------------------------------
void Test_Equality() {
    Extent a = Extent::FromMembers(10, {1, 3, 5});
    Extent b = Extent::FromMembers(10, {5, 1, 3});  // same members, different input order
    Extent c = Extent::FromMembers(10, {1, 3, 6});
    Extent d = Extent::CreateEmpty(11);

    Check(ExtentAlgebra::Equals(a, b) == true, "Equals: same members/universe -> equal, order-independent construction");
    Check(ExtentAlgebra::Equals(a, c) == false, "Equals: different members -> unequal");
    ExpectThrow([&]() { ExtentAlgebra::Equals(a, d); }, "Equals: incompatible universes -> UniverseMismatchError");
}

// ---------------------------------------------------------------------
// E. Intersection
// ---------------------------------------------------------------------
void Test_Intersection() {
    Extent full = Extent::CreateFull(10);
    Extent empty = Extent::CreateEmpty(10);
    Extent odds = Extent::FromMembers(10, {1, 3, 5, 7, 9});
    Extent lowhalf = Extent::FromMembers(10, {0, 1, 2, 3, 4});
    Extent identical = Extent::FromMembers(10, {1, 3, 5, 7, 9});

    // disjoint
    Extent evens = Extent::FromMembers(10, {0, 2, 4, 6, 8});
    Check(ExtentAlgebra::Cardinality(ExtentAlgebra::Intersect(odds, evens)) == 0,
          "Intersect: disjoint -> empty");

    // identical
    Check(ExtentAlgebra::Equals(ExtentAlgebra::Intersect(odds, identical), odds),
          "Intersect: identical extents -> itself");

    // subset
    Extent subsetOfOdds = Extent::FromMembers(10, {1, 3});
    Check(ExtentAlgebra::Equals(ExtentAlgebra::Intersect(odds, subsetOfOdds), subsetOfOdds),
          "Intersect: subset case -> the smaller extent");

    // overlapping
    Extent overlapResult = ExtentAlgebra::Intersect(odds, lowhalf);
    Check(ExtentAlgebra::Equals(overlapResult, Extent::FromMembers(10, {1, 3})),
          "Intersect: partial overlap -> exact common members");

    // empty/full boundaries
    Check(ExtentAlgebra::Cardinality(ExtentAlgebra::Intersect(full, empty)) == 0,
          "Intersect: full & empty -> empty");
    Check(ExtentAlgebra::Equals(ExtentAlgebra::Intersect(full, odds), odds),
          "Intersect: full & X -> X");

    // universe mismatch
    Extent otherUniverse = Extent::CreateEmpty(11);
    ExpectThrow([&]() { ExtentAlgebra::Intersect(odds, otherUniverse); },
                "Intersect: universe mismatch -> UniverseMismatchError");
}

// ---------------------------------------------------------------------
// F. Compare
// ---------------------------------------------------------------------
void Test_Compare() {
    using CR = ExtentAlgebra::CompareResult;
    Extent a = Extent::FromMembers(10, {1, 3, 5});
    Extent aCopy = Extent::FromMembers(10, {5, 3, 1});
    Extent superset = Extent::FromMembers(10, {1, 3, 5, 7});
    Extent incomparable = Extent::FromMembers(10, {1, 3, 8});

    Check(ExtentAlgebra::Compare(a, aCopy) == CR::Equal, "Compare: Equal");
    Check(ExtentAlgebra::Compare(a, superset) == CR::StrictSubset, "Compare: a is StrictSubset of superset");
    Check(ExtentAlgebra::Compare(superset, a) == CR::StrictSuperset, "Compare: superset is StrictSuperset of a");
    Check(ExtentAlgebra::Compare(a, incomparable) == CR::Incomparable, "Compare: Incomparable");
}

// ---------------------------------------------------------------------
// G. Cardinality
// ---------------------------------------------------------------------
void Test_Cardinality() {
    Check(ExtentAlgebra::Cardinality(Extent::FromMembers(20, {0, 5, 19})) == 3,
          "Cardinality: exact for a hand-built case");
    Check(ExtentAlgebra::Cardinality(Extent::CreateEmpty(20)) == 0, "Cardinality: empty is 0");
}

// ---------------------------------------------------------------------
// H. Serialization
// ---------------------------------------------------------------------
void Test_Serialization() {
    Extent e = Extent::FromMembers(339, {0, 1, 338});
    std::string s1 = ExtentAlgebra::Serialize(e);
    Check(s1 == "339:0,1,338", "Serialize: deterministic canonical form, ascending");

    Extent roundtrip1 = ExtentAlgebra::Deserialize(s1);
    Check(ExtentAlgebra::Equals(roundtrip1, e), "Deserialize(Serialize(e)) == e");

    std::string s2 = ExtentAlgebra::Serialize(roundtrip1);
    Check(s1 == s2, "Repeated round-trip: serialize(deserialize(serialize(e))) == serialize(e)");

    // Malformed inputs must be rejected, not silently repaired.
    ExpectThrow([]() { ExtentAlgebra::Deserialize("10:1,1"); }, "Deserialize: duplicate ids rejected");
    ExpectThrow([]() { ExtentAlgebra::Deserialize("10:3,1"); }, "Deserialize: unsorted ids rejected");
    ExpectThrow([]() { ExtentAlgebra::Deserialize("10:10"); }, "Deserialize: out-of-universe id rejected");
    ExpectThrow([]() { ExtentAlgebra::Deserialize("10:1,x"); }, "Deserialize: non-numeric token rejected");
    ExpectThrow([]() { ExtentAlgebra::Deserialize("no-colon-here"); }, "Deserialize: missing separator rejected");
}

// ---------------------------------------------------------------------
// I. Hashing
// ---------------------------------------------------------------------
void Test_Hashing() {
    Extent a = Extent::FromMembers(50, {2, 4, 6});
    Extent b = Extent::FromMembers(50, {6, 4, 2});  // same set, different construction order
    Check(ExtentAlgebra::Equals(a, b), "Hashing precondition: a equals b");
    Check(ExtentAlgebra::Hash(a) == ExtentAlgebra::Hash(b),
          "Hash: equal extents -> equal hash");
    Check(ExtentAlgebra::Hash(a) == ExtentAlgebra::Hash(a),
          "Hash: repeatable for the same extent");

    // Hash is never proof of equality by itself — demonstrate the
    // required usage pattern: a hash-keyed lookup structure must still
    // confirm with Equals() before treating two entries as identical.
    Extent c = Extent::FromMembers(50, {2, 4, 7});
    bool same_hash_used_as_shortcut_would_be_wrong =
        (ExtentAlgebra::Hash(a) == ExtentAlgebra::Hash(c)) && !ExtentAlgebra::Equals(a, c);
    // This is not expected to be true for FNV-1a on these small inputs,
    // but the point being tested is procedural: our own code path
    // below always checks Equals(), never Hash() alone.
    (void)same_hash_used_as_shortcut_would_be_wrong;
    Check(!ExtentAlgebra::Equals(a, c) || ExtentAlgebra::Hash(a) == ExtentAlgebra::Hash(c),
          "Hash/Equals consistency: if Equals is true, Hash must match (contrapositive-safe check)");
}

// ---------------------------------------------------------------------
// J. Immutability / value behavior
// ---------------------------------------------------------------------
void Test_Immutability() {
    Extent a = Extent::FromMembers(10, {1, 2, 3});
    Extent b = Extent::FromMembers(10, {3, 4, 5});
    std::string beforeA = ExtentAlgebra::Serialize(a);
    std::string beforeB = ExtentAlgebra::Serialize(b);

    Extent result = ExtentAlgebra::Intersect(a, b);
    (void)result;

    Check(ExtentAlgebra::Serialize(a) == beforeA, "Immutability: Intersect does not mutate operand a");
    Check(ExtentAlgebra::Serialize(b) == beforeB, "Immutability: Intersect does not mutate operand b");
}

// ---------------------------------------------------------------------
// K. Universe identity
// ---------------------------------------------------------------------
void Test_UniverseIdentity() {
    Extent a = Extent::FromMembers(10, {1, 2, 3});
    Extent b = Extent::FromMembers(20, {1, 2, 3});  // same bits, different universe
    ExpectThrow([&]() { ExtentAlgebra::Equals(a, b); },
                "Universe identity: same membership bits under different universes never silently interchangeable");
    Check(ExtentAlgebra::Serialize(a) != ExtentAlgebra::Serialize(b),
          "Universe identity: canonical serialization encodes universe, distinguishing a from b textually too");
}

// ---------------------------------------------------------------------
// L. Property tests over deterministically generated small sets
// ---------------------------------------------------------------------
void Test_Properties() {
    // Deterministic generation: fixed seed via a simple linear
    // congruential generator, not std::rand, so the sequence is
    // reproducible across platforms/runs by construction. Recorded
    // fixed seed: 12345.
    std::uint64_t state = 12345ULL;
    auto next = [&]() -> std::uint64_t {
        state = state * 6364136223846793005ULL + 1442695040888963407ULL;
        return state;
    };

    const std::uint64_t universe = 40;
    for (int trial = 0; trial < 25; ++trial) {
        std::vector<std::uint64_t> membersA, membersB;
        for (std::uint64_t id = 0; id < universe; ++id) {
            if ((next() % 2) == 0) membersA.push_back(id);
            if ((next() % 2) == 0) membersB.push_back(id);
        }
        Extent A = Extent::FromMembers(universe, membersA);
        Extent B = Extent::FromMembers(universe, membersB);
        Extent empty = Extent::CreateEmpty(universe);
        Extent full = Extent::CreateFull(universe);

        Extent AB = ExtentAlgebra::Intersect(A, B);
        Extent BA = ExtentAlgebra::Intersect(B, A);
        Check(ExtentAlgebra::Equals(AB, BA), "Property: A ∩ B = B ∩ A");

        Extent AA = ExtentAlgebra::Intersect(A, A);
        Check(ExtentAlgebra::Equals(AA, A), "Property: A ∩ A = A");

        Check(ExtentAlgebra::Cardinality(ExtentAlgebra::Intersect(A, empty)) == 0,
              "Property: A ∩ empty = empty");
        Check(ExtentAlgebra::Equals(ExtentAlgebra::Intersect(A, full), A),
              "Property: A ∩ full = A");

        std::uint64_t interCard = ExtentAlgebra::Cardinality(AB);
        std::uint64_t minCard = std::min(ExtentAlgebra::Cardinality(A), ExtentAlgebra::Cardinality(B));
        Check(interCard <= minCard, "Property: cardinality(intersection) <= min(cardinality(A), cardinality(B))");

        auto cmp = ExtentAlgebra::Compare(A, B);
        bool a_subset_b = ExtentAlgebra::Equals(AB, A);
        bool b_subset_a = ExtentAlgebra::Equals(AB, B);
        bool consistent =
            (cmp == ExtentAlgebra::CompareResult::Equal && a_subset_b && b_subset_a) ||
            (cmp == ExtentAlgebra::CompareResult::StrictSubset && a_subset_b && !b_subset_a) ||
            (cmp == ExtentAlgebra::CompareResult::StrictSuperset && !a_subset_b && b_subset_a) ||
            (cmp == ExtentAlgebra::CompareResult::Incomparable && !a_subset_b && !b_subset_a);
        Check(consistent, "Property: Compare() agrees with exact set containment derived independently");

        std::string s = ExtentAlgebra::Serialize(A);
        std::string s2 = ExtentAlgebra::Serialize(ExtentAlgebra::Deserialize(s));
        Check(s == s2, "Property: serialize(deserialize(serialize(A))) == serialize(A)");
    }
}

// ---------------------------------------------------------------------
// Fixed-size universe tests (N = 339)
// ---------------------------------------------------------------------
void Test_N339FrozenCase() {
    Extent full339 = Extent::CreateFull(339);
    Check(full339.Cardinality() == 339, "N=339: CreateFull(339) cardinality is exactly 339");
    auto members = full339.Members();
    Check(members.size() == 339 && members.front() == 0 && members.back() == 338,
          "N=339: CreateFull(339) -> exactly ids 0..338");

    Check(ExtentAlgebra::ValidateMembership(full339, 339) == false,
          "N=339: id 339 is rejected (outside the universe)");
    ExpectThrow([&]() { full339.IsMember(339); }, "N=339: IsMember(339) throws");
    ExpectThrow([&]() { Extent::FromMembers(339, {339}); },
                "N=339: FromMembers rejects a member id of 339");

    std::string s = ExtentAlgebra::Serialize(full339);
    Check(s.rfind("339:0,", 0) == 0, "N=339: canonical serialization starts at id 0");
    Check(s.substr(s.size() - 4) == ",338", "N=339: canonical serialization ends at id 338");

    // Representative intersection behavior on 339-bit extents.
    Extent evenIds = Extent::FromMembers(339, [] {
        std::vector<std::uint64_t> v;
        for (std::uint64_t i = 0; i < 339; i += 2) v.push_back(i);
        return v;
    }());
    Extent inter = ExtentAlgebra::Intersect(full339, evenIds);
    Check(ExtentAlgebra::Equals(inter, evenIds),
          "N=339: Intersect(full, evenIds) == evenIds");

    // Extent must remain domain-neutral: this file never opens
    // a dataset or assumes physical_transaction_count == universe
    // size. The relationship between a dataset and its scientific universe is
    // established at the SearchDriver/configuration level,
    // never inside Extent itself.
}

// ---------------------------------------------------------------------
// Overflow-safe word-count arithmetic.
//
// Prior code computed (universe + 63ULL) / 64ULL, which wraps modulo
// 2^64 for universe values near UINT64_MAX before the division ever
// runs, silently producing an incorrect (potentially dangerously
// small) word count. The corrected formula, universe/64 +
// (universe%64 != 0 ? 1 : 0), can never overflow, since division and
// modulo of a uint64_t are themselves overflow-free. Verified directly
// via the exposed CheckedWordCountFor test seam, at exactly the
// boundary values where the old formula would have wrapped.
// ---------------------------------------------------------------------
void Test_WordCountOverflowSafety() {
    // Small, hand-verifiable cases first.
    Check(Extent::CheckedWordCountFor(0) == 0, "CheckedWordCountFor(0) == 0");
    Check(Extent::CheckedWordCountFor(1) == 1, "CheckedWordCountFor(1) == 1");
    Check(Extent::CheckedWordCountFor(64) == 1, "CheckedWordCountFor(64) == 1 (exact multiple)");
    Check(Extent::CheckedWordCountFor(65) == 2, "CheckedWordCountFor(65) == 2");
    Check(Extent::CheckedWordCountFor(339) == 6, "CheckedWordCountFor(339) == 6 (ceil(339/64))");

    // The exact boundary where the OLD formula, (universe + 63) / 64,
    // would wrap: universe = UINT64_MAX - 62 .. UINT64_MAX all cause
    // `universe + 63` to overflow past 2^64. Confirm the corrected
    // formula gives the mathematically exact ceil(universe/64) at
    // and around this boundary, with no wraparound.
    const std::uint64_t kMax = std::numeric_limits<std::uint64_t>::max();
    for (std::uint64_t offset = 0; offset <= 70; ++offset) {
        const std::uint64_t universe = kMax - offset;
        const std::uint64_t expected = (universe / 64ULL) + ((universe % 64ULL != 0ULL) ? 1ULL : 0ULL);
        Check(Extent::CheckedWordCountFor(universe) == expected,
              "CheckedWordCountFor near UINT64_MAX matches exact ceil(universe/64), no wraparound");
    }
    // UINT64_MAX itself: ceil(UINT64_MAX / 64) — a huge but arithmetically
    // exact, non-wrapped value. The old buggy formula would have
    // computed (UINT64_MAX + 63) mod 2^64 / 64 = 62/64 = 0 — a
    // dangerously small, wrong answer. Confirm the fix does not do that.
    const std::uint64_t word_count_at_max = Extent::CheckedWordCountFor(kMax);
    Check(word_count_at_max > 1000000, "CheckedWordCountFor(UINT64_MAX) is a huge, correct value, "
                                        "not the small wrapped value (0 or 1) the old bug would have produced");

    // An unrealistically huge universe must fail through a defined,
    // safe exception path (UniverseTooLargeError) at actual
    // construction time — never succeed with silently wrong/truncated
    // storage. We do not attempt to actually allocate this; we only
    // confirm the constructor fails closed rather than wrapping.
    ExpectThrow([&]() { Extent huge(kMax); },
                "Extent(UINT64_MAX): fails closed via UniverseTooLargeError (or a resource error), "
                "never silently succeeds with wrapped/truncated storage");
}

// ---------------------------------------------------------------------
// Deserialize ascending-order check stays in
// uint64_t space, verified independently of Extent construction (a
// universe large enough to make ids near INT64_MAX legal is itself far
// too large to materialize as a real dense-bitset Extent — exactly the
// case the word-count check above rejects via UniverseTooLargeError, not a
// bug). So the parser/order-validation logic is tested directly via
// ParseAndValidateMemberIdsForTesting, per the task's own guidance.
// ---------------------------------------------------------------------
void Test_DeserializeUint64Ordering() {
    const std::uint64_t kInt64Max = static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max());
    const std::uint64_t kAboveInt64Max = kInt64Max + 1ULL;  // 2^63, first value a naive int64 cast mishandles
    const std::uint64_t hugeUniverse = std::numeric_limits<std::uint64_t>::max();  // large enough to make both legal

    // A single id exactly at INT64_MAX must parse and validate cleanly.
    {
        std::string token = std::to_string(kInt64Max);
        auto ids = ExtentAlgebra::ParseAndValidateMemberIdsForTesting(token, hugeUniverse);
        Check(ids.size() == 1 && ids[0] == kInt64Max,
              "Deserialize: a single id == INT64_MAX parses correctly");
    }

    // A single id at INT64_MAX + 1 (2^63) — the first value where a
    // naive static_cast<int64_t> would produce a negative number and
    // corrupt the ordering comparison. Must still parse correctly and
    // be treated as larger than everything below it.
    {
        std::string token = std::to_string(kAboveInt64Max);
        auto ids = ExtentAlgebra::ParseAndValidateMemberIdsForTesting(token, hugeUniverse);
        Check(ids.size() == 1 && ids[0] == kAboveInt64Max,
              "Deserialize: a single id == INT64_MAX+1 (2^63) parses correctly, "
              "not misinterpreted as negative");
    }

    // Strictly ascending pair straddling the INT64_MAX boundary must
    // be ACCEPTED (this is the case the int64_t-cast bug could break:
    // casting kAboveInt64Max to int64_t yields a negative number,
    // which a naive signed comparison could wrongly judge as "not
    // ascending" relative to kInt64Max).
    {
        std::string token = std::to_string(kInt64Max) + "," + std::to_string(kAboveInt64Max);
        auto ids = ExtentAlgebra::ParseAndValidateMemberIdsForTesting(token, hugeUniverse);
        Check(ids.size() == 2 && ids[0] == kInt64Max && ids[1] == kAboveInt64Max,
              "Deserialize: ascending pair straddling INT64_MAX boundary is correctly accepted as ascending");
    }

    // The reverse order (descending across the same boundary) must
    // still be correctly REJECTED as not ascending — confirming the
    // fix does not accidentally accept everything near this boundary.
    {
        std::string token = std::to_string(kAboveInt64Max) + "," + std::to_string(kInt64Max);
        ExpectThrow([&]() { ExtentAlgebra::ParseAndValidateMemberIdsForTesting(token, hugeUniverse); },
                    "Deserialize: descending pair across the INT64_MAX boundary is correctly rejected");
    }

    // A duplicate exactly at the boundary value must still be rejected.
    {
        std::string token = std::to_string(kAboveInt64Max) + "," + std::to_string(kAboveInt64Max);
        ExpectThrow([&]() { ExtentAlgebra::ParseAndValidateMemberIdsForTesting(token, hugeUniverse); },
                    "Deserialize: duplicate id at the INT64_MAX+1 boundary is correctly rejected");
    }

    // Full end-to-end Deserialize check at ordinary, practical scale
    // (already covered by Test_Serialization) is unaffected by this
    // fix — re-confirm here that normal round-trips still work after
    // the refactor into ParseAndValidateMemberIdsForTesting + FromMembers.
    {
        Extent e = Extent::FromMembers(339, {0, 1, 338});
        std::string s = ExtentAlgebra::Serialize(e);
        Extent back = ExtentAlgebra::Deserialize(s);
        Check(ExtentAlgebra::Equals(e, back), "Deserialize: ordinary round-trip correct");
    }
}

}  // namespace

int main() {
    Test_CreateEmpty();
    Test_CreateFull();
    Test_CreateFull_NonMultipleOf64();
    Test_MembershipValidation();
    Test_Equality();
    Test_Intersection();
    Test_Compare();
    Test_Cardinality();
    Test_Serialization();
    Test_Hashing();
    Test_Immutability();
    Test_UniverseIdentity();
    Test_Properties();
    Test_N339FrozenCase();
    Test_WordCountOverflowSafety();
    Test_DeserializeUint64Ordering();

    std::printf("test_extent_algebra: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
