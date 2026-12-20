#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""SGP-Miner golden-results regression check.

Usage:
  golden_check.py run <engine> <case-name> [--golden-dir DIR]   run one case and compare with its reference
  golden_check.py normalize <result.json> <out>                 write the normalized form of a result file
  golden_check.py list [core|extended]                          list case names

A result is compared in full: every retained pattern (extent), its support and Δ, and every covering arc
(general -> specific, identified by extents). The normalized form is deterministic JSON; references are stored
readable (gzip for large ones) together with SHA-256 hashes in MANIFEST.sha256. On a mismatch the checker
reports exactly which extents are missing/extra, which Δ changed, and which arcs differ.
Pattern identity: retained (closed) patterns are identified by extent/support/Δ. Graph patterns are compared
directly by persistent identifier (SGP1): for cases with a graph-pattern reference, the full set of graph
patterns passed to the stability step is compared as identifier -> extent.
"""
import gzip, hashlib, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def load_json(path):
    opener = gzip.open if path.endswith('.gz') else open
    with opener(path, 'rt') as f:
        return json.load(f)


def normalize(result):
    nodes = result['Nodes']
    arcs = result['Arcs']
    ext = [tuple(sorted(n['Ext']['Inds'])) for n in nodes]
    order = sorted(range(len(nodes)), key=lambda i: (-len(ext[i]), ext[i]))
    pos = {old: new for new, old in enumerate(order)}
    patterns = [{'extent': list(ext[i]), 'support': len(ext[i]), 'delta': nodes[i]['Interest']} for i in order]
    arc_list = sorted((pos[a['S']], pos[a['D']]) for a in arcs)
    return {'patterns': patterns, 'arcs': [list(a) for a in arc_list]}


def dumps(norm):
    return json.dumps(norm, separators=(',', ':'), sort_keys=True)


def compare(ref, got):
    """Returns a list of human-readable differences (empty = identical)."""
    diffs = []
    R = {tuple(p['extent']): p for p in ref['patterns']}
    G = {tuple(p['extent']): p for p in got['patterns']}
    missing = [e for e in R if e not in G]
    extra = [e for e in G if e not in R]
    for e in missing[:10]:
        diffs.append(f"missing pattern: support {len(e)}, delta {R[e]['delta']}, extent {list(e)[:12]}{'...' if len(e) > 12 else ''}")
    for e in extra[:10]:
        diffs.append(f"extra pattern:   support {len(e)}, delta {G[e]['delta']}, extent {list(e)[:12]}{'...' if len(e) > 12 else ''}")
    if len(missing) > 10 or len(extra) > 10:
        diffs.append(f"... {len(missing)} missing and {len(extra)} extra patterns in total")
    for e in R:
        if e in G and R[e]['delta'] != G[e]['delta']:
            diffs.append(f"delta changed: support {len(e)}: {R[e]['delta']} -> {G[e]['delta']}")
    ra = {(tuple(ref['patterns'][a]['extent']), tuple(ref['patterns'][b]['extent'])) for a, b in ref['arcs']}
    ga = {(tuple(got['patterns'][a]['extent']), tuple(got['patterns'][b]['extent'])) for a, b in got['arcs']}
    if ra != ga:
        diffs.append(f"arcs differ: {len(ra - ga)} missing, {len(ga - ra)} extra (reference {len(ra)}, got {len(ga)})")
    if not diffs and dumps(ref) != dumps(got):
        diffs.append("normalized serialization differs although content compares equal")
    return diffs


def normalize_graph_patterns(data):
    return {'id_version': data['IdVersion'], 'label_scheme': data['LabelScheme'],
            'graph_patterns': sorted([[g['Id'], sorted(g['Ext'])] for g in data['GraphPatterns']])}


def compare_graph_patterns(ref, got):
    diffs = []
    if (ref['id_version'], ref['label_scheme']) != (got['id_version'], got['label_scheme']):
        diffs.append(f"graph-pattern id version/scheme changed: {ref['id_version']}/{ref['label_scheme']} -> {got['id_version']}/{got['label_scheme']}")
    R = {i: e for i, e in ref['graph_patterns']}
    G = {i: e for i, e in got['graph_patterns']}
    miss = [i for i in R if i not in G]; extra = [i for i in G if i not in R]
    changed = [i for i in R if i in G and R[i] != G[i]]
    for i in miss[:5]: diffs.append(f"missing graph pattern {i[:24]}... (support {len(R[i])})")
    for i in extra[:5]: diffs.append(f"extra graph pattern {i[:24]}... (support {len(G[i])})")
    for i in changed[:5]: diffs.append(f"graph pattern {i[:24]}... extent changed: support {len(R[i])} -> {len(G[i])}")
    if len(miss) + len(extra) + len(changed) > 15:
        diffs.append(f"... graph patterns: {len(miss)} missing, {len(extra)} extra, {len(changed)} changed in total")
    if not diffs and ref['graph_patterns'] != got['graph_patterns']:      # whole sorted rows: a repeated ID is not lost
        diffs.append(f"graph-pattern rows differ (reference {len(ref['graph_patterns'])}, got {len(got['graph_patterns'])} rows; repeated IDs)")
    return diffs


def cases():
    return load_json(os.path.join(HERE, 'cases.json'))


def main(argv):
    if argv[1] == 'list':
        want = argv[2] if len(argv) > 2 else None
        for c in cases():
            if want is None or c['suite'] == want:
                print(c['name'])
        return 0
    if argv[1] == 'normalize':
        args = argv[2:]
        with open(args[1], 'w') as f:
            f.write(dumps(normalize(load_json(args[0]))))
        return 0
    engine, name = argv[2], argv[3]
    golden = argv[argv.index('--golden-dir') + 1] if '--golden-dir' in argv else HERE
    case = next(c for c in cases() if c['name'] == name)
    ref = load_json(os.path.join(golden, case['reference']))
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, 'result.json')
        gp_out = os.path.join(tmp, 'patterns.json')
        args = [engine] + [a.replace('@DATA@', os.path.join(HERE, 'data'))
                           for a in case['args']] + ['--out', out]
        extra = os.environ.get('GOLDEN_ENGINE_EXTRA', '').split()   # used only by the guard self-test
        if case.get('graph_patterns_reference'):
            extra = extra + ['--patterns', gp_out]
        r = subprocess.run(args + extra, capture_output=True, text=True)
        if r.returncode != 0:
            print(f"FAIL {name} [{case['family']}]: engine exited {r.returncode}: {r.stderr.strip()[:300]}")
            return 1
        got = normalize(load_json(out))
        diffs = compare(ref, got)
        if case.get('graph_patterns_reference'):
            gref = load_json(os.path.join(golden, case['graph_patterns_reference']))
            ggot = normalize_graph_patterns(load_json(gp_out))
            diffs += compare_graph_patterns(gref, ggot)
    if diffs:
        print(f"FAIL {name} [{case['family']}] vs {case['reference']}:")
        for d in diffs:
            print('  ' + d)
        return 1
    gp_note = f", graph-pattern IDs checked" if case.get('graph_patterns_reference') else ""
    print(f"PASS {name} [{case['family']}]: {len(got['patterns'])} patterns, {len(got['arcs'])} arcs{gp_note}, "
          f"sha256 {hashlib.sha256(dumps(got).encode()).hexdigest()[:16]}")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
