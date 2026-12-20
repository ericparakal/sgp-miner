#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Byte-compares the enumerator report stream on 300 fixed random databases with the stored reference."""
import subprocess, sys
out = subprocess.run([sys.argv[1]], capture_output=True, text=True, check=True).stdout
ref = open(sys.argv[2]).read()
if out != ref:
    for i, (a, b) in enumerate(zip(ref.splitlines(), out.splitlines())):
        if a != b: print(f"FAIL report stream differs at database line {i + 1}"); sys.exit(1)
    print("FAIL report stream length differs"); sys.exit(1)
print(f"PASS report stream: {len(ref.splitlines())} databases, byte-identical")
