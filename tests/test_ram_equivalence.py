#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Serializer equivalence: sgpminer.save_result vs the standalone
save_result_streaming.

The streaming serializer is checked against the original serializer as the
behavioral authority.

Notes on what this suite proves:

  1. SINGLE-VERTEX DETECTION.  Single-vertex patterns are counted from mine()["graph_patterns"]
     (keys: canonical, edges, extent, id, occurrences, vertex_labels); the entries of
     mine()["patterns"] carry only 'delta', 'extent' and 'support'.  The 'main' corpus
     yields 6 stable single-vertex patterns.

  2. SINGLE-VERTEX GATE.  The run FAILS if no case actually produced a stable single-vertex
     pattern, so that include_single_vertex=True cannot be reported as exercised without
     a qualifying pattern.

  3. OBJECT IDENTITY CHECKS MADE EXPLICIT: the fallback object
     identifiers must carry the 'SGPO1F.' prefix, must equal sha256 of the object's
     as-supplied serialization, and universe.object_id_method must read
     'fallback:as-supplied-serialization' in BOTH files.

The ORIGINAL serializer remains the only oracle.  One mining run feeds both serializers,
so any difference is the serializer's and not the engine's.  The C++ engine is
used exactly as shipped and no reference artifact is modified.
"""
import gzip, hashlib, json, os, shutil, sys, tempfile, unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.environ.get("SGP_PKG") or os.path.dirname(_HERE)
STREAM_DIR = os.environ.get("STREAM_DIR") or os.path.join(PKG, "lib")
IN_ROOT = os.environ.get("IN_ROOT") or os.path.join(_HERE, "data", "ram")
sys.path[:0] = [os.path.join(PKG, "engine", "prebuilt"), os.path.join(PKG, "lib")]
if STREAM_DIR not in sys.path:
    sys.path.insert(0, STREAM_DIR)

import sgpminer
from streaming_interchange import save_result_streaming

PASS = FAIL = 0
SV_TOTAL = 0          # stable single-vertex patterns seen across all cases


def rec(name, ok, detail=""):
    global PASS, FAIL
    if ok: PASS += 1
    else:  FAIL += 1
    print("  %-4s %s%s" % ("PASS" if ok else "FAIL", name, ("  -- " + detail) if detail else ""))


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def load(p):
    with gzip.open(p, "rb") as f: return json.loads(f.read().decode())


def canon(o):
    """Order-insensitive canonical form for semantic comparison."""
    if isinstance(o, dict):  return {k: canon(v) for k, v in sorted(o.items())}
    if isinstance(o, list):
        c = [canon(v) for v in o]
        try:    return sorted(c, key=lambda v: json.dumps(v, sort_keys=True))
        except Exception: return c
    return o


def count_single_vertex(mined):
    """CORRECTED detector: graph structure is in 'graph_patterns', not 'patterns'."""
    gp = mined.get("graph_patterns") or []
    sv = [g for g in gp
          if len(g.get("vertex_labels") or []) == 1 and not (g.get("edges") or [])]
    return len(gp), sv


CFG = dict(min_support=12, delta_threshold=5, max_pattern_number=100000,
           include_single_vertex=True, support_universe="scientific",
           tie_rule="fail", adjust_threshold=True)


def check_object_identity(name, doc, which):
    """Explicitly verify the SGPO1F. fallback identifiers and the original
    object_id_method."""
    uni = doc.get("universe") or {}
    method = uni.get("object_id_method")
    rec("%s[%s]: universe.object_id_method == 'fallback:as-supplied-serialization'" % (name, which),
        method == "fallback:as-supplied-serialization", repr(method))
    ids = uni.get("object_stable_ids")
    if ids is None:
        for k in ("object_ids", "stable_ids", "objects"):
            if isinstance(uni.get(k), list): ids = uni[k]; break
    if not isinstance(ids, list) or not ids:
        rec("%s[%s]: universe carries a non-empty object id list" % (name, which), False,
            "universe keys: %s" % sorted(uni))
        return None
    rec("%s[%s]: every object id carries the 'SGPO1F.' fallback prefix" % (name, which),
        all(isinstance(i, str) and i.startswith("SGPO1F.") for i in ids),
        "%d ids, e.g. %s" % (len(ids), ids[0]))
    scheme = (doc.get("mining_parameters") or {}).get("object_id_scheme")
    rec("%s[%s]: mining_parameters.object_id_scheme is the default ''" % (name, which),
        scheme == "", repr(scheme))
    return ids


def check_fallback_recomputation(name, graphs, ids):
    """The fallback id must be sha256 over fca.cpp:96's ObjectStableIdFallback string.

    Recomputed here from the documented construction, independently of either
    serializer's code.  LIMITATION: this verifies that the ids match the documented
    construction, not that the construction itself is what the C++ does -- the latter
    is established by the byte-identity of the two files, where the ORIGINAL is the
    authority.  Length prefixes are BYTE counts (std::string::size()), not character
    counts; the character-count form was an earlier defect and is what this check
    caught."""
    CONTRACT, TOKEN = "GC1", "raw"

    def n(s):
        return len(s.encode("utf-8"))

    def fallback(g):
        p = ["SGPOF1|contract=", CONTRACT, "|scheme=", str(n(TOKEN)), ":", TOKEN,
             "|n=", str(len(g["vertex_labels"])), "|V:"]
        for lab in g["vertex_labels"]:
            p += [str(n(lab)), ":", lab]
        ed = []
        for e in g["edges"]:
            a, b, lab = e[0], e[1], e[2]
            lo, hi = (a, b) if a <= b else (b, a)
            ed.append("%d-%d:%d:%s;" % (lo, hi, n(lab), lab))
        ed.sort()
        p += ["|E:"] + ed
        return "SGPO1F." + hashlib.sha256("".join(p).encode("utf-8")).hexdigest()

    want = [fallback(g) for g in graphs]
    ok = want == list(ids)
    if ok:
        rec("%s: fallback ids == 'SGPO1F.' + sha256(as-supplied serialization)" % name, True,
            "%d ids recomputed independently" % len(want))
    else:
        first = next((i for i in range(min(len(want), len(ids))) if want[i] != ids[i]), None)
        rec("%s: fallback ids == 'SGPO1F.' + sha256(as-supplied serialization)" % name, False,
            "len %d vs %d; first mismatch at %s" % (len(want), len(ids), first))


def run_case(name, graphs_path, cfg, outdir):
    global SV_TOTAL
    print("\n=== case %s ===" % name)
    with open(graphs_path) as f: graphs = json.load(f)["graphs"]
    print("  graphs: %d   config: %s" % (len(graphs), json.dumps(cfg, sort_keys=True)))
    try:
        mined = sgpminer.mine(graphs, **cfg)
    except Exception as e:
        rec("%s: mining completes" % name, False, "%s: %s" % (type(e).__name__, e)); return
    ngp, sv = count_single_vertex(mined)
    SV_TOTAL += len(sv)
    rec("%s: mining completes" % name, True,
        "%d stable patterns, %d graph_patterns, %d single-vertex" %
        (len(mined.get("patterns") or []), ngp, len(sv)))
    for g in sv:
        print("       single-vertex: labels=%s canonical=%s" %
              (g.get("vertex_labels"), g.get("canonical")))

    os.makedirs(outdir, exist_ok=True)
    a = os.path.join(outdir, "original.json.gz")
    b = os.path.join(outdir, "streaming.json.gz")
    try:
        sgpminer.save_result(mined, graphs, a, label_scheme=sgpminer.RAW_LABEL_SCHEME, **cfg)
    except Exception as e:
        rec("%s: ORIGINAL save_result succeeds" % name, False, "%s: %s" % (type(e).__name__, e)); return
    rec("%s: ORIGINAL save_result succeeds" % name, True, "%d bytes" % os.path.getsize(a))
    try:
        save_result_streaming(mined, graphs, b, label_scheme=sgpminer.RAW_LABEL_SCHEME, **cfg)
    except Exception as e:
        rec("%s: CORRECTED save_result_streaming succeeds" % name, False,
            "%s: %s" % (type(e).__name__, e)); return
    rec("%s: CORRECTED save_result_streaming succeeds" % name, True, "%d bytes" % os.path.getsize(b))

    # ---- BYTE comparison ------------------------------------------------------
    ha, hb = sha(a), sha(b)
    rec("%s: files are BYTE-identical" % name, ha == hb,
        ("sha256 %s" % ha[:16]) if ha == hb
        else ("original %s vs streaming %s" % (ha[:16], hb[:16])))

    # ---- SEMANTIC comparison -------------------------------------------------
    try:
        da, db = load(a), load(b)
    except Exception as e:
        rec("%s: both files parse as gzip JSON" % name, False, "%s: %s" % (type(e).__name__, e)); return
    rec("%s: both files parse as gzip JSON" % name, True, "")
    rec("%s: identical top-level key sets" % name, sorted(da) == sorted(db),
        "original %s" % sorted(da))
    rec("%s: content_sha256 agrees" % name,
        da.get("content_sha256") == db.get("content_sha256"),
        str(da.get("content_sha256"))[:16])

    # The interchange document keeps its patterns under "scientific".
    pa = (da.get("scientific") or {}).get("patterns") or []; pb = (db.get("scientific") or {}).get("patterns") or []
    rec("%s: same pattern count" % name, len(pa) == len(pb), "%d vs %d" % (len(pa), len(pb)))
    rec("%s: saved pattern count equals mined count" % name, len(pa) == len(mined.get("patterns") or []), "%d saved, %d mined" % (len(pa), len(mined.get("patterns") or [])))

    def key(p): return p.get("pattern_id") or json.dumps(canon(p), sort_keys=True)
    ka = {key(p): p for p in pa}; kb = {key(p): p for p in pb}
    rec("%s: identical pattern identity sets" % name, set(ka) == set(kb),
        "%d identities" % len(ka))
    for field in ("support", "delta", "vertex_labels", "edges", "extent", "canonical",
                  "occurrences", "extent_object_indices", "intent_size", "id"):
        present = [k for k in ka if field in ka[k]]
        if not present: continue
        bad = [k for k in present if canon(ka[k].get(field)) != canon(kb.get(k, {}).get(field))]
        rec("%s: '%s' agrees on every pattern" % (name, field), not bad,
            "%d patterns compared%s" % (len(present),
            ("" if not bad else ", %d differ" % len(bad))))

    for field in sorted(set(da) - {"patterns", "content_sha256"}):
        rec("%s: top-level '%s' agrees" % (name, field),
            canon(da.get(field)) == canon(db.get(field)), "")

    # ---- object identity, explicitly ------------------------------------------
    ids_a = check_object_identity(name, da, "original")
    ids_b = check_object_identity(name, db, "corrected")
    rec("%s: object id lists are identical between the two serializers" % name,
        ids_a is not None and ids_a == ids_b,
        "%s ids" % (len(ids_a) if ids_a else "no"))
    if ids_a:
        check_fallback_recomputation(name, graphs, ids_a)


def main(outroot=None, inp=None):
    global PASS, FAIL, SV_TOTAL
    PASS = FAIL = SV_TOTAL = 0
    outroot = outroot or os.environ.get("OUT_ROOT") or tempfile.mkdtemp(prefix="sgpram-")
    inp = inp or IN_ROOT
    print("SGP-Miner standalone serializer equivalence")
    print("  engine         : %s" % sgpminer.ENGINE_VERSION)
    print("  package        : %s" % PKG)
    print("  serializer     : %s" % os.path.join(STREAM_DIR, "streaming_interchange.py"))
    print("  serializer sha : %s" % sha(os.path.join(STREAM_DIR, "streaming_interchange.py")))

    run_case("main",    os.path.join(inp, "synthetic_main.json"),    CFG, os.path.join(outroot, "main"))
    run_case("single",  os.path.join(inp, "synthetic_single.json"),
             {**CFG, "min_support": 6}, os.path.join(outroot, "single"))
    run_case("special", os.path.join(inp, "synthetic_special.json"),
             {**CFG, "min_support": 2}, os.path.join(outroot, "special"))
    run_case("tiny",    os.path.join(inp, "synthetic_tiny.json"),
             {**CFG, "min_support": 1}, os.path.join(outroot, "tiny"))
    run_case("one",     os.path.join(inp, "synthetic_one.json"),
             {**CFG, "min_support": 1}, os.path.join(outroot, "one"))
    run_case("nofreq",  os.path.join(inp, "synthetic_tiny.json"),
             {**CFG, "min_support": 999}, os.path.join(outroot, "nofreq"))
    # A corpus designed so that exactly one stable pattern exists and it is
    # single-vertex.
    run_case("svertex", os.path.join(inp, "synthetic_svertex.json"),
             {**CFG, "min_support": 20}, os.path.join(outroot, "svertex"))
    # large case: 20,000 graphs / 191,952 extent elements, the RAM-benchmark corpus
    run_case("large",   os.path.join(inp, "synthetic_ram.json"),
             {**CFG, "min_support": 4000}, os.path.join(outroot, "large"))

    print("\n=== single-vertex gate ===")
    rec("a stable SINGLE-VERTEX pattern was actually produced and serialized",
        SV_TOTAL > 0, "%d across all cases" % SV_TOTAL)

    print("\n=== totals: PASS=%d FAIL=%d ===" % (PASS, FAIL))
    return 1 if FAIL else 0


class RamSerializerEquivalence(unittest.TestCase):
    """The equivalence suite (held; not in the default set of tests/run_tests.py, and not run by any script).

    Run directly (python3 tests/test_ram_equivalence.py), the module prints the full per-check report to standard
    output and leaves its output files in a new temporary folder (or in OUT_ROOT when that is set). This test method,
    run through unittest, writes the output files to a temporary folder that it removes afterwards; the report still
    goes to standard output.
    """

    def test_streaming_serializer_is_equivalent_to_the_engines(self):
        out = tempfile.mkdtemp(prefix="sgpram-")
        try:
            rc = main(outroot=out)
        finally:
            shutil.rmtree(out, ignore_errors=True)
        self.assertEqual(rc, 0, "the streaming serializer is NOT equivalent to the "
                                "engine's save_result; run this module directly for "
                                "the per-check report")


if __name__ == "__main__":
    sys.exit(main())

