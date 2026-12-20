// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// SGP-Miner public C++ API.
//
// This header is the only interface that programs, the command-line tool and the Python binding use.
// It exposes no engine-internal types. Semantics are those of this engine:
// Delta-stable closed graph patterns (Buzmakov, Kuznetsov, Napoli) over frequent connected
// labelled subgraphs, with the covering relation (partial order) among retained patterns.
#ifndef SGPMINER_SGPMINER_HPP_
#define SGPMINER_SGPMINER_HPP_

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

namespace sgpminer {

// Engine / API version recorded in every run record.
inline constexpr const char* kEngineVersion = "SGP-Miner O10 (library boundary v1)";

// A labelled, undirected, simple graph. Labels are opaque tokens compared as strings.
struct LabeledGraph {
    struct Edge {
        std::uint32_t a = 0;
        std::uint32_t b = 0;
        std::string label;
    };
    std::vector<std::string> vertex_labels;
    std::vector<Edge> edges;
    // Optional vertex provenance supplied by an adapter (e.g. sentence index, atom index): empty, or one entry per vertex.
    // Stored and returned without interpretation; never part of any identity.
    std::vector<std::string> vertex_sources;
    // Optional adapter-supplied stable object identifier, opaque to the platform. Either every graph of an
    // input supplies one or none does; the identifier scheme is declared in Config::object_id_scheme.
    std::string object_id;
};

// A graph whose vertices and edges carry named attributes (e.g. element, aromatic, charge, bond order).
// A LabelScheme turns attributes into the labels that are mined.
struct AttributedGraph {
    struct Edge {
        std::uint32_t a = 0;
        std::uint32_t b = 0;
        std::map<std::string, std::string> attributes;
    };
    std::vector<std::map<std::string, std::string>> vertex_attributes;
    std::vector<Edge> edges;
    std::vector<std::string> vertex_sources;  // optional vertex provenance, copied unchanged by ApplyLabelScheme
    std::string object_id;                    // optional adapter-supplied stable object ID, copied unchanged
};

// Which vertex and edge attributes become labels, in which order. The scheme is part of every pattern identifier,
// so patterns mined under different schemes can never compare equal.
//  - token(): "raw" for the built-in raw scheme; otherwise "<name>~<first 12 hex of SHA-256(definition)>", so two
//    different definitions can never share a token even if they share a name.
//  - definition(): canonical text "v=[<len>:<attr>,...];e=[<len>:<attr>,...]".
//  - Label encoding: with one attribute the label is the attribute value itself; with several, the label is the
//    concatenation of "<len>:<value>" in scheme order (unambiguous). A missing attribute is an error (fail closed).
struct LabelScheme {
    std::string name;
    std::vector<std::string> vertex_attributes;
    std::vector<std::string> edge_attributes;

