#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""A deterministic NON-MOLECULAR corpus whose purpose is one stable single-vertex pattern.

Design: a label 'hub' appears in every graph; its neighbour label varies across 8 values,
so {hub} alone keeps full support while every one-step extension drops to a eighth of it.
The Delta margin is therefore large and {hub} survives as a stable single-vertex pattern.

Verified empirically before being fixed here: this corpus yields exactly 1 stable pattern
and it is single-vertex ('SGP1|n=1|m=0|V:3:hub|E:', support 40, delta 40).
"""
import json, sys

def build(n=40, fan=8):
    return [{"id": "sv_%03d" % i,
             "vertex_labels": ["hub", "n%d" % (i % fan)],
             "edges": [[0, 1, "e"]]} for i in range(n)]

if __name__ == "__main__":
    p = sys.argv[1] + "/synthetic_svertex.json"
    with open(p, "w") as f:
        json.dump({"graphs": build()}, f, sort_keys=True, separators=(",", ":"))
        f.write("\n")
    print("  svertex    40 graphs -> %s" % p)
