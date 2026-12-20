// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — Extent value type.
//
// Implementation of the Extent contract, written from its
// specification.
//
// Extent is an immutable value type representing a fixed-universe
// occurrence set (0..N-1). It carries no scientific meaning beyond
// "which ids are members" plus "what universe size this set was
// constructed under" — it does not know about graphs, patterns,
// file formats, or any dataset. It is domain-neutral by design.
//
// Scientific identity: the canonical, ascending sorted-id serialization
// (ExtentAlgebra::Serialize), never a hash. Hashing exists only as an
// internal lookup accelerator (ExtentAlgebra::Hash) and must never be
// treated as authoritative — see extent_algebra.hpp.

#ifndef STABLEGRAPH_CORE_EXTENT_HPP_
#define STABLEGRAPH_CORE_EXTENT_HPP_

#include <cstdint>
#include <stdexcept>
#include <string>
#include <vector>

namespace stablegraph::core {

// Thrown whenever an id is presented to an Extent operation outside
// that Extent's own universe [0, N). Fail-closed: never silently
// clamped, truncated, or ignored.
class OutOfUniverseError : public std::runtime_error {
public:
    explicit OutOfUniverseError(const std::string& what) : std::runtime_error(what) {}
};

// Thrown when a requested universe size cannot be represented safely
// by this implementation's backing representation — specifically,
// when computing the required word count for the dense-bitset backing
// would itself be unsafe (e.g. arithmetic that could overflow) or the
// resulting word count is not a practically constructible allocation.
// Fail-closed: never silently wraps, truncates, or under-allocates.
class UniverseTooLargeError : public std::runtime_error {
public:
    explicit UniverseTooLargeError(const std::string& what) : std::runtime_error(what) {}
};

// A fixed-universe, immutable membership set over ids [0, N).
//
// Representation (implementation choice, behind the stable API below): a
// dense bitset, ceil(N/64) 64-bit words, bit i of the bitset
// corresponds to id i. This is the default backing
// — no alternative representation was required,
// so none was introduced.
class Extent {
public:
    // Constructs the empty Extent over the given universe size.
    // universe may be 0 (a degenerate, valid, empty-of-everything case).
    // If universe is so large that the required backing storage
    // cannot actually be allocated, throws UniverseTooLargeError
    // (converted from the standard allocation failure) rather than
    // wrapping, truncating, or under-allocating. The word-count
    // arithmetic itself (CheckedWordCountFor) never overflows for any
    // representable universe value — only the physical allocation can
    // fail, and only for universe sizes far beyond anything this
    // project's use cases require (no scientific maximum is
    // imposed; this is a resource-limit failure, not a modeling limit).
    explicit Extent(std::uint64_t universe);

    // Factory matching ExtentAlgebra::CreateEmpty/CreateFull naming in
    // the design; delegates to the constructor / CreateFull below.
    static Extent CreateEmpty(std::uint64_t universe);
    static Extent CreateFull(std::uint64_t universe);

    // Builds an Extent from an explicit member list. The input need
    // not be sorted or de-duplicated; this function sorts and
    // de-duplicates internally. Any member >= universe is a hard
    // error (OutOfUniverseError) — never silently dropped or clamped.
    static Extent FromMembers(std::uint64_t universe, std::vector<std::uint64_t> members);

    // Universe size this Extent was constructed under. Fixed for the
    // lifetime of the value (Extent is immutable).
    std::uint64_t Universe() const noexcept { return universe_; }

    // Number of member ids currently set (the pattern's support, in
    // SearchDriver terms — but Extent itself does not know that).
    std::uint64_t Cardinality() const noexcept;

    // True iff id is a member of this Extent's set. id must satisfy
    // 0 <= id < Universe(); otherwise throws OutOfUniverseError.
    // (To merely check whether an id is a *legal* id for this
    // universe without asking about set membership, use
    // ExtentAlgebra::ValidateMembership, which never throws.)
    bool IsMember(std::uint64_t id) const;

    // Deterministic ascending member list — the canonical logical
    // content of this Extent, independent of internal word layout.
    std::vector<std::uint64_t> Members() const;

    // Raw word access, for ExtentAlgebra's internal use only (e.g.
    // Intersect, Compare). Not part of the scientific contract; do
    // not treat word count/layout as scientific identity.
    const std::vector<std::uint64_t>& RawWordsForAlgebraUseOnly() const noexcept { return words_; }

private:
    friend class ExtentAlgebra;  // direct word-wise intersection
    std::uint64_t universe_;
    std::vector<std::uint64_t> words_;  // ceil(universe_ / 64) words

public:
    // Overflow-safe computation of ceil(universe / 64), the number of
    // 64-bit words required to back a bitset of this universe size.
    // Deliberately expressed as (universe / 64) + (universe % 64 != 0
    // ? 1 : 0) rather than (universe + 63) / 64: the latter can wrap
    // modulo 2^64 for universe values near UINT64_MAX before the
    // division ever runs, silently producing an incorrect (and
    // potentially dangerously small) word count. Division and modulo
    // of a uint64_t can never overflow, so this formulation is safe
    // for every representable universe value and never throws.
    //
    // Exposed as a public, stable, testable seam
    // so this arithmetic can be verified
    // directly at boundary values (e.g. near UINT64_MAX) without
    // requiring an actual multi-exabyte allocation. Not part of the
    // scientific contract — an implementation detail intentionally
    // made visible for testing.
    static std::uint64_t CheckedWordCountFor(std::uint64_t universe) noexcept;
};

}  // namespace stablegraph::core

#endif  // STABLEGRAPH_CORE_EXTENT_HPP_
