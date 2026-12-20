# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""READ-ONLY: establish, key by key, what the ORIGINAL serializer does with each
configuration key when it is OMITTED, versus when it is passed explicitly.

Nothing is modified. The original sgpminer.save_result is the only authority consulted.
For each key in sgpminer._DEFAULTS we ask three questions:
  1. does the binding ACCEPT the _DEFAULTS value when passed explicitly?
  2. what does the document contain when the key is OMITTED?
  3. is omitting it the same as passing the _DEFAULTS value?
"""
import gzip, json, os, sys, tempfile
PKG = os.environ["SGP_PKG"]
sys.path[:0] = [os.path.join(PKG, "engine", "prebuilt"), os.path.join(PKG, "lib")]
import sgpminer

BASE = dict(min_support=12, delta_threshold=5, max_pattern_number=100000,
            include_single_vertex=True, support_universe="scientific",
            tie_rule="fail", adjust_threshold=True)
CORPUS = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "data", "ram", "synthetic_main.json")
graphs = json.load(open(CORPUS))["graphs"]

def write(cfg):
    mined = sgpminer.mine(graphs, **cfg)
    p = tempfile.mkstemp(suffix=".json.gz")[1]
    sgpminer.save_result(mined, graphs, p,
                         label_scheme=sgpminer.RAW_LABEL_SCHEME, **cfg)
    raw = open(p, "rb").read()
    doc = json.loads(gzip.open(p, "rb").read().decode())
    os.unlink(p)
    return doc, raw

def flat(doc, prefix=""):
    out = {}
    for k, v in doc.items():
        key = prefix + k
        if isinstance(v, dict):
            out.update(flat(v, key + "."))
        elif isinstance(v, list):
            out[key] = "list[%d]" % len(v)
        else:
            out[key] = v
    return out

base_doc, base_raw = write(dict(BASE))
base_flat = flat(base_doc)
print("baseline: %d bytes, config omits %s\n"
      % (len(base_raw), sorted(set(sgpminer._DEFAULTS) - set(BASE))))

print("%-22s %-10s %-34s %s" % ("key", "accepted?", "doc fields it controls (omitted)", "omit == _DEFAULTS value?"))
print("-" * 118)
for key in sorted(sgpminer._DEFAULTS):
    dv = sgpminer._DEFAULTS[key]
    if key == "label_scheme":
        print("%-22s %-10s %-34s %s" % (key, "n/a", "passed as an explicit argument", "n/a"))
        continue
    try:
        doc2, raw2 = write({**BASE, key: dv})
        accepted = "yes"
        same = "SAME" if raw2 == base_raw else "DIFFERS"
        if raw2 != base_raw:
            f2 = flat(doc2)
            diff = [k for k in set(base_flat) | set(f2)
                    if base_flat.get(k) != f2.get(k) and k != "content_sha256"]
            same = "DIFFERS: " + ", ".join(sorted(diff)[:4])
    except Exception as e:
        accepted = "NO"
        same = "%s: %s" % (type(e).__name__, str(e)[:48])
    # which document fields carry this key's name
    fields = sorted(k for k in base_flat if k.split(".")[-1] == key
                    or k.split(".")[-1] == {"occurrences": "collect_occurrences"}.get(key, key))
    shown = ", ".join("%s=%r" % (f, base_flat[f]) for f in fields) or "(none by that name)"
    print("%-22s %-10s %-34s %s" % (key, accepted, shown[:34], same))
    if len(shown) > 34:
        print("%-22s %-10s   ...%s" % ("", "", shown[34:]))
