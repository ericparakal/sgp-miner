// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — PatternHandle.
//
// Minimal scaffolding only, by design: PatternHandle carries only the
// minimal interface/type scaffolding needed for compilation and has no
// scientific equality semantics.
//
// PatternHandle is an OPAQUE witness token identifying a topology/search
// state produced by an Enumerator. SearchDriver must never inspect its
// content, compare it for scientific purposes, or let it influence any
// scientific decision — only Extent, Δ-measure scores, and pruning-policy
// decisions may do that.
//
// A trivial opaque integer token is sufficient (a richer
// PatternHandle representation is not introduced
// here). Production core semantics must never depend on this test
// representation being an integer specifically.

#ifndef STABLEGRAPH_CORE_PATTERN_HANDLE_HPP_
#define STABLEGRAPH_CORE_PATTERN_HANDLE_HPP_

#include <cstdint>

namespace stablegraph::core {

// Deliberately NOT comparable, NOT hashable, and carries no accessor
// beyond opaque construction — this is enforced at the type level so
// SearchDriver code cannot accidentally branch on a PatternHandle's
// content even by mistake. Only the Enumerator implementation that
// produced a given PatternHandle knows what it means.
class PatternHandle {
public:
    explicit PatternHandle(std::uint64_t opaque_token) : opaque_token_(opaque_token) {}

    // Only for the Enumerator implementation's own internal bookkeeping
    // (e.g. a mock's own log) — SearchDriver itself never calls this.
    std::uint64_t OpaqueTokenForEnumeratorUseOnly() const noexcept { return opaque_token_; }

private:
    std::uint64_t opaque_token_;
};

}  // namespace stablegraph::core

#endif  // STABLEGRAPH_CORE_PATTERN_HANDLE_HPP_
