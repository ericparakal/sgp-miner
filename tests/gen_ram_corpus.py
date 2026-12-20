#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""A deterministic corpus large enough for the serializer's memory profile to show.

The RAM cost of the original serializer is dominated by the extents arrays: the C++
Finish() builds a Json node per extent element, then makes two full canonical-text
copies plus a deflate bound. So the corpus is shaped for LARGE EXTENTS -- few labels
over many graphs, so that each frequent pattern's extent covers most of the population.
"""
import json, random, sys

VLAB = ["a", "b", "c"]
ELAB = ["x", "y"]

def build(n, seed):
    r = random.Random(seed)
    out = []
    for i in range(n):
        k = r.randint(3, 5)
        vl = [VLAB[r.randrange(len(VLAB))] for _ in range(k)]
        ed = [[j, j + 1, ELAB[r.randrange(len(ELAB))]] for j in range(k - 1)]
        out.append({"id": "r%06d" % i, "vertex_labels": vl, "edges": ed})
    return out

if __name__ == "__main__":
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 20000
    p = sys.argv[1] + "/synthetic_ram.json"
    with open(p, "w") as f:
        json.dump({"graphs": build(n, 20261103)}, f, sort_keys=True, separators=(",", ":"))
        f.write("\n")
    print("  ram corpus: %d graphs -> %s" % (n, p))
