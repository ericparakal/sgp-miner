// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — PatternCache.
//
// Implementation of the PatternCache contract.
// Written from the PatternCache
// specification (extent-level coalescing
// of candidates).
//
// PatternCache is a domain-neutral, SearchDriver-side bookkeeping
// structure. It performs EXTENT-LEVEL coalescing only:
//
//   - Two candidates with an extent-equal Extent (same membership
//     under the same universe) coalesce to ONE scientific record.
//   - PatternCache owns NO topology, and NO Enumerator/frontier state.
//     It never decides whether an enumeration search-tree node should be
//     expanded, rejected, or suppressed — that remains entirely
//     outside PatternCache's authority; the Enumerator
// frontier is a wholly separate structure the enumeration backend owns.
//   - Two DIFFERENT (non-isomorphic) topologies that happen to share
//     an Extent still coalesce to one PatternCache record — this is
//     correct and required by the specification — but nothing
//     about that coalescing may ever be read as "these two topologies
//     are the same" or as license to drop one of them from wherever
// the enumeration backend's own frontier tracks them.
//
// Scientific identity of a record is the Extent's own canonical
// content (full membership under a fixed universe), never a hash and
// never any PatternHandle-like metadata. A hash is used only as a
// lookup accelerator; every lookup confirms full ExtentAlgebra::Equals
// before treating two records as identical — a hash collision between
// unequal extents must never merge their records.

#ifndef STABLEGRAPH_CORE_PATTERN_CACHE_HPP_
#define STABLEGRAPH_CORE_PATTERN_CACHE_HPP_

#include <cstdint>
#include <deque>
#include <optional>
#include <unordered_map>
#include <vector>

#include "stablegraph/core/extent.hpp"

namespace stablegraph::core {

class PatternCache {
public:
    // One scientific bookkeeping record for one distinct Extent.
    //
    // `delta` and `children` are exactly the Δ-measure
    // bookkeeping fields (see delta_measure.hpp for the mechanisms
    // that populate them) — PatternCache itself does not compute Δ;
    // it only stores it, alongside the Extent it belongs to.
    //
    // `representative_topology_id` is an OPTIONAL, NON-AUTHORITATIVE
    // opaque marker (e.g. for later export/debugging once the enumeration backend
    // exists) — PatternCache never uses it for equality, lookup, or
    // any scientific decision, and it is not a registry of "every
    // topology that maps to this extent" (PatternCache deliberately
    // keeps no such list — see the header comment above).
    struct Record {
        Extent extent;
        std::uint64_t delta = 0;
        std::vector<Extent> children;
        std::optional<std::uint64_t> representative_topology_id;
    };

    PatternCache() = default;
    PatternCache(const PatternCache&) = delete;
    PatternCache& operator=(const PatternCache&) = delete;

    // Looks up a record with an extent-equal Extent (ExtentAlgebra
    // hash-accelerated lookup, ALWAYS confirmed by full
    // ExtentAlgebra::Equals before two records are treated as the
    // same — a hash collision between unequal extents never merges
    // records). If found, returns the existing record UNCHANGED
    // (initial_delta_if_new and topology_id_if_new are ignored — a
    // second insertion of an already-known extent never overwrites
    // existing Δ-bookkeeping; callers that need to update an existing
    // record's delta/children do so explicitly via the reference
    // returned here). If not found, creates a new record with the
    // given initial delta and (optional) topology id, inserts it, and
    // returns it.
    //
    // `was_newly_created`, if non-null, is set to true iff this call
    // created a new record (false if an existing record was found) —
    // exposed explicitly, rather than left for a caller to infer
    // heuristically (e.g. from an empty children list or a delta
    // value), since either of those can coincidentally match on an
    // already-existing record too.
    Record& GetOrInsert(const Extent& extent,
                         std::uint64_t initial_delta_if_new,
                         std::optional<std::uint64_t> topology_id_if_new = std::nullopt,
                         bool* was_newly_created = nullptr);

    // Testing-only seam: identical semantics to GetOrInsert, but uses
    // an explicitly-provided hash bucket key instead of computing
    // ExtentAlgebra::Hash(extent) — lets a test deliberately force two
    // UNEQUAL Extents into the same bucket, to verify the collision-
    // resolution path (full-equality disambiguation) independent of
    // FNV-1a's actual behavior on any particular input. Not part of
    // the scientific contract.
    Record& GetOrInsertWithExplicitHashForTesting(
        const Extent& extent,
        std::uint64_t forced_hash,
        std::uint64_t initial_delta_if_new,
        std::optional<std::uint64_t> topology_id_if_new = std::nullopt,
        bool* was_newly_created = nullptr);

    // Returns a pointer to the record for `extent` if one exists
    // (extent-equal, universe-compatible), else nullptr. Never creates.
    Record* Find(const Extent& extent);
    const Record* Find(const Extent& extent) const;

    std::size_t Size() const noexcept { return records_.size(); }

    // Deterministic export: records in ascending canonical-
    // serialization order (ExtentAlgebra::Serialize), NEVER in
    // unordered-container bucket/iteration order, which is not
    // guaranteed stable across implementations or runs.
    std::vector<const Record*> RecordsInCanonicalOrder() const;

private:
    Record& GetOrInsertImpl(const Extent& extent,
                             std::uint64_t hash_key,
                             std::uint64_t initial_delta_if_new,
                             std::optional<std::uint64_t> topology_id_if_new,
                             bool* was_newly_created);

    // Stable storage: std::deque never invalidates references to
    // existing elements on push_back, unlike std::vector, which is
    // required here since callers hold Record& across further
    // PatternCache operations (Mechanism 1/2 processing).
    std::deque<Record> records_;

    // hash -> indices into records_ sharing that hash bucket (for
    // collision disambiguation via full equality).
    std::unordered_map<std::uint64_t, std::vector<std::size_t>> index_;
};

// Adds `new_child` to `children` under the subsumption
// discipline of the specification (the antichain rule
// below, decided by extent comparison
// only:
// subset, equal, superset or
// incomparable). This function is written from that
// specification.
//
// `children` is maintained as an ANTICHAIN of Extents under the subset
// partial order: no two children in the list are ever related by
// subset-or-equal to each other.
//
//   - If new_child is a subset-or-equal of any existing child already
//     in `children`, new_child is redundant (already covered) and is
//     NOT added. `children` is left unchanged.
//   - If new_child is a strict superset of any existing child, that
//     existing child is now redundant and is removed. Multiple
//     existing children can be subsumed by one new, larger child.
//   - Children incomparable to new_child (neither subset nor superset)
//     are left untouched.
//   - If new_child was not discarded, it is added to `children` after
//     any subsumed children have been removed.
//
// Internal list ORDER is not scientifically significant (Mechanism 1
// and Mechanism 2, delta_measure.hpp, depend only on antichain
// MEMBERSHIP via existential/commutative operations over the list,
// never on its order) — this function appends survivors in a fixed,
// deterministic convention; insertion position is not
// part of the scientific contract, and it is not
// relied upon.
//
// Associated topology/witness metadata never participates in this
// relation — subsumption is decided purely by Extent content, as the
// specification states.
void AddChildWithSubsumption(std::vector<Extent>& children, const Extent& new_child);

}  // namespace stablegraph::core

#endif  // STABLEGRAPH_CORE_PATTERN_CACHE_HPP_
