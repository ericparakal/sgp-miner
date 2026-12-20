// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see pattern_cache.hpp for the contract this implements.
// Written from the PatternCache specification.

#include "stablegraph/core/pattern_cache.hpp"

#include <algorithm>

#include "stablegraph/core/extent_algebra.hpp"

namespace stablegraph::core {

PatternCache::Record& PatternCache::GetOrInsertImpl(
    const Extent& extent,
    std::uint64_t hash_key,
    std::uint64_t initial_delta_if_new,
    std::optional<std::uint64_t> topology_id_if_new,
    bool* was_newly_created) {
    auto& bucket = index_[hash_key];
    for (std::size_t idx : bucket) {
        // Hash equality is only ever an accelerator: every candidate
        // in the bucket is confirmed via full ExtentAlgebra::Equals
        // before being treated as the same record. Two unequal
        // extents that happen to share hash_key remain distinct.
        if (ExtentAlgebra::Equals(records_[idx].extent, extent)) {
            if (was_newly_created) *was_newly_created = false;
            return records_[idx];
        }
    }
    records_.push_back(Record{extent, initial_delta_if_new, {}, topology_id_if_new});
    const std::size_t new_idx = records_.size() - 1;
    bucket.push_back(new_idx);
    if (was_newly_created) *was_newly_created = true;
    return records_[new_idx];
}

PatternCache::Record& PatternCache::GetOrInsert(
    const Extent& extent,
    std::uint64_t initial_delta_if_new,
    std::optional<std::uint64_t> topology_id_if_new,
    bool* was_newly_created) {
    return GetOrInsertImpl(extent, ExtentAlgebra::Hash(extent), initial_delta_if_new,
                            topology_id_if_new, was_newly_created);
}

PatternCache::Record& PatternCache::GetOrInsertWithExplicitHashForTesting(
    const Extent& extent,
    std::uint64_t forced_hash,
    std::uint64_t initial_delta_if_new,
    std::optional<std::uint64_t> topology_id_if_new,
    bool* was_newly_created) {
    return GetOrInsertImpl(extent, forced_hash, initial_delta_if_new,
                            topology_id_if_new, was_newly_created);
}

PatternCache::Record* PatternCache::Find(const Extent& extent) {
    auto it = index_.find(ExtentAlgebra::Hash(extent));
    if (it == index_.end()) return nullptr;
    for (std::size_t idx : it->second) {
        if (ExtentAlgebra::Equals(records_[idx].extent, extent)) {
            return &records_[idx];
        }
    }
    return nullptr;
}

const PatternCache::Record* PatternCache::Find(const Extent& extent) const {
    return const_cast<PatternCache*>(this)->Find(extent);
}

std::vector<const PatternCache::Record*> PatternCache::RecordsInCanonicalOrder() const {
    std::vector<const Record*> result;
    result.reserve(records_.size());
    for (const auto& r : records_) result.push_back(&r);
    std::sort(result.begin(), result.end(), [](const Record* a, const Record* b) {
        // Deterministic, independent of unordered_map bucket layout:
        // ordered by each record's own canonical serialization, which
        // is a total order (the identity rule).
        return ExtentAlgebra::Serialize(a->extent) < ExtentAlgebra::Serialize(b->extent);
    });
    return result;
}

void AddChildWithSubsumption(std::vector<Extent>& children, const Extent& new_child) {
    // Phase 1: is new_child redundant — subset-or-equal of ANY existing
    // child? If so, new_child contributes nothing; `children` is left
    // completely untouched (the specification's short-circuit "no need
    // to add child" rule).
    for (const Extent& existing : children) {
        const auto cmp = ExtentAlgebra::Compare(new_child, existing);
        if (cmp == ExtentAlgebra::CompareResult::Equal ||
            cmp == ExtentAlgebra::CompareResult::StrictSubset) {
            return;
        }
    }

    // Phase 2: new_child survives redundancy checking. Remove every
    // existing child that new_child strictly subsumes, keep every
    // child incomparable to it, then add new_child.
    std::vector<Extent> survivors;
    survivors.reserve(children.size());
    for (const Extent& existing : children) {
        const auto cmp = ExtentAlgebra::Compare(new_child, existing);
        if (cmp == ExtentAlgebra::CompareResult::StrictSuperset) {
            continue;  // existing is now redundant, drop it
        }
        // Phase 1 already ruled out Equal/StrictSubset for every
        // existing child, so only StrictSuperset or Incomparable can
        // occur here.
        survivors.push_back(existing);
    }
    survivors.push_back(new_child);
    children = std::move(survivors);
}

}  // namespace stablegraph::core