    static LabelScheme Raw() { return LabelScheme{"raw", {"label"}, {"label"}}; }  // labels exactly as given
    std::string definition() const;
    std::string token() const;   // validates the scheme; throws Error if invalid
};

// Applies a label scheme; throws Error if an attribute is missing or the scheme is invalid.
LabeledGraph ApplyLabelScheme(const AttributedGraph& g, const LabelScheme& scheme);

enum class SupportUniverse {
    kScientific,       // support and extents over objects 0..objects-1 (default)
    kAllTransactions,  // support counted over every input graph, extents reduced to 0..objects-1
};

enum class TieRule {
    kFailClosed,    // default: stop with an error when the adaptive cut would split a tie
    kEvictAllTied,  // evict every pattern tied at the cut
};

// closed selection of engine components. The defaults are the reference enumerator and Delta measure.
// Adding a component later means one enum value and one branch in the internal factory; no engine types are exposed here.
enum class EnumerationBackend { kTrackA };
enum class InterestMeasure { kDeltaStability };
// Stable identifiers of the selected components, as recorded in run records and interchange files.
const char* Name(EnumerationBackend backend);
const char* Name(InterestMeasure measure);

struct Config {
    std::uint64_t objects = 0;              // prefix form: the first N input graphs are the objects; 0 = all
    // explicit object universe as input-graph indices (unique, in range). Empty = the prefix form above.
    // Setting both this and objects != 0 is an error. Extents are always reported in input-graph indices.
    std::vector<std::uint64_t> object_universe;
    EnumerationBackend backend = EnumerationBackend::kTrackA;
    InterestMeasure measure = InterestMeasure::kDeltaStability;
    std::uint64_t min_support = 20;
    std::uint64_t delta_threshold = 5;      // retain Delta >= threshold
    std::uint64_t max_pattern_number = 10000;
    bool adjust_threshold = true;
    std::int64_t max_graph_size = -1;       // -1 = unbounded (vertex count)
    bool include_single_vertex = true;      // default true
    SupportUniverse support_universe = SupportUniverse::kScientific;
    TieRule tie_rule = TieRule::kFailClosed;
    // The scheme that produced the labels of the mined graphs; recorded in the run record and in every pattern ID.
    LabelScheme label_scheme = LabelScheme::Raw();
    // Return every occurrence (pattern vertex -> host-graph vertex) of every graph pattern. Off by default (can be large).
    bool collect_occurrences = false;
    // Free-form provenance supplied by the caller (dataset name, hash, split, adapter version, ...). Stored and returned
    // unchanged in the run record; never interpreted by the engine.
    std::map<std::string, std::string> provenance;
    // Name of the identifier scheme of adapter-supplied object IDs (e.g. "InChIKey", "source-document-id"); required when
    // the graphs carry object_id, recorded in provenance, never interpreted.
    std::string object_id_scheme;
};

// A frequent connected graph that was passed to the stability step, with its persistent identifier.
// Identifier format: "SGP1.<label-scheme>.<sha256 hex>" (see PatternId). Vertices and edges are in canonical order.
// One occurrence of a graph pattern: host graph index and, for each pattern vertex (in the pattern's canonical
// numbering, i.e. GraphPattern::vertex_labels order), the host-graph vertex it maps to.
struct Occurrence {
    std::uint64_t graph = 0;
    std::vector<std::uint32_t> host_vertex;
    std::vector<std::string> host_source;   // vertex provenance of the host vertices, if the host graph carried it
};

struct GraphPattern {
    std::string id;
    std::string canonical;                 // the canonical serialization that is hashed into `id`
    std::vector<std::string> vertex_labels;
    std::vector<LabeledGraph::Edge> edges;
    std::vector<std::uint64_t> extent;     // sorted object indices containing the graph (scientific universe)
    std::vector<Occurrence> occurrences;   // filled only when Config::collect_occurrences is set
};

// One retained Delta-stable closed pattern, identified (in this API version) by its extent.
struct Pattern {
    std::vector<std::uint64_t> extent;  // sorted object indices
    std::uint64_t support = 0;          // = extent.size()
    std::uint64_t delta = 0;
};

// Covering relation: patterns[specific].extent is strictly inside patterns[general].extent, nothing retained between.
struct Arc {
    std::size_t general = 0;
    std::size_t specific = 0;
};

struct RunRecord {
    std::string engine_version = kEngineVersion;
    Config config;                          // the complete configuration of the run — the single source of truth
    std::vector<std::uint64_t> object_universe;  // the object universe as input-graph indices (sorted)
    std::uint64_t input_graphs = 0;
    std::uint64_t objects = 0;              // = object_universe.size()
    std::uint64_t final_threshold = 0;
    std::string label_scheme_token;       // e.g. "raw" or "element-aromatic~1a2b3c4d5e6f"
    std::string label_scheme_definition;
    std::map<std::string, std::string> provenance;  // copied unchanged from Config::provenance
    double wall_seconds = 0.0;
    std::map<std::string, double> diagnostics;  // counters (measurement only; never part of scientific identity)
};

struct Result {
    std::vector<Pattern> patterns;  // deterministic order: larger extents first, then lexicographic
    std::vector<Arc> arcs;
    std::vector<GraphPattern> graph_patterns;  // every graph passed to the stability step, in stream order
    RunRecord record;
};

class Error : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};
// Thrown when the adaptive threshold would split a tie under TieRule::kFailClosed.
class TieUnresolvedError : public Error {
public:
    using Error::Error;
};
// Resource exhaustion (e.g. memory) during a computation — never reported as invalid input.
class ResourceError : public Error {
public:
    using Error::Error;
};

