# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""A name given in a call to a route in COVERED must be exactly a str. So must each key of effective_config's `cfg`.

Other values, containers, dictionary keys and native functions are not covered by this test (they are tested in the
snapshot, boundary and contract modules). The two lists below name every public function, constructor and method in
MODULES; each route outside COVERED gives the reason. If one is added, removed or renamed, or its signature changes,
the test fails until its entry is updated.
"""
import contextlib
import collections
import hashlib
import inspect
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PKG, "lib"))
import engine_file_check  # noqa: E402
# The engine folder the package's commands and runner would use: the bundled one, or SGP_MINER_ENGINE_DIR when it is set.
ENGINE_DIR = engine_file_check._select_engine_dir(PKG)[0]
sys.path.insert(0, ENGINE_DIR)

import sgpminer                                                        # noqa: E402
import cli                                                             # noqa: E402
import graph_input                                                     # noqa: E402
import result_writer                                                   # noqa: E402
import sgp_miner_api as api                                            # noqa: E402
import streaming_interchange as si                                     # noqa: E402
import support_resolver                                                # noqa: E402
import engine_file_check                                               # noqa: E402

MODULES = (sgpminer, sgpminer.fca, sgpminer.orchestration, api, result_writer, si, graph_input, support_resolver, cli,
           engine_file_check)
PACKAGE_FILES = ["__init__.py", "_load.py", "_loadsplit.py", "_publish.py", "_rules.py", "fca.py", "orchestration.py"]
LIB_FILES = ["cli.py", "engine_file_check.py", "graph_input.py", "result_writer.py", "sgp_miner_api.py", "streaming_interchange.py", "support_resolver.py"]
FROM_PYTHON = {"Any", "Dict", "List", "Optional", "Tuple", "Union", "Decimal", "Fraction", "InvalidOperation"}
IN_CALL = "a setting or argument name is not an ordinary text string"
IN_DICT = "unknown configuration keys: a name that is not text"
SETTINGS = tuple(sgpminer._DEFAULTS)
CONFIG = "**config"

GRAPHS = [{"vertex_labels": list(labels), "edges": [[i, i + 1, "e"] for i in range(len(labels) - 1)]}
          for labels in ("ABC", "AB", "CD", "AB", "AB")]
CFG = dict(objects=3, min_support=3, delta_threshold=1, max_pattern_number=1000, include_single_vertex=False,
           support_universe="all", tie_rule="evict-all")
EDGE = {"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]]}
VALID_CONCEPT_SET = os.path.join(HERE, "data", "fca_valid_concept_set_F1.json.gz")   # made by fca.save (approved evidence)
CONCEPTS = {"concepts": [{"description": [0]}], "patterns": [EDGE], "has_intents": True,
            **{k: None for k in ("sgp_arcs", "stable_poset_covers", "object_ids", "object_id_method", "object_universe_id",
                                 "universe_declaration")}}
ONE_RUN = {"patterns": [], "arcs": [], "graph_patterns": [],           # a valid result of a run on one graph (EDGE)
           "record": {"input_graphs": 1, "objects": 1, "object_universe": [0], "final_threshold": 1,
                      "engine_version": "x", "provenance": {}, "wall_seconds": 0.0, "diagnostics": {}}}
# The save routes' ordinary call gives ONE_RUN with its graph: a complete result (every part the writers always read,
# docs/MANUAL.md 'Supported input types'), so that their controls reach the next step and their refusals mean something.

# Covered: route -> (signature, error, the named inputs of an ordinary call, the settings it takes by name).
COVERED = {
    "sgpminer.mine": ("graphs, **config", TypeError, dict(graphs=[]), SETTINGS),
    "sgpminer.Miner.__init__": ("self, **config", TypeError, dict(), SETTINGS),
    "sgpminer.Miner.mine": ("self, graphs", TypeError, dict(graphs=[]), ()),
    "sgpminer.Miner.intents": ("self, graphs, result", TypeError, dict(graphs=[], result={}), ()),
    "sgpminer.compute_intents": ("graphs, result, **config", TypeError, dict(graphs=[], result={}), SETTINGS),
    "sgpminer.enumerate_frequent": ("graphs, expand=None, output=None, **config", TypeError,
                                    dict(graphs=[], expand={}, output={}), SETTINGS),
    "sgpminer.save_result": ("result, graphs, path, **config", TypeError, dict(result=ONE_RUN, graphs=[EDGE], path="PATH"),
                             SETTINGS),
    "sgpminer.fca.build": ("graphs, result, intents=True, **config", TypeError,
                           dict(graphs=[], result={}, intents=True), SETTINGS),
    "sgpminer.fca.save": ("graphs, result, path, intents=True, **config", TypeError,
                          dict(graphs=[EDGE], result=ONE_RUN, path="PATH", intents=True), SETTINGS),
    "sgpminer.fca.load": ("path", TypeError, dict(path="PATH"), ()),
    "sgpminer.fca.equivalence_classes": ("population", TypeError, dict(population=[]), ()),
    "sgpminer.fca.full_lattice": ("population, objects, limit=0, object_universe=None", TypeError,
                                  dict(population=[], objects=1, limit=1, object_universe=[0]), ()),
    "sgpminer.fca.ConceptSet.incidence": ("self, graphs", TypeError, dict(graphs=[]), ()),
    "sgpminer.fca.ConceptSet.transform": ("self, graphs", TypeError, dict(graphs=[]), ()),
    "sgpminer.fca.ConceptSet.concept_occurrences": ("self, index, graph", TypeError, dict(index=0, graph=EDGE), ()),
    "sgp_miner_api.mine": ("graphs, **config", TypeError, dict(graphs=[]), SETTINGS),
    "sgp_miner_api.save_result": ("result, graphs, path, label_scheme=None, **config", TypeError,
                                  dict(result=ONE_RUN, graphs=[EDGE], path="PATH", label_scheme=sgpminer.RAW_LABEL_SCHEME),
                                  SETTINGS + ("collect_occurrences", "graph_contract", "sgpminer", "mined")),
    "sgp_miner_api.contains_pattern": ("pattern, host", TypeError, dict(pattern=EDGE, host=EDGE), ()),
    "sgp_miner_api.find_occurrences": ("pattern, host, limit=None", TypeError, dict(pattern=EDGE, host=EDGE, limit=1), ()),
    "streaming_interchange.save_result_streaming": (
        "mined, graphs, path, label_scheme=None, graph_contract='GC1', *, exclusive=False, report_bytes=None, **config",
        si.InterchangeError,
        dict(mined=ONE_RUN, graphs=[EDGE], path="PATH", label_scheme=sgpminer.RAW_LABEL_SCHEME, graph_contract="GC1"),
        SETTINGS + ("collect_occurrences",)),
    "streaming_interchange.build_document": (
        "mined, graphs, cfg, label_scheme, graph_contract, content_sha256=None", si.InterchangeError,
        dict(mined=ONE_RUN, graphs=[EDGE], cfg={}, label_scheme=sgpminer.RAW_LABEL_SCHEME, graph_contract="GC1",
             content_sha256=None), ()),
    "sgpminer.orchestration.mine_by_group": ("graphs, groups, **config", TypeError,
                                             dict(graphs=GRAPHS, groups={"g": [0, 1]}), SETTINGS),
    "streaming_interchange.effective_config": ("cfg, object_count=None", si.InterchangeError,
                                               dict(cfg={}, object_count=1), ()),
}

# Not covered by this test: route -> (signature, reason). Each reason says why the route is outside this test.
SELF_ONLY = "takes only self: no name or setting is given in a call"
NATIVE = "a native function reached only through a covered Python route"
WRAPPED = "fixed parameters only (no settings by name); its inputs are checked by the snapshot and boundary tests"
QUERY = ("graph query with one optional keyword parameter that is not a setting ({}); an `_exact_names` route (its name "
         "check is tested in test_a_name_that_is_not_text_is_refused_on_every_wrapped_route) whose inputs are checked by "
         "the snapshot and boundary tests")
COMMAND = "command-line route: its options are tested through cli.main in the command tests"
READING = "reads a file or population given by position: tested in the reader tests"
SUPPORT = "support-resolution helper with fixed parameters: tested in test_support_resolver"
STREAM = "a helper of the memory-saving writer, reached through save_result_streaming, which is covered"
ERROR = "an exception class: nothing is checked when it is made"
NOT_COVERED = {
    "sgpminer.fca.ConceptSet.__init__": ("self, data", "takes the data dict made by the package's own loader or build"),
    "sgpminer.fca.ConceptSet.descriptions": ("self", SELF_ONLY),
    "sgpminer.fca.ConceptSet.to_json": ("self", SELF_ONLY),
    "sgpminer.fca.ConceptSet.to_poset_networkx": ("self", SELF_ONLY),
    "sgpminer.label_scheme_token": ("scheme", WRAPPED),
    "sgpminer.read_graph_file": ("path", WRAPPED),
    "sgpminer.pattern_id": ("graph, label_scheme_token='raw'", QUERY.format("label_scheme_token")),
    "sgpminer.canonical_serialization": ("graph", WRAPPED),
    "sgpminer.contains_pattern": ("pattern, host", WRAPPED),
    "sgpminer.find_occurrences": ("pattern, host, limit=0", QUERY.format("limit")),
    "sgpminer.maximal_elements": ("patterns", WRAPPED),
    "sgpminer.load_result": ("path, graphs=None", WRAPPED),
    **{n: ("exception", ERROR) for n in (
        "sgpminer.Error", "sgpminer.ResourceError", "sgpminer.TieUnresolvedError", "sgp_miner_api.GraphContractError",
        "sgp_miner_api.GraphInputError", "sgp_miner_api.QueryError", "streaming_interchange.InterchangeError",
        "graph_input.GraphInputError", "support_resolver.SupportConfigurationError", "cli.GraphInputError",
        "cli.SupportConfigurationError",
        # rc25, E-rc25-23: the two new public exception classes (subclasses of each route's documented class)
        "sgpminer.DurabilityUnconfirmed", "streaming_interchange.DurabilityUnconfirmed",
        # rc25, E-rc25-41 (RD v1.7 row -41): the two new public exception classes of descriptor-bound publication
        "sgpminer.ReplaceInterfered", "streaming_interchange.ReplaceInterfered")},
    "streaming_interchange.Lazy.__init__": ("self, make", STREAM),
    "streaming_interchange.emit": ("v", STREAM),
    "streaming_interchange.esc": ("s", STREAM),
    "streaming_interchange.object_stable_id_fallback": ("graph, token, graph_contract", STREAM),
    "graph_input.engine_graphs": ("population", READING),
    "graph_input.population_identity": ("population", READING),
    "graph_input.read_graphs": ("path, fmt=None", READING),
    "graph_input.read_json": ("path", READING),
    "graph_input.read_tve": ("path", READING),
    "support_resolver.cap_reached_message": ("record", SUPPORT),
    "support_resolver.percent_interval_for": ("target_support, population_size", SUPPORT),
    "support_resolver.resolve_support": ("SUPPORT_SIGNATURE", SUPPORT),
    "cli.build_parser": ("entry_name='dev_cli'", COMMAND),
    "cli.effective_regime": ("sgpminer, mined, graphs, config", COMMAND),
    "cli.engine_graphs": ("population", READING),
    "cli.main": ("argv=None, entry_name='dev_cli', engine_located_by='development PYTHONPATH'", COMMAND),
    "cli.parse_object_universe": ("spec, n", COMMAND),
    "cli.population_identity": ("population", READING),
    "cli.read_graphs": ("path, fmt=None", READING),
    "cli.resolve_support": ("SUPPORT_SIGNATURE", SUPPORT),
    "cli.write_v3_outputs": ("sgpminer, mined, graphs, config, ids, args, record", COMMAND),
}

# the reviewed exemption list. Adding, removing or changing an exemption fails until it is listed here and the
# digest of NOT_COVERED (route, signature, reason) is renewed after review.
REVIEWED_EXEMPTIONS = (
    "cli.GraphInputError",
    "cli.SupportConfigurationError",
    "cli.build_parser",
    "cli.effective_regime",
    "cli.engine_graphs",
    "cli.main",
    "cli.parse_object_universe",
    "cli.population_identity",
    "cli.read_graphs",
    "cli.resolve_support",
    "cli.write_v3_outputs",
    "graph_input.GraphInputError",
    "graph_input.engine_graphs",
    "graph_input.population_identity",
    "graph_input.read_graphs",
    "graph_input.read_json",
    "graph_input.read_tve",
    "sgp_miner_api.GraphContractError",
    "sgp_miner_api.GraphInputError",
    "sgp_miner_api.QueryError",
    "sgpminer.DurabilityUnconfirmed",
    "sgpminer.Error",
    "sgpminer.ReplaceInterfered",
    "sgpminer.ResourceError",
    "sgpminer.TieUnresolvedError",
    "sgpminer.canonical_serialization",
    "sgpminer.contains_pattern",
    "sgpminer.fca.ConceptSet.__init__",
    "sgpminer.fca.ConceptSet.descriptions",
    "sgpminer.fca.ConceptSet.to_json",
    "sgpminer.fca.ConceptSet.to_poset_networkx",
    "sgpminer.find_occurrences",
    "sgpminer.label_scheme_token",
    "sgpminer.load_result",
    "sgpminer.maximal_elements",
    "sgpminer.pattern_id",
    "sgpminer.read_graph_file",
    "streaming_interchange.DurabilityUnconfirmed",
    "streaming_interchange.InterchangeError",
    "streaming_interchange.Lazy.__init__",
    "streaming_interchange.ReplaceInterfered",
    "streaming_interchange.emit",
    "streaming_interchange.esc",
    "streaming_interchange.object_stable_id_fallback",
    "support_resolver.SupportConfigurationError",
    "support_resolver.cap_reached_message",
    "support_resolver.percent_interval_for",
    "support_resolver.resolve_support",
)
# rc25 Pass H: re-pinned for E-rc25-23 ("two new public exception classes are added"): NOT_COVERED =
# v1.5's 44 rows unchanged (pin de7aa8af..., the reasons of pattern_id and find_occurrences corrected) + the 2 registered
# DurabilityUnconfirmed rows (sgpminer., streaming_interchange.); no other row added, removed or changed.
# rc25 Pass O: re-pinned for E-rc25-41 (RD v1.7 row -41: "New public classes: sgpminer.ReplaceInterfered ...,
# streaming_interchange.ReplaceInterfered"): the 46 rows above unchanged (pin 41db5e72...) + the 2 ReplaceInterfered rows
# (ERROR); no other row added, removed or changed.
REVIEWED_EXEMPTIONS_SHA256 = "2acbf239bd686f61b7b141c4c2f733d88eda1ccab17fb1500bf86235abc195e1"

# value-check evidence for every covered route, separate from the route list and from the name checks. Each entry
# is a call that changes ONE ordinary input of the route's ordinary call to a wrong value; it must be refused before any
# stand-in is reached (stand-ins replace every native function; `defaults` False keeps the memory-saving writer's own
# first step real, so its checks run). A route added to COVERED fails test_every_covered_route_checks_its_values until
# its evidence is listed here.
BAD_GRAPH = {"vertex_labels": ["A", "B"], "edges": [[0, 7, "e"]]}     # EDGE with one endpoint that is not a vertex


def _a_run(input_graphs, objects):
    """A result of a run whose record has these counts (one graph, EDGE, is given in every call)."""
    return {"patterns": [], "arcs": [], "graph_patterns": [],
            "record": {"input_graphs": input_graphs, "objects": objects, "object_universe": [0], "final_threshold": 1,
                       "engine_version": "x", "provenance": {}, "wall_seconds": 0.0, "diagnostics": {}}}


# the save routes' wrong result is chosen per writer, and differs from the control ONE_RUN in ONE
# value: the memory-saving writer refuses another input graph count, the engine's writer more objects than graphs.
WRONG_RUN = "WRONG_RUN"                                                 # resolved per writer by row_call
GRAPH_COUNT_RUN = _a_run(2, 1)
OBJECT_COUNT_RUN = _a_run(1, 2)
WRONG_RUNS = {"streaming": GRAPH_COUNT_RUN, "engine": OBJECT_COUNT_RUN}
WRONG_VALUE = {"streaming": "/record/input_graphs", "engine": "/record/objects"}
NOT_GZIP = "NOT_GZIP"                                                   # a file that is not a gzip concept set
VALUE_CHECKS = {
    "sgpminer.mine": ((dict(graphs=[BAD_GRAPH]), True), (dict(min_support=0), True)),
    "sgpminer.Miner.__init__": (("Miner(min_support=0).mine", True),),
    "sgpminer.Miner.mine": ((dict(graphs=[BAD_GRAPH]), True),),
    "sgpminer.Miner.intents": ((dict(graphs=[BAD_GRAPH]), True),),
    "sgpminer.compute_intents": ((dict(graphs=[BAD_GRAPH]), True), (dict(min_support=0), True)),
    "sgpminer.enumerate_frequent": ((dict(graphs=[BAD_GRAPH]), True), (dict(min_support=0), True)),
    "sgpminer.save_result": ((dict(graphs=[BAD_GRAPH]), True), (dict(min_support=0), True)),
    "sgpminer.fca.build": ((dict(graphs=[BAD_GRAPH]), True), (dict(min_support=0), True)),
    "sgpminer.fca.save": ((dict(graphs=[BAD_GRAPH]), True), (dict(min_support=0), True)),
    "sgpminer.fca.load": ((dict(path=NOT_GZIP), True),),
    "sgpminer.fca.equivalence_classes": ((dict(population=[BAD_GRAPH]), True),),
    "sgpminer.fca.full_lattice": ((dict(population=[BAD_GRAPH]), True),),
    "sgpminer.fca.ConceptSet.incidence": ((dict(graphs=[BAD_GRAPH]), True),),
    "sgpminer.fca.ConceptSet.transform": ((dict(graphs=[BAD_GRAPH]), True),),
    "sgpminer.fca.ConceptSet.concept_occurrences": ((dict(graph=BAD_GRAPH), True),),
    "sgp_miner_api.mine": ((dict(graphs=[BAD_GRAPH]), True), (dict(min_support=0), True)),
    "sgp_miner_api.save_result": ((dict(result=WRONG_RUN, graphs=[EDGE]), False),),
    "sgp_miner_api.contains_pattern": ((dict(pattern=BAD_GRAPH), True), (dict(host=BAD_GRAPH), True)),
    "sgp_miner_api.find_occurrences": ((dict(pattern=BAD_GRAPH), True), (dict(host=BAD_GRAPH), True)),
    "streaming_interchange.save_result_streaming": ((dict(mined=WRONG_RUN, graphs=[EDGE]), False),),
    # s3.1 (a documented change; see the save contract): build_document is not a save and applies no run checks, so a wrong
    # run is not its evidence; its row changes ONE setting value, which it still refuses before any stand-in.
    "streaming_interchange.build_document": ((dict(cfg={"support_universe": "nonsense"}), False),),
    "sgpminer.orchestration.mine_by_group": ((dict(graphs=[BAD_GRAPH, EDGE]), True), (dict(min_support=0), True)),
    "streaming_interchange.effective_config": ((dict(cfg={"support_universe": "nonsense"}), False),),
}


# each value-check row is refused with this exact exception type and text (a temporary folder
# shown as TMP), and its control (the same call with the changed input restored) is not refused with that text, so the
# refusal is caused by the changed input. Rows are listed in VALUE_CHECKS order. `Miner.__init__` stores its settings
# without checking them; its row measures the first call that uses them (`mine`), with `min_support=1` as the control.
VALUE_REFUSALS = {
    'sgpminer.mine': ({'streaming': ('Error', 'graph 0: an edge endpoint is not a vertex of the graph')},
        {'streaming': ('ValueError', "'min_support' must be from 1 to 18446744073709551615")},),
    'sgpminer.Miner.__init__': ({'streaming': ('ValueError', "'min_support' must be from 1 to 18446744073709551615")},),
    'sgpminer.Miner.mine': ({'streaming': ('Error', 'graph 0: an edge endpoint is not a vertex of the graph')},),
    'sgpminer.Miner.intents': ({'streaming': ('Error', 'graph 0: an edge endpoint is not a vertex of the graph')},),
    'sgpminer.compute_intents': ({'streaming': ('Error', 'graph 0: an edge endpoint is not a vertex of the graph')},
        {'streaming': ('ValueError', "'min_support' must be from 1 to 18446744073709551615")},),
    'sgpminer.enumerate_frequent': ({'streaming': ('Error', 'graph 0: an edge endpoint is not a vertex of the graph')},
        {'streaming': ('ValueError', "'min_support' must be from 1 to 18446744073709551615")},),
    'sgpminer.save_result': ({'streaming': ('Error', 'graph 0: an edge endpoint is not a vertex of the graph')},
        {'streaming': ('ValueError', "'min_support' must be from 1 to 18446744073709551615")},),
    'sgpminer.fca.build': ({'streaming': ('Error', 'graph 0: an edge endpoint is not a vertex of the graph')},
        {'streaming': ('ValueError', "'min_support' must be from 1 to 18446744073709551615")},),
    'sgpminer.fca.save': ({'streaming': ('Error', 'graph 0: an edge endpoint is not a vertex of the graph')},
        {'streaming': ('ValueError', "'min_support' must be from 1 to 18446744073709551615")},),
    'sgpminer.fca.load': ({'streaming': ('Error', 'the concept-set file is not a valid SGP-Miner concept set; nothing was loaded')},),
    'sgpminer.fca.equivalence_classes': ({'streaming': ('Error', 'pattern 0: an edge endpoint is not a vertex of the graph')},),
    'sgpminer.fca.full_lattice': ({'streaming': ('Error', 'pattern 0: an edge endpoint is not a vertex of the graph')},),
    'sgpminer.fca.ConceptSet.incidence': ({'streaming': ('Error', 'graph 0: an edge endpoint is not a vertex of the graph')},),
    'sgpminer.fca.ConceptSet.transform': ({'streaming': ('Error', 'graph 0: an edge endpoint is not a vertex of the graph')},),
    'sgpminer.fca.ConceptSet.concept_occurrences': ({'streaming': ('Error', 'host: an edge endpoint is not a vertex of the graph')},),
    'sgp_miner_api.mine': ({'streaming': ('Error', 'graph 0: an edge endpoint is not a vertex of the graph')},
        {'streaming': ('ValueError', "'min_support' must be from 1 to 18446744073709551615")},),
    'sgp_miner_api.save_result': ({'streaming': ('InterchangeError', 'SaveResult: the graphs do not match the run (input graph count)'), 'engine': ('Error', 'the record has more objects than there are graphs')},),
    'sgp_miner_api.contains_pattern': ({'streaming': ('GraphInputError', 'edge (0, 7) refers to a vertex outside 0..1 — graph pattern')},
        {'streaming': ('GraphInputError', 'edge (0, 7) refers to a vertex outside 0..1 — graph host')},),
    'sgp_miner_api.find_occurrences': ({'streaming': ('GraphInputError', 'edge (0, 7) refers to a vertex outside 0..1 — graph pattern')},
        {'streaming': ('GraphInputError', 'edge (0, 7) refers to a vertex outside 0..1 — graph host')},),
    'streaming_interchange.save_result_streaming': ({'streaming': ('InterchangeError', 'SaveResult: the graphs do not match the run (input graph count)')},),
    'streaming_interchange.build_document': ({'streaming': ('InterchangeError', "support_universe: unknown value 'nonsense'; accepted values: 'scientific', 'all', 'all-transactions', 'all_transactions'")},),
    'sgpminer.orchestration.mine_by_group': ({'streaming': ('Error', 'graph 0: an edge endpoint is not a vertex of the graph')},
        {'streaming': ('ValueError', "'min_support' must be from 1 to 18446744073709551615")},),
    'streaming_interchange.effective_config': ({'streaming': ('InterchangeError', "support_universe: unknown value 'nonsense'; accepted values: 'scientific', 'all', 'all-transactions', 'all_transactions'")},),
}
VALUE_CONTROLS = {"sgp_miner_api.save_result": dict(result=ONE_RUN, graphs=[EDGE]),
                  "streaming_interchange.save_result_streaming": dict(mined=ONE_RUN, graphs=[EDGE])}   # cfg stays {}
# every other control is the row's own call with only the changed input corrected: BAD_GRAPH
# becomes EDGE (the same graph with the endpoint corrected) and min_support 0 becomes 1 (control_of). Each control's
# outcome is pinned per writer, in VALUE_CHECKS order (recorded with the real package; a stand-in replaces every
# native function).
VALUE_CONTROL_OUTCOMES = {
    'sgpminer.mine': ({'streaming': ('a stand-in was reached', ['_mine'])}, {'streaming': ('a stand-in was reached', ['_mine'])},),
    'sgpminer.Miner.__init__': ({'streaming': ('a stand-in was reached', ['_mine'])},),
    'sgpminer.Miner.mine': ({'streaming': ('a stand-in was reached', ['_mine'])},),
    'sgpminer.Miner.intents': ({'streaming': ('a stand-in was reached', ['_compute_intents'])},),
    'sgpminer.compute_intents': ({'streaming': ('a stand-in was reached', ['_compute_intents'])}, {'streaming': ('a stand-in was reached', ['_compute_intents'])},),
    'sgpminer.enumerate_frequent': ({'streaming': ('a stand-in was reached', ['_enumerate_frequent'])}, {'streaming': ('a stand-in was reached', ['_enumerate_frequent'])},),
    'sgpminer.save_result': ({'streaming': ('a stand-in was reached', ['_label_scheme_token', 'save_result'])}, {'streaming': ('a stand-in was reached', ['_label_scheme_token', 'save_result'])},),
    'sgpminer.fca.build': ({'streaming': ('a stand-in was reached', ['fca_build'])}, {'streaming': ('a stand-in was reached', ['fca_build'])},),
    'sgpminer.fca.save': ({'streaming': ('a stand-in was reached', ['_label_scheme_token', 'fca_save_concept_set'])}, {'streaming': ('a stand-in was reached', ['_label_scheme_token', 'fca_save_concept_set'])},),
    'sgpminer.fca.load': ({'streaming': ('a stand-in was reached', ['fca_load_concept_set'])},),
    'sgpminer.fca.equivalence_classes': ({'streaming': ('a stand-in was reached', ['fca_equivalence_classes'])},),
    'sgpminer.fca.full_lattice': ({'streaming': ('a stand-in was reached', ['fca_full_lattice'])},),
    'sgpminer.fca.ConceptSet.incidence': ({'streaming': ('a stand-in was reached', ['fca_concept_incidence'])},),
    'sgpminer.fca.ConceptSet.transform': ({'streaming': ('a stand-in was reached', ['fca_concept_incidence'])},),
    'sgpminer.fca.ConceptSet.concept_occurrences': ({'streaming': ('a stand-in was reached', ['find_occurrences'])},),
    'sgp_miner_api.mine': ({'streaming': ('a stand-in was reached', ['_mine'])}, {'streaming': ('a stand-in was reached', ['_mine'])},),
    'sgp_miner_api.save_result': ({'streaming': ('a stand-in was reached', ['_label_scheme_token']), 'engine': ('a stand-in was reached', ['_label_scheme_token', 'save_result'])},),
    'sgp_miner_api.contains_pattern': ({'streaming': ('a stand-in was reached', ['_contains_pattern'])}, {'streaming': ('a stand-in was reached', ['_contains_pattern'])},),
    'sgp_miner_api.find_occurrences': ({'streaming': ('a stand-in was reached', ['_find_occurrences'])}, {'streaming': ('a stand-in was reached', ['_find_occurrences'])},),
    'streaming_interchange.save_result_streaming': ({'streaming': ('a stand-in was reached', ['_label_scheme_token'])},),
    'streaming_interchange.build_document': ({'streaming': ('a stand-in was reached', ['_label_scheme_token'])},),
    'sgpminer.orchestration.mine_by_group': ({'streaming': ('a stand-in was reached', ['_mine'])}, {'streaming': ('a stand-in was reached', ['_mine'])},),
    'streaming_interchange.effective_config': ({'streaming': ('returned', [])},),
}
# The engine writer's save routes make the save request's one token cross-check (D3) before the writer: their controls
# answer that call (with the token the engine gives, tests/standin_engine_writer.py) and then must reach the writer next,
# with no other compiled call between them. Every other call still stops at the first stand-in.
TOKEN_ANSWERED = {("sgpminer.save_result", "streaming"), ("sgpminer.fca.save", "streaming"),
                  ("sgp_miner_api.save_result", "engine")}
# rc25 Fix 1: result_writer.write_result became the private result_writer._save_result (E-rc25-32), so it is no longer a
# public route and its rows are gone from the lists above; its names are still checked through the public facade
# sgp_miner_api.save_result (both writers, covered here) and by test_ordinary_calls_by_position_and_by_name_agree below.


def control_of(change):
    """The row's change with only its wrong value corrected."""
    def fix(v):
        if v is BAD_GRAPH:
            return EDGE
        if type(v) is list:
            return [fix(x) for x in v]
        if type(v) is dict and v.get("support_universe") == "nonsense":
            return dict(v, support_universe="scientific")
        return v
    out = {k: fix(v) for k, v in change.items()}
    if out.get("min_support") == 0:
        out["min_support"] = 1
    return out


