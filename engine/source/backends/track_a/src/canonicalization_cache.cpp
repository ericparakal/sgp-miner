// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// See canonicalization_cache.hpp for the contract. canonicalizer.cpp
// itself is NOT modified by this file — Canonicalize() is called here
// exactly as any other caller would call it.

#include "stablegraph/track_a/canonicalization_cache.hpp"

namespace stablegraph::track_a {

std::string CanonicalizationCacheKey(const Graph& g) {
    std::string key;
    const auto& labels = g.VertexLabels();
    key.reserve(labels.size() * 4 + g.Edges().size() * 8 + 2);
    for (auto l : labels) {
        key += std::to_string(l);
        key += ',';
    }
    key += '|';
    for (const auto& e : g.Edges()) {
        key += std::to_string(e.a);
        key += '-';
        key += std::to_string(e.b);
        key += ':';
        key += std::to_string(e.label);
        key += ',';
    }
    return key;
}

const CanonicalizeResult& CanonicalizationCache::GetOrCompute(const Graph& g) {
    ++total_calls_;
    const std::string key = CanonicalizationCacheKey(g);
    auto it = entries_.find(key);
    if (it != entries_.end()) {
        ++hits_;
        return it->second;
    }
    // Cache miss: the existing Canonicalize(),
    // called exactly as before -- no argument transformation, no
    // alternate code path.
    CanonicalizeResult result = Canonicalize(g);
    auto [inserted_it, ok] = entries_.emplace(key, std::move(result));
    (void)ok;
    return inserted_it->second;
}

void CanonicalizationCache::Reset() {
    entries_.clear();
    total_calls_ = 0;
    hits_ = 0;
}

std::size_t CanonicalizationCache::ApproximateBytes() const noexcept {
    std::size_t total = 0;
    for (const auto& [key, result] : entries_) {
        total += key.capacity();
        total += result.form.max_code.vertex_labels.capacity() * sizeof(LabelId);
        total += result.form.max_code.adjacency.capacity() * sizeof(std::int64_t);
        for (const auto& labeling : result.max_labelings) {
            total += labeling.capacity() * sizeof(VertexId);
        }
        total += result.max_labelings.capacity() * sizeof(Labeling);
        total += result.canonical_graph.VertexCount() * sizeof(LabelId);
        total += result.canonical_graph.Edges().size() * sizeof(Edge);
        total += 64;  // rough per-entry node/bucket overhead (unordered_map + string object)
    }
    return total;
}

}  // namespace stablegraph::track_a
