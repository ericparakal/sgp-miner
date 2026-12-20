// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Internal helpers shared by the SGP-Miner library sources (not part of the public API).
#ifndef SGPMINER_INTERNAL_HPP_
#define SGPMINER_INTERNAL_HPP_
#include <cstdint>
#include <vector>
#include "sgpminer/sgpminer.hpp"
namespace sgpminer::detail {
// The graph in the dataset-independent SGP1 canonical numbering (labels ranked by text, engine canonicalizer), written
// back with label texts. If position_to_input is given, it receives the input vertex for each canonical position.
LabeledGraph CanonicalLabeled(const LabeledGraph& g, std::vector<std::uint32_t>* position_to_input = nullptr);
// the internal graph order for a run: object-universe members in ascending input order, then the rest.
// For a prefix (first-N objects) universe this is the identity permutation, so results are unchanged.
struct UniversePlan {
    std::vector<std::uint64_t> order;      // internal index -> input index
    std::vector<std::uint64_t> universe;   // object universe as input indices, ascending
    std::uint64_t objects = 0;             // = universe.size()
};
UniversePlan PlanUniverse(const Config& config, std::size_t input_graphs);

}  // namespace sgpminer::detail
#endif
