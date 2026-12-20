#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Runs a brute-force harness and requires every reported failure/mismatch count to be zero."""
import re, subprocess, sys
out = subprocess.run([sys.argv[1]], capture_output=True, text=True, check=True).stdout
keys = ['mismatches_vs_published_definition', 'order_dependent_cases', 'runs ending with live records below final threshold',
        'failures', 'differ_from_no-cutting_reference', 'label-renaming_dependent']
bad = [(k, v) for k in keys for v in re.findall(re.escape(k) + r'=(\d+)', out) if v != '0']
found = [k for k in keys if re.search(re.escape(k) + r'=\d+', out)]
if bad or not found:
    print("FAIL harness:", bad or "no counters found", "\n" + out); sys.exit(1)
print("PASS harness:", " | ".join(l.strip() for l in out.strip().splitlines()))
