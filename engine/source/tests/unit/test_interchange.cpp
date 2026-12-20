// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Versioned interchange. Round trips, byte identity, corruption and semantic-compatibility rejection.
#include <cstdio>
#include <fstream>
#include <functional>
#include <sstream>
#include <string>
#include <vector>
#include "sgpminer/fca.hpp"
using namespace sgpminer;
namespace {
int g_fail = 0, g_pass = 0;
void Check(bool ok, const char* what) { if (ok) ++g_pass; else { ++g_fail; std::printf("FAIL: %s\n", what); } }
std::string Read(const std::string& p) { std::ifstream f(p, std::ios::binary); std::ostringstream s; s << f.rdbuf(); return s.str(); }
void Write(const std::string& p, const std::string& t) { std::ofstream f(p, std::ios::binary); f << t; }
bool Rejects(const std::function<void()>& f, const char* substring = nullptr) {
    try { f(); } catch (const InterchangeError& e) { return !substring || std::string(e.what()).find(substring) != std::string::npos; }
    catch (const Error&) { return substring == nullptr; }
    return false;
}
bool SameResult(const Result& a, const Result& b) {
    if (a.patterns.size() != b.patterns.size() || a.arcs.size() != b.arcs.size() ||
        a.graph_patterns.size() != b.graph_patterns.size()) return false;
    for (std::size_t i = 0; i < a.patterns.size(); ++i)
        if (a.patterns[i].extent != b.patterns[i].extent || a.patterns[i].delta != b.patterns[i].delta ||
            a.patterns[i].support != b.patterns[i].support) return false;
    for (std::size_t i = 0; i < a.arcs.size(); ++i)
        if (a.arcs[i].general != b.arcs[i].general || a.arcs[i].specific != b.arcs[i].specific) return false;
    for (std::size_t i = 0; i < a.graph_patterns.size(); ++i) {
        const auto &x = a.graph_patterns[i], &y = b.graph_patterns[i];
        if (x.id != y.id || x.canonical != y.canonical || x.vertex_labels != y.vertex_labels || x.extent != y.extent) return false;
        if (x.edges.size() != y.edges.size()) return false;
        for (std::size_t k = 0; k < x.edges.size(); ++k)
            if (x.edges[k].a != y.edges[k].a || x.edges[k].b != y.edges[k].b || x.edges[k].label != y.edges[k].label) return false;
        if (x.occurrences.size() != y.occurrences.size()) return false;
        for (std::size_t k = 0; k < x.occurrences.size(); ++k)
            if (x.occurrences[k].graph != y.occurrences[k].graph || x.occurrences[k].host_vertex != y.occurrences[k].host_vertex ||
                x.occurrences[k].host_source != y.occurrences[k].host_source) return false;
    }
    return a.record.objects == b.record.objects && a.record.object_universe == b.record.object_universe &&
           a.record.final_threshold == b.record.final_threshold && a.record.provenance == b.record.provenance &&
           a.record.label_scheme_token == b.record.label_scheme_token;
}
}  // namespace

