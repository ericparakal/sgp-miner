// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// stablegraph_run — command-line front end of SGP-Miner. Uses only the public API (sgpminer/sgpminer.hpp).
//
// Options (generic defaults; dataset-specific settings live only in test/benchmark configurations):
//   --in FILE                 input graph file in t/v/e format (required)
//   --out FILE                result JSON (default: result.json)
//   --objects N               scientific universe size (default 0 = all input graphs)
//   --minsup N                minimum support (default 20)
//   --thld N                  Delta threshold, retain Delta >= thld (default 5)
//   --maxpat N                MaxPatternNumber for the adaptive threshold (default 10000)
//   --adjust 0|1              AdjustThreshold (default 1)
//   --single-vertex include|exclude   single-vertex patterns (default include = scientific)
//   --support-universe scientific|all (default scientific = objects 0..N-1)
//   --tie fail|evict-all      tie rule at the cap (default fail)
//   --stats FILE              measurement counters (separate file; result file unchanged)
//   --patterns FILE           graph patterns with persistent IDs (separate file; result file unchanged)
//   --occurrences             also write every occurrence (pattern vertex -> host vertex) into the --patterns file
//   --provenance KEY=VALUE    free-form provenance, repeatable; stored and echoed, never interpreted
#include <cstdio>
#include <map>
#include <string>
#include <sys/resource.h>

#include "sgpminer/sgpminer.hpp"

namespace {
int Usage() { std::fprintf(stderr, "see the header of stablegraph_run.cpp or README.md for options\n"); return 2; }
// Closes an output file; false (after "cannot write PATH" on stderr) if any write to it or the close failed.
bool Finish(FILE* f, const std::string& path) {
    const bool write_failed = std::ferror(f) != 0;
    const bool close_failed = std::fclose(f) != 0;
    if (write_failed || close_failed) { std::fprintf(stderr, "cannot write %s\n", path.c_str()); return false; }
    return true;
}
}  // namespace

