# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Independent brute-force reference for the regression tests in test_check2_regression.py.

Pure Python. It never imports or calls the engine. From the pattern enumeration, the embedding test and the Delta
definition it gives (a) the expected output at a fixed threshold and (b) the
expected output of an adaptive run, obtained by applying the documented adaptive rule (search_driver.cpp:161-179,
pruning.cpp MaybeRaise) step by step to the definition-level live population.

Objects are graph positions 0..n-1. Extents are frozensets of positions.
Usage (prints every expectation the tests use): python3 -I -B check2_reference.py inputs.json
"""
import itertools
import json
import sys


class Ambiguous(Exception):
    """The adaptive expectation is not determined by the definition for this input (see expected_adaptive)."""


def graphs_of(raw):
    return [(list(map(str, g["vertex_labels"])), [(a, b, str(l)) for a, b, l in g.get("edges", [])]) for g in raw]


def canon(labels, edges):
    n, best = len(labels), None
    for p in itertools.permutations(range(n)):
        lab = tuple(labels[p.index(i)] for i in range(n))
        es = tuple(sorted((min(p[a], p[b]), max(p[a], p[b]), l) for a, b, l in edges))
        key = (lab, es)
        if best is None or key < best:
            best = key
    return best


def connected(vs, es):
    vs = set(vs)
    seen = {next(iter(vs))}
    stack = list(seen)
    while stack:
        v = stack.pop()
        for a, b, _ in es:
            for x, y in ((a, b), (b, a)):
                if x == v and y not in seen:
                    seen.add(y)
                    stack.append(y)
    return seen == vs


def subpatterns(labels, edges, single):
    """Every connected pattern of one graph (edge-connected subgraphs; single vertices when `single`), canonical."""
    out = set()
    if single:
        for l in labels:
            out.add(canon([l], []))
    for k in range(1, len(edges) + 1):
        for sub in itertools.combinations(edges, k):
            vs = sorted({a for a, _, _ in sub} | {b for _, b, _ in sub})
            if not connected(vs, sub):
                continue
            m = {v: i for i, v in enumerate(vs)}
            out.add(canon([labels[v] for v in vs], [(m[a], m[b], l) for a, b, l in sub]))
    return out


def occurs(pat, hlab, hes):
    """Injective, label- and edge-preserving, non-induced embedding of pat into the host (brute force)."""
    plab, pes = pat
    hset = {(min(a, b), max(a, b), l) for a, b, l in hes}
    for img in itertools.permutations(range(len(hlab)), len(plab)):
        if all(plab[i] == hlab[img[i]] for i in range(len(plab))) and \
           all((min(img[a], img[b]), max(img[a], img[b]), l) in hset for a, b, l in pes):
            return True
    return False


def patterns(raw, single=False, min_support=1):
    """{canonical pattern: extent} over every frequent connected pattern."""
    gs = graphs_of(raw)
    pats = set().union(*(subpatterns(l, e, single) for l, e in gs))
    ext = {p: frozenset(i for i, (l, e) in enumerate(gs) if occurs(p, l, e)) for p in pats}
    return {p: x for p, x in ext.items() if len(x) >= min_support}


def closure(extents, universe):
    """{U} together with every intersection of a non-empty family of the given extents."""
    closed = {universe}
    frontier = set(extents) - closed
    closed |= frontier
    while frontier:
        new = {a & b for a in closed for b in frontier}
        frontier = new - closed
        closed |= frontier
    return closed


def delta(P, closed):
    """Delta(P) = min over closed C strictly inside P of |P| - |C|, or |P| if there is none."""
    sub = [len(P) - len(C) for C in closed if C < P]
    return min(sub) if sub else len(P)


def expected_static(raw, theta, single=False, min_support=1):
    """Fixed threshold (adjust_threshold False): {extent: Delta} for every closed extent with Delta >= theta."""
    U = frozenset(range(len(raw)))
    closed = closure(patterns(raw, single, min_support).values(), U)
    return {E: delta(E, closed) for E in closed if delta(E, closed) >= theta}


def _contains(big, small):
    return len(big[1]) > len(small[1]) and occurs(small, list(big[0]), list(big[1]))


def _simulate(order, ext, U, theta, cap, tie_rule, supers):
    """One stream order. Returns ("ok", final_theta, {extent: Delta}) or ("tie", step)."""
    closed = {U}
    live = {U}                                      # the top record is live before the first report
    for step, p in enumerate(order):
        G = ext[p]
        before = closed
        closed = closure(list(before) + [G], U)
        d = {E: delta(E, closed) for E in closed}
        useful = any(E <= G for E in live) or any(d[B] >= theta for B in closed - before)
        if not useful and supers[p]:
            raise Ambiguous("a Reject at a pattern with larger patterns in the stream (step %d)" % step)
        live = {E for E in closed if d[E] >= theta}                       # hard pruning at the threshold in force
        vals = sorted((d[E] for E in live), reverse=True)                 # MaybeRaise: eligible = live (all >= theta)
        if len(vals) > cap:
            kept, cut = vals[cap - 1], vals[cap]
            if kept == cut and tie_rule in ("fail", "fail-closed"):
                return ("tie", step)
            theta = cut + 1                                              # strictly greater than the old threshold
            live = {E for E in live if d[E] >= theta}                    # evicted in the same step
    return ("ok", theta, {E: d[E] for E in live})


def expected_adaptive(raw, theta0, cap, tie_rule="fail", single=False, min_support=1):
    """adjust_threshold True. Applies the documented rule to the definition-level live population
    live_k = {E in C_k : Delta_k(E) >= theta}, where C_k is the closure of the first k reported extents with U, over
    EVERY stream order the enumerator can produce up to its within-level order (breadth-first by edge count). The
    expectation must be the same for every such order, else Ambiguous is raised (the input is then unsuitable)."""
    if cap < 1:
        raise ValueError("an explicit positive max_pattern_number is required")
    ext = patterns(raw, single, min_support)
    U = frozenset(range(len(raw)))
    levels = {}
    for p in ext:
        levels.setdefault(len(p[1]) + (0 if p[1] else -1), []).append(p)
    supers = {p: any(_contains(q, p) for q in ext) for p in ext}
    outcomes = set()
    for parts in itertools.product(*(itertools.permutations(sorted(levels[k])) for k in sorted(levels))):
        r = _simulate([p for part in parts for p in part], ext, U, theta0, cap, tie_rule, supers)
        outcomes.add((r[0], r[1], frozenset(r[2].items())) if r[0] == "ok" else ("tie",))
    if len(outcomes) != 1:
        raise Ambiguous("the outcome depends on the stream order: %r" % sorted(outcomes, key=repr))
    o, = outcomes
    return ("tie",) if o[0] == "tie" else ("ok", o[1], dict(o[2]))


def show(d):
    return sorted(([sorted(E), v] for E, v in d.items()), key=lambda r: (-len(r[0]), r[0]))


if __name__ == "__main__":
    data = json.load(open(sys.argv[1]))
    out = {}
    for name, case in data.items():
        if name.startswith("_"):
            continue
        g = case["graphs"]
        out[name] = {"theta%d" % t: show(expected_static(g, t)) for t in (0, 1, 2, 5)}
    json.dump(out, sys.stdout, indent=1)
    print()
