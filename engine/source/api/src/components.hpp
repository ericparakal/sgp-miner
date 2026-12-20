// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Component seam: the factory that maps the public component enums to the engine components.
// Not installed. Adding a back-end means one enum value in the public header and one branch here.
#ifndef SGPMINER_COMPONENTS_HPP_
#define SGPMINER_COMPONENTS_HPP_

#include <cstdint>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "sgpminer/sgpminer.hpp"
#include "stablegraph/core/enumerator.hpp"
#include "stablegraph/core/interest_measure.hpp"

namespace sgpminer::detail {

// Everything the API needs from an enumeration back-end, in generic terms (no engine types leak through here).
class MiningBackend {
public:
    virtual ~MiningBackend() = default;
    // Loads the graphs in internal order; the first `support_universe_size` of them form the support view.
    virtual void Load(const std::vector<const LabeledGraph*>& graphs, const Config& config,
                      std::uint64_t support_universe_size) = 0;
    virtual stablegraph::core::IEnumerator& Enumerator() = 0;
    // The reported pattern's canonical graph with label tokens, in the engine's canonical vertex order.
    virtual LabeledGraph PatternGraph(std::uint64_t token) const = 0;
    // Occurrences of a reported pattern; `sgp_to_engine` maps SGP1 canonical positions to engine positions.
    // Host graphs are internal indices below `objects`.
    virtual std::vector<Occurrence> Occurrences(std::uint64_t token, const std::vector<std::uint32_t>& sgp_to_engine,
                                                std::uint64_t objects) const = 0;
    virtual std::map<std::string, double> Diagnostics() const = 0;   // run-scoped; no process-global state
};

// Validates the selected components (rejects unsupported values) without constructing anything.
void ValidateComponents(const Config& config);
std::unique_ptr<MiningBackend> MakeBackend(const Config& config);
std::unique_ptr<stablegraph::core::IInterestMeasure> MakeMeasure(const Config& config);

}  // namespace sgpminer::detail

#endif  // SGPMINER_COMPONENTS_HPP_
