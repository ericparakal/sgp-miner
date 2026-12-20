// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — Enumerator port.
//
// Minimal fixed interface. This file defines the
// PORT (contract) SearchDriver depends on — it contains no production
// backend implementation. A mock implementation for testing
// lives in tests/, not here.
//
// SearchDriver must never inspect graph topology, PatternHandle
// content, or any Enumerator-specific detail through this interface —
// only PatternReport::extent and the port methods below are used.

#ifndef STABLEGRAPH_CORE_ENUMERATOR_HPP_
#define STABLEGRAPH_CORE_ENUMERATOR_HPP_

#include <stdexcept>
#include <string>

#include "stablegraph/core/extent.hpp"
#include "stablegraph/core/pattern_handle.hpp"

namespace stablegraph::core {

// The decision SearchDriver communicates back to the Enumerator on the
// NEXT Next() call, per the decision-timing rule:
// computed after the current step's work completes, applied to the
// following Next() call — never the same call.
enum class UsageDecision { Expand, Reject };

// One report from Enumerator::Next(). `handle` is an opaque witness
// (never inspected by SearchDriver); `extent` is the only scientific
// content SearchDriver reads. `end_of_stream` true means the frontier
// is empty — no other field is meaningful in
// that case.
struct PatternReport {
    bool end_of_stream = false;
    Extent extent = Extent::CreateEmpty(0);
    PatternHandle handle{0};
};

// Thrown by an Enumerator implementation to signal a typed failure.
// SearchDriver must propagate this and fail closed — never treat a
// partial run as a valid result.
class EnumeratorError : public std::runtime_error {
public:
    explicit EnumeratorError(const std::string& what) : std::runtime_error(what) {}
};

// The fixed Enumerator port. The production implementation lives in
// backends/track_a/; only the interface shape is
// fixed here: Init/Next/Materialize/Close/SupportsBranchRejection.
class IEnumerator {
public:
    virtual ~IEnumerator() = default;

    // Backend-specific setup. SearchDriver calls this once before the
    // projection loop begins; this scaffolding does not
    // prescribe backend-specific parameters beyond the interface shape.
    virtual void Init() = 0;

    // Returns the next PatternReport, given the usageDecision computed
    // from the PREVIOUS report (per the decision-timing rule).
    // The very first call receives whatever value the caller passes;
    // SearchDriver's own first-call convention (Expand, as its
    // specification states) is SearchDriver's responsibility, not
    // this interface's.
    virtual PatternReport Next(UsageDecision last_usage_decision) = 0;

    // Materializes a full topology representation for `handle`, for
    // later export/debugging use only. SearchDriver
    // itself never calls this — domain-neutral throughout, per the
    // interface contract. Declared here only so a
    // concrete Enumerator (mock or production) satisfies the complete
    // port shape.
    virtual void Materialize(const PatternHandle& handle) = 0;

    virtual void Close() = 0;

    virtual bool SupportsBranchRejection() const = 0;
};

}  // namespace stablegraph::core

#endif  // STABLEGRAPH_CORE_ENUMERATOR_HPP_