def row_call(route, change, writer, control, d, bad):
    """(function, named inputs, the inputs compared by the one-value test) of one value-check row for one writer, or of
    its control: `d` is the temporary folder and `bad` the file that is not a gzip concept set."""
    if change == "Miner(min_support=0).mine":
        support = 1 if control else 0
        return sgpminer.Miner(min_support=support).mine, dict(graphs=[EDGE]), dict(min_support=support, graphs=[EDGE])
    f = get(route)
    given = change
    if control:
        given = VALUE_CONTROLS[route] if route in VALUE_CONTROLS else control_of(change)
    given = {k: (WRONG_RUNS[writer] if type(v) is str and v == WRONG_RUN else v) for k, v in given.items()}
    call = {k: (os.path.join(d, "out.json.gz") if v == "PATH" else v)
            for k, v in dict(COVERED[route][2], **given).items()}
    if route == "sgpminer.fca.load" and control:
        call = dict(path=VALID_CONCEPT_SET)
    call = {k: (bad if v == NOT_GZIP else v) for k, v in call.items()}
    return f, call, call


def differences(a, b, at=""):
    """The paths at which two plain values differ (dicts and lists compared item by item)."""
    if type(a) is dict and type(b) is dict:
        return [p for k in sorted(set(a) | set(b), key=str)
                for p in (differences(a[k], b[k], at + "/" + str(k)) if k in a and k in b else [at + "/" + str(k)])]
    if type(a) is list and type(b) is list and len(a) == len(b):
        return [p for i, (x, y) in enumerate(zip(a, b)) for p in differences(x, y, at + "/" + str(i))]
    return [] if type(a) is type(b) and a == b else [at]


