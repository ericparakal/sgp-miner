// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — LabelInterner.
//
// Implementation of the label-interning
// requirement: arbitrary input tokens are interned to dense integer IDs,
// scoped per-GraphDatabase, in deterministic first-seen order. No global
// mutable label registry — each LabelInterner instance owns its own
// state, so separate GraphDatabase instances never leak or share
// interning state. Written from the requirements of
// this project's label
// interning.

#ifndef STABLEGRAPH_TRACK_A_LABEL_INTERNER_HPP_
#define STABLEGRAPH_TRACK_A_LABEL_INTERNER_HPP_

#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

namespace stablegraph::track_a {

using LabelId = std::uint32_t;

class LabelInterner {
public:
    LabelInterner() = default;
    LabelInterner(const LabelInterner&) = delete;
    LabelInterner& operator=(const LabelInterner&) = delete;
    LabelInterner(LabelInterner&&) = default;
    LabelInterner& operator=(LabelInterner&&) = default;

    // Returns the LabelId for `token`. A repeated token always returns
    // the SAME id it was first assigned; a genuinely new token is
    // assigned the next dense id in first-seen order (0, 1, 2, ...).
    LabelId Intern(const std::string& token);

    // The token originally interned for `id`. Throws std::out_of_range
    // if `id` was never assigned (fail-closed, no silent default).
    const std::string& TokenFor(LabelId id) const;

    std::size_t Size() const noexcept { return tokens_.size(); }

private:
    std::vector<std::string> tokens_;                    // index = LabelId, first-seen order
    std::unordered_map<std::string, LabelId> index_;      // token -> LabelId
};

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_LABEL_INTERNER_HPP_
