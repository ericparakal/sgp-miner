// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// the backend / measure seam. Default selection reproduces the reference results, the selection is recorded, and an
// unsupported value is rejected wherever the engine is constructed.
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include "sgpminer/fca.hpp"
using namespace sgpminer;
namespace {
int g_fail = 0, g_pass = 0;
void Check(bool ok, const char* what) { if (ok) ++g_pass; else { ++g_fail; std::printf("FAIL: %s\n", what); } }
bool Throws(void (*f)(const std::vector<LabeledGraph>&), const std::vector<LabeledGraph>& g) {
    try { f(g); } catch (const Error&) { return true; } return false;
}
}  // namespace

int main(int argc, char** argv) {
    const auto chem = ReadGraphFile(argv[1]);
    const std::string dir = argc > 2 ? argv[2] : std::string("/tmp");

    Config defaults;
    defaults.objects = 120;
    Check(defaults.backend == EnumerationBackend::kTrackA && defaults.measure == InterestMeasure::kDeltaStability,
          "the reference components are the defaults");
    Check(std::string(Name(EnumerationBackend::kTrackA)) == "track_a" &&
          std::string(Name(InterestMeasure::kDeltaStability)) == "delta_stability", "component names are stable identifiers");

    Config explicit_selection = defaults;
    explicit_selection.backend = EnumerationBackend::kTrackA;
    explicit_selection.measure = InterestMeasure::kDeltaStability;
    const Result a = Mine(chem, defaults), b = Mine(chem, explicit_selection);
    bool same = a.patterns.size() == b.patterns.size() && a.arcs.size() == b.arcs.size();
    for (std::size_t i = 0; same && i < a.patterns.size(); ++i)
        same = a.patterns[i].extent == b.patterns[i].extent && a.patterns[i].delta == b.patterns[i].delta;
    Check(same, "selecting the defaults explicitly gives identical results");
    Check(a.record.config.backend == EnumerationBackend::kTrackA && a.record.config.measure == InterestMeasure::kDeltaStability,
          "the selection is recorded in the run record");

    // The selection is carried in the interchange file and validated on load.
    const std::string path = dir + "/interchange_seam.json";
    SaveResult(a, chem, path);
    std::ifstream in(path);
    std::ostringstream ss;
    ss << in.rdbuf();
    const std::string text = ss.str();
    Check(text.find("\"backend\":\"track_a\"") != std::string::npos && text.find("\"measure\":\"delta_stability\"") != std::string::npos,
          "the interchange file records the backend and measure");
    Check(LoadResult(path).result.record.config.backend == EnumerationBackend::kTrackA,
          "the loaded result carries the recorded backend");

    // An unsupported value is rejected at every place the engine is constructed.
    Config bad_backend = defaults, bad_measure = defaults;
    bad_backend.backend = static_cast<EnumerationBackend>(99);
    bad_measure.measure = static_cast<InterestMeasure>(99);
    auto rejects = [&](const Config& c, const char* what) {
        bool mine_rejects = false, enumerate_rejects = false;
        try { Mine(chem, c); } catch (const Error&) { mine_rejects = true; }
        try { EnumerateFrequent(chem, c); } catch (const Error&) { enumerate_rejects = true; }
        Check(mine_rejects && enumerate_rejects, what);
    };
    rejects(bad_backend, "an unsupported enumeration backend is rejected by Mine and EnumerateFrequent");
    rejects(bad_measure, "an unsupported interest measure is rejected by Mine and EnumerateFrequent");

    std::printf("interchange_seam: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
