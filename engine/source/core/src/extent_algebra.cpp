// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see extent_algebra.hpp for the contract this implements.
// Written from the ExtentAlgebra specification.

#include "stablegraph/core/extent_algebra.hpp"

#include <sstream>
#include <string>
#include <vector>

namespace stablegraph::core {

namespace {

void RequireSameUniverse(const Extent& a, const Extent& b, const char* op) {
    if (a.Universe() != b.Universe()) {
        std::ostringstream oss;
        oss << "ExtentAlgebra::" << op << ": universe mismatch ("
            << a.Universe() << " vs " << b.Universe() << ")";
        throw UniverseMismatchError(oss.str());
    }
}

}  // namespace

Extent ExtentAlgebra::Intersect(const Extent& a, const Extent& b) {
    RequireSameUniverse(a, b, "Intersect");
    // Optimisation: the result's words are the word-wise AND of
    // the operands' words (padding bits are zero in both operands, hence zero in the result),
    // which is exactly the word layout FromMembers would produce for the same member set.
    Extent result(a.Universe());
    const auto& wa = a.RawWordsForAlgebraUseOnly();
    const auto& wb = b.RawWordsForAlgebraUseOnly();
    for (std::size_t i = 0; i < wa.size(); ++i) result.words_[i] = wa[i] & wb[i];
    return result;
}

bool ExtentAlgebra::Equals(const Extent& a, const Extent& b) {
    RequireSameUniverse(a, b, "Equals");
    return a.RawWordsForAlgebraUseOnly() == b.RawWordsForAlgebraUseOnly();
}

ExtentAlgebra::CompareResult ExtentAlgebra::Compare(const Extent& a, const Extent& b) {
    RequireSameUniverse(a, b, "Compare");
    const auto& wa = a.RawWordsForAlgebraUseOnly();
    const auto& wb = b.RawWordsForAlgebraUseOnly();

    bool a_has_extra = false;  // a contains a bit b does not
    bool b_has_extra = false;  // b contains a bit a does not

    for (std::uint64_t i = 0; i < wa.size(); ++i) {
        if (wa[i] & ~wb[i]) a_has_extra = true;
        if (wb[i] & ~wa[i]) b_has_extra = true;
    }

    if (!a_has_extra && !b_has_extra) return CompareResult::Equal;
    if (!a_has_extra && b_has_extra) return CompareResult::StrictSubset;    // a subset of b
    if (a_has_extra && !b_has_extra) return CompareResult::StrictSuperset;  // a superset of b
    return CompareResult::Incomparable;
}

std::uint64_t ExtentAlgebra::Hash(const Extent& a) {
    // Deterministic hash over the canonical serialization, not over
    // incidental representation details — see header comment.
    const std::string canonical = Serialize(a);
    // FNV-1a 64-bit — a simple, deterministic, dependency-free hash.
    std::uint64_t h = 0xcbf29ce484222325ULL;
    for (unsigned char c : canonical) {
        h ^= static_cast<std::uint64_t>(c);
        h *= 0x100000001b3ULL;
    }
    return h;
}

bool ExtentAlgebra::ValidateMembership(const Extent& a, std::uint64_t id) noexcept {
    return id < a.Universe();
}

std::string ExtentAlgebra::Serialize(const Extent& a) {
    std::ostringstream oss;
    oss << a.Universe() << ":";
    bool first = true;
    for (std::uint64_t id : a.Members()) {
        if (!first) oss << ",";
        oss << id;
        first = false;
    }
    return oss.str();
}

std::vector<std::uint64_t> ExtentAlgebra::ParseAndValidateMemberIdsForTesting(
    const std::string& members_part, std::uint64_t universe) {
    std::vector<std::uint64_t> ids;
    if (members_part.empty()) {
        return ids;
    }
    std::istringstream iss(members_part);
    std::string token;
    bool have_last = false;
    std::uint64_t last_seen = 0;  // only meaningful once have_last is true
    while (std::getline(iss, token, ',')) {
        if (token.empty() ||
            token.find_first_not_of("0123456789") != std::string::npos) {
            throw MalformedExtentError("ExtentAlgebra::Deserialize: malformed id token");
        }
        std::uint64_t id;
        try {
            id = std::stoull(token);
        } catch (...) {
            throw MalformedExtentError("ExtentAlgebra::Deserialize: id token overflow/invalid");
        }
        if (id >= universe) {
            throw MalformedExtentError("ExtentAlgebra::Deserialize: id out of declared universe");
        }
        // Ascending-order check kept entirely in uint64_t space — no
        // signed narrowing participates in canonical extent parsing,
        // so this remains correct for every representable uint64_t
        // id, including values above INT64_MAX.
        if (have_last && id <= last_seen) {
            throw MalformedExtentError(
                "ExtentAlgebra::Deserialize: ids not strictly ascending (unsorted or duplicate)");
        }
        last_seen = id;
        have_last = true;
        ids.push_back(id);
    }
    return ids;
}

Extent ExtentAlgebra::Deserialize(const std::string& s) {
    const auto colon = s.find(':');
    if (colon == std::string::npos) {
        throw MalformedExtentError("ExtentAlgebra::Deserialize: missing ':' separator");
    }
    const std::string universe_part = s.substr(0, colon);
    const std::string members_part = s.substr(colon + 1);

    if (universe_part.empty() ||
        universe_part.find_first_not_of("0123456789") != std::string::npos) {
        throw MalformedExtentError("ExtentAlgebra::Deserialize: malformed universe field");
    }
    std::uint64_t universe = 0;
    try {
        universe = std::stoull(universe_part);
    } catch (...) {
        throw MalformedExtentError("ExtentAlgebra::Deserialize: universe field overflow/invalid");
    }

    std::vector<std::uint64_t> ids = ParseAndValidateMemberIdsForTesting(members_part, universe);
    return Extent::FromMembers(universe, std::move(ids));
}

}  // namespace stablegraph::core