int main(int argc, char** argv) {
    std::map<std::string, std::string> opt{{"--in", ""}, {"--out", "result.json"}, {"--objects", "0"},
        {"--minsup", "20"}, {"--thld", "5"}, {"--maxpat", "10000"}, {"--adjust", "1"}, {"--single-vertex", "include"},
        {"--support-universe", "scientific"}, {"--tie", "fail"}, {"--stats", ""}, {"--patterns", ""}};
    std::map<std::string, std::string> provenance;
    bool occurrences = false;
    for (int i = 1; i < argc; ++i) {
        std::string k = argv[i];
        if (k == "--occurrences") { occurrences = true; continue; }
        if (k == "--provenance") {
            if (i + 1 >= argc) return Usage();
            const std::string kv = argv[++i];
            const auto eq = kv.find('=');
            if (eq == std::string::npos || eq == 0) return Usage();
            provenance[kv.substr(0, eq)] = kv.substr(eq + 1);
            continue;
        }
        if (!opt.count(k) || i + 1 >= argc) return Usage();
        opt[k] = argv[++i];
    }
    if (opt["--in"].empty()) { std::fprintf(stderr, "--in FILE is required\n"); return Usage(); }
    sgpminer::Config cfg;
    cfg.provenance = provenance;
    cfg.collect_occurrences = occurrences;
    cfg.objects = std::stoull(opt["--objects"]);
    cfg.min_support = std::stoull(opt["--minsup"]);
    cfg.delta_threshold = std::stoull(opt["--thld"]);
    cfg.max_pattern_number = std::stoull(opt["--maxpat"]);
    cfg.adjust_threshold = opt["--adjust"] == "1";
    cfg.include_single_vertex = opt["--single-vertex"] == "include";
    cfg.support_universe = opt["--support-universe"] == "all" ? sgpminer::SupportUniverse::kAllTransactions : sgpminer::SupportUniverse::kScientific;
    cfg.tie_rule = opt["--tie"] == "evict-all" ? sgpminer::TieRule::kEvictAllTied : sgpminer::TieRule::kFailClosed;

    sgpminer::Result res;
    try {
        res = sgpminer::Mine(sgpminer::ReadGraphFile(opt["--in"]), cfg);
    } catch (const sgpminer::TieUnresolvedError& e) {
        std::fprintf(stderr, "stopped: %s\n(use --tie evict-all to evict every pattern tied at the cut)\n", e.what());
        return 3;
    } catch (const sgpminer::Error& e) {
        std::fprintf(stderr, "%s\n", e.what());
        return 1;
    }

    FILE* f = std::fopen(opt["--out"].c_str(), "w");
    if (!f) { std::fprintf(stderr, "cannot write %s\n", opt["--out"].c_str()); return 1; }
    std::fprintf(f, "{\"Params\":{\"Input\":\"%s\",\"Objects\":%llu,\"MinSupport\":%llu,\"Thld\":%llu,\"FinalThld\":%llu,"
                    "\"MaxPatternNumber\":%llu,\"AdjustThreshold\":%s,\"SingleVertex\":\"%s\",\"SupportUniverse\":\"%s\",\"Tie\":\"%s\"},\n",
                 opt["--in"].c_str(), (unsigned long long)cfg.objects, (unsigned long long)cfg.min_support, (unsigned long long)cfg.delta_threshold,
                 (unsigned long long)res.record.final_threshold, (unsigned long long)cfg.max_pattern_number, cfg.adjust_threshold ? "true" : "false",
                 opt["--single-vertex"].c_str(), opt["--support-universe"].c_str(), opt["--tie"].c_str());
    if (!provenance.empty()) {   // written only when supplied, so files without provenance are unchanged
        auto esc = [](const std::string& t) { std::string o; for (char c : t) { if (c == '"' || c == '\\') o.push_back('\\'); o.push_back(c); } return o; };
        std::fprintf(f, " \"Provenance\":{");
        std::size_t k = 0;
        for (const auto& [key, value] : provenance) std::fprintf(f, "%s\"%s\":\"%s\"", k++ ? "," : "", esc(key).c_str(), esc(value).c_str());
        std::fprintf(f, "},\n");
    }
    std::fprintf(f, " \"NodesCount\":%zu,\"ArcsCount\":%zu,\n \"Nodes\":[", res.patterns.size(), res.arcs.size());
    for (std::size_t i = 0; i < res.patterns.size(); ++i) {
        const auto& m = res.patterns[i].extent;
        std::fprintf(f, "%s\n  {\"Ext\":{\"Count\":%zu,\"Inds\":[", i ? "," : "", m.size());
        for (std::size_t k = 0; k < m.size(); ++k) std::fprintf(f, k ? ",%llu" : "%llu", (unsigned long long)m[k]);
        std::fprintf(f, "]},\"Interest\":%llu}", (unsigned long long)res.patterns[i].delta);
    }
    std::fprintf(f, "],\n \"Arcs\":[");
    for (std::size_t i = 0; i < res.arcs.size(); ++i)
        std::fprintf(f, i ? ",{\"S\":%zu,\"D\":%zu}" : "{\"S\":%zu,\"D\":%zu}", res.arcs[i].general, res.arcs[i].specific);
    std::fprintf(f, "]}\n");
    if (!Finish(f, opt["--out"])) return 1;

    if (!opt["--patterns"].empty()) {   // graph patterns passed to the stability step, with persistent IDs
        auto esc = [](const std::string& t) { std::string o; for (char c : t) { if (c == '"' || c == '\\') o.push_back('\\'); o.push_back(c); } return o; };
        FILE* pf = std::fopen(opt["--patterns"].c_str(), "w");
        if (!pf) { std::fprintf(stderr, "cannot write %s\n", opt["--patterns"].c_str()); return 1; }
        std::fprintf(pf, "{\"IdVersion\":\"%s\",\"LabelScheme\":\"%s\",\"GraphPatterns\":[", sgpminer::kPatternIdVersion, res.record.label_scheme_token.c_str());
        for (std::size_t i = 0; i < res.graph_patterns.size(); ++i) {
            const auto& gp = res.graph_patterns[i];
            std::fprintf(pf, "%s\n {\"Id\":\"%s\",\"V\":[", i ? "," : "", gp.id.c_str());
            for (std::size_t k = 0; k < gp.vertex_labels.size(); ++k) std::fprintf(pf, k ? ",\"%s\"" : "\"%s\"", esc(gp.vertex_labels[k]).c_str());
            std::fprintf(pf, "],\"E\":[");
            for (std::size_t k = 0; k < gp.edges.size(); ++k) std::fprintf(pf, k ? ",[%u,%u,\"%s\"]" : "[%u,%u,\"%s\"]", gp.edges[k].a, gp.edges[k].b, esc(gp.edges[k].label).c_str());
            std::fprintf(pf, "],\"Ext\":[");
            for (std::size_t k = 0; k < gp.extent.size(); ++k) std::fprintf(pf, k ? ",%llu" : "%llu", (unsigned long long)gp.extent[k]);
            std::fprintf(pf, "]");
            if (occurrences) {
                std::fprintf(pf, ",\"Occ\":[");
                for (std::size_t k = 0; k < gp.occurrences.size(); ++k) {
                    std::fprintf(pf, k ? ",[%llu,[" : "[%llu,[", (unsigned long long)gp.occurrences[k].graph);
                    for (std::size_t v = 0; v < gp.occurrences[k].host_vertex.size(); ++v) std::fprintf(pf, v ? ",%u" : "%u", gp.occurrences[k].host_vertex[v]);
                    std::fprintf(pf, "]]");
                }
                std::fprintf(pf, "]");
            }
            std::fprintf(pf, "}");
        }
        std::fprintf(pf, "]}\n");
        if (!Finish(pf, opt["--patterns"])) return 1;
    }
    if (!opt["--stats"].empty()) {   // measurement only: separate file, result file unchanged
        rusage ru{}; getrusage(RUSAGE_SELF, &ru);
        FILE* sf = std::fopen(opt["--stats"].c_str(), "w");
        if (!sf) { std::fprintf(stderr, "cannot write %s\n", opt["--stats"].c_str()); return 1; }
        std::fprintf(sf, "{\"wall_seconds\":%.3f,\"cpu_seconds\":%.3f,\"peak_rss_mb\":%.1f", res.record.wall_seconds,
                     ru.ru_utime.tv_sec + ru.ru_utime.tv_usec / 1e6 + ru.ru_stime.tv_sec + ru.ru_stime.tv_usec / 1e6, ru.ru_maxrss / 1024.0);
        for (const auto& [k, v] : res.record.diagnostics) std::fprintf(sf, ",\"%s\":%.0f", k.c_str(), v);
        std::fprintf(sf, ",\"retained_stable_patterns\":%zu,\"arcs\":%zu}\n", res.patterns.size(), res.arcs.size());
        if (!Finish(sf, opt["--stats"])) return 1;
    }
    std::printf("patterns=%zu arcs=%zu final_threshold=%llu seconds=%.1f -> %s\n", res.patterns.size(), res.arcs.size(),
                (unsigned long long)res.record.final_threshold, res.record.wall_seconds, opt["--out"].c_str());
    return 0;
}
