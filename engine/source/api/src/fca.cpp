// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// SGP-Miner FCA layer. Uses only the public SGP-Miner API plus the self-contained SHA-256 helper.
#include "sgpminer/fca.hpp"

#include <algorithm>
#include <map>
#include <set>
#include <sstream>
#include <unordered_set>

#include "sha256.hpp"

namespace sgpminer::fca {
namespace {

using Bits = std::vector<std::uint64_t>;

Bits ToBits(const std::vector<std::uint64_t>& members, std::uint64_t universe) {
    Bits b(universe / 64 + (universe % 64 != 0 ? 1 : 0), 0);   // no wrap for a huge universe
    for (auto x : members) {
        if (x >= universe) throw Error("fca: an extent member is outside the object universe");   // an index outside the input graphs is refused
        b[x / 64] |= (1ULL << (x % 64));
    }
    return b;
}
bool StrictSubset(const Bits& a, const Bits& b) {   // a ⊂ b
    bool proper = false;
    for (std::size_t i = 0; i < a.size(); ++i) {
        if (a[i] & ~b[i]) return false;
        if (b[i] & ~a[i]) proper = true;
    }
    return proper;
}
std::vector<std::uint64_t> Members(const Bits& b) {
    std::vector<std::uint64_t> m;
    for (std::size_t i = 0; i < b.size(); ++i)
        for (int k = 0; k < 64; ++k) if (b[i] & (1ULL << k)) m.push_back(i * 64 + k);
    return m;
}
std::string Key(const Bits& b) { return std::string(reinterpret_cast<const char*>(b.data()), b.size() * sizeof(std::uint64_t)); }

// Covers (general, specific) of a family of distinct sets: for each set, the minimal strict supersets.
std::vector<std::pair<std::size_t, std::size_t>> Covers(const std::vector<Bits>& sets) {
    std::vector<std::size_t> size(sets.size());
    for (std::size_t i = 0; i < sets.size(); ++i) size[i] = Members(sets[i]).size();
    std::vector<std::pair<std::size_t, std::size_t>> out;
    for (std::size_t j = 0; j < sets.size(); ++j) {
        std::vector<std::size_t> sup;
        for (std::size_t i = 0; i < sets.size(); ++i) if (i != j && StrictSubset(sets[j], sets[i])) sup.push_back(i);
        std::sort(sup.begin(), sup.end(), [&](std::size_t a, std::size_t b) { return size[a] != size[b] ? size[a] < size[b] : a < b; });
        std::vector<std::size_t> minimal;
        for (std::size_t s : sup) {
            bool has_smaller = false;
            for (std::size_t k : minimal) if (StrictSubset(sets[k], sets[s])) { has_smaller = true; break; }
            if (!has_smaller) minimal.push_back(s);
        }
        for (std::size_t i : minimal) out.push_back({i, j});
    }
    std::sort(out.begin(), out.end());
    return out;
}

LabeledGraph AsGraph(const GraphPattern& p) { LabeledGraph g; g.vertex_labels = p.vertex_labels; g.edges = p.edges; return g; }

std::string JoinSorted(std::vector<std::string> v) {
    std::sort(v.begin(), v.end());
    std::string s;
    for (const auto& x : v) { s += x; s += '\n'; }
    return s;
}
std::string Esc(const std::string& t) {
    std::string o;
    for (char c : t) { if (c == '"' || c == '\\') o.push_back('\\'); o.push_back(c); }
    return o;
}
}  // namespace

std::string UniverseDeclaration::Text() const {
    std::ostringstream o;
    o << "contract=" << graph_contract << ";scheme=" << label_scheme_token.size() << ":" << label_scheme_token << ";min_support="
      << min_support << ";single_vertex=" << (include_single_vertex ? 1 : 0) << ";max_graph_size=" << max_graph_size
      << ";support_universe=" << support_universe;
    return o.str();
}

UniverseDeclaration UniverseDeclaration::FromConfig(const Config& c) {
    UniverseDeclaration u;
    u.label_scheme_token = c.label_scheme.token();
    u.min_support = c.min_support;
    u.include_single_vertex = c.include_single_vertex;
    u.max_graph_size = c.max_graph_size;
    u.support_universe = c.support_universe == SupportUniverse::kAllTransactions ? "all-transactions" : "scientific";
    return u;
}

std::string ObjectStableIdAdapter(const std::string& id_scheme, const std::string& object_id) {
    return "SGPO1A." + detail::Sha256Hex(std::to_string(id_scheme.size()) + ":" + id_scheme + std::to_string(object_id.size()) + ":" + object_id);
}

std::string ObjectStableIdFallback(const LabeledGraph& g, const std::string& token) {
    std::string s = std::string("SGPOF1|contract=") + kGraphContractVersion + "|scheme=" + std::to_string(token.size()) + ":" + token +
                    "|n=" + std::to_string(g.vertex_labels.size()) + "|V:";
    for (const auto& l : g.vertex_labels) s += std::to_string(l.size()) + ":" + l;
    std::vector<std::string> edges;
    for (const auto& e : g.edges) {
        const auto a = std::min(e.a, e.b), b = std::max(e.a, e.b);
        edges.push_back(std::to_string(a) + "-" + std::to_string(b) + ":" + std::to_string(e.label.size()) + ":" + e.label + ";");
    }
    std::sort(edges.begin(), edges.end());
    s += "|E:";
    for (const auto& e : edges) s += e;
    return "SGPO1F." + detail::Sha256Hex(s);
}

ConceptSet FromRun(const std::vector<LabeledGraph>& graphs, const Result& run) {
    const Config& config = run.record.config;   // single source of truth
    ConceptSet s;
    s.universe = UniverseDeclaration::FromConfig(config);
    s.config = config;
    s.run_record = run.record;
    if (run.record.input_graphs != 0 && run.record.input_graphs != graphs.size())
        throw Error("fca::FromRun: the graphs do not match the run (input graph count)");
    if (run.record.object_universe.empty() && run.record.objects > graphs.size())
        throw Error("fca::FromRun: the graphs do not match the run (objects)");
    // the universe is an explicit list of input-graph indices (ascending); prefix-form runs record 0..objects-1.
    std::vector<std::uint64_t> universe = run.record.object_universe;
    if (universe.empty()) for (std::uint64_t i = 0; i < run.record.objects; ++i) universe.push_back(i);
    std::size_t with_id = 0;
    for (const auto& g : graphs) with_id += g.object_id.empty() ? 0 : 1;
    if (with_id != 0 && with_id != graphs.size())
        throw Error("fca::FromRun: either every graph supplies an object_id or none does");
    if (with_id != 0) {
        if (config.object_id_scheme.empty()) throw Error("fca::FromRun: adapter-supplied object IDs require Config::object_id_scheme");
        for (const auto& g : graphs) s.object_ids.push_back(ObjectStableIdAdapter(config.object_id_scheme, g.object_id));
        s.object_id_method = "adapter:" + config.object_id_scheme;
    } else {
        for (const auto& g : graphs) s.object_ids.push_back(ObjectStableIdFallback(g, s.universe.label_scheme_token));
        s.object_id_method = "fallback:as-supplied-serialization";
    }
    for (std::uint64_t x : universe) if (x >= graphs.size()) throw Error("fca::FromRun: an object universe member is not an input graph");   // an index outside the input graphs is refused
    std::vector<std::string> u;
    for (std::uint64_t x : universe) u.push_back(s.object_ids[x]);
    std::string universe_text = "method=" + s.object_id_method + "\nU:\n" + JoinSorted(u);   // sorted multiset (duplicates kept)
    if (s.universe.support_universe == "all-transactions") {
        std::vector<char> in_u(graphs.size(), 0);
        for (std::uint64_t x : universe) in_u[x] = 1;
        std::vector<std::string> extra;
        for (std::size_t k = 0; k < graphs.size(); ++k) if (!in_u[k]) extra.push_back(s.object_ids[k]);
        universe_text += "S:\n" + JoinSorted(extra);
    }
    s.object_universe_id = "SGPU1." + detail::Sha256Hex(universe_text);
    for (const auto& p : run.patterns) for (auto x : p.extent) if (x >= graphs.size()) throw Error("fca::FromRun: an extent member is not an input graph");   // an index outside the input graphs is refused
    for (const auto& p : run.patterns) {
        Concept c;
        c.extent = p.extent;
        c.support = p.support;
        c.delta = p.delta;
        std::vector<std::string> ids;
        for (auto x : p.extent) ids.push_back(s.object_ids[x]);
        c.extent_id = "SGPE1." + detail::Sha256Hex(JoinSorted(ids));
        s.concepts.push_back(std::move(c));
    }
    for (const auto& a : run.arcs) s.sgp_arcs.push_back({a.general, a.specific});
    return s;
}

void AddCompleteIntents(ConceptSet& s, const std::vector<LabeledGraph>& graphs) {
    const Config& config = s.config;
    Result r;
    r.record = s.run_record;
    for (const auto& c : s.concepts) { Pattern p; p.extent = c.extent; p.support = c.support; p.delta = c.delta; r.patterns.push_back(p); }
    r.record = s.run_record;
    IntentResult ir = ComputeIntents(graphs, r);
    s.patterns = std::move(ir.graph_patterns);
    const std::string universe_text = s.universe.Text();
    for (std::size_t i = 0; i < s.concepts.size(); ++i) {
        Concept& c = s.concepts[i];
        c.intent = ir.intents[i];
        std::vector<LabeledGraph> members;
        for (std::size_t j : c.intent) members.push_back(AsGraph(s.patterns[j]));
        c.description.clear();
        for (std::size_t k : MaximalElements(members)) c.description.push_back(c.intent[k]);
        std::vector<std::string> ids;
        for (std::size_t j : c.description) ids.push_back(s.patterns[j].id);
        c.description_id = "SGPD1." + detail::Sha256Hex(s.universe.graph_contract + "\n" + s.universe.label_scheme_token + "\n" + JoinSorted(ids));
        c.instance_id = "SGPI1." + detail::Sha256Hex(c.description_id + "\n" + universe_text + "\n" + s.object_universe_id + "\n" + c.extent_id);
    }
    s.has_intents = true;
}

std::vector<std::pair<std::size_t, std::size_t>> StablePosetCovers(const ConceptSet& s) {
    // Extents are input-graph indices, so the bit universe is the input size.
    const std::uint64_t objects = s.run_record.input_graphs != 0 ? s.run_record.input_graphs : s.run_record.objects;
    std::vector<Bits> sets;
    for (const auto& c : s.concepts) sets.push_back(ToBits(c.extent, objects));
    return Covers(sets);
}

std::vector<EquivalenceClass> EquivalenceClasses(const std::vector<GraphPattern>& population) {
    std::map<std::vector<std::uint64_t>, std::size_t> index;
    std::vector<EquivalenceClass> out;
    for (std::size_t i = 0; i < population.size(); ++i) {
        auto it = index.find(population[i].extent);
        if (it == index.end()) { it = index.emplace(population[i].extent, out.size()).first; out.push_back({population[i].extent, {}, {}}); }
        out[it->second].members.push_back(i);
    }
    for (auto& cls : out) {
        std::vector<LabeledGraph> g;
        for (std::size_t i : cls.members) g.push_back(AsGraph(population[i]));
        for (std::size_t k : MaximalElements(g)) cls.support_closed.push_back(cls.members[k]);
    }
    return out;
}

std::vector<std::vector<std::uint8_t>> ConceptIncidence(const ConceptSet& s, const std::vector<LabeledGraph>& graphs) {
    if (!s.has_intents) throw Error("fca::ConceptIncidence requires descriptions (call AddCompleteIntents first)");
    std::vector<LabeledGraph> pats;
    for (const auto& p : s.patterns) pats.push_back(AsGraph(p));
    std::vector<std::vector<std::uint8_t>> out(graphs.size(), std::vector<std::uint8_t>(s.concepts.size(), 0));
    for (std::size_t h = 0; h < graphs.size(); ++h) {
        std::map<std::size_t, bool> contains;   // per pattern, computed once per graph
        for (std::size_t c = 0; c < s.concepts.size(); ++c) {
            bool all = true;
            for (std::size_t j : s.concepts[c].description) {
                auto it = contains.find(j);
                if (it == contains.end()) it = contains.emplace(j, ContainsPattern(pats[j], graphs[h])).first;
                if (!it->second) { all = false; break; }
            }
            out[h][c] = all ? 1 : 0;
        }
    }
    return out;
}

std::vector<std::vector<std::uint64_t>> PatternIncidence(const std::vector<GraphPattern>& patterns,
                                                         const std::vector<LabeledGraph>& graphs, bool counts) {
    std::vector<std::vector<std::uint64_t>> out(graphs.size(), std::vector<std::uint64_t>(patterns.size(), 0));
    for (std::size_t p = 0; p < patterns.size(); ++p) {
        const LabeledGraph g = AsGraph(patterns[p]);
        for (std::size_t h = 0; h < graphs.size(); ++h)
            out[h][p] = counts ? FindOccurrences(g, graphs[h]).size() : (ContainsPattern(g, graphs[h]) ? 1 : 0);
    }
    return out;
}

std::vector<std::vector<Occurrence>> ConceptOccurrences(const ConceptSet& s, std::size_t concept_index, const LabeledGraph& graph) {
    if (!s.has_intents) throw Error("fca::ConceptOccurrences requires descriptions (call AddCompleteIntents first)");
    std::vector<std::vector<Occurrence>> out;
    for (std::size_t j : s.concepts.at(concept_index).description) out.push_back(FindOccurrences(AsGraph(s.patterns[j]), graph));
    return out;
}

Lattice FullLattice(const std::vector<GraphPattern>& population, std::uint64_t objects, std::size_t limit) {
    Lattice L;
    std::vector<std::uint64_t> all(objects);
    for (std::uint64_t i = 0; i < objects; ++i) all[i] = i;
    std::vector<Bits> closed{ToBits(all, objects)};
    std::unordered_set<std::string> seen{Key(closed[0])};
    std::set<std::vector<std::uint64_t>> distinct;
    for (const auto& p : population) distinct.insert(p.extent);
    for (const auto& ext : distinct) {
        const Bits t = ToBits(ext, objects);
        const std::size_t n = closed.size();
        for (std::size_t i = 0; i < n; ++i) {
            Bits x = closed[i];
            for (std::size_t w = 0; w < x.size(); ++w) x[w] &= t[w];
            if (seen.insert(Key(x)).second) {
                closed.push_back(std::move(x));
                if (limit && closed.size() > limit) { L.complete = false; break; }
            }
        }
        if (!L.complete) break;
    }
    std::sort(closed.begin(), closed.end(), [](const Bits& a, const Bits& b) {
        const auto ma = Members(a), mb = Members(b);
        return ma.size() != mb.size() ? ma.size() > mb.size() : ma < mb; });
    for (const auto& b : closed) L.extents.push_back(Members(b));
    if (L.complete) L.lattice_covers = Covers(closed);
    return L;
}

std::string ToJson(const ConceptSet& s) {
    std::ostringstream o;
    o << "{\"FcaLayer\":\"SGP-Miner FCA F2\",\"UniverseDeclaration\":\"" << Esc(s.universe.Text()) << "\",\"ObjectIdMethod\":\"" << Esc(s.object_id_method) << "\",\"ObjectUniverseId\":\""
      << s.object_universe_id << "\",\"EngineVersion\":\"" << Esc(s.run_record.engine_version) << "\",\"Objects\":" << s.run_record.objects
      << ",\"FinalThreshold\":" << s.run_record.final_threshold << ",\"Provenance\":{";
    std::size_t k = 0;
    for (const auto& [key, v] : s.run_record.provenance) o << (k++ ? "," : "") << "\"" << Esc(key) << "\":\"" << Esc(v) << "\"";
    o << "},\"Concepts\":[";
    for (std::size_t i = 0; i < s.concepts.size(); ++i) {
        const auto& c = s.concepts[i];
        o << (i ? "," : "") << "\n {\"Index\":" << i << ",\"Support\":" << c.support << ",\"Delta\":" << c.delta << ",\"ExtentId\":\"" << c.extent_id
          << "\",\"DescriptionId\":\"" << c.description_id << "\",\"InstanceId\":\"" << c.instance_id << "\",\"Extent\":[";
        for (std::size_t j = 0; j < c.extent.size(); ++j) o << (j ? "," : "") << c.extent[j];
        o << "],\"Description\":[";
        for (std::size_t j = 0; j < c.description.size(); ++j) o << (j ? "," : "") << "\"" << s.patterns[c.description[j]].id << "\"";
        o << "],\"IntentSize\":" << c.intent.size() << "}";
    }
    o << "],\n\"SgpArcs\":[";
    for (std::size_t i = 0; i < s.sgp_arcs.size(); ++i) o << (i ? "," : "") << "[" << s.sgp_arcs[i].first << "," << s.sgp_arcs[i].second << "]";
    o << "],\n\"Patterns\":[";
    for (std::size_t i = 0; i < s.patterns.size(); ++i) o << (i ? "," : "") << "\"" << s.patterns[i].id << "\"";
    o << "]}\n";
    return o.str();
}

ConceptSet FromRun(const std::vector<LabeledGraph>& graphs, const Config& config, const Result& run) {
    if (!SameRunConfiguration(config, run.record.config))
        throw Error("fca::FromRun: the supplied configuration differs from the run configuration (the run configuration is the single source of truth)");
    return FromRun(graphs, run);
}

void AddCompleteIntents(ConceptSet& s, const std::vector<LabeledGraph>& graphs, const Config& config) {
    if (!SameRunConfiguration(config, s.config))
        throw Error("fca::AddCompleteIntents: the supplied configuration differs from the run configuration");
    AddCompleteIntents(s, graphs);
}

}  // namespace sgpminer::fca
