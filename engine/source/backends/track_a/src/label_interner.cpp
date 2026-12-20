// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see label_interner.hpp for the contract this implements.
// Written from the label-interning specification.

#include "stablegraph/track_a/label_interner.hpp"

#include <stdexcept>

namespace stablegraph::track_a {

LabelId LabelInterner::Intern(const std::string& token) {
    auto it = index_.find(token);
    if (it != index_.end()) {
        return it->second;
    }
    const LabelId new_id = static_cast<LabelId>(tokens_.size());
    tokens_.push_back(token);
    index_.emplace(token, new_id);
    return new_id;
}

const std::string& LabelInterner::TokenFor(LabelId id) const {
    return tokens_.at(id);  // throws std::out_of_range if never assigned
}

}  // namespace stablegraph::track_a
