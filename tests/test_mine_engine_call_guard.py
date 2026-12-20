# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""GUARD 1 (rc25; owner decision of 8 Dec 2026, replacing MineCodeIdentity in test_save_regressions on conditions).
REAL engine. NOT RUN until the rc25 modules are finished.

What it pins, in the calling process:
- The engine: the extension actually LOADED. Its path is resolved from /proc/self/maps; the module
  sys.modules["sgpminer._sgpminer"] must be that mapped file. Neither a constant, nor a module name, nor BUNDLED_ENGINE
  identifies it.
- The mining call: the native `mine` callable is taken from that loaded module object. It is intercepted by identity
  wherever the package holds it, so it is found under any private name. Each public mining route must call it exactly
  once, with positional and keyword arguments equal BY VALUE AND ORDER to the baseline recorded on frozen v1.5 with this
  same module (repr of the positional arguments and of the ordered list of keyword (name, value) pairs; repr pins types,
  e.g. tuple vs list, bool vs int).
- The returned result: it must be the native function's own return value with at most the identity key
  (record["input_graphs_sha256"], E-rc25-18) added.

The baseline file is guard1_mine_call_baseline_v15.json, beside this file. It is produced on frozen v1.5 by
    python3 -I -B tests/test_mine_engine_call_guard.py --record-baseline tests/guard1_mine_call_baseline_v15.json
run from the v1.5 tree (SGP_MINER_ENGINE_DIR as for that tree). It is then registered with its SHA-256. A missing
baseline is a FAILURE, never a skip.

Stronger and weaker than the source-text pin it replaces (MineCodeIdentity):
- It pins what reaches the frozen engine and what comes back, so it is stronger on substance (behaviour, not text).
- It covers only the routes and inputs listed below, so it is weaker on universality: a change of mine()'s Python code
  that alters the engine call only for other inputs is not detected here. Guard 2, the Step 5 mining-result differential
  against v1.5 on the full corpus, covers that."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
BASELINE = os.path.join(HERE, "guard1_mine_call_baseline_v15.json")

GRAPHS = [{"vertex_labels": ["C", "C", "O"], "edges": [[0, 1, "s"], [1, 2, "d"]]},
          {"vertex_labels": ["C", "O"], "edges": [[0, 1, "d"]]},
          {"vertex_labels": ["C", "C", "O", "N"], "edges": [[0, 1, "s"], [1, 2, "d"], [2, 3, "s"]], "object_id": "g2"},
          {"vertex_labels": ["N", "C"], "edges": [[0, 1, "s"]]}]
ATTRIBUTED = [{"vertex_attributes": [{"e": x} for x in g["vertex_labels"]],
               "edges": [[a, b, {"o": lab}] for a, b, lab in g["edges"]]} for g in GRAPHS]
SCHEME = {"name": "el", "vertex_attributes": ["e"], "edge_attributes": ["o"]}
CASES = [
    ("mine default", "mine", GRAPHS, {"min_support": 2}),
    ("mine alternative regime", "mine", GRAPHS, dict(min_support=2, delta_threshold=1, include_single_vertex=False,
                                                     support_universe="all-transactions", tie_rule="evict-all")),
    ("mine object universe", "mine", GRAPHS, dict(min_support=1, object_universe=[2, 0, 1])),
    ("mine provenance and cap", "mine", GRAPHS, dict(min_support=2, provenance={"k": "v"}, max_pattern_number=50)),
    ("mine attributed", "mine", ATTRIBUTED, dict(min_support=2, label_scheme=SCHEME)),
    ("Miner.mine", "Miner", GRAPHS, {"min_support": 2, "delta_threshold": 1}),
    ("sgp_miner_api.mine", "api", GRAPHS, {"min_support": 2}),
    ("mine_by_group", "group", GRAPHS, {"min_support": 1}),
]


