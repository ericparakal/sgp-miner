// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — ExtentAlgebra.
//
// Implementation of the ExtentAlgebra contract of the specification.
// Written from that specification.
//
//
// ExtentAlgebra is a stateless set of operations over Extent values.
// It never mutates its operands (Extent is immutable). Universe
// mismatches and out-of-universe ids are always hard errors — never
// silently truncated, padded, clamped, or coerced.
//
// Hashing is ONLY an internal lookup accelerator. It is never treated
// as scientific identity. Scientific identity is always the canonical
// serialization (Serialize) — see extent.hpp's own header comment.

#ifndef STABLEGRAPH_CORE_EXTENT_ALGEBRA_HPP_
#define STABLEGRAPH_CORE_EXTENT_ALGEBRA_HPP_

#include <cstdint>
#include <stdexcept>
#include <string>
#include <vector>

#include "stablegraph/core/extent.hpp"

namespace stablegraph::core {

// Thrown whenever two Extents with different Universe() values are
// passed to an operation that requires a shared universe (Intersect,
// Equals, Compare). Same-membership-bits-under-different-universes
// must never be silently treated as interchangeable
// — this exception is how that requirement is enforced.
class UniverseMismatchError : public std::runtime_error {
public:
    explicit UniverseMismatchError(const std::string& what) : std::runtime_error(what) {}
};

// Thrown by Deserialize on any input that is not a well-formed
// canonical serialization: wrong format, non-numeric tokens, ids not
// in strictly ascending order, duplicate ids, or an id outside the
// declared universe.
class MalformedExtentError : public std::runtime_error {
public:
    explicit MalformedExtentError(const std::string& what) : std::runtime_error(what) {}
};

class ExtentAlgebra {
public:
    enum class CompareResult { Equal, StrictSubset, StrictSuperset, Incomparable };

    static Extent CreateEmpty(std::uint64_t universe) { return Extent::CreateEmpty(universe); }
    static Extent CreateFull(std::uint64_t universe) { return Extent::CreateFull(universe); }

    // Set intersection. Throws UniverseMismatchError if a.Universe() != b.Universe().
    static Extent Intersect(const Extent& a, const Extent& b);

    // Exact set equality (same universe AND same members). Throws
    // UniverseMismatchError if the universes differ — equality across
    // incompatible universes is not defined as "false", it is a hard
    // error, consistent with the fail-closed posture applied uniformly
    // to every ExtentAlgebra operation in this implementation.
    static bool Equals(const Extent& a, const Extent& b);

    // Full partial-order comparison. Throws UniverseMismatchError if
    // the universes differ.
    static CompareResult Compare(const Extent& a, const Extent& b);

    static std::uint64_t Cardinality(const Extent& a) noexcept { return a.Cardinality(); }

    // Deterministic hash of a's canonical logical content (universe +
    // ascending member list) — NOT of incidental internal word-vector
    // capacity or any other representation detail beyond what
    // Cardinality/Members already expose. Two Extents that are Equals()
    // always produce the same Hash(); the converse is not guaranteed
    // (this is an accelerator, not an identity — callers must always
    // confirm with Equals() before treating two extents as the same).
    static std::uint64_t Hash(const Extent& a);

    // Checks whether `id` is a legal id for a's universe (0 <= id <
    // Universe()). Never throws — this is the non-throwing pre-check
    // callers are expected to use before trusting an id; operations
    // that actually dereference an out-of-universe id (IsMember,
    // FromMembers, Deserialize) throw instead, per the fail-closed
    // posture.
    static bool ValidateMembership(const Extent& a, std::uint64_t id) noexcept;

    // Canonical serialization: "<universe>:<ascending comma-separated ids>",
    // e.g. "10:0,1,2,9" or "10:" for the empty extent. This is the
    // scientific identity of an Extent — see the header comment above.
    static std::string Serialize(const Extent& a);

    // Canonical extent identity: "<universe>:<ascending comma-separated ids>"
    // (Deserialize below is the exact inverse.)
    static Extent Deserialize(const std::string& s);

    // Parses and validates the ascending-id-list grammar used after
    // the ':' in the canonical serialization, WITHOUT constructing an
    // Extent (which would require allocating the full dense-bitset
    // backing). Exposed as a stable, testable seam so the uint64_t-only
    // ordering/bounds logic can be verified directly at boundary
    // values (e.g. ids at and above INT64_MAX) against a huge
    // `universe` bound, without requiring an impractical multi-exabyte
    // allocation. Not part of the scientific contract — an
    // implementation detail intentionally made visible for testing.
    // Throws MalformedExtentError on the same conditions as
    // Deserialize: non-numeric tokens, ids not strictly ascending
    // (unsorted or duplicate), or an id outside `universe`.
    static std::vector<std::uint64_t> ParseAndValidateMemberIdsForTesting(
        const std::string& members_part, std::uint64_t universe);
};

}  // namespace stablegraph::core

#endif  // STABLEGRAPH_CORE_EXTENT_ALGEBRA_HPP_
