// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Partial order of the final result.
// Written from the science definition (pattern-structure order = extent
// inclusion; the covering relation is its immediate part).
#pragma once
#include <cstddef>
#include <utility>
#include <vector>
#include "stablegraph/core/extent.hpp"
namespace stablegraph::core {
// Returns every pair (general, specific) of indices into `extents` such that
// extents[specific] is strictly contained in extents[general] and no other extent
// in the list lies strictly between them.
std::vector<std::pair<std::size_t, std::size_t>> ComputeCoveringRelation(const std::vector<Extent>& extents);
}  // namespace stablegraph::core