// interchange (save/load) failures: malformed, corrupted, incompatible or provenance-mismatched files.
class InterchangeError : public Error {
public:
    using Error::Error;
};

// Persistent pattern identity (version SGP1).
// CanonicalSerialization(g) is a dataset-independent canonical text for the isomorphism class of the labelled graph g:
//  1. vertex labels and edge labels are each ranked by their text (byte order), independently of any dataset;
//  2. the graph relabelled with those ranks is put in canonical form by the engine's canonicalizer
//     (exhaustive individualization-refinement, maximum code);
//  3. the canonical graph is written with the original label texts: "SGP1|n=..|m=..|V:" then each vertex label as
//     "<length>:<text>", then "|E:" and each edge as "<i>-<j>:<length>:<text>;".
// Isomorphic graphs give identical serializations; non-isomorphic graphs give different ones.
// PatternId(g, scheme) = "SGP1." + scheme + "." + SHA-256(serialization) in lowercase hex.
inline constexpr const char* kPatternIdVersion = "SGP1";
inline constexpr const char* kRawLabelScheme = "raw";  // token of LabelScheme::Raw()
std::string CanonicalSerialization(const LabeledGraph& g);
std::string PatternId(const LabeledGraph& g, const std::string& label_scheme_token = kRawLabelScheme);

// Splits an identifier "SGP1.<scheme-token>.<hash>" into its parts; throws Error if malformed.
struct ParsedPatternId { std::string version, scheme_token, hash; };
ParsedPatternId ParsePatternId(const std::string& id);

// Interchange: deterministic, versioned save/load. A saved result carries its own configuration and
// object universe; loading returns them together, so a result can never be paired with a different configuration.
struct LoadedResult {
    Result result;                              // result.record.config is the run configuration
    std::vector<std::string> object_stable_ids; // by input index
    std::string object_id_method;               // "adapter:<scheme>" or "fallback:as-supplied-serialization"
    std::string object_universe_id;
};
void         SaveResult(const Result& run, const std::vector<LabeledGraph>& graphs, const std::string& path);
LoadedResult LoadResult(const std::string& path);
void         VerifyAgainstGraphs(const LoadedResult& loaded, const std::vector<LabeledGraph>& graphs);

// Reads a t/v/e graph file (the t/v/e format) into labelled graphs, in file order.
std::vector<LabeledGraph> ReadGraphFile(const std::string& path);

// Runs the full pipeline: enumeration, stability search, partial order. The labels are taken as produced by
// config.label_scheme (default: raw).
Result Mine(const std::vector<LabeledGraph>& graphs, const Config& config);
// Applies config.label_scheme to attributed graphs, then mines.
Result Mine(const std::vector<AttributedGraph>& graphs, const Config& config);

// ---- Generic services for the FCA layer ------------------------------------------------

// True if `pattern` is contained in `host` under Graph Contract v1: there is an injective map from pattern vertices
// to host vertices preserving vertex labels, mapping every pattern edge to a host edge with the same label
// (subgraph isomorphism, not induced). Exact; exponential only in pathological cases of large patterns.
bool ContainsPattern(const LabeledGraph& pattern, const LabeledGraph& host);

// All occurrences of `pattern` in `host` (Graph Contract v1 semantics: injective, label- and edge-preserving, not induced).
// host_vertex is indexed by the pattern's own vertex numbering; graph is set to 0. `limit` > 0 stops after that many.
// The number of returned mappings (limit 0) is the pattern occurrence count of the FCA layer.
std::vector<Occurrence> FindOccurrences(const LabeledGraph& pattern, const LabeledGraph& host, std::size_t limit = 0);