def value_outcome(route, change, defaults, writer, control=False):
    """(outcome, exception type name, text with the temporary folder as TMP, stand-in calls) of one value-check row,
    or of its control (the change left out)."""
    with mock.patch.object(result_writer, "SELECTED", writer), tempfile.TemporaryDirectory() as d:
        bad = os.path.join(d, "not_gzip.json.gz")
        with open(bad, "wb") as fh:
            fh.write(b"not gzip")
        answer = ("_label_scheme_token",) if control and (route, writer) in TOKEN_ANSWERED else ()
        with stand_ins(defaults, answer) as calls:
            f, call, _ = row_call(route, change, writer, control, d, bad)
            try:
                f(**call)
                return ("returned", None, None, list(calls))
            except Reached:
                return ("a stand-in was reached", None, None, list(calls))
            except Exception as e:
                return ("refused", type(e).__name__, None, list(calls))  # wording not compared (RD v1.0 §0.2)


def exemption_digest():
    lines = "".join("%s\t%s\t%s\n" % (r, NOT_COVERED[r][0], NOT_COVERED[r][1]) for r in sorted(NOT_COVERED))
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


# The routes that `_exact_names` wraps, and the parameters that may only be given by position.
EXACT_NAME_ROUTES = frozenset((
    "sgpminer.mine", "sgpminer.Miner.__init__", "sgpminer.Miner.mine", "sgpminer.Miner.intents", "sgpminer.compute_intents",
    "sgpminer.enumerate_frequent", "sgpminer.save_result", "sgpminer.pattern_id", "sgpminer.canonical_serialization",
    "sgpminer.contains_pattern", "sgpminer.find_occurrences", "sgpminer.maximal_elements", "sgpminer.load_result",
    "sgpminer.fca.build", "sgpminer.fca.save", "sgpminer.fca.load", "sgpminer.fca.equivalence_classes", "sgpminer.fca.full_lattice",
    "sgpminer.fca.ConceptSet.incidence", "sgpminer.fca.ConceptSet.transform", "sgpminer.fca.ConceptSet.concept_occurrences",
    "sgpminer.orchestration.mine_by_group"))
