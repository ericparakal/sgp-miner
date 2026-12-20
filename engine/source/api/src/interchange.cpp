// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// SGP-Miner interchange format. Deterministic, versioned save/load of mining results and FCA concept sets.
// Depends on the public API, the canonical JSON helper, SHA-256 and zlib (for .json.gz).
#include <algorithm>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <zlib.h>

#include "canonical_json.hpp"
#include "internal.hpp"
#include "sgpminer/fca.hpp"
#include "sgpminer/sgpminer.hpp"
#include "sha256.hpp"

namespace sgpminer {
namespace {
using detail::Json;

constexpr const char* kFormat = "sgpminer-interchange";
constexpr const char* kFormatVersion = "1.0";
constexpr const char* kBackendTrackA = "track_a";
constexpr const char* kMeasureDelta = "delta_stability";

std::string ReadFile(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw InterchangeError("cannot open " + path);
    std::ostringstream ss;
    ss << in.rdbuf();
    return ss.str();
}

void WriteFile(const std::string& path, const std::string& bytes) {
    std::ofstream out(path, std::ios::binary);
    if (!out) throw InterchangeError("cannot write " + path);
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    if (!out) throw InterchangeError("write failed: " + path);
    out.flush();
    if (!out) throw InterchangeError("write failed: " + path);
    out.close();
    if (out.fail()) throw InterchangeError("write failed: " + path);
}

bool IsGzipPath(const std::string& p) { return p.size() > 3 && p.compare(p.size() - 3, 3, ".gz") == 0; }

// Deterministic gzip: MTIME 0, no name or comment, OS 255, level 9, default strategy.
std::string GzipCompress(const std::string& in) {
    z_stream zs{};
    if (deflateInit2(&zs, 9, Z_DEFLATED, 15 + 16, 8, Z_DEFAULT_STRATEGY) != Z_OK) throw InterchangeError("gzip: deflateInit2 failed");
    gz_header header{};
    header.time = 0;
    header.os = 255;
    header.name = Z_NULL;
    header.comment = Z_NULL;
    header.extra = Z_NULL;
    if (deflateSetHeader(&zs, &header) != Z_OK) { deflateEnd(&zs); throw InterchangeError("gzip: header setup failed"); }
    std::string out;
    out.resize(deflateBound(&zs, static_cast<uLong>(in.size())) + 64);
    zs.next_in = reinterpret_cast<Bytef*>(const_cast<char*>(in.data()));
    zs.avail_in = static_cast<uInt>(in.size());
    zs.next_out = reinterpret_cast<Bytef*>(out.data());
    zs.avail_out = static_cast<uInt>(out.size());
    const int rc = deflate(&zs, Z_FINISH);
    const std::size_t produced = out.size() - zs.avail_out;
    deflateEnd(&zs);
    if (rc != Z_STREAM_END) throw InterchangeError("gzip: compression failed");
    out.resize(produced);
    return out;
}

std::string GzipDecompress(const std::string& in) {
    z_stream zs{};
    if (inflateInit2(&zs, 15 + 16) != Z_OK) throw InterchangeError("gzip: inflateInit2 failed");
    zs.next_in = reinterpret_cast<Bytef*>(const_cast<char*>(in.data()));
    zs.avail_in = static_cast<uInt>(in.size());
    std::string out;
    char buffer[65536];
    int rc = Z_OK;
    do {
        zs.next_out = reinterpret_cast<Bytef*>(buffer);
        zs.avail_out = sizeof(buffer);
        rc = inflate(&zs, Z_NO_FLUSH);
        if (rc != Z_OK && rc != Z_STREAM_END) { inflateEnd(&zs); throw InterchangeError("gzip: the file is corrupted or not gzip"); }
        out.append(buffer, sizeof(buffer) - zs.avail_out);
    } while (rc != Z_STREAM_END);
    inflateEnd(&zs);
    return out;
}

// ---- configuration <-> JSON ----------------------------------------------------------------------------------
Json ConfigToJson(const Config& c) {
    Json j = Json::Object();
    j["objects"] = Json::UInt(c.objects);
    j["object_universe"] = Json::UIntArray(c.object_universe);
    j["min_support"] = Json::UInt(c.min_support);
    j["delta_threshold"] = Json::UInt(c.delta_threshold);
    j["max_pattern_number"] = Json::UInt(c.max_pattern_number);
    j["adjust_threshold"] = Json::Bool(c.adjust_threshold);
    j["max_graph_size"] = Json::Str(std::to_string(c.max_graph_size));   // signed values are carried as strings
    j["include_single_vertex"] = Json::Bool(c.include_single_vertex);
    j["support_universe"] = Json::Str(c.support_universe == SupportUniverse::kAllTransactions ? "all-transactions" : "scientific");
    j["tie_rule"] = Json::Str(c.tie_rule == TieRule::kEvictAllTied ? "evict-all-tied" : "fail-closed");
    j["backend"] = Json::Str(kBackendTrackA);
    j["measure"] = Json::Str(kMeasureDelta);
    j["collect_occurrences"] = Json::Bool(c.collect_occurrences);
    j["object_id_scheme"] = Json::Str(c.object_id_scheme);
    Json ls = Json::Object();
    ls["name"] = Json::Str(c.label_scheme.name);
    ls["vertex_attributes"] = Json::StrArray(c.label_scheme.vertex_attributes);
    ls["edge_attributes"] = Json::StrArray(c.label_scheme.edge_attributes);
    ls["token"] = Json::Str(c.label_scheme.token());
    ls["definition"] = Json::Str(c.label_scheme.definition());
    j["label_scheme"] = ls;
    return j;
}

Config ConfigFromJson(const Json& j) {
    Config c;
    c.objects = j.AsUInt("objects");
    c.object_universe = j.AsUIntArray("object_universe");
    c.min_support = j.AsUInt("min_support");
    c.delta_threshold = j.AsUInt("delta_threshold");
    c.max_pattern_number = j.AsUInt("max_pattern_number");
    c.adjust_threshold = j.AsBool("adjust_threshold");
    c.max_graph_size = std::stoll(j.AsString("max_graph_size"));
    c.include_single_vertex = j.AsBool("include_single_vertex");
    const std::string su = j.AsString("support_universe");
    if (su == "all-transactions") c.support_universe = SupportUniverse::kAllTransactions;
    else if (su == "scientific") c.support_universe = SupportUniverse::kScientific;
    else throw InterchangeError("unsupported support-universe value: " + su);
    const std::string tr = j.AsString("tie_rule");
    if (tr == "evict-all-tied") c.tie_rule = TieRule::kEvictAllTied;
    else if (tr == "fail-closed") c.tie_rule = TieRule::kFailClosed;
    else throw InterchangeError("unsupported tie rule: " + tr);
    const std::string backend = j.AsString("backend"), measure = j.AsString("measure");
    if (backend != kBackendTrackA) throw InterchangeError("unsupported enumeration backend: " + backend);
    if (measure != kMeasureDelta) throw InterchangeError("unsupported interest measure: " + measure);
    c.collect_occurrences = j.AsBool("collect_occurrences");
    c.object_id_scheme = j.AsString("object_id_scheme");
    const Json& ls = j.At("label_scheme");
    c.label_scheme.name = ls.AsString("name");
    c.label_scheme.vertex_attributes = ls.AsStrArray("vertex_attributes");
    c.label_scheme.edge_attributes = ls.AsStrArray("edge_attributes");
    if (c.label_scheme.token() != ls.AsString("token") || c.label_scheme.definition() != ls.AsString("definition"))
        throw InterchangeError("the stored label-scheme token or definition does not match its attributes");
    return c;
}

Json GraphPatternToJson(const GraphPattern& g) {
    Json j = Json::Object();
    j["id"] = Json::Str(g.id);
    j["canonical"] = Json::Str(g.canonical);
    j["vertex_labels"] = Json::StrArray(g.vertex_labels);
    Json edges = Json::Array();
    for (const auto& e : g.edges) {
        Json t = Json::Array();
        t.array.push_back(Json::UInt(e.a));
        t.array.push_back(Json::UInt(e.b));
        t.array.push_back(Json::Str(e.label));
        edges.array.push_back(t);
    }
    j["edges"] = edges;
    j["extent"] = Json::UIntArray(g.extent);
    Json occ = Json::Array();
    for (const auto& o : g.occurrences) {
        Json t = Json::Object();
        t["graph"] = Json::UInt(o.graph);
        t["host_vertex"] = Json::UIntArray(std::vector<std::uint64_t>(o.host_vertex.begin(), o.host_vertex.end()));
        t["host_source"] = Json::StrArray(o.host_source);
        occ.array.push_back(t);
    }
    j["occurrences"] = occ;
    return j;
}

GraphPattern GraphPatternFromJson(const Json& j) {
    GraphPattern g;
    g.id = j.AsString("id");
    g.canonical = j.AsString("canonical");
    g.vertex_labels = j.AsStrArray("vertex_labels");
    for (const auto& e : j.At("edges").array) {
        if (e.kind != Json::Kind::kArray || e.array.size() != 3) throw InterchangeError("malformed edge record");
        LabeledGraph::Edge edge;
        edge.a = static_cast<std::uint32_t>(e.array[0].uint_value);
        edge.b = static_cast<std::uint32_t>(e.array[1].uint_value);
        edge.label = e.array[2].string_value;
        g.edges.push_back(std::move(edge));
    }
    g.extent = j.AsUIntArray("extent");
    for (const auto& o : j.At("occurrences").array) {
        Occurrence occ;
        occ.graph = o.AsUInt("graph");
        for (auto v : o.AsUIntArray("host_vertex")) occ.host_vertex.push_back(static_cast<std::uint32_t>(v));
        occ.host_source = o.AsStrArray("host_source");
        g.occurrences.push_back(std::move(occ));
    }
    // integrity: the stored identity must follow from the stored canonical graph
    LabeledGraph lg;
    lg.vertex_labels = g.vertex_labels;
    lg.edges = g.edges;
    if (CanonicalSerialization(lg) != g.canonical) throw InterchangeError("a stored canonical serialization does not match its graph");
    return g;
}

void LoadNonScientific(const Json& j, RunRecord& rec) {   // kept so that re-saving reproduces the file exactly
    const Json& ns = j.At("non_scientific");
    rec.wall_seconds = std::stod(ns.AsString("wall_seconds"));
    rec.diagnostics.clear();
    for (const auto& [k, v] : ns.At("diagnostics").object) rec.diagnostics[k] = std::stod(v.string_value);
}

Json Envelope(const std::string& kind, const Result& run, const std::vector<std::string>& object_ids,
              const std::string& object_id_method, const std::string& object_universe_id) {
    Json j = Json::Object();
    j["format"] = Json::Str(kFormat);
    j["format_version"] = Json::Str(kFormatVersion);
    j["kind"] = Json::Str(kind);
    j["engine_version"] = Json::Str(run.record.engine_version);
    Json sem = Json::Object();
    sem["graph_contract"] = Json::Str(fca::kGraphContractVersion);
    sem["pattern_id"] = Json::Str(kPatternIdVersion);
    sem["concept_ids"] = Json::Str("SGPD1/SGPI1/SGPE1/SGPU1");
    sem["object_ids"] = Json::Str("SGPO1A/SGPO1F");
    sem["backend"] = Json::Str(kBackendTrackA);
    sem["measure"] = Json::Str(kMeasureDelta);
    j["semantic_versions"] = sem;
    j["mining_parameters"] = ConfigToJson(run.record.config);
    Json u = Json::Object();
    u["object_universe"] = Json::UIntArray(run.record.object_universe);
    u["objects"] = Json::UInt(run.record.objects);
    u["input_graph_count"] = Json::UInt(run.record.input_graphs);
    u["support_universe"] = Json::Str(run.record.config.support_universe == SupportUniverse::kAllTransactions ? "all-transactions" : "scientific");
    u["object_stable_ids"] = Json::StrArray(object_ids);
    u["object_id_method"] = Json::Str(object_id_method);
    u["object_universe_id"] = Json::Str(object_universe_id);
    j["universe"] = u;
    Json prov = Json::Object();
    for (const auto& [k, v] : run.record.provenance) prov[k] = Json::Str(v);
    j["provenance"] = prov;
    Json ns = Json::Object();
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.6f", run.record.wall_seconds);
    ns["wall_seconds"] = Json::Str(buffer);
    Json diag = Json::Object();
    for (const auto& [k, v] : run.record.diagnostics) {
        std::snprintf(buffer, sizeof(buffer), "%.6f", v);
        diag[k] = Json::Str(buffer);
    }
    ns["diagnostics"] = diag;
    j["non_scientific"] = ns;
    return j;
}

void CheckEnvelope(const Json& j, const std::string& expected_kind) {
    if (!j.Has("format") || j.AsString("format") != kFormat) throw InterchangeError("not an SGP-Miner interchange file");
    const std::string version = j.AsString("format_version");
    if (version.substr(0, version.find('.')) != std::string(kFormatVersion).substr(0, 1))
        throw InterchangeError("unsupported format major version: " + version);
    if (j.AsString("kind") != expected_kind) throw InterchangeError("unexpected document kind: " + j.AsString("kind"));
    const Json& sem = j.At("semantic_versions");
    if (sem.AsString("graph_contract") != fca::kGraphContractVersion) throw InterchangeError("unsupported graph contract: " + sem.AsString("graph_contract"));
    if (sem.AsString("pattern_id") != kPatternIdVersion) throw InterchangeError("unsupported pattern-ID version: " + sem.AsString("pattern_id"));
    if (sem.AsString("concept_ids") != "SGPD1/SGPI1/SGPE1/SGPU1") throw InterchangeError("unsupported concept-ID version: " + sem.AsString("concept_ids"));
    if (sem.AsString("object_ids") != "SGPO1A/SGPO1F") throw InterchangeError("unsupported object-ID version: " + sem.AsString("object_ids"));
    if (sem.AsString("backend") != kBackendTrackA) throw InterchangeError("unsupported enumeration backend: " + sem.AsString("backend"));
    if (sem.AsString("measure") != kMeasureDelta) throw InterchangeError("unsupported interest measure: " + sem.AsString("measure"));
    const std::string method = j.At("universe").AsString("object_id_method");
    if (method != "fallback:as-supplied-serialization" && method.rfind("adapter:", 0) != 0)
        throw InterchangeError("unsupported object-ID method: " + method);
}

std::string Finish(Json j) {   // adds content_sha256 over the canonical text of everything else
    const std::string body = detail::ToCanonicalText(j);
    j["content_sha256"] = Json::Str(detail::Sha256Hex(body));
    return detail::ToCanonicalText(j);
}

Json OpenAndVerify(const std::string& path, const std::string& kind) {
    std::string bytes = ReadFile(path);
    if (IsGzipPath(path)) bytes = GzipDecompress(bytes);
    Json j;
    try { j = detail::ParseCanonical(bytes); }
    catch (const detail::JsonError& e) { throw InterchangeError(std::string("malformed interchange file: ") + e.what()); }
    if (!j.Has("content_sha256")) throw InterchangeError("the file has no content hash");
    const std::string stored = j.AsString("content_sha256");
    Json without = j;
    without.object.erase("content_sha256");
    if (detail::Sha256Hex(detail::ToCanonicalText(without)) != stored)
        throw InterchangeError("content hash mismatch: the file is corrupted or was modified without recomputing the hash");
    try { CheckEnvelope(j, kind); }
    catch (const detail::JsonError& e) { throw InterchangeError(std::string("malformed envelope: ") + e.what()); }
    return j;
}
}  // namespace

// ---- mining results -------------------------------------------------------------------------------------------
void SaveResult(const Result& run, const std::vector<LabeledGraph>& graphs, const std::string& path) {
    if (run.record.input_graphs != graphs.size())
        throw InterchangeError("SaveResult: the graphs do not match the run (input graph count)");
    const std::string token = run.record.config.label_scheme.token();
    const std::string scheme = run.record.config.object_id_scheme;
    std::size_t with_id = 0;
    for (const auto& g : graphs) with_id += g.object_id.empty() ? 0 : 1;
    if (with_id != 0 && with_id != graphs.size()) throw InterchangeError("SaveResult: either every graph supplies an object_id or none does");
    if (with_id != 0 && scheme.empty()) throw InterchangeError("SaveResult: adapter object IDs require Config::object_id_scheme");
    std::vector<std::string> ids;
    for (const auto& g : graphs)
        ids.push_back(with_id ? fca::ObjectStableIdAdapter(scheme, g.object_id) : fca::ObjectStableIdFallback(g, token));
    const std::string method = with_id ? "adapter:" + scheme : "fallback:as-supplied-serialization";
    for (auto x : run.record.object_universe) if (x >= graphs.size()) throw InterchangeError("SaveResult: an object universe member is not an input graph");   // an index outside the input graphs is refused
    std::vector<std::string> universe_ids;
    for (auto x : run.record.object_universe) universe_ids.push_back(ids[x]);
    std::sort(universe_ids.begin(), universe_ids.end());
    std::string universe_text = "U:\n";
    for (const auto& s : universe_ids) universe_text += s + "\n";
    if (run.record.config.support_universe == SupportUniverse::kAllTransactions) {
        std::vector<std::string> extra;
        std::vector<char> in_u(graphs.size(), 0);
        for (auto x : run.record.object_universe) in_u[x] = 1;
        for (std::size_t i = 0; i < graphs.size(); ++i) if (!in_u[i]) extra.push_back(ids[i]);
        std::sort(extra.begin(), extra.end());
        universe_text += "S:\n";
        for (const auto& s : extra) universe_text += s + "\n";
    }
    const std::string universe_id = "SGPU1." + detail::Sha256Hex(universe_text);

    Json j = Envelope("mining-result", run, ids, method, universe_id);
    Json sci = Json::Object();
    sci["final_threshold"] = Json::UInt(run.record.final_threshold);
    Json pats = Json::Array();
    for (const auto& p : run.patterns) {
        Json t = Json::Object();
        t["extent"] = Json::UIntArray(p.extent);
        t["delta"] = Json::UInt(p.delta);
        pats.array.push_back(t);
    }
    sci["patterns"] = pats;
    Json arcs = Json::Array();
    for (const auto& a : run.arcs) {
        Json t = Json::Array();
        t.array.push_back(Json::UInt(a.general));
        t.array.push_back(Json::UInt(a.specific));
        arcs.array.push_back(t);
    }
    sci["arcs"] = arcs;
    Json gps = Json::Array();
    for (const auto& g : run.graph_patterns) gps.array.push_back(GraphPatternToJson(g));
    sci["graph_patterns"] = gps;
    sci["occurrences_collected"] = Json::Bool(run.record.config.collect_occurrences);
    j["scientific"] = sci;
    const std::string text = Finish(std::move(j));
    WriteFile(path, IsGzipPath(path) ? GzipCompress(text) : text);
}

LoadedResult LoadResult(const std::string& path) {
    const Json j = OpenAndVerify(path, "mining-result");
    LoadedResult out;
    try {
        out.result.record.config = ConfigFromJson(j.At("mining_parameters"));
        const Json& u = j.At("universe");
        out.result.record.object_universe = u.AsUIntArray("object_universe");
        out.result.record.objects = u.AsUInt("objects");
        out.result.record.input_graphs = u.AsUInt("input_graph_count");
        out.object_stable_ids = u.AsStrArray("object_stable_ids");
        out.object_id_method = u.AsString("object_id_method");
        out.object_universe_id = u.AsString("object_universe_id");
        out.result.record.engine_version = j.AsString("engine_version");
        LoadNonScientific(j, out.result.record);
        out.result.record.label_scheme_token = out.result.record.config.label_scheme.token();
        out.result.record.label_scheme_definition = out.result.record.config.label_scheme.definition();
        for (const auto& [k, v] : j.At("provenance").object) out.result.record.provenance[k] = v.string_value;
        const Json& sci = j.At("scientific");
        out.result.record.final_threshold = sci.AsUInt("final_threshold");
        for (const auto& p : sci.At("patterns").array) {
            Pattern pt;
            pt.extent = p.AsUIntArray("extent");
            pt.support = pt.extent.size();
            pt.delta = p.AsUInt("delta");
            out.result.patterns.push_back(std::move(pt));
        }
        for (const auto& a : sci.At("arcs").array) {
            if (a.kind != Json::Kind::kArray || a.array.size() != 2) throw InterchangeError("malformed arc record");
            out.result.arcs.push_back({static_cast<std::size_t>(a.array[0].uint_value), static_cast<std::size_t>(a.array[1].uint_value)});
        }
        for (const auto& g : sci.At("graph_patterns").array) out.result.graph_patterns.push_back(GraphPatternFromJson(g));
    } catch (const detail::JsonError& e) {
        throw InterchangeError(std::string("malformed mining result: ") + e.what());
    }
    // internal consistency
    const std::uint64_t objects = out.result.record.objects;
    if (out.result.record.object_universe.size() != objects) throw InterchangeError("object universe size does not match the object count");
    if (out.object_stable_ids.size() != out.result.record.input_graphs) throw InterchangeError("object identity list has the wrong length");
    std::vector<char> in_universe(out.result.record.input_graphs, 0);
    for (auto x : out.result.record.object_universe) {
        if (x >= out.result.record.input_graphs) throw InterchangeError("object universe index out of range");
        in_universe[x] = 1;
    }
    for (const auto& p : out.result.patterns)
        for (auto x : p.extent) if (x >= out.result.record.input_graphs || !in_universe[x]) throw InterchangeError("an extent leaves the object universe");
    for (const auto& a : out.result.arcs)
        if (a.general >= out.result.patterns.size() || a.specific >= out.result.patterns.size()) throw InterchangeError("an arc index is out of range");
    return out;
}

void VerifyAgainstGraphs(const LoadedResult& loaded, const std::vector<LabeledGraph>& graphs) {
    if (graphs.size() != loaded.result.record.input_graphs)
        throw InterchangeError("provenance mismatch: the number of graphs differs from the saved run");
    const std::string token = loaded.result.record.config.label_scheme.token();
    const std::string scheme = loaded.result.record.config.object_id_scheme;
    const bool adapter_ids = loaded.object_id_method.rfind("adapter:", 0) == 0;
    for (std::size_t i = 0; i < graphs.size(); ++i)
        if ((adapter_ids ? fca::ObjectStableIdAdapter(scheme, graphs[i].object_id) : fca::ObjectStableIdFallback(graphs[i], token))
            != loaded.object_stable_ids[i])
            throw InterchangeError("provenance mismatch: graph " + std::to_string(i) + " differs from the saved object identity");
}

namespace fca {

void SaveConceptSet(const ConceptSet& s, const std::string& path) {
    Result run;
    run.record = s.run_record;
    Json j = Envelope("concept-set", run, s.object_ids, s.object_id_method, s.object_universe_id);
    Json sci = Json::Object();
    sci["has_intents"] = Json::Bool(s.has_intents);
    sci["universe_declaration"] = Json::Str(s.universe.Text());
    Json cs = Json::Array();
    for (const auto& c : s.concepts) {
        Json t = Json::Object();
        t["extent"] = Json::UIntArray(c.extent);
        t["delta"] = Json::UInt(c.delta);
        t["extent_id"] = Json::Str(c.extent_id);
        t["description_id"] = Json::Str(c.description_id);
        t["instance_id"] = Json::Str(c.instance_id);
        t["intent"] = Json::UIntArray(std::vector<std::uint64_t>(c.intent.begin(), c.intent.end()));
        t["description"] = Json::UIntArray(std::vector<std::uint64_t>(c.description.begin(), c.description.end()));
        cs.array.push_back(t);
    }
    sci["concepts"] = cs;
    Json pats = Json::Array();
    for (const auto& p : s.patterns) pats.array.push_back(GraphPatternToJson(p));
    sci["patterns"] = pats;
    Json arcs = Json::Array();
    for (const auto& a : s.sgp_arcs) {
        Json t = Json::Array();
        t.array.push_back(Json::UInt(a.first));
        t.array.push_back(Json::UInt(a.second));
        arcs.array.push_back(t);
    }
    sci["sgp_arcs"] = arcs;
    j["scientific"] = sci;
    const std::string text = Finish(std::move(j));
    WriteFile(path, IsGzipPath(path) ? GzipCompress(text) : text);
}

ConceptSet LoadConceptSet(const std::string& path) {
    const Json j = OpenAndVerify(path, "concept-set");
    ConceptSet s;
    try {
        s.config = ConfigFromJson(j.At("mining_parameters"));
        s.universe = UniverseDeclaration::FromConfig(s.config);
        const Json& u = j.At("universe");
        s.object_ids = u.AsStrArray("object_stable_ids");
        s.object_id_method = u.AsString("object_id_method");
        s.object_universe_id = u.AsString("object_universe_id");
        s.run_record.config = s.config;
        s.run_record.object_universe = u.AsUIntArray("object_universe");
        s.run_record.objects = u.AsUInt("objects");
        s.run_record.input_graphs = u.AsUInt("input_graph_count");
        s.run_record.engine_version = j.AsString("engine_version");
        LoadNonScientific(j, s.run_record);
        for (const auto& [k, v] : j.At("provenance").object) s.run_record.provenance[k] = v.string_value;
        const Json& sci = j.At("scientific");
        s.has_intents = sci.AsBool("has_intents");
        if (sci.AsString("universe_declaration") != s.universe.Text())
            throw InterchangeError("the stored universe declaration does not match the stored parameters");
        for (const auto& p : sci.At("patterns").array) s.patterns.push_back(GraphPatternFromJson(p));
        for (const auto& c : sci.At("concepts").array) {
            Concept k;
            k.extent = c.AsUIntArray("extent");
            k.support = k.extent.size();
            k.delta = c.AsUInt("delta");
            k.extent_id = c.AsString("extent_id");
            k.description_id = c.AsString("description_id");
            k.instance_id = c.AsString("instance_id");
            for (auto x : c.AsUIntArray("intent")) k.intent.push_back(static_cast<std::size_t>(x));
            for (auto x : c.AsUIntArray("description")) k.description.push_back(static_cast<std::size_t>(x));
            for (std::size_t idx : k.description) if (idx >= s.patterns.size()) throw InterchangeError("a description index is out of range");
            for (std::size_t idx : k.intent) if (idx >= s.patterns.size()) throw InterchangeError("an intent index is out of range");
            s.concepts.push_back(std::move(k));
        }
        for (const auto& a : sci.At("sgp_arcs").array) {
            if (a.kind != Json::Kind::kArray || a.array.size() != 2) throw InterchangeError("malformed arc record");
            if (a.array[0].uint_value >= s.concepts.size() || a.array[1].uint_value >= s.concepts.size())
                throw InterchangeError("an arc index is out of range");
            s.sgp_arcs.push_back({static_cast<std::size_t>(a.array[0].uint_value), static_cast<std::size_t>(a.array[1].uint_value)});
        }
    } catch (const detail::JsonError& e) {
        throw InterchangeError(std::string("malformed concept set: ") + e.what());
    }
    return s;
}

}  // namespace fca
}  // namespace sgpminer