// Indices of the ⊑-maximal members of a set of patterns (for max(B)): a member is dropped if it is properly
// contained in another member (containment and different pattern identity).
std::vector<std::size_t> MaximalElements(const std::vector<LabeledGraph>& patterns);

// ---- Constrained frequent enumeration ----
// Enumerates the declared pattern universe P under `config`. An expansion predicate decides which patterns are
// output-eligible and expanded; it alone may prune and must have hereditary failure (once false, false for every
// supergraph). An output filter decides which enumerated patterns are returned; it never prunes.
// Built-in expansion predicates are mathematically admissible (proved in the FCA-layer semantics); caller-defined ones are accepted with a
// declaration, which is not a platform proof: results obtained with them are marked exactness_conditional.
struct PatternInfo {                    // what predicates and filters may inspect
    const std::vector<std::uint64_t>* extent = nullptr;   // scientific extent: objects 0..objects-1
    std::uint64_t support = 0;          // count in the configured support universe (all input graphs under
                                        // SupportUniverse::kAllTransactions); all support-based predicates and filters use it
    std::uint32_t vertices = 0;
    std::uint32_t edges = 0;
};
struct ExpansionPredicate {
    std::uint64_t support_at_least = 0;                            // on PatternInfo::support; 0 = no bound (min_support still applies)
    std::uint32_t max_vertices = 0;                                // 0 = no bound
    std::vector<std::vector<std::uint64_t>> extent_contains_any;   // empty = no condition; else t(p) ⊇ some target
    std::function<bool(const PatternInfo&)> caller_defined;        // optional
    bool caller_declares_hereditary_failure = false;               // required if caller_defined is set
};
struct OutputFilter {
    std::uint64_t min_support = 0, max_support = 0;                // on PatternInfo::support; 0 = no bound
    std::uint32_t min_vertices = 0, max_vertices = 0;              // 0 = no bound
    std::function<bool(const PatternInfo&)> caller_defined;        // optional
};
struct EnumerationResult {
    std::vector<GraphPattern> patterns;       // enumeration order; empty when a sink is used
    std::uint64_t enumerated = 0;             // patterns satisfying the expansion predicate
    std::uint64_t output = 0;                 // of those, patterns passing the output filter
    std::uint64_t pruned = 0;                 // patterns failing the expansion predicate (not expanded)
    bool exactness_conditional = false;       // true if a caller-defined expansion predicate was used
    RunRecord record;
};
EnumerationResult EnumerateFrequent(const std::vector<LabeledGraph>& graphs, const Config& config,
                                    const ExpansionPredicate& expand = {}, const OutputFilter& output = {},
                                    const std::function<void(const GraphPattern&)>& sink = {});

// Complete intents of the retained concepts of a mining result, relative to the declared pattern universe P:
// the intent of a retained extent E is every pattern p ∈ P (same configuration: minimum support, universe, single-vertex
// policy, maximum size, label scheme) with extent(p) ⊇ E.
// Method: constrained enumeration with the built-in expansion predicate "extent contains at least one retained extent".
// This is exact: every supergraph h of g has extent(h) ⊆ extent(g), so a graph whose extent contains no retained extent
// cannot have any supergraph in any intent. Independent of the order in which graphs are processed.
struct IntentResult {
    std::vector<GraphPattern> graph_patterns;              // every frequent graph found by the pass (IDs, graphs, extents)
    std::vector<std::vector<std::size_t>> intents;         // intents[i] = indices into graph_patterns, for mined.patterns[i]
    RunRecord record;
};
// The configuration is taken from mined.record.config (single source of truth).
IntentResult ComputeIntents(const std::vector<LabeledGraph>& graphs, const Result& mined);
// Compatibility overload: `config` must equal mined.record.config exactly, otherwise an Error is thrown.
IntentResult ComputeIntents(const std::vector<LabeledGraph>& graphs, const Config& config, const Result& mined);
// True when two configurations agree in every field that defines a run.
bool SameRunConfiguration(const Config& a, const Config& b);

}  // namespace sgpminer

#endif  // SGPMINER_SGPMINER_HPP_
