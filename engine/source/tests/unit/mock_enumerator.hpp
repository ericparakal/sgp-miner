// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — Mock Enumerator (TEST-ONLY infrastructure).
//
// Deliberately simple and transparent: a deterministic scripted list of
// PatternReports, played back in order, with logs of every Next() call
// and every usageDecision received, so tests can verify SearchDriver's
// projection-loop timing exactly. This is NOT a graph enumerator — no
// adjacency structures, no topology algorithm, no canonicalization.
// Building a "miniature graph enumerator" here would defeat the purpose
// of testing SearchDriver in isolation.

#ifndef STABLEGRAPH_TESTS_MOCK_ENUMERATOR_HPP_
#define STABLEGRAPH_TESTS_MOCK_ENUMERATOR_HPP_

#include <cstdint>
#include <optional>
#include <string>
#include <vector>

#include "stablegraph/core/enumerator.hpp"

namespace stablegraph::test_support {

using stablegraph::core::EnumeratorError;
using stablegraph::core::Extent;
using stablegraph::core::IEnumerator;
using stablegraph::core::PatternHandle;
using stablegraph::core::PatternReport;
using stablegraph::core::UsageDecision;

// One scripted step. If `throw_error` is set, Next() throws
// EnumeratorError with that message instead of returning a report —
// used for the required "Enumerator error fails closed" test.
struct ScriptedStep {
    Extent extent;
    std::uint64_t opaque_token;
    std::optional<std::string> throw_error;
};

class MockEnumerator : public IEnumerator {
public:
    explicit MockEnumerator(std::vector<ScriptedStep> script) : script_(std::move(script)) {}

    void Init() override {
        init_call_count_++;
    }

    PatternReport Next(UsageDecision last_usage_decision) override {
        next_call_count_++;
        usage_decisions_received_.push_back(last_usage_decision);

        if (cursor_ >= script_.size()) {
            PatternReport r;
            r.end_of_stream = true;
            return r;
        }

        const ScriptedStep& step = script_[cursor_];
        ++cursor_;

        if (step.throw_error.has_value()) {
            throw EnumeratorError(*step.throw_error);
        }

        PatternReport r;
        r.end_of_stream = false;
        r.extent = step.extent;
        r.handle = PatternHandle(step.opaque_token);
        return r;
    }

    // SearchDriver itself never calls this (domain-neutral, per the interface
    // contract) — implemented trivially
    // only to satisfy the complete port shape.
    void Materialize(const PatternHandle& /*handle*/) override {
        materialize_call_count_++;
    }

    void Close() override {
        close_call_count_++;
    }

    bool SupportsBranchRejection() const override { return supports_branch_rejection_; }
    void SetSupportsBranchRejection(bool v) { supports_branch_rejection_ = v; }

    // --- Test-inspection accessors (mock-only, not part of IEnumerator) ---
    int InitCallCount() const noexcept { return init_call_count_; }
    int NextCallCount() const noexcept { return next_call_count_; }
    int CloseCallCount() const noexcept { return close_call_count_; }
    int MaterializeCallCount() const noexcept { return materialize_call_count_; }
    const std::vector<UsageDecision>& UsageDecisionsReceived() const noexcept { return usage_decisions_received_; }

private:
    std::vector<ScriptedStep> script_;
    std::size_t cursor_ = 0;
    int init_call_count_ = 0;
    int next_call_count_ = 0;
    int close_call_count_ = 0;
    int materialize_call_count_ = 0;
    bool supports_branch_rejection_ = false;
    std::vector<UsageDecision> usage_decisions_received_;
};

}  // namespace stablegraph::test_support

#endif  // STABLEGRAPH_TESTS_MOCK_ENUMERATOR_HPP_
