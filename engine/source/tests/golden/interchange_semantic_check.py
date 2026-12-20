#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""semantic-compatibility rejection. Rewrites a saved interchange file, repairs the content hash the way a future or
foreign writer would, and requires the loader to reject it for the right reason. Usage: interchange_semantic_check.py <loader> <file>"""
import hashlib, json, os, subprocess, sys, tempfile

loader, source = sys.argv[1], sys.argv[2]
good = json.loads(open(source).read())
tmp = tempfile.mkdtemp()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def rewrite(mutate, name):
    d = json.loads(json.dumps(good))
    mutate(d)
    d.pop("content_sha256", None)
    d["content_sha256"] = hashlib.sha256((canonical(d) + "\n").encode()).hexdigest()   # the writer hashes the text plus newline
    path = os.path.join(tmp, name)
    open(path, "w").write(canonical(d) + "\n")
    return path


def load(path):
    r = subprocess.run([loader, path], capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


ok = True
rc, msg = load(rewrite(lambda d: None, "control.json"))
if rc != 0:
    print("FAIL control file (rewritten and rehashed) must still load:", msg[:120]); ok = False
else:
    print("PASS control file still loads:", msg)

cases = [
    (lambda d: d["semantic_versions"].__setitem__("graph_contract", "GC2"), "graph contract"),
    (lambda d: d["semantic_versions"].__setitem__("pattern_id", "SGP2"), "pattern-ID"),
    (lambda d: d["mining_parameters"].__setitem__("backend", "future_backend"), "backend"),
    (lambda d: d["mining_parameters"].__setitem__("measure", "some_other_measure"), "measure"),
    (lambda d: d["semantic_versions"].__setitem__("object_ids", "SGPO2"), "object-ID"),
    (lambda d: d["semantic_versions"].__setitem__("concept_ids", "SGPD2"), "concept-ID"),
    (lambda d: d["mining_parameters"].__setitem__("support_universe", "galaxy"), "support-universe"),
    (lambda d: d["mining_parameters"].__setitem__("tie_rule", "coin-toss"), "tie rule"),
    (lambda d: d["universe"].__setitem__("object_id_method", "guesswork"), "object-ID method"),
    (lambda d: d["mining_parameters"]["label_scheme"].__setitem__("token", "raw-but-wrong"), "label"),
    (lambda d: d.__setitem__("format_version", "2.0"), "format major version"),
    (lambda d: d.__setitem__("format", "some-other-format"), "not an SGP-Miner interchange file"),
    (lambda d: d["scientific"]["patterns"][0]["extent"].append(999999), "universe"),
    (lambda d: d["universe"]["object_stable_ids"].pop(), "object identity list"),
]
for i, (mutate, expect) in enumerate(cases):
    rc, msg = load(rewrite(mutate, "case%d.json" % i))
    good_case = rc != 0 and expect.lower() in msg.lower()
    print(("PASS " if good_case else "FAIL ") + expect + ": " + msg[:110])
    ok = ok and good_case

print("interchange semantic rejection:", "ALL PASS" if ok else "FAILURES")
sys.exit(0 if ok else 1)
