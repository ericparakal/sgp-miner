#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Peak-RSS of the ORIGINAL serializer vs the corrected standalone writer.

Each serializer runs in its OWN subprocess so that ru_maxrss attributes the peak to it
and not to whatever ran before. The mining result is produced once per subprocess from
the same corpus and the same configuration, so the difference measured is the
serializer's. The baseline subprocess mines and then exits WITHOUT serializing, so the
mining peak can be subtracted and the serializer's own contribution isolated.

Usage:  ram_benchmark.py <corpus.json> <min_support>        (driver)
        ram_benchmark.py --child <mode> <corpus> <min_support> <out>
"""
import json, os, resource, subprocess, sys, tempfile

PKG = os.environ["SGP_PKG"]

def child(mode, corpus, min_support, out):
    sys.path[:0] = [os.path.join(PKG, "engine", "prebuilt"), os.path.join(PKG, "lib")]
    sys.path.insert(0, os.environ["STREAM_DIR"])
    import sgpminer
    cfg = dict(min_support=int(min_support), delta_threshold=5,
               max_pattern_number=100000, include_single_vertex=True,
               support_universe="scientific", tie_rule="fail",
               adjust_threshold=True)
    graphs = json.load(open(corpus))["graphs"]
    mined = sgpminer.mine(graphs, **cfg)
    npat = len(mined.get("patterns") or [])
    ext = sum(len(p.get("extent") or []) for p in mined.get("patterns") or [])
    after_mine = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if mode == "original":
        sgpminer.save_result(mined, graphs, out,
                             label_scheme=sgpminer.RAW_LABEL_SCHEME, **cfg)
    elif mode == "streaming":
        from streaming_interchange import save_result_streaming
        save_result_streaming(mined, graphs, out,
                              label_scheme=sgpminer.RAW_LABEL_SCHEME, **cfg)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps({"mode": mode, "patterns": npat, "extent_elements": ext,
                      "peak_kb": peak, "after_mine_kb": after_mine,
                      "bytes": os.path.getsize(out) if mode != "baseline" else 0}))

def main():
    corpus, ms = sys.argv[1], sys.argv[2]
    res = {}
    for mode in ("baseline", "original", "streaming"):
        fd, out = tempfile.mkstemp(suffix=".json.gz")
        try:
            os.close(fd)
            r = subprocess.run([sys.executable, "-I", "-B", __file__, "--child", mode, corpus, ms, out],
                               capture_output=True, text=True, env=os.environ)
        finally:
            try:
                os.unlink(out)
            except FileNotFoundError:
                pass
            except OSError as e:
                print("  note: could not remove %s: %s" % (out, e))
        if r.returncode != 0:
            print("  %s FAILED: %s" % (mode, (r.stderr or "").strip()[-300:])); return 1
        res[mode] = json.loads(r.stdout.strip().splitlines()[-1])
    b = res["baseline"]
    print("  corpus            : %s" % corpus)
    print("  stable patterns   : %d" % b["patterns"])
    print("  extent elements   : %d" % b["extent_elements"])
    print("  mining-only peak  : %8.1f MB" % (b["peak_kb"] / 1024.0))
    print()
    print("  %-12s %12s %14s %12s" % ("serializer", "peak RSS", "serializer own", "file bytes"))
    print("  " + "-" * 54)
    for mode in ("original", "streaming"):
        r = res[mode]
        own = (r["peak_kb"] - b["peak_kb"]) / 1024.0
        print("  %-12s %9.1f MB %11.1f MB %12d"
              % (mode, r["peak_kb"] / 1024.0, own, r["bytes"]))
    o = (res["original"]["peak_kb"] - b["peak_kb"]) / 1024.0
    s = (res["streaming"]["peak_kb"] - b["peak_kb"]) / 1024.0
    print()
    if o > 0:
        print("  serializer peak reduced by %.1f MB (%.1f%% of the original's own cost)"
              % (o - s, 100.0 * (o - s) / o))
    print("  total peak: %.1f MB -> %.1f MB"
          % (res["original"]["peak_kb"] / 1024.0, res["streaming"]["peak_kb"] / 1024.0))
    print("  outputs byte-identical: %s"
          % ("not compared here -- see the equivalence suite"))
    return 0

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--child":
        child(*sys.argv[2:]); sys.exit(0)
    sys.exit(main())