POSITIONAL_ONLY = {"sgpminer.read_graph_file": ("path",), "sgpminer.canonical_serialization": ("graph",), "sgpminer.contains_pattern": ("pattern", "host"),
                   "sgpminer.maximal_elements": ("patterns",), "sgpminer.load_result": ("path", "graphs"),
                   "sgpminer.label_scheme_token": ("scheme",)}


def signature(f):
    if isinstance(f, types.BuiltinFunctionType):
        return "native"
    if isinstance(f, type) and issubclass(f, BaseException):
        return "exception"
    text, star = [], False
    for p in inspect.signature(f).parameters.values():
        if p.kind is p.KEYWORD_ONLY and not star:
            text.append("*")
            star = True
        text.append(str(p.replace(annotation=p.empty)))
    return ", ".join(text)


def public_routes(modules=MODULES):
    """Every public function, constructor and method in these modules: name -> function."""
    found = {}
    for module in modules:
        for name, value in vars(module).items():
            if name.startswith("_") or isinstance(value, types.ModuleType) or not callable(value) or name in FROM_PYTHON:
                continue
            where = module.__name__ + "." + name
            if isinstance(value, type) and not issubclass(value, BaseException):
                if value.__bases__ != (object,):
                    found[where + " (has a base class)"] = value
                for member, f in vars(value).items():
                    if member in ("__init__", "__new__", "__call__") or (not member.startswith("_") and (
                            callable(f) or isinstance(f, (staticmethod, classmethod, property)))):
                        found[where + "." + member] = f
            else:
                found[where] = value
    return found


