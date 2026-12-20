# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Shared set-up of the boundary regression tests test_v11_a1, test_v11_a2 and test_v11_a3. No engine is loaded.

mine_routes() loads the package folders (engine/prebuilt/sgpminer and engine/source/python/sgpminer) with a stand-in
`_sgpminer` in which EVERY compiled function fails the test if it is called, except `mine`, which only records its call
(nothing is mined). This is the arrangement of tests/test_mine_checks.py, rebuilt here so the tests do not depend on its
helpers. For the save routes the stand-in base of tests/test_python_boundary and tests/test_save_simplification_checks
is used.
Values used: numbers from -1000 to 1000 only; a pattern cap only from 1 to 1000 (never zero, negative or too large for its
type).
"""
import importlib.util
import os
import sys
import types
from unittest import mock

TREE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # the package folder (this file is in tests/)
for _p in (os.path.join(TREE, "lib"), os.path.join(TREE, "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
sys.dont_write_bytecode = True
PACKAGES = [os.path.join(TREE, "engine", "prebuilt", "sgpminer"), os.path.join(TREE, "engine", "source", "python", "sgpminer")]
COMPILED = ("read_graph_file", "pattern_id", "canonical_serialization", "label_scheme_token", "contains_pattern",
            "find_occurrences", "load_result", "maximal_elements", "enumerate_frequent", "compute_intents")
NAME = "sgpminer_v11_stand_in"


def load_package(folder, calls, fail):
    """The package in `folder` with the stand-in engine; calls records every compiled call."""
    engine = types.ModuleType(NAME + "._sgpminer")
    for name in COMPILED:
        setattr(engine, name, lambda *a, _n=name, **k: (calls.append(_n), fail(_n + " was called")))
    engine.Error = type("Error", (RuntimeError,), {})
    engine.TieUnresolvedError = engine.ResourceError = type("Other", (engine.Error,), {})
    engine.ENGINE_VERSION = "stand-in"
    engine.mine = lambda graphs, **config: (calls.append("mine"), {"stand-in": 1})[1]
    spec = importlib.util.spec_from_file_location(NAME, os.path.join(folder, "__init__.py"),
                                                  submodule_search_locations=[folder])
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {NAME: module, NAME + "._sgpminer": engine}):
        spec.loader.exec_module(module)
    return module


def mine_routes(calls, fail):
    """(route name, package, call(graphs, config)) for mine, Miner(**c).mine, Miner().config.update(c), api.mine."""
    import sgp_miner_api as api
    out = []
    for folder in PACKAGES:
        s = load_package(folder, calls, fail)
        where = os.path.relpath(folder, TREE)

        def facade(g, c, s=s):
            with mock.patch.dict(sys.modules, {"sgpminer": s}):
                return api.mine(g, **c)

        def later(g, c, s=s):
            m = s.Miner()
            m.config.update(c)
            return m.mine(g)
        out += [(where + " mine", s, lambda g, c, s=s: s.mine(g, **c)),
                (where + " Miner.mine", s, lambda g, c, s=s: s.Miner(**c).mine(g)),
                (where + " Miner.config", s, later), (where + " api.mine", s, facade)]
    return out


def graph():
    return {"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]]}


def attributed():
    return {"vertex_attributes": [{"x": "A", "label": "A"}, {"x": "B", "label": "B"}],
            "edges": [(0, 1, {"label": "e"})]}
