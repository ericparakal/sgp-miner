// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — core module placeholder.
//
// Link-check placeholder. Contains no scientific code.
//
// This header exists solely to give the build graph a real compilation
// unit to link, so that the configure/build/test cycle can be
// verified end to end independently of the scientific components.
//
// The core components are implemented in their own headers:
//   - Extent / ExtentAlgebra — extent.hpp / extent_algebra.hpp
//   - PatternHandle — pattern_handle.hpp (minimal)
//   - PatternCache — pattern_cache.hpp
//   - DeltaMeasure / InterestMeasure — measures/delta_measure/delta_measure.hpp
//   - HardThresholdPruner / AdaptiveThresholdPolicy
//     — pruning.hpp (an equal-Δ tie at the pattern cap fails closed under the scientific tie rule)
//   - SearchDriver — search_driver.hpp
//   - Enumerator interface — enumerator.hpp; the production enumerator is in backends/track_a/
//   - the enumeration backend's canonicalizer, canonical-parent rule and accumulation — backends/track_a/
//
// None of these components is implemented in this file.
// Do not add scientific behaviour here.

namespace stablegraph::core {

// A trivial, non-scientific function whose only purpose is to prove the
// core library compiles and links as part of the build/test check.
inline int stage0_placeholder_marker() {
    return 0;
}

}  // namespace stablegraph::core