def get(route):
    """The function to call for a covered route. Methods are bound to a small object."""
    if route == "sgpminer.Miner.__init__":
        return sgpminer.Miner
    if route.startswith("sgpminer.Miner."):
        return getattr(sgpminer.Miner(), route.rsplit(".", 1)[1])
    if route.startswith("sgpminer.fca.ConceptSet."):
        return getattr(sgpminer.fca.ConceptSet(CONCEPTS), route.rsplit(".", 1)[1])
    module, name = route.rsplit(".", 1)
    return getattr({m.__name__: m for m in MODULES}[module], name)


class Reached(BaseException):
    """A stand-in was called."""


@contextlib.contextmanager
def stand_ins(defaults=True, answer=()):
    """Every native function, and (with `defaults`) the streaming writer's first step, is replaced. Gives the list of
    calls made. A name in `answer` (only `_label_scheme_token`) is recorded and answered as the engine answers it;
    every other stand-in stops the call."""
    calls = []

    def stand_in(name):
        def call(*args, **kwargs):
            calls.append(name)
            if name in answer:
                sys.path.insert(0, HERE)
                import standin_engine_writer
                return standin_engine_writer.label_scheme_token(args[0], sgpminer.Error)
            raise Reached(name)
        return call
    with contextlib.ExitStack() as stack:
        for module in (sgpminer, sgpminer._sgpminer):
            for name, value in list(vars(module).items()):
                if isinstance(value, types.BuiltinFunctionType):
                    stack.enter_context(mock.patch.object(module, name, stand_in(name)))
        if defaults:
            stack.enter_context(mock.patch.object(si, "_engine_defaults", stand_in("_engine_defaults")))
        yield calls


