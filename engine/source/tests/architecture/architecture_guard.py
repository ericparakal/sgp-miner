#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Architectural guard for the domain-neutral rule.

Hard checks (fail the test):
  1. No engine or API build file requests a domain or ML library (a chemistry toolkit or an ML framework).
  2. No engine or API source includes such a library.
  3. The public header sgpminer/sgpminer.hpp includes only C++ standard-library headers.
  4. The engine binaries given on the command line link no such library (checked with ldd).
Soft check (reported, never failing): domain words in engine/API source lines. Such words may legitimately appear in
provenance comments or test names, so the word scan is only a lint; dependency and interface separation are the
real protection.
"""
import os, re, subprocess, sys

root = sys.argv[1]
binaries = sys.argv[2:]
ENGINE_DIRS = ['core', 'measures', 'backends', 'api']
import hashlib
# Forbidden library names, recorded only as (length, SHA-256 of the lower-case text): substrings anywhere, and whole words.
_SUB = {(5, "3d429dab90f118a9440c87f2eed9fe3a5101b6d90eaf4330dff75f94e0c071ad"), (5, "37bf51bfba4699a940ce31349422b24a5bc55a2b179ed7aec74459a9ae8d57b7"), (3, "f3c15579939a55e9b20603476af806da5b59b580c882dd964fdb1e20f1cf3842")}
_WORD = {(3, "1f311134efe1f98d5a9e049b42d7c73c3f9d825abe3319e16e21cfa65fa368b7")}


class _Forbidden:
    """Same matching as a case-insensitive regex of the names: any substring in _SUB, or a whole word in _WORD."""
    def search(self, line):
        t = line.lower().encode('utf-8', errors='ignore')
        for n in {3, 5}:
            for i in range(0, len(t) - n + 1):
                if (n, hashlib.sha256(t[i:i + n]).hexdigest()) in _SUB:
                    return True
        for w in re.findall(rb'\b\w+\b', t):
            if (len(w), hashlib.sha256(w).hexdigest()) in _WORD:
                return True
        return False


FORBIDDEN_LIBS = _Forbidden()
DOMAIN_WORDS = re.compile(r'\b(toxic\w*|mutagen\w*|molecul\w*|smiles)\b', re.IGNORECASE)
failures, lint = [], []

for d in ENGINE_DIRS:
    for dirpath, _, files in os.walk(os.path.join(root, d)):
        for name in files:
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            if name == 'CMakeLists.txt':
                for i, line in enumerate(open(path, errors='replace'), 1):
                    if re.search(r'find_package|target_link_libraries', line) and FORBIDDEN_LIBS.search(line):
                        failures.append(f'{rel}:{i}: build file requests a domain/ML library: {line.strip()}')
            elif name.endswith(('.cpp', '.hpp', '.h', '.inl')):
                for i, line in enumerate(open(path, errors='replace'), 1):
                    if line.lstrip().startswith('#include') and FORBIDDEN_LIBS.search(line):
                        failures.append(f'{rel}:{i}: includes a domain/ML library: {line.strip()}')
                    if DOMAIN_WORDS.search(line):
                        lint.append(f'{rel}:{i}: {line.strip()[:110]}')

header = os.path.join(root, 'api', 'include', 'sgpminer', 'sgpminer.hpp')
for i, line in enumerate(open(header), 1):
    m = re.match(r'\s*#include\s*([<"])([^>"]+)[>"]', line)
    if m and (m.group(1) == '"' or '/' in m.group(2) or '.' in m.group(2)):
        failures.append(f'api/include/sgpminer/sgpminer.hpp:{i}: public header includes a non-standard header: {line.strip()}')

for b in binaries:
    out = subprocess.run(['ldd', b], capture_output=True, text=True).stdout
    for line in out.splitlines():
        if FORBIDDEN_LIBS.search(line):
            failures.append(f'{os.path.basename(b)} links a domain/ML library: {line.strip()}')

print(f'architecture guard: {len(failures)} violations; soft lint: {len(lint)} domain-word lines in engine/API sources')
for l in lint[:20]:
    print('  lint (informational):', l)
for f in failures:
    print('  VIOLATION:', f)
sys.exit(1 if failures else 0)