def loaded_extension():
    """(resolved path of the ONE mapped _sgpminer extension, the module object loaded from it)."""
    import engine_file_check                     # the runner's sealed copy counts as the file it was checked at
    mapped = engine_file_check._mapped_engine_files()
    assert len(mapped) == 1, "not exactly one engine extension is mapped: %r" % mapped
    module = sys.modules["sgpminer._sgpminer"]
    assert module.__file__ and os.path.realpath(module.__file__) == mapped[0], "the loaded module is not the mapped file"
    return mapped[0], module


class Spy:
    """Calls the native function; records repr of its arguments by value and order."""
    def __init__(self, native):
        self.native, self.calls = native, []

    def __call__(self, *args, **kwargs):
        self.calls.append({"args": repr(args), "kwargs": repr(list(kwargs.items()))})
        self.last = self.native(*args, **kwargs)
        return self.last


def holders(native):
    """Every (namespace dict, name) in the loaded sgpminer package modules that holds the native mine by identity."""
    out = []
    for name, mod in list(sys.modules.items()):
        if (name == "sgpminer" or name.startswith("sgpminer.")) and name != "sgpminer._sgpminer" and mod is not None:
            for k, v in list(vars(mod).items()):
                if v is native:
                    out.append((vars(mod), k))
    return out


def observe():
    """{case: {"calls": [...], "extra_result_keys": [...]}} for CASES, with the native mine intercepted by identity."""
    import sgpminer
    import sgpminer.orchestration as orchestration
    sys.path.insert(0, os.path.join(PKG, "lib"))
    import sgp_miner_api
    _path, module = loaded_extension()
    native = module.mine
    found = holders(native)
    assert found, "the package holds no reference to the loaded extension's mine"
    routes = {"mine": lambda g, c: sgpminer.mine(g, **c), "Miner": lambda g, c: sgpminer.Miner(**c).mine(g),
              "api": lambda g, c: sgp_miner_api.mine(g, **c),
              "group": lambda g, c: orchestration.mine_by_group(g, {"a": [0, 1, 2], "b": [1, 3]}, **c)}
    seen = {}
    for name, route, graphs, config in CASES:
        spy = Spy(native)
        for ns, k in found:
            ns[k] = spy
        try:
            out = routes[route](json.loads(json.dumps(graphs)), json.loads(json.dumps(config)))
        finally:
            for ns, k in found:
                ns[k] = native
        results = [out] if route != "group" else [v["result"] for v in out.values()]
        extra = []
        for r in results:
            extra.append(sorted(set(r.get("record", {})) - set(getattr(spy, "last", {}).get("record", {}))))
        seen[name] = {"calls": spy.calls, "extra_result_keys": extra}
    return seen


class MineEngineCall(unittest.TestCase):
    def test_mine_reaches_the_loaded_extension_with_pinned_arguments(self):
        self.assertTrue(os.path.exists(BASELINE), "Guard 1 baseline missing: record it on frozen v1.5 (see the module text)")
        with open(BASELINE, encoding="utf-8") as fh:
            want = json.load(fh)["cases"]
        got = observe()
        self.assertEqual(sorted(got), sorted(want))
        for name in want:
            with self.subTest(case=name):
                self.assertEqual(got[name]["calls"], want[name]["calls"], "the engine call differs by value or order")
                for extra in got[name]["extra_result_keys"]:
                    self.assertLessEqual(set(extra), {"input_graphs_sha256"}, "the result differs beyond the identity key")


def _engine_on_path():
    sys.path[:0] = [os.path.join(PKG, "lib"), HERE]
    import engine_file_check
    sys.path.insert(0, engine_file_check._select_engine_dir(PKG)[0])


_engine_on_path()

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--record-baseline":
        cases = observe()
        with open(sys.argv[2], "x", encoding="utf-8") as fh:          # never overwrites a recorded baseline
            json.dump({"recorded_on": "frozen v1.5", "engine": loaded_extension()[0], "cases": cases}, fh, indent=1)
            fh.write("\n")
    else:
        unittest.main()
