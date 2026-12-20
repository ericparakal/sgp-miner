#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Compares a full occurrence-mapping dump (every pattern and every stored pattern-vertex -> host-vertex mapping)
with its stored reference; reports the first differing line. Usage: occurrence_check.py <dump-exe> <reference> <dump-args...>"""
import gzip, subprocess, sys
exe, ref = sys.argv[1], sys.argv[2]
out = subprocess.run([exe] + sys.argv[3:], capture_output=True, text=True, check=True).stdout.splitlines()
refl = (gzip.open(ref, 'rt') if ref.endswith('.gz') else open(ref)).read().splitlines()
for i, (a, b) in enumerate(zip(refl, out)):
    if a != b:
        print(f"FAIL occurrences differ at line {i + 1}:\n  reference: {a[:160]}\n  got:       {b[:160]}"); sys.exit(1)
if len(refl) != len(out):
    print(f"FAIL occurrence dump length {len(out)} lines, reference {len(refl)}"); sys.exit(1)
print(f"PASS occurrences: {sum(1 for l in out if l.startswith('P'))} patterns, {sum(1 for l in out if l.startswith(' '))} mappings identical to {ref.split('/')[-1]}")
