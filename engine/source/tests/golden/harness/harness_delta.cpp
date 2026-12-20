// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
#include <array>
#include <functional>
// Level 3 diagnostic harness (analysis only; not part of the enumeration backend).
// Drives the engine's SearchDriver + DeltaInterestMeasure with a
// mock enumerator that reports a fixed list of "item" extents and never
// cuts branches, then compares the final live set with a brute-force
// computation of the published definition:
//   closed extents = full universe + all intersections of item tidsets;
//   Delta(E) = |E| - max{|C| : C closed, C strictly inside E}  (bottom = empty set);
//   expected result = { E closed : Delta(E) >= theta }.
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <map>
#include <random>
#include <set>
#include <vector>

#include "stablegraph/core/enumerator.hpp"
#include "stablegraph/core/extent_algebra.hpp"
#include "stablegraph/core/pattern_cache.hpp"
#include "stablegraph/core/pruning.hpp"
#include "stablegraph/core/search_driver.hpp"
#include "stablegraph/delta_measure/delta_measure.hpp"

using namespace stablegraph::core;
using Mask = std::uint32_t;

class ListEnumerator : public IEnumerator {
public:
    ListEnumerator(std::uint64_t n, std::vector<Mask> items) : n_(n), items_(std::move(items)) {}
    void Init() override { i_ = 0; }
    PatternReport Next(UsageDecision) override {
        PatternReport r;
        if (i_ >= items_.size()) { r.end_of_stream = true; return r; }
        std::vector<std::uint64_t> m;
        for (std::uint64_t b = 0; b < n_; ++b) if (items_[i_] >> b & 1u) m.push_back(b);
        r.extent = Extent::FromMembers(n_, m);
        r.handle = PatternHandle(i_++);
        return r;
    }
    void Materialize(const PatternHandle&) override {}
    void Close() override {}
    bool SupportsBranchRejection() const override { return true; }
private:
    std::uint64_t n_; std::vector<Mask> items_; std::size_t i_ = 0;
};

static Mask ToMask(const Extent& e) {
    Mask m = 0; for (auto id : e.Members()) m |= (1u << id); return m;
}

static std::map<Mask, std::uint64_t> RunTrackA(std::uint64_t n, const std::vector<Mask>& items,
                                               std::uint64_t theta, AdaptiveThresholdPolicy* ap,
                                               std::uint64_t* final_thld = nullptr) {
    PatternCache cache;
    ListEnumerator en(n, items);
    stablegraph::delta_measure::DeltaInterestMeasure dm;
    SearchDriver drv(cache, en, dm, n, theta, ap);
    drv.Run();
    std::map<Mask, std::uint64_t> out;
    for (auto* r : drv.LiveRecordsSnapshot()) out[ToMask(r->extent)] = r->delta;
    if (final_thld) *final_thld = drv.CurrentHardThreshold();
    return out;
}

static std::map<Mask, std::uint64_t> BruteForce(std::uint64_t n, const std::vector<Mask>& items,
                                                std::uint64_t theta) {
    const Mask full = (n == 32) ? 0xFFFFFFFFu : ((1u << n) - 1u);
    std::set<Mask> closed{full};
    for (Mask it : items) {  // closure under intersection
        std::set<Mask> add;
        for (Mask c : closed) add.insert(c & it);
        closed.insert(add.begin(), add.end());
    }
    std::map<Mask, std::uint64_t> out;
    for (Mask e : closed) {
        if (e == 0) continue;
        std::uint64_t best = 0;  // bottom = empty set
        for (Mask c : closed)
            if (c != e && (c & e) == c) best = std::max<std::uint64_t>(best, __builtin_popcount(c));
        std::uint64_t d = __builtin_popcount(e) - best;
        if (d >= theta) out[e] = d;
    }
    return out;
}

int main() {
    std::mt19937 rng(20260921);
    int trials = 0, mismatch = 0, order_mismatch = 0;
    for (int t = 0; t < 3000; ++t) {
        const std::uint64_t n = 4 + rng() % 7;           // universe 4..10
        const int k = 1 + rng() % 8;                     // 1..8 items
        const std::uint64_t theta = 1 + rng() % 3;       // 1..3
        const double dens = 0.3 + (rng() % 5) * 0.1;
        std::vector<Mask> items;
        for (int i = 0; i < k; ++i) {
            Mask m = 0;
            for (std::uint64_t b = 0; b < n; ++b) if ((rng() % 1000) < dens * 1000) m |= (1u << b);
            items.push_back(m);
        }
        auto got = RunTrackA(n, items, theta, nullptr);
        auto exp = BruteForce(n, items, theta);
        ++trials;
        if (got != exp) {
            if (++mismatch <= 3) {
                std::printf("MISMATCH n=%llu theta=%llu items:", (unsigned long long)n, (unsigned long long)theta);
                for (Mask m : items) std::printf(" %x", m);
                std::printf("\n  trackA:"); for (auto& [m, d] : got) std::printf(" %x:%llu", m, (unsigned long long)d);
                std::printf("\n  brute :"); for (auto& [m, d] : exp) std::printf(" %x:%llu", m, (unsigned long long)d);
                std::printf("\n");
            }
        }
        std::vector<Mask> perm = items;
        std::shuffle(perm.begin(), perm.end(), rng);
        if (RunTrackA(n, perm, theta, nullptr) != got) ++order_mismatch;
    }
    std::printf("fixed-threshold trials=%d  mismatches_vs_published_definition=%d  order_dependent_cases=%d\n",
                trials, mismatch, order_mismatch);

    // L2-1 probe: adaptive raising. After Run(), are there live records below the final threshold?
    int raise_runs = 0, stale_after_raise = 0;
    for (int t = 0; t < 3000; ++t) {
        const std::uint64_t n = 6 + rng() % 5;
        const int k = 3 + rng() % 6;
        std::vector<Mask> items;
        for (int i = 0; i < k; ++i) { Mask m = 0; for (std::uint64_t b = 0; b < n; ++b) if (rng() & 1) m |= (1u << b); items.push_back(m); }
        AdaptiveThresholdPolicy ap(1, 2);
        std::uint64_t thld = 0;
        std::map<Mask, std::uint64_t> got;
        try { got = RunTrackA(n, items, 1, &ap, &thld); } catch (const AdaptiveThresholdTieUnresolvedError&) { continue; }
        if (thld > 1) {
            ++raise_runs;
            for (auto& [m, d] : got) if (d < thld) { ++stale_after_raise; break; }
        }
    }
    std::printf("adaptive runs where threshold rose=%d  runs ending with live records below final threshold=%d\n",
                raise_runs, stale_after_raise);
    return (mismatch == 0 && order_mismatch == 0) ? 0 : 1;
}
