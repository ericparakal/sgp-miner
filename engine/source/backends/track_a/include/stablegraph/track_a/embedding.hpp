// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// StableGraph Engine — Embedding.
//
// Written from the embedding requirements. An
// Embedding identifies a transaction/host GraphId plus a total,
// injective mapping from every pattern vertex to one host-graph vertex.
// The engine retains ALL distinct injective embeddings — never quotiented by
// pattern automorphism, never reduced to one orientation, never
// deduplicated except for exact-duplicate mapping records.

#ifndef STABLEGRAPH_TRACK_A_EMBEDDING_HPP_
#define STABLEGRAPH_TRACK_A_EMBEDDING_HPP_

#include <cstdint>
#include <initializer_list>
#include <stdexcept>
#include <vector>

#include "stablegraph/track_a/graph.hpp"
#include "stablegraph/track_a/graph_database.hpp"

namespace stablegraph::track_a {

struct Embedding {
    GraphId graph_id;
    // pattern_to_host[p] = the host VertexId that pattern vertex p maps
    // to. Total over 0..pattern_vertex_count-1; injective (validated at
    // construction sites, not by this struct itself).
    std::vector<VertexId> pattern_to_host;

    bool operator==(const Embedding& other) const noexcept {
        return graph_id == other.graph_id && pattern_to_host == other.pattern_to_host;
    }
};

// True iff `mapping` is injective (no repeated host vertex).
// Compact occurrence storage.
// All occurrences of one pattern have the same width (the pattern's vertex count), so they
// are stored contiguously: one graph id per occurrence plus one flat array of mappings.
// The exact pattern-vertex -> host-vertex mapping of every occurrence is kept verbatim
// (mapping(i)[p] == old Embedding::pattern_to_host[p]); nothing is reconstructed or
// approximated. Element access and iteration yield Embedding values for compatibility.
class EmbeddingStore {
public:
    EmbeddingStore() = default;
    EmbeddingStore(std::initializer_list<Embedding> list) { for (const Embedding& e : list) push_back(e); }
    EmbeddingStore& operator=(std::initializer_list<Embedding> list) {
        clear();
        for (const Embedding& e : list) push_back(e);
        return *this;
    }
    std::size_t size() const noexcept { return graph_ids_.size(); }
    bool empty() const noexcept { return graph_ids_.empty(); }
    std::uint32_t width() const noexcept { return width_; }
    GraphId graph_id(std::size_t i) const { return graph_ids_[i]; }
    const VertexId* mapping(std::size_t i) const { return flat_.data() + i * static_cast<std::size_t>(width_); }
    void push_back(GraphId gid, const VertexId* map, std::uint32_t width) {
        if (graph_ids_.empty()) width_ = width;
        else if (width != width_) throw std::logic_error("EmbeddingStore: occurrences of one pattern must have equal width");
        graph_ids_.push_back(gid);
        flat_.insert(flat_.end(), map, map + width);
    }
    void push_back(const Embedding& e) {
        push_back(e.graph_id, e.pattern_to_host.data(), static_cast<std::uint32_t>(e.pattern_to_host.size()));
    }
    Embedding operator[](std::size_t i) const {
        return Embedding{graph_ids_[i], std::vector<VertexId>(mapping(i), mapping(i) + width_)};
    }
    class const_iterator {
    public:
        const_iterator(const EmbeddingStore* s, std::size_t i) : s_(s), i_(i) {}
        Embedding operator*() const { return (*s_)[i_]; }
        const_iterator& operator++() { ++i_; return *this; }
        bool operator!=(const const_iterator& o) const { return i_ != o.i_; }
        bool operator==(const const_iterator& o) const { return i_ == o.i_; }
    private:
        const EmbeddingStore* s_;
        std::size_t i_;
    };
    const_iterator begin() const { return const_iterator(this, 0); }
    const_iterator end() const { return const_iterator(this, size()); }
    void clear() { graph_ids_.clear(); flat_.clear(); width_ = 0; }
    void shrink_to_fit() { graph_ids_.shrink_to_fit(); flat_.shrink_to_fit(); }
    // Removes exact duplicates (same graph id and same mapping), keeping first occurrences in order.
    void DeduplicateExact();
private:
    std::vector<GraphId> graph_ids_;
    std::vector<VertexId> flat_;
    std::uint32_t width_ = 0;
};

bool IsInjective(const std::vector<VertexId>& mapping);

// True iff `mapping`, interpreted as pattern-vertex -> host-vertex,
// is a valid embedding of `pattern` into `host`: total, injective,
// vertex labels agree, every pattern edge maps to a host edge with the
// matching edge label.
bool IsValidEmbedding(const Graph& pattern, const Graph& host, const std::vector<VertexId>& mapping);

// Removes exact-duplicate Embedding records (same graph_id AND same
// mapping) from `embeddings`, preserving first-occurrence order.
// Embeddings that differ in ANY mapping entry are NEVER removed by
// this function, even if related by a pattern automorphism.
void DeduplicateExact(std::vector<Embedding>& embeddings);

}  // namespace stablegraph::track_a

#endif  // STABLEGRAPH_TRACK_A_EMBEDDING_HPP_
