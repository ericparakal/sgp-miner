// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see extent.hpp for the contract this implements.
// Written from the Extent specification.

#include "stablegraph/core/extent.hpp"

#include <algorithm>
#include <sstream>

namespace stablegraph::core {

std::uint64_t Extent::CheckedWordCountFor(std::uint64_t universe) noexcept {
    // Overflow-safe: universe / 64 and universe % 64 can never
    // overflow a uint64_t, unlike (universe + 63) / 64, which can
    // wrap for universe values near UINT64_MAX before the division
    // ever executes.
    return (universe / 64ULL) + ((universe % 64ULL != 0ULL) ? 1ULL : 0ULL);
}

Extent::Extent(std::uint64_t universe) : universe_(universe) {
    const std::uint64_t word_count = CheckedWordCountFor(universe);
    try {
        words_.assign(word_count, 0ULL);
    } catch (const std::length_error&) {
        std::ostringstream oss;
        oss << "Extent: universe " << universe << " requires " << word_count
            << " words, which cannot be allocated on this platform";
        throw UniverseTooLargeError(oss.str());
    } catch (const std::bad_alloc&) {
        std::ostringstream oss;
        oss << "Extent: universe " << universe << " requires " << word_count
            << " words (out of memory)";
        throw UniverseTooLargeError(oss.str());
    }
}

Extent Extent::CreateEmpty(std::uint64_t universe) {
    return Extent(universe);
}

Extent Extent::CreateFull(std::uint64_t universe) {
    Extent e(universe);
    for (std::uint64_t i = 0; i < e.words_.size(); ++i) {
        e.words_[i] = ~0ULL;
    }
    // Clear any bits beyond `universe` in the final word, so that
    // Cardinality() and Members() never report ids >= universe even
    // though the last word may be only partially used.
    const std::uint64_t used_bits_in_last_word = universe % 64ULL;
    if (!e.words_.empty() && used_bits_in_last_word != 0) {
        const std::uint64_t mask = (1ULL << used_bits_in_last_word) - 1ULL;
        e.words_.back() &= mask;
    }
    return e;
}

Extent Extent::FromMembers(std::uint64_t universe, std::vector<std::uint64_t> members) {
    Extent e(universe);
    std::sort(members.begin(), members.end());
    members.erase(std::unique(members.begin(), members.end()), members.end());
    for (std::uint64_t id : members) {
        if (id >= universe) {
            std::ostringstream oss;
            oss << "Extent::FromMembers: member id " << id
                << " is out of universe [0, " << universe << ")";
            throw OutOfUniverseError(oss.str());
        }
        e.words_[id / 64ULL] |= (1ULL << (id % 64ULL));
    }
    return e;
}

std::uint64_t Extent::Cardinality() const noexcept {
    std::uint64_t count = 0;
    for (std::uint64_t w : words_) {
#if defined(__GNUC__) || defined(__clang__)
        count += static_cast<std::uint64_t>(__builtin_popcountll(w));
#else
        std::uint64_t v = w;
        while (v) {
            v &= (v - 1ULL);
            ++count;
        }
#endif
    }
    return count;
}

bool Extent::IsMember(std::uint64_t id) const {
    if (id >= universe_) {
        std::ostringstream oss;
        oss << "Extent::IsMember: id " << id
            << " is out of universe [0, " << universe_ << ")";
        throw OutOfUniverseError(oss.str());
    }
    return (words_[id / 64ULL] >> (id % 64ULL)) & 1ULL;
}

std::vector<std::uint64_t> Extent::Members() const {
    std::vector<std::uint64_t> result;
    result.reserve(Cardinality());
    for (std::uint64_t id = 0; id < universe_; ++id) {
        if ((words_[id / 64ULL] >> (id % 64ULL)) & 1ULL) {
            result.push_back(id);
        }
    }
    return result;  // ascending by construction (loop is ascending)
}

}  // namespace stablegraph::core