def disguised(claims, text="some other text"):
    """A str subclass object that says it equals `claims` and has its hash. Every method that runs is listed in `ran`."""
    ran = []

    class Disguised(str):
        def __hash__(self):
            ran.append("hash")
            return hash(claims)

        def __eq__(self, other):
            ran.append("eq")
            return str.__eq__(claims, other)

        def __ne__(self, other):
            ran.append("ne")
            return str.__ne__(claims, other)

        def __str__(self):
            ran.append("str")
            return claims

        def __repr__(self):
            ran.append("repr")
            return repr(claims)

        def __format__(self, spec):
            ran.append("format")
            return claims

    return Disguised(text), ran


class ExactNames(unittest.TestCase):
    def test_every_public_route_is_listed(self):
        self.assertEqual(sorted(set(COVERED) & set(NOT_COVERED)), [])
        support = signature(support_resolver.resolve_support)
        self.assertTrue(support.startswith("*, population_size, population_identity, "))
        listed = {r: (support if s[0] == "SUPPORT_SIGNATURE" else s[0]) for r, s in {**COVERED, **NOT_COVERED}.items()}
        found = {r: signature(f) for r, f in public_routes().items()}
        for route in sorted(set(found) | set(listed)):                # one check for each route, so that a failure names it
            with self.subTest(route=route):
                self.assertEqual(found.get(route, "no such route"), listed.get(route, "not listed"))
        self.assertEqual(set(found), set(listed))
        for route, (_, reason) in NOT_COVERED.items():
            self.assertTrue(reason, route)
            self.assertNotEqual(reason.strip(), "not covered by this test", route)   # a reason, not a placeholder
        for folder, names in ((os.path.dirname(sgpminer.__file__), PACKAGE_FILES), (os.path.dirname(si.__file__), LIB_FILES)):
            self.assertEqual(sorted(n for n in os.listdir(folder) if n.endswith(".py")), names)

    def test_the_exemption_list_is_pinned(self):
        self.assertEqual(tuple(sorted(NOT_COVERED)), REVIEWED_EXEMPTIONS, "an exemption was added or removed without review")
        self.assertEqual(exemption_digest(), REVIEWED_EXEMPTIONS_SHA256, "an exemption was changed without review")

    def test_every_covered_route_checks_its_values(self):
        """the route list, the name checks and this value-check evidence are separate. Every covered route
        has at least one wrong ordinary value that it refuses before any stand-in is reached."""
        self.assertEqual(sorted(VALUE_CHECKS), sorted(COVERED), "a covered route has no value-check evidence")
        self.assertEqual(sorted(VALUE_REFUSALS), sorted(VALUE_CHECKS), "a value-check row has no pinned refusal")
        self.assertEqual(sorted(VALUE_CONTROL_OUTCOMES), sorted(VALUE_CHECKS), "a value-check row has no pinned control")
        for route, checks in VALUE_CHECKS.items():
            self.assertEqual(len(VALUE_REFUSALS[route]), len(checks), route)
        for route, checks in VALUE_CHECKS.items():
            inputs = COVERED[route][2]
            self.assertTrue(checks, route)
            for change, defaults in checks:
                for writer in self.writers(route):
                    with self.subTest(route=route, change=str(change)[:60], writer=writer):
                        outcome, kind, text, calls = value_outcome(route, change, defaults, writer)
                        self.assertEqual((outcome, calls), ("refused", []), "a wrong value was not refused first")
                        want = VALUE_REFUSALS[route][checks.index((change, defaults))][writer]
                        # the class is compared, not the text (RD v1.0 §0.2): value_outcome keeps no text
                        self.assertEqual(kind, want[0], "refused for another reason (another class)")
                        control = value_outcome(route, change, defaults, writer, control=True)
                        self.assertIn(control[0], ("returned", "a stand-in was reached"),
                                      "the control (the change restored) is refused: the change is not shown to be the cause")
                        self.assertEqual([control[0], control[3]],
                                         list(VALUE_CONTROL_OUTCOMES[route][checks.index((change, defaults))][writer]),
                                         "the control did not reach its pinned outcome and next call")

    def test_build_document_applies_no_run_check(self):
        """s3.1 (documented change) pinned: build_document is not a save, so the wrong run that every save route refuses
        (another input graph count) is not refused by it; it goes on to the label scheme token, as its control does."""
        for mined in (GRAPH_COUNT_RUN, ONE_RUN):
            with self.subTest(input_graphs=mined["record"]["input_graphs"]):
                outcome = value_outcome("streaming_interchange.build_document", dict(mined=mined, graphs=[EDGE]), False,
                                        "streaming")
                self.assertEqual([outcome[0], outcome[3]], ["a stand-in was reached", ["_label_scheme_token"]])

    def test_each_control_changes_one_value(self):
        """every row's control differs from its wrong call in exactly one value; for the save routes
        it is the value that the writer's own refusal is about (WRONG_VALUE)."""
        for route, checks in VALUE_CHECKS.items():
            for change, defaults in checks:
                for writer in self.writers(route):
                    with self.subTest(route=route, change=str(change)[:60], writer=writer):
                        wrong = row_call(route, change, writer, False, "TMP", "BAD")[2]
                        right = row_call(route, change, writer, True, "TMP", "BAD")[2]
                        found = differences(wrong, right)
                        self.assertEqual(len(found), 1, found)
                        if route in VALUE_CONTROLS:
                            self.assertTrue(found[0].endswith(WRONG_VALUE[writer]), found)

    def test_a_new_route_is_noticed(self):
        before = public_routes()
        for module in MODULES:
            with self.subTest(module=module.__name__), mock.patch.object(module, "a_new_route", lambda graphs: None, create=True):
                self.assertEqual(set(public_routes()) - set(before), {module.__name__ + ".a_new_route"})
        for cls in (sgpminer.Miner, sgpminer.fca.ConceptSet):
            with self.subTest(cls=cls.__name__), mock.patch.object(cls, "a_new_method", lambda self: None, create=True):
                self.assertEqual(len(set(public_routes()) - set(before)), 1)

    def test_both_package_copies_are_the_same(self):
        source = os.path.join(PKG, "engine", "source", "python", "sgpminer")
        self.assertEqual(sorted(n for n in os.listdir(source) if n.endswith(".py")), PACKAGE_FILES)
        for name in PACKAGE_FILES:
            with self.subTest(file=name):
                with open(os.path.join(source, name), "rb") as a, open(os.path.join(PKG, "engine", "prebuilt", "sgpminer", name), "rb") as b:
                    self.assertEqual(a.read(), b.read())

    def writers(self, route):
        return ("streaming", "engine") if route == "sgp_miner_api.save_result" else ("streaming",)

    def test_ordinary_names_reach_the_next_step(self):
        """The control: with ordinary names, every covered route reaches a stand-in, so the refusals below mean something."""
        for route, (_, _, inputs, settings) in COVERED.items():
            for writer in self.writers(route):
                with self.subTest(route=route, writer=writer), mock.patch.object(result_writer, "SELECTED", writer):
                    f = get(route)
                    with stand_ins() as calls:
                        call = dict(path=VALID_CONCEPT_SET) if route == "sgpminer.fca.load" else inputs   # a valid file
                        if route == "sgpminer.Miner.__init__":
                            f(**call)                                 # it calls nothing native
                        else:
                            with self.assertRaises(Reached):
                                f(**call)
                            self.assertEqual(len(calls), 1)

    def test_a_disguised_name_is_refused_before_anything_else(self):
        for route, (_, error, inputs, settings) in COVERED.items():
            f = get(route)
            own = tuple(inputs) + (("self",) if "Miner." in route or "ConceptSet." in route else ())
            for writer in self.writers(route):
                for name in dict.fromkeys(own + settings + ("no_such_name",)):
                    for claims in (name, None):                       # a disguised name, then a plain subclass with that text
                        for last in (False, True):
                            with self.subTest(route=route, writer=writer, name=name, disguised=claims is not None, last=last), \
                                    mock.patch.object(result_writer, "SELECTED", writer), tempfile.TemporaryDirectory() as d:
                                key, ran = disguised(name) if claims else (type("Plain", (str,), {})(name), [])
                                path = os.path.join(d, "existing")
                                with open(path, "wb") as out:
                                    out.write(b"existing")
                                before = os.stat(path)
                                others = [(k, path if v == "PATH" else v) for k, v in inputs.items() if k != name]
                                value = path if inputs.get(name) == "PATH" else inputs.get(name, 1)
                                pairs = others + [(key, value)] if last else [(key, value)] + others
                                call = dict(pairs)
                                # What Python itself runs for such a call, measured with an empty function of the same kind.
                                del ran[:]
                                if route.endswith(".__init__"):
                                    type("Empty", (), {"__init__": lambda *a, **k: None})(**call)
                                elif "Miner." in route or "ConceptSet." in route:
                                    type("Empty", (), {"m": lambda *a, **k: None})().m(**call)
                                else:
                                    (lambda *a, **k: None)(**call)
                                python_alone = list(ran)
                                del ran[:]
                                with stand_ins() as calls:
                                    try:
                                        f(**call)
                                    except Reached as e:
                                        self.fail("not refused; it reached %s" % e)
                                    except Exception as e:
                                        seen = e
                                    else:
                                        self.fail("not refused")
                                    ran_by_us = list(ran)
                                self.assertIs(type(seen), error)
                                self.assertTrue(seen.args)  # wording not compared (RD v1.0 §0.2)
                                self.assertEqual(calls, [])
                                self.assertEqual(ran_by_us, python_alone)
                                after = os.stat(path)
                                self.assertEqual(os.listdir(d), ["existing"])
                                self.assertEqual((after.st_ino, after.st_mtime_ns), (before.st_ino, before.st_mtime_ns))
                                with open(path, "rb") as out:
                                    self.assertEqual(out.read(), b"existing")

    def test_the_settings_dictionary_must_be_exact(self):
        """effective_config's own check, also through build_document."""
        routes = {"effective_config": lambda c: si.effective_config(c, 1),
                  "build_document": lambda c: si.build_document({}, [], c, sgpminer.RAW_LABEL_SCHEME, "GC1")}

        class Loud(dict):
            def items(self): raise AssertionError("items() was called")
            def keys(self): raise AssertionError("keys() was called")
            def __iter__(self): raise AssertionError("it was read")
            def __getitem__(self, k): raise AssertionError("it was read")
            def __contains__(self, k): raise AssertionError("it was read")

        # K5 (documented change): build_document reads its settings through the save boundary, which
        # refuses anything but an exact dict, before any of it is read, with mine()'s TypeError and text.
        refusal = {"effective_config": (si.InterchangeError, "the configuration must be a dictionary"),
                   "build_document": (TypeError, "the settings must be an ordinary dict whose names are ordinary text")}
        for route, call in routes.items():
            for cfg in (collections.OrderedDict(CFG), collections.defaultdict(int, CFG), types.MappingProxyType(dict(CFG)),
                        list(CFG.items()), None):
                with self.subTest(route=route, cfg=type(cfg).__name__):
                    with self.assertRaises(refusal[route][0]) as e:
                        call(cfg)
                    if route == "build_document":
                        self.assertIs(type(e.exception), TypeError)
                    self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
            for name in SETTINGS + ("collect_occurrences", "no_such_name"):
                for last in (False, True):
                    with self.subTest(route=route, key=name, last=last):
                        key, ran = disguised(name)
                        others = [(k, v) for k, v in CFG.items() if k != name]
                        cfg = dict(others + [(key, 1)] if last else [(key, 1)] + others)
                        del ran[:]
                        with self.assertRaises(si.InterchangeError) as e:
                            call(cfg)
                        self.assertEqual(ran, [])
                        self.assertTrue(e.exception.args)  # wording not compared (RD v1.0 §0.2)
            for key in (3, ("objects",), None, b"objects"):
                with self.subTest(route=route, key=key):
                    with self.assertRaises(si.InterchangeError) as e:
                        call({**CFG, key: 1, "no_such_name": 1})
                    self.assertTrue(e.exception.args)  # wording not compared (RD v1.0 §0.2)

    def test_unknown_ordinary_names_are_still_refused(self):
        mined = sgpminer.mine(GRAPHS, **CFG)
        real = {"result": mined, "mined": mined, "graphs": GRAPHS, "population": [], "cfg": dict(CFG)}
        for route, (_, error, inputs, settings) in COVERED.items():
            for writer in self.writers(route):
                # The binding or Python refuses the name. It is the streaming writer's own error only for a setting name.
                wanted = TypeError if not settings else (
                    si.InterchangeError if route.endswith("save_result_streaming") or (len(self.writers(route)) == 2 and writer == "streaming")
                    else TypeError)
                with self.subTest(route=route, writer=writer), mock.patch.object(result_writer, "SELECTED", writer), \
                        tempfile.TemporaryDirectory() as d:
                    call = {k: os.path.join(d, "none") if v == "PATH" else real.get(k, v) for k, v in inputs.items()}
                    if route == "sgpminer.fca.load":
                        continue                                     # Python refuses it, as in the routes like it; not called here
                    with self.assertRaises((TypeError, si.InterchangeError)) as e:
                        get(route)(**call, no_such_name=1)
                    self.assertIs(type(e.exception), wanted)
                    self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
                    self.assertEqual(os.listdir(d), [])

    def test_ordinary_calls_by_position_and_by_name_agree(self):
        mined = sgpminer.mine(GRAPHS, **CFG)

        def core(r):
            return {k: r[k] for k in ("patterns", "arcs", "graph_patterns")}
        self.assertTrue(mined["patterns"])
        self.assertEqual(core(sgpminer.mine(graphs=GRAPHS, **CFG)), core(mined))
        self.assertEqual(core(api.mine(graphs=GRAPHS, **CFG)), core(mined))
        miner = sgpminer.Miner(**CFG)
        self.assertEqual(core(miner.mine(GRAPHS)), core(miner.mine(graphs=GRAPHS)))
        self.assertEqual(miner.intents(GRAPHS, mined), miner.intents(graphs=GRAPHS, result=mined))
        self.assertEqual(sgpminer.compute_intents(GRAPHS, mined, **CFG),
                         sgpminer.compute_intents(graphs=GRAPHS, result=mined, **CFG))
        found = sgpminer.enumerate_frequent(GRAPHS, {}, {}, **CFG)
        self.assertEqual(found["patterns"], sgpminer.enumerate_frequent(graphs=GRAPHS, expand={}, output={}, **CFG)["patterns"])
        self.assertEqual(api.contains_pattern(EDGE, GRAPHS[0]), api.contains_pattern(pattern=EDGE, host=GRAPHS[0]))
        self.assertEqual(api.find_occurrences(EDGE, GRAPHS[0], 1), api.find_occurrences(pattern=EDGE, host=GRAPHS[0], limit=1))
        raw = sgpminer.RAW_LABEL_SCHEME
        with tempfile.TemporaryDirectory() as d:
            def saved(call):
                p = os.path.join(d, "f.json")
                call(p)
                with open(p, "rb") as f:
                    data = f.read()
                os.unlink(p)
                self.assertTrue(data)
                return data
            self.assertEqual(saved(lambda p: sgpminer.save_result(mined, GRAPHS, p, label_scheme=raw, **CFG)),
                             saved(lambda p: sgpminer.save_result(result=mined, graphs=GRAPHS, path=p, label_scheme=raw, **CFG)))
            self.assertEqual(saved(lambda p: si.save_result_streaming(mined, GRAPHS, p, raw, "GC1", **CFG)),
                             saved(lambda p: si.save_result_streaming(mined=mined, graphs=GRAPHS, path=p, label_scheme=raw,
                                                                      graph_contract="GC1", **CFG)))
            for writer in ("streaming", "engine"):
                with self.subTest(writer=writer), mock.patch.object(result_writer, "SELECTED", writer):
                    self.assertEqual(saved(lambda p: api.save_result(mined, GRAPHS, p, raw, **CFG)),
                                     saved(lambda p: api.save_result(result=mined, graphs=GRAPHS, path=p, label_scheme=raw, **CFG)))
                    self.assertEqual(saved(lambda p: result_writer._save_result(sgpminer, mined, GRAPHS, p, **CFG)),
                                     saved(lambda p: result_writer._save_result(sgpminer=sgpminer, result=mined, graphs=GRAPHS,
                                                                                path=p, **CFG)))

    def test_positional_only_parameters_stay_positional_only(self):
        found = {}
        for route, f in public_routes().items():
            if isinstance(f, types.BuiltinFunctionType) or (isinstance(f, type) and issubclass(f, BaseException)):
                continue
            try:
                params = inspect.signature(f).parameters.values()
            except (TypeError, ValueError):
                continue
            names = tuple(p.name for p in params if p.kind is p.POSITIONAL_ONLY)
            if names:
                found[route] = names
        self.assertEqual(found, POSITIONAL_ONLY)

    def test_a_name_that_is_not_text_is_refused_on_every_wrapped_route(self):
        """For the wrapped routes that COVERED doesn't call: refused with the fixed text before anything native is called."""
        for route in sorted(EXACT_NAME_ROUTES - set(COVERED)):
            f = get(route)
            first = next(iter(inspect.signature(f).parameters))
            for key in (type("Plain", (str,), {})("no_such_name"), disguised(first)[0]):
                with self.subTest(route=route, key=str.__str__(key)), stand_ins() as calls:
                    with self.assertRaises(TypeError) as e:
                        f(**{key: 1})
                    self.assertTrue(e.exception.args)  # wording not compared (RD v1.0 §0.2)
                    self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
