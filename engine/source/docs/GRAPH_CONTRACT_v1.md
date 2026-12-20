# SGP-Miner Graph Contract v1

**Status:** the graph contract of the SGP-Miner core. The core supports exactly the graph class defined
here. A new domain that can be represented faithfully under this contract needs only an adapter and a label scheme, not a
change to the mining core. A domain that needs a different mathematical graph class (directed graphs, multigraphs,
hypergraphs, weighted or continuous attributes, temporal structure, …) requires a new contract version and, possibly, a core
extension. **Core changes are driven by changes in the mathematical graph model, never by application names.**

## 1. Input collection
- A finite, ordered sequence of host graphs G₀, …, G_{N−1}. The **object index** of a host graph is its position in the
  sequence (0-based). No other graph identifier is used by the core. Identifiers from the source data belong in provenance.
- The **scientific universe** is objects 0 … U−1, with U ≤ N (`Config::objects`; 0 means U = N). Support and extents are
  computed over the universe, except with the explicit option `support_universe = all transactions`.

## 2. Host graphs
| Property | Contract v1 |
|---|---|
| Finite | yes |
| Simple | yes: no self-loops, no parallel edges (violations are rejected as errors) |
| Direction | undirected; an edge (a, b) is the same as (b, a) |
| Connectivity | host graphs **may be disconnected**; isolated vertices are allowed; an empty graph is allowed |
| Vertex labels | **mandatory**, exactly one per vertex |
| Edge labels | **mandatory**, exactly one per edge; the empty string is a valid label (e.g. for unlabelled edges) |
| Label values | discrete, opaque byte strings, compared only for equality (and by byte order for identifiers). Vertex and edge labels are separate namespaces. The core never interprets label meaning. |
| Vertex numbering | 0 … n−1 within each host graph; used only to state edges and occurrences |

**File form (t/v/e):** `t # <id>` starts a graph, `v <local-id> <label>` adds a vertex, `e <a> <b> <label>` adds an edge. In
this file form labels are integer tokens. Malformed records are rejected (fail closed). Graph position in the file is the
object index; the `<id>` field is not used for ordering.

## 3. Patterns and occurrences
- **Patterns** are connected labelled graphs under the same rules, with at least one vertex.
- An **occurrence** of pattern P in host graph G is an injective map φ from the vertices of P to the vertices of G that
  preserves vertex labels, and maps every edge {u, v} of P with label ℓ to an edge {φ(u), φ(v)} of G with label ℓ. This is
  subgraph isomorphism, **not induced**: G may contain further edges between the images.
- In results, an occurrence is given as (host object index, host vertex for each pattern vertex in the pattern's canonical
  numbering). Its generic meaning is always *pattern vertex → host-graph vertex*; adapters may interpret vertices as atoms,
  concepts or anything else.
- The **extent** of a pattern is the set of object indices (within the universe) with at least one occurrence. **Support**
  is the size of the extent.

## 4. Sameness and identity
- Two labelled graphs are **the same pattern** exactly when they are isomorphic by a bijection preserving vertex labels,
  edges and edge labels.
- **Persistent identifier (SGP1):** `SGP1.<label-scheme token>.<SHA-256 of the canonical serialization>`. It depends only
  on the labelled graph and the declared label scheme. It never depends on dataset, object order, discovery order,
  threshold, run, split or domain.

## 5. Determinism
For identical input sequences and configuration, the core produces identical results: pattern order, arcs, identifiers, and
byte-identical result serialization.

## 6. What is outside Contract v1
Directed edges, multi-edges, self-loops, hyperedges, multiple labels per element without a label scheme, numeric or continuous
attributes, and temporal graphs. Adapters may encode some of these faithfully within v1. For example, a directed relation
s→o with relation r can become a relation vertex labelled r, joined to s by an edge labelled `subj` and to o by an edge
labelled `obj`. Whether such an encoding is faithful for a given scientific purpose is the adapter's responsibility and must
be documented in that adapter's label scheme.
