// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// see tiny_loader.hpp for the contract this implements.
// Written from the tiny-loader specification.

#include "stablegraph/track_a/tiny_loader.hpp"

#include <optional>
#include <sstream>
#include <vector>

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

GraphDatabase LoadTinyGraphDatabase(std::istream& in) {
    GraphDatabase db;
    bool have_current_graph = false;
    std::optional<GraphBuilder> current;
    std::string line;
    int line_no = 0;

    auto FlushCurrent = [&]() {
        if (have_current_graph && current.has_value()) {
            db.AddGraph(current->Build());
        }
        current.reset();
        have_current_graph = false;
    };

    while (std::getline(in, line)) {
        ++line_no;
        // Trim trailing carriage return (tolerate CRLF input) — this is
        // whitespace hygiene, not format inference.
        if (!line.empty() && line.back() == '\r') line.pop_back();

        if (line.empty() || line[0] == '#') {
            continue;
        }

        std::istringstream iss(line);
        std::string kind;
        iss >> kind;

        if (kind == "GRAPH") {
            std::string rest;
            if (iss >> rest) {
                std::ostringstream oss;
                oss << "LoadTinyGraphDatabase: line " << line_no << ": 'GRAPH' takes no arguments";
                throw TinyLoaderError(oss.str());
            }
            FlushCurrent();
            current.emplace();
            have_current_graph = true;
            continue;
        }

        if (!have_current_graph) {
            std::ostringstream oss;
            oss << "LoadTinyGraphDatabase: line " << line_no
                << ": '" << kind << "' encountered before any 'GRAPH' line";
            throw TinyLoaderError(oss.str());
        }

        if (kind == "V") {
            std::string label_token;
            std::string extra;
            if (!(iss >> label_token) || (iss >> extra)) {
                std::ostringstream oss;
                oss << "LoadTinyGraphDatabase: line " << line_no
                    << ": malformed 'V' record (expected exactly one label token)";
                throw TinyLoaderError(oss.str());
            }
            const LabelId label = db.VertexLabelInterner().Intern(label_token);
            current->AddVertex(label);
            continue;
        }

        if (kind == "E") {
            std::string src_tok, dst_tok, label_token, extra;
            if (!(iss >> src_tok >> dst_tok >> label_token) || (iss >> extra)) {
                std::ostringstream oss;
                oss << "LoadTinyGraphDatabase: line " << line_no
                    << ": malformed 'E' record (expected <src> <dst> <label>)";
                throw TinyLoaderError(oss.str());
            }
            const auto src = ParseUnsignedToken(src_tok);
            const auto dst = ParseUnsignedToken(dst_tok);
            if (!src.has_value() || !dst.has_value()) {
                std::ostringstream oss;
                oss << "LoadTinyGraphDatabase: line " << line_no
                    << ": malformed 'E' record (endpoints must be non-negative integers)";
                throw TinyLoaderError(oss.str());
            }
            const LabelId label = db.EdgeLabelInterner().Intern(label_token);
            // AddEdge itself fail-closed validates self-loop/parallel-
            // edge/endpoint-range — propagated, not re-checked here.
            current->AddEdge(static_cast<VertexId>(*src), static_cast<VertexId>(*dst), label);
            continue;
        }

        std::ostringstream oss;
        oss << "LoadTinyGraphDatabase: line " << line_no << ": unrecognized record kind '" << kind << "'";
        throw TinyLoaderError(oss.str());
    }

    FlushCurrent();
    return db;
}

}  // namespace stablegraph::track_a
