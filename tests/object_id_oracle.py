"""Test oracle (rc25 Pass B step 5): the object-id fallback derivation (fca.cpp ObjectStableIdFallback), written
independently of the package's one implementation (sgpminer._rules.object_ids). Moved here VERBATIM from
lib/streaming_interchange.py, where it had no product caller (Pass B step 5)."""
import hashlib


def object_stable_id_fallback(graph, token, graph_contract):
    """fca.cpp:96 ObjectStableIdFallback, reproduced exactly.

        "SGPOF1|contract=" + contract + "|scheme=" + len(token) + ":" + token
        + "|n=" + len(vertex_labels) + "|V:" + for each label: len+":"+label
        + "|E:" + sorted("min-max:len:label;") for each edge
      -> "SGPO1F." + sha256hex

    A public helper kept with its rc20 signature and behaviour. No save route and no other function of this
    module calls it: a save derives its object identities once, in the save request (sgpminer._rules.object_ids).
    """
    # LENGTH PREFIXES ARE BYTE COUNTS, not character counts. fca.cpp uses
    # std::string::size(), which is bytes; Python len() on a str is characters. The two
    # agree for ASCII labels and diverge for every non-ASCII one. Confirmed against the
    # engine's serializer: for labels outside ASCII the byte-length form reproduces the
    # engine's identifier and the character-length form does not. Compared with the save
    # request's derivation, non-ASCII labels included, in tests/test_save_contract_matrix.py.
    def _n(s):
        return len(s.encode("utf-8"))

    parts = ["SGPOF1|contract=", graph_contract, "|scheme=", str(_n(token)), ":",
             token, "|n=", str(len(graph["vertex_labels"])), "|V:"]
    for lab in graph["vertex_labels"]:
        parts.append(str(_n(lab)))
        parts.append(":")
        parts.append(lab)
    edges = []
    for e in graph["edges"]:
        a, b, lab = e[0], e[1], e[2]
        lo, hi = (a, b) if a <= b else (b, a)
        edges.append("%d-%d:%d:%s;" % (lo, hi, _n(lab), lab))
    edges.sort()
    parts.append("|E:")
    parts.extend(edges)
    s = "".join(parts)
    return "SGPO1F." + hashlib.sha256(s.encode("utf-8")).hexdigest()


def run_graphs_sha256(s, graphs):
    """The run digest of a labelled population as package `s` derives it (RULES' reader and digest), or None. Pass C:
    the package's private _graphs_sha256 had no product caller and was removed; this is its text, for the tests."""
    reads = s._binding_reads(graphs)
    return None if reads is None else s._r.graphs_digest(reads)
