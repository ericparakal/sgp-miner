// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Generic t/v/e labelled-graph reader — see tve_graph_reader.hpp for the format contract. Written
// from the t/v/e format specification of this project.
//

#include "stablegraph/track_a/tve_graph_reader.hpp"

#include <map>
#include <optional>
#include <sstream>

#include "stablegraph/track_a/graph.hpp"

namespace stablegraph::track_a {

namespace {

std::optional<std::uint64_t> ParseUnsignedToken(const std::string& tok) {
    if (tok.empty() || tok.find_first_not_of("0123456789") != std::string::npos) {
        return std::nullopt;
    }
    try {
        return std::stoull(tok);
    } catch (...) {
        return std::nullopt;
    }
}

}  // namespace

GraphDatabase LoadTveGraphDatabase(std::istream& in) {
    GraphDatabase db;
    bool have_current_graph = false;
    std::optional<GraphBuilder> current;
    std::map<std::uint64_t, VertexId> local_to_vid;
    std::string line;
    int line_no = 0;

    auto FlushCurrent = [&]() {
        if (have_current_graph && current.has_value()) {
            db.AddGraph(current->Build());
        }
        current.reset();
        local_to_vid.clear();
        have_current_graph = false;
    };

    while (std::getline(in, line)) {
        ++line_no;
        // Tolerate CRLF — whitespace
        // hygiene, not format inference.
        if (!line.empty() && line.back() == '\r') line.pop_back();

        if (line.empty()) {
            std::ostringstream oss;
            oss << "LoadTveGraphDatabase: line " << line_no
                << ": blank line is not a valid record in this format";
            throw TveGraphReaderError(oss.str());
        }

        std::istringstream iss(line);
        std::string kind;
        iss >> kind;

        if (kind == "t") {
            std::string hash_tok, id_tok, extra;
            if (!(iss >> hash_tok >> id_tok) || hash_tok != "#" || (iss >> extra)) {
                std::ostringstream oss;
                oss << "LoadTveGraphDatabase: line " << line_no
                    << ": malformed 't' record (expected 't # <id>')";
                throw TveGraphReaderError(oss.str());
            }
            if (!ParseUnsignedToken(id_tok).has_value()) {
                std::ostringstream oss;
                oss << "LoadTveGraphDatabase: line " << line_no
                    << ": malformed 't' record (transaction id must be a non-negative integer)";
                throw TveGraphReaderError(oss.str());
            }
            FlushCurrent();
            current.emplace();
            have_current_graph = true;
            continue;
        }

        if (!have_current_graph) {
            std::ostringstream oss;
            oss << "LoadTveGraphDatabase: line " << line_no
                << ": '" << kind << "' encountered before any 't # <id>' line";
            throw TveGraphReaderError(oss.str());
        }

        if (kind == "v") {
            std::string id_tok, label_tok, extra;
            if (!(iss >> id_tok >> label_tok) || (iss >> extra)) {
                std::ostringstream oss;
                oss << "LoadTveGraphDatabase: line " << line_no
                    << ": malformed 'v' record (expected 'v <id> <label>')";
                throw TveGraphReaderError(oss.str());
            }
            const auto local_id = ParseUnsignedToken(id_tok);
            const auto label_val = ParseUnsignedToken(label_tok);
            if (!local_id.has_value() || !label_val.has_value()) {
                std::ostringstream oss;
                oss << "LoadTveGraphDatabase: line " << line_no
                    << ": malformed 'v' record (id and label must be non-negative integers)";
                throw TveGraphReaderError(oss.str());
            }
            if (local_to_vid.count(*local_id) != 0) {
                std::ostringstream oss;
                oss << "LoadTveGraphDatabase: line " << line_no
                    << ": duplicate local vertex id " << *local_id << " within the same transaction";
                throw TveGraphReaderError(oss.str());
            }
            const LabelId label = db.VertexLabelInterner().Intern(std::to_string(*label_val));
            const VertexId vid = current->AddVertex(label);
            local_to_vid[*local_id] = vid;
            continue;
        }

        if (kind == "e") {
            std::string src_tok, dst_tok, label_tok, extra;
            if (!(iss >> src_tok >> dst_tok >> label_tok) || (iss >> extra)) {
                std::ostringstream oss;
                oss << "LoadTveGraphDatabase: line " << line_no
                    << ": malformed 'e' record (expected 'e <src> <dst> <label>')";
                throw TveGraphReaderError(oss.str());
            }
            const auto src_local = ParseUnsignedToken(src_tok);
            const auto dst_local = ParseUnsignedToken(dst_tok);
            const auto label_val = ParseUnsignedToken(label_tok);
            if (!src_local.has_value() || !dst_local.has_value() || !label_val.has_value()) {
                std::ostringstream oss;
                oss << "LoadTveGraphDatabase: line " << line_no
                    << ": malformed 'e' record (endpoints and label must be non-negative integers)";
                throw TveGraphReaderError(oss.str());
            }
            const auto src_it = local_to_vid.find(*src_local);
            const auto dst_it = local_to_vid.find(*dst_local);
            if (src_it == local_to_vid.end() || dst_it == local_to_vid.end()) {
                std::ostringstream oss;
                oss << "LoadTveGraphDatabase: line " << line_no
                    << ": 'e' record references an undeclared local vertex id in this transaction";
                throw TveGraphReaderError(oss.str());
            }
            const LabelId label = db.EdgeLabelInterner().Intern(std::to_string(*label_val));
            // AddEdge itself fail-closed validates self-loop/parallel-
            // edge/endpoint-range — propagated, not re-checked here.
            current->AddEdge(src_it->second, dst_it->second, label);
            continue;
        }

        std::ostringstream oss;
        oss << "LoadTveGraphDatabase: line " << line_no
            << ": unrecognized record kind '" << kind << "'";
        throw TveGraphReaderError(oss.str());
    }

    FlushCurrent();
    return db;
}

}  // namespace stablegraph::track_a
