// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Covering relation (partial order) — written from the science definition.
#include "stablegraph/core/partial_order.hpp"
#include <cstdint>
namespace stablegraph::core {
namespace {
struct BitRow { std::vector<std::uint64_t> words; std::size_t count = 0; };
bool StrictlyInside(const BitRow& a, const BitRow& b) {
    if (a.count >= b.count) return false;
    for (std::size_t i = 0; i < a.words.size(); ++i) {
        if (a.words[i] & ~b.words[i]) return false;
    }
    return true;
}
}  // namespace
std::vector<std::pair<std::size_t, std::size_t>> ComputeCoveringRelation(const std::vector<Extent>& extents) {
    std::size_t words = 1;
    std::vector<BitRow> rows(extents.size());
    for (std::size_t i = 0; i < extents.size(); ++i) {
        for (std::uint64_t x : extents[i].Members()) {
            const std::size_t w = static_cast<std::size_t>(x / 64);
            if (rows[i].words.size() <= w) rows[i].words.resize(w + 1, 0);
            rows[i].words[w] |= (std::uint64_t{1} << (x % 64));
            ++rows[i].count;
        }
        if (rows[i].words.size() > words) words = rows[i].words.size();
    }
    for (BitRow& r : rows) r.words.resize(words, 0);
    std::vector<std::pair<std::size_t, std::size_t>> arcs;
    for (std::size_t s = 0; s < rows.size(); ++s) {
        std::vector<std::size_t> above;
        for (std::size_t g = 0; g < rows.size(); ++g) {
            if (StrictlyInside(rows[s], rows[g])) above.push_back(g);
        }
        for (std::size_t g : above) {
            bool immediate = true;
            for (std::size_t c : above) {
                if (c != g && StrictlyInside(rows[c], rows[g])) { immediate = false; break; }
            }
            if (immediate) arcs.emplace_back(g, s);
        }
    }
    return arcs;
}
}  // namespace stablegraph::core
