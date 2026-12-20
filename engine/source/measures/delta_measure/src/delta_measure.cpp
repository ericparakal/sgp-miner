// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see delta_measure.hpp for the contract this implements.
// Written from the Δ-measure specification.

#include "stablegraph/delta_measure/delta_measure.hpp"

#include <algorithm>

#include "stablegraph/core/extent_algebra.hpp"

namespace stablegraph::delta_measure {

using stablegraph::core::ExtentAlgebra;

PreimageResult ProcessPreimage(PatternCache& cache,
                                PatternCache::Record& parent,
                                const Extent& g,
                                std::uint64_t threshold) {
    PreimageResult result;

    // --- Snapshot FIRST, before Mechanism 1 mutates parent.children. ---
    // This is the ordering requirement: Mechanism 2's sibling
    // list is the parent's PRE-EXISTING children, never including
    // whatever this same call is about to append for `g`.
    const std::vector<Extent> pre_existing_siblings = parent.children;

    // --- Mechanism 1: existing pattern `parent` vs newly reported G. ---
    const Extent r = ExtentAlgebra::Intersect(parent.extent, g);
    const std::uint64_t parent_card = ExtentAlgebra::Cardinality(parent.extent);
    const std::uint64_t r_card = ExtentAlgebra::Cardinality(r);
    // r is Intersect(parent.extent, g), hence always a subset of
    // parent.extent (ExtentAlgebra::Intersect's own postcondition), so
    // parent_card >= r_card always — this subtraction never underflows.
    const std::uint64_t ext_diff_1 = parent_card - r_card;

    result.ext_diff_1 = ext_diff_1;
    result.ext_diff_1_was_zero = (ext_diff_1 == 0);

    if (ext_diff_1 == 0) {
        // G did not refine `parent` at all. By definition:
        // Delta(parent) is NOT changed, and no extra diagnostic
        // bookkeeping (GraphCount/MinGraphSupport) is invented here,
        // by design. Mechanism 2 is never
        // attempted in this case.
        return result;
    }

    // ext_diff_1 > 0: Mechanism 1 unconditionally updates `parent`,
    // REGARDLESS of whether the resulting candidate B is ever admitted
    // by Mechanism 2 below. Uses the antichain/subsumption
    // discipline (AddChildWithSubsumption, the addChild
    // semantics of the specification)
    // rather than an unconditional raw append.
    stablegraph::core::AddChildWithSubsumption(parent.children, r);
    parent.delta = std::min(parent.delta, ext_diff_1);

    result.candidate_attempted = true;

    // --- Mechanism 2: candidate B = r, checked against the PRE-EXISTING
    // sibling snapshot taken above (never against parent.children as it
    // stands now, which already includes this call's own r). ---
    const std::uint64_t b_card = r_card;  // B.extent == r
    std::uint64_t delta_b = b_card;       // Initialize: Delta(B) = |B.extent|

    std::vector<Extent> accepted_children_for_b;
    accepted_children_for_b.reserve(pre_existing_siblings.size());

    bool rejected = false;
    for (const Extent& sibling : pre_existing_siblings) {
        const Extent r2 = ExtentAlgebra::Intersect(sibling, g);
        const std::uint64_t r2_card = ExtentAlgebra::Cardinality(r2);
        // r2 = Intersect(sibling, g). PROVEN invariant, not merely
        // assumed: sibling is itself always a subset of parent.extent
        // (every entry in parent.children was constructed as an
        // intersection of parent.extent with some earlier G'), so
        // r2 = sibling ∩ g ⊆ parent.extent ∩ g = r = B.extent — hence
        // r2_card <= b_card always holds, and the subtraction below
        // never underflows. The guard is kept anyway as a fail-closed
        // invariant check (defense in depth), not because underflow is
        // believed possible.
        const std::uint64_t ext_diff_2 = (r2_card <= b_card) ? (b_card - r2_card) : 0;

        // Reject when ext_diff_2 < max(threshold, 1): ext_diff_2 == 0
        // means B is contained in a prior sibling's extent, so B is not
        // admitted by this route; this also applies at threshold 0.
        if (ext_diff_2 < threshold || ext_diff_2 == 0) {
            rejected = true;
            break;  // Reject B outright; nothing partial is retained.
        }
        // Same antichain/subsumption discipline applied to the
        // candidate's own accumulating children list, so a coalesced
        // b_record.children (below) is already a proper antichain by
        // construction, not merely a raw list of every r2 seen.
        stablegraph::core::AddChildWithSubsumption(accepted_children_for_b, r2);
        delta_b = std::min(delta_b, ext_diff_2);
    }

    if (rejected) {
        result.candidate_admitted = false;
        result.candidate_record = nullptr;
        return result;
    }

    // B survived every sibling check (including the vacuous case of no
    // prior siblings at all): admit it into the cache.
    bool was_newly_created = false;
    PatternCache::Record& b_record = cache.GetOrInsert(r, delta_b, std::nullopt, &was_newly_created);
    // If B's extent coalesced with an already-known equal-extent
    // record (the coalescing rule), GetOrInsert
    // returns the EXISTING record unchanged and reports
    // was_newly_created == false — per PatternCache's own contract, a
    // second insertion never silently overwrites existing
    // Δ-bookkeeping. b_record.children is therefore populated here
    // ONLY on a genuine first insertion (was_newly_created == true),
    // determined explicitly rather than guessed from incidental field
    // values, which could coincidentally match on an already-existing
    // record too: two different construction routes to the same
    // extent must not fight over whose sibling-derived children list
    // "wins" — the first admitted record's bookkeeping stands.
    if (was_newly_created) {
        b_record.children = accepted_children_for_b;
    }

    result.candidate_admitted = true;
    result.candidate_record = &b_record;
    return result;
}

stablegraph::core::InterestOutcome DeltaInterestMeasure::Process(
    PatternCache& cache,
    PatternCache::Record& parent,
    const Extent& reported_extent,
    std::uint64_t threshold) {
    PreimageResult r = ProcessPreimage(cache, parent, reported_extent, threshold);
    stablegraph::core::InterestOutcome outcome;
    outcome.no_op_match = r.ext_diff_1_was_zero;
    outcome.candidate_admitted = r.candidate_admitted;
    outcome.candidate_record = r.candidate_record;
    return outcome;
}

}  // namespace stablegraph::delta_measure