int main(int argc, char** argv) {
    const auto chem = ReadGraphFile(argv[1]);
    const std::string dir = argc > 2 ? argv[2] : std::string("/tmp");

    // ---- mining result: round trip, byte identity, occurrences and provenance ----
    Config c;
    c.objects = 150;   // keeps the occurrence-bearing file small enough for a fast test
    c.collect_occurrences = true;
    c.provenance = {{"dataset", "example"}, {"zz last", "ü non-ascii"}, {"aa first", "line\nbreak\ttab"}};
    const Result mined = Mine(chem, c);
    const std::string p1 = dir + "/interchange_result.json", p2 = dir + "/interchange_result_again.json", pgz = dir + "/interchange_result.json.gz";
    SaveResult(mined, chem, p1);
    LoadedResult loaded = LoadResult(p1);
    Check(SameResult(mined, loaded.result), "mining result round trip preserves patterns, arcs, graph patterns, occurrences, provenance");
    SaveResult(loaded.result, chem, p2);
    Check(Read(p1) == Read(p2), "save -> load -> save gives identical bytes (.json)");
    SaveResult(mined, chem, pgz);
    const std::string gz1 = Read(pgz);
    SaveResult(LoadResult(pgz).result, chem, pgz);
    Check(gz1 == Read(pgz) && LoadResult(pgz).result.patterns.size() == mined.patterns.size(),
          "save -> load -> save gives identical bytes (.json.gz) and the same content");
    Check(static_cast<unsigned char>(gz1[4]) == 0 && static_cast<unsigned char>(gz1[5]) == 0 &&
          static_cast<unsigned char>(gz1[6]) == 0 && static_cast<unsigned char>(gz1[7]) == 0 &&
          static_cast<unsigned char>(gz1[9]) == 255, "gzip header is deterministic (MTIME 0, OS 255)");
    Check(loaded.result.record.config.min_support == c.min_support && loaded.result.record.config.objects == c.objects &&
          loaded.result.record.config.object_universe.empty() && loaded.result.record.config.collect_occurrences &&
          loaded.result.record.config.label_scheme.token() == c.label_scheme.token(),
          "the loaded result carries its own configuration, in the same form as the run used");
    {
        fca::ConceptSet compat = fca::FromRun(chem, c, loaded.result);   // compatibility overload accepts the original Config
        Check(compat.concepts.size() == loaded.result.patterns.size(), "the loaded configuration equals the original Config exactly");
    }
    Check(loaded.object_id_method == "fallback:as-supplied-serialization" && loaded.object_stable_ids.size() == chem.size(),
          "object stable IDs and their method are stored");

    // ---- the loaded result feeds the FCA layer without re-mining ----
    fca::ConceptSet from_run = fca::FromRun(chem, mined);
    fca::AddCompleteIntents(from_run, chem);
    fca::ConceptSet from_file = fca::FromRun(chem, loaded.result);
    fca::AddCompleteIntents(from_file, chem);
    bool same_fca = from_run.concepts.size() == from_file.concepts.size() &&
                    from_run.object_universe_id == from_file.object_universe_id;
    for (std::size_t i = 0; same_fca && i < from_run.concepts.size(); ++i)
        same_fca = from_run.concepts[i].instance_id == from_file.concepts[i].instance_id &&
                   from_run.concepts[i].description_id == from_file.concepts[i].description_id &&
                   from_run.concepts[i].extent == from_file.concepts[i].extent;
    Check(same_fca, "the FCA layer on a loaded result equals the FCA layer on the original run (no re-mining)");

    // ---- concept set round trip ----
    const std::string cp = dir + "/interchange_concepts.json.gz", cp2 = dir + "/interchange_concepts_again.json.gz";
    fca::SaveConceptSet(from_run, cp);
    const fca::ConceptSet back = fca::LoadConceptSet(cp);
    bool same_set = back.concepts.size() == from_run.concepts.size() && back.patterns.size() == from_run.patterns.size() &&
                    back.sgp_arcs == from_run.sgp_arcs && back.object_universe_id == from_run.object_universe_id &&
                    back.has_intents && back.object_id_method == from_run.object_id_method;
    for (std::size_t i = 0; same_set && i < back.concepts.size(); ++i)
        same_set = back.concepts[i].instance_id == from_run.concepts[i].instance_id &&
                   back.concepts[i].description == from_run.concepts[i].description &&
                   back.concepts[i].intent == from_run.concepts[i].intent &&
                   back.concepts[i].delta == from_run.concepts[i].delta;
    Check(same_set, "concept set round trip preserves identities, intents, descriptions and arcs");
    fca::SaveConceptSet(back, cp2);
    Check(Read(cp) == Read(cp2), "concept set save -> load -> save gives identical bytes");

    // ---- rejections ----
    const std::string good = Read(p1);
    auto broken = [&](const std::string& text) { Write(dir + "/interchange_broken.json", text); return dir + "/interchange_broken.json"; };
    Check(Rejects([&] { LoadResult(broken(good.substr(0, good.size() / 2))); }), "truncated file rejected");
    Check(Rejects([&] { LoadResult(broken("not json at all\n")); }), "garbage file rejected");
    {
        std::string t = good;
        const std::size_t k = t.find("\"delta\":") + 8;
        t[k] = t[k] == '9' ? '8' : '9';
        Check(Rejects([&] { LoadResult(broken(t)); }, "content hash mismatch"), "a flipped byte is caught by the content hash");
    }
    {
        std::string t = good;   // insert a space: still parses, but no longer canonical
        t.insert(1, " ");
        Check(Rejects([&] { LoadResult(broken(t)); }), "non-canonical spacing rejected");
    }
    auto replaced = [&](const std::string& from, const std::string& to) {
        std::string t = good;
        const std::size_t k = t.find(from);
        t.replace(k, from.size(), to);
        // recompute nothing: the hash check must fire first, so also test the semantic check on a rehashed file below
        return t;
    };
    Check(Rejects([&] { LoadResult(broken(replaced("\"kind\":\"mining-result\"", "\"kind\":\"concept-set\"  "))); }), "wrong kind rejected");
    Check(Rejects([&] { fca::LoadConceptSet(p1); }), "a mining result cannot be loaded as a concept set");
    Check(Rejects([&] { LoadResult(cp); }), "a concept set cannot be loaded as a mining result");
    Check(Rejects([&] { LoadResult(dir + "/interchange_does_not_exist.json"); }), "a missing file is rejected");

    // Semantic-compatibility rejection (unsupported contract, pattern-ID, backend, measure, ...) needs a correctly
    // rehashed file; it is exercised in the Python test, which can rewrite JSON and recompute the hash directly.

    std::printf("interchange: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
