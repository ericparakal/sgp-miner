# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The conformance matrix of the save routes' supported-input contract (docs/MANUAL.md, "Supported input types").

generate() makes every case FROM tests/save_contract.tsv ONLY (its rows and its text templates), never from the package's
own tables. The cases are run by test_save_contract_matrix.py (a stand-in engine: every refusal, the snapshot spies and
the front-end equivalence; no compiled engine is loaded) and test_save_contract_matrix_valid.py (the real engine, accepted
cases only: bytes and loading). This module builds the inputs of a case; it imports nothing of the package."""
import collections, copy, json, os, re, types

HERE = os.path.dirname(os.path.abspath(__file__))
CONTRACT = os.path.join(HERE, "save_contract_v2.tsv")   # the rc21 contract with the E14 provenance text
FIXTURE = os.path.join(HERE, "data", "save_contract", "baseline.json")
EXPECTED_COUNTS = {"A": 1850, "B": 2162, "C": 2783, "D": 1560, "E": 54, "F2": 805, "F3": 828, "G": 16}  # frozen before the first run
EXPECTED_TOTAL = 10058

NOT_RUN_GRAPHS = "the graphs given are not the run's graphs: they do not match the result's graph identity"
NOT_SAVED = "the supplied graphs do not match the saved result"
NOT_EMBEDDING = "an occurrence does not map the pattern's labels and edges onto its graph"
CASE = collections.namedtuple("CASE", "case prop field_id field locator variant route expect errclass text baseline note")


# ------------------------------------------------------------------------------------------------ generation
# The rules between the GENERATOR markers are the frozen generator's (only its comments are worded for this file): the
# cases they make are compared, case by case, with the frozen matrix; test_m0 checks the counts.
# ---- GENERATOR BEGIN ----
ROUTES = collections.OrderedDict([("FAC_S", ("R1", "R2", "R3")), ("FAC_E", ("R4", "R5", "R6")), ("SR", ("R7",)),
                                  ("FS", ("R8",)), ("LG", ("L2",))])
HELPER = ("R2", "R3", "R5", "R6")
KEYWORD = ("R1", "R4", "R7", "R8")
ERRCLASS = {"FAC_S": "InterchangeError", "FAC_E": "sgpminer.Error", "SR": "sgpminer.Error", "FS": "sgpminer.Error",
            "LG": "sgpminer.Error"}
GROUP_OF = {r: g for g, rs in ROUTES.items() for r in rs}
SEQ_KINDS = [("list", "L"), ("tuple", "T"), ("list_subclass_lying_iter", "L"), ("tuple_subclass_lying_iter", "T"),
             ("range", "Rg"), ("deque_counting", None), ("generator_counting", None), ("iterator_counting", None),
             ("set_counting", None), ("frozenset_counting", None), ("dict_counting", None), ("dict_keys", None),
             ("str_counting", None), ("bytes", None), ("custom_iterable_counting", None), ("mapping_counting", None)]
MAP_KINDS = [("dict", {"D"}), ("dict_subclass_lying", {"D"}), ("mapping_registered", {"M"}),
             ("protocol_mapping", {"Pm", "Pi"}), ("protocol_keys_only", {"Pm"}), ("items_object", {"Pi"}),
             ("items_dynamic", {"Pi"}), ("list_of_pairs", set()), ("generator_counting", set()),
             ("custom_iterable_counting", set()), ("str", set()), ("list_holding_mapping_counting", set())]
W_VALUES = ["same", "int_subclass_lying", "true", "false", "neg1", "big", "float", "text", "none"]
X_VALUES = [("same", True), ("str_subclass_lying", True), ("bytes", False), ("int", False), ("none", False),
            ("lone_surrogate", False)]
B_VALUES = ["true", "one", "truthy_text"]
ROW_KINDS = [("pair_list", "L"), ("pair_tuple", "T"), ("pair_list_subclass", "L"), ("pair_tuple_subclass", "T"),
             ("dict_row", "D"), ("dict_row_subclass", "D"), ("dict_row_mapping", "M"), ("pair_of_3", "L3"),
             ("deque_counting", None), ("generator_counting", None), ("set_counting", None), ("str", None), ("int", None)]
DICTROW = [("ok_lists", "sources", "ACCEPT"), ("ok_host_vertex_tuple", "sources", "ACCEPT"),
           ("ok_host_source_tuple", "sources", "ACCEPT"), ("ok_host_vertex_tuple_subclass", "sources", "ACCEPT"),
           ("ok_host_source_list_subclass", "sources", "ACCEPT"), ("ok_occurrences_tuple", "sources", "ACCEPT"),
           ("ok_all_tuples", "sources", "ACCEPT"), ("ok_no_sources_empty", "nosources", "ACCEPT"),
           ("ok_no_sources_empty_tuple", "nosources", "ACCEPT"),
           ("src_wrong_values", "sources", "T-OCC-SRC"), ("src_wrong_count", "sources", "T-OCC-SRC"),
           ("src_empty_but_graph_has_sources", "sources", "T-OCC-SRC"),
           ("src_given_but_graph_has_none", "nosources", "T-OCC-SRC"), ("src_order_swapped", "sources", "T-OCC-SRC"),
           ("keys_missing_host_source", "sources", "T-OCC-ROW"), ("keys_extra", "sources", "T-OCC-ROW"),
           ("keys_extra_nontext", "sources", "T-OCC-ROW"),
           ("host_source_generator_counting", "sources", "T-SEQ(host_source)"),
           ("host_source_set_counting", "sources", "T-SEQ(host_source)"),
           ("host_source_item_bytes", "sources", "T-TEXT(host_source)"),
           ("host_vertex_deque_counting", "sources", "T-SEQ(host_vertex)"),
           ("graph_true", "sources", "T-OCC-W"), ("host_vertex_item_false", "sources", "T-OCC-W"),
           ("graph_out_of_range", "sources", "T-OCC-G"), ("host_vertex_out_of_range", "sources", "T-OCC-V")]
SPELLS = {"support_universe": ("scientific", "all", "'scientific', 'all', 'all-transactions', 'all_transactions'"),
          "tie_rule": ("fail", "evict", "'fail', 'fail-closed', 'evict', 'evict-all', 'evict-all-tied'")}
SHOWN = {"int": "<int object>", "none": "<NoneType object>", "bytes": "<bytes object>"}
RUN_NAMES = ("min_support", "delta_threshold", "max_pattern_number", "adjust_threshold", "max_graph_size",
             "include_single_vertex", "support_universe", "tie_rule", "label_scheme", "object_id_scheme")
SCHEME_NOT_DICT = ("ordered_dict", "dict_subclass_counting", "mapping_counting", "list_of_pairs", "text")
SCHEME_ATTR_BAD = ("deque_counting", "generator_counting", "list_subclass_counting", "tuple_subclass_counting",
                   "set_counting", "text", "item_str_subclass", "item_bytes")
HEADER = ["case", "prop", "field_id", "field", "locator", "variant", "route", "expect", "errclass", "text", "baseline",
          "note"]


def read_contract(path):
    templates, rows, header = {}, [], None
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    for line in lines:
        m = re.match(r"#\s+(T-[A-Z0-9-]+)\s+=\s+(.*?)(\s{2,}\(existing.*\))?$", line)
        if m:
            templates[m.group(1)] = m.group(2).strip()
            continue
        if line.startswith("#") or not line.strip():
            continue
        cells = line.split("\t")
        if header is None:
            header = cells
            continue
        if len(cells) != len(header):
            raise SystemExit("row with %d cells, header has %d: %s" % (len(cells), len(header), cells[0]))
        rows.append(dict(zip(header, cells)))
    return templates, rows


def text(T, spec, field):
    m = re.fullmatch(r"(T-[A-Z0-9-]+)\((.*)\)", spec)
    if m:
        return T[m.group(1)].replace("{field}", m.group(2))
    if spec in T:
        return T[spec].replace("{field}", field)
    return spec


def per_group(spec):
    out = {}
    if ":" not in spec:
        return {g: spec for g in ROUTES}
    for part in spec.split(";"):
        groups, code = part.split(":", 1)
        for g in groups.split(","):
            for gg in (("FAC_S", "FAC_E") if g == "FAC" else (g,)):
                out[gg] = code
    return out


def errclass(row, group):
    spec = row["errclass"]
    if spec == "route":
        return ERRCLASS[group]
    if ":" not in spec:
        return spec
    for part in spec.split(";"):
        groups, cls = part.split(":", 1)
        if group in groups.split(","):
            return cls
    return ERRCLASS[group]


def generate_cases(path):
    T, rows = read_contract(path)
    for need in ("T-PROV", "T-NUM", "T-ALIAS", "T-REP", "T-NOTG", "T-O1-SR", "T-O1-FS", "T-O1-LG", "T-SEQ", "T-SEQ-RG",
                 "T-MAP", "T-MAP-M", "T-BOOL-END", "T-BOOL-NUM", "T-WHOLE", "T-TEXT", "T-TF", "T-OCC-W", "T-OCC-G",
                 "T-OCC-V", "T-OCC-2", "T-OCC-ROW", "T-OCC-SRC", "T-NOT-MAPPING", "T-CAP", "T-CFG", "T-NAME-S",
                 "T-UNKNOWN-S", "T-UNKNOWN-E", "T-EXACT", "T-SPELL", "T-SPELL-T", "T-SCH-DICT", "T-SCH-KEYS",
                 "T-SCH-KEY", "T-SCH-NEED", "T-SCH-NAME", "T-SCH-ATTR", "T-SCH-OK", "T-SCH-EMPT", "T-RUN-SET",
                 "T-RUN-UNK", "T-PROVSET", "T-PROV-NUL", "T-OIDS", "T-BAD-ID", "T-NOT-RUN", "T-NOT-SAV", "T-OID-ALL",
                 "T-OID-SCH", "T-FILE"):
        if need not in T:
            raise SystemExit("template missing in the contract: " + need)
    cases = []

    def add(prop, row, variant, routes, expect, txt="", cls="", baseline="sources", note=""):
        """routes: a group name, or a tuple of routes; txt and cls: a value, or a dict route -> value."""
        rs = ROUTES[routes] if isinstance(routes, str) else routes
        for route in rs:
            c = cls[route] if isinstance(cls, dict) else cls
            t = txt[route] if isinstance(txt, dict) else txt
            cases.append([prop, row["id"], row["field"], row["locator"], variant, route, expect,
                          c if expect == "REFUSE" else "", t if expect == "REFUSE" else "", baseline, note])

    def save_routes(row):
        return tuple(r for g in ("FAC_S", "FAC_E", "SR", "FS") if row[g] not in ("-", "") for r in ROUTES[g])

    def by_route(fn, routes):
        return {r: fn(r) for r in routes}

    for row in rows:
        kind = row["kind"]
        groups = [g for g in ROUTES if row[g] not in ("-", "")]
        if kind in ("SEQ", "MAP", "W", "X", "CFGW", "ALIAS", "PV", "F", "ATTR", "B", "ROW", "DICTROW"):
            for g in groups:
                codes = set(row[g].split(","))
                cls = errclass(row, g)
                if kind == "SEQ":
                    code = row["text_container"]
                    for variant, sat in SEQ_KINDS:
                        if sat is not None and sat in codes:
                            add("A", row, variant, g, "ACCEPT")
                        else:
                            add("C", row, variant, g, "REFUSE", text(T, code, row["field"]), cls)
                elif kind == "MAP":
                    code = per_group(row["text_container"])[g]
                    for variant, sat in MAP_KINDS:
                        if sat & codes:
                            add("A", row, variant, g, "ACCEPT")
                        else:
                            add("C", row, variant, g, "REFUSE", text(T, code, row["field"]), cls)
                elif kind == "W":
                    ranges = row["range_values"].split(";") if row["range_values"] != "-" else []
                    for v in W_VALUES:
                        if v in ("same", "int_subclass_lying"):
                            add("A", row, v, g, "ACCEPT")
                        elif v in ("true", "false"):
                            add("B", row, v, g, "REFUSE", text(T, row["text_bool"], row["field"]), cls)
                        elif v in ("float", "text", "none"):
                            add("B", row, v, g, "REFUSE", text(T, row["text_nonvalue"], row["field"]), cls)
                        elif (v == "neg1" and "-1" in ranges) or (v == "big" and "BIG" in ranges):
                            add("B", row, v, g, "REFUSE", text(T, row["text_range"], row["field"]), cls)
                elif kind == "X":
                    for v, ok in X_VALUES:
                        if ok:
                            add("A", row, v, g, "ACCEPT")
                        else:
                            add("B", row, v, g, "REFUSE", text(T, row["text_nonvalue"], row["field"]), cls)
                elif kind == "CFGW":
                    for v in ("true", "false"):
                        add("B", row, v, g, "REFUSE", text(T, row["text_bool"], row["field"]), cls)
                    add("A", row, "int_subclass_lying", g, "ACCEPT")
                    for v in ("float", "text"):
                        add("B", row, v, g, "REFUSE", text(T, row["text_nonvalue"], row["field"]), ERRCLASS[g])
                    if row["id"] == "C6e":
                        for v in ("neg1", "big"):
                            add("B", row, v, g, "REFUSE", text(T, row["text_range"], row["field"]), ERRCLASS[g])
                        add("B", row, "repeated", g, "REFUSE", T["T-REP"], ERRCLASS[g])
                elif kind == "ALIAS":
                    for v in ("both_true", "both_false", "both_truthy_equal"):
                        add("A", row, v, g, "ACCEPT")
                    add("B", row, "both_differ", g, "REFUSE", T["T-ALIAS"], cls)
                elif kind == "PV":
                    for v, ok in X_VALUES:
                        if ok:
                            add("A", row, v, g, "ACCEPT")
                        else:
                            add("B", row, v, g, "REFUSE", T["T-PROV"], cls)
                elif kind == "F":
                    for v in ("float", "int", "float_subclass"):
                        add("A", row, v, g, "ACCEPT")
                    for v in ("text", "none", "bytes"):
                        add("B", row, v, g, "REFUSE", T["T-NUM"], cls)
                elif kind == "ATTR":
                    if g == "FAC_S":
                        add("A", row, "attr_ok", g, "ACCEPT", baseline="attributed")
                        add("B", row, "attr_value_int", g, "REFUSE", text(T, "T-TEXT(vertex attribute)", ""), cls,
                            baseline="attributed")
                        add("B", row, "attr_key_int", g, "REFUSE", text(T, "T-TEXT(vertex attribute)", ""), cls,
                            baseline="attributed")
                        add("B", row, "attr_edge_label_text", g, "REFUSE", text(T, "T-MAP-M(edge attributes)", ""), cls,
                            baseline="attributed")
                        add("B", row, "attr_edge_value_int", g, "REFUSE", text(T, "T-TEXT(edge attribute)", ""), cls,
                            baseline="attributed")
                        add("C", row, "attr_row_list_holding_mapping_counting", g, "REFUSE",
                            text(T, "T-MAP-M(vertex_attributes)", ""), cls, baseline="attributed")
                    else:
                        code = {"FAC_E": "T-O1-SR", "SR": "T-O1-SR", "FS": "T-O1-FS", "LG": "T-O1-LG"}[g]
                        add("B", row, "attr_ok", g, "REFUSE", T[code], cls, baseline="attributed")
                elif kind == "B":
                    for name in ("include_single_vertex", "adjust_threshold", "occurrences", "collect_occurrences"):
                        for v in B_VALUES:
                            add("A", dict(row, locator="config." + name, field=name), v, g, "ACCEPT")
                        # a value whose truth cannot be read: the caller's own error, before anything else is
                        # read, nothing written, no compiled call
                        add("B", dict(row, locator="config." + name, field=name), "truth_raises", g, "REFUSE",
                            "the truth of this value cannot be read", "ValueError")
                elif kind == "ROW":
                    for variant, sat in ROW_KINDS:
                        if sat == "L3":
                            add("B", row, variant, g, "REFUSE", T["T-OCC-2"], cls)
                        elif sat is not None and sat in codes:
                            add("A", row, variant, g, "ACCEPT")
                        else:
                            add("C", row, variant, g, "REFUSE", T["T-OCC-ROW"], cls)
                elif kind == "DICTROW":
                    for variant, base, exp in DICTROW:
                        if exp == "ACCEPT":
                            add("A", row, variant, g, "ACCEPT", baseline=base)
                        else:
                            add("B" if "counting" not in variant else "C", row, variant, g, "REFUSE",
                                text(T, exp, row["field"]), cls, baseline=base)
            continue
        # ---- the newer kinds: every case names its routes explicitly ----
        SV = save_routes(row)
        route_cls = {r: ERRCLASS[GROUP_OF[r]] for r in ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "L2")}
        if kind == "CFG":
            add("A", row, "dict", HELPER, "ACCEPT")
            for v in ("ordered_dict_counting", "dict_subclass_counting", "mapping_counting", "mapping_proxy",
                      "list_of_pairs", "none"):
                add("C", row, v, HELPER, "REFUSE", T["T-CFG"], "TypeError")
        elif kind == "NAMES":
            add("A", row, "known_names", SV, "ACCEPT")
            unk = by_route(lambda r: text(T, "T-UNKNOWN-S", "'min_suport'") if GROUP_OF[r] == "FAC_S"
                           else text(T, "T-UNKNOWN-E", "min_suport"), SV)
            ucls = by_route(lambda r: "InterchangeError" if GROUP_OF[r] == "FAC_S" else "TypeError", SV)
            add("B", row, "unknown_name", SV, "REFUSE", unk, ucls)
            add("C", row, "unknown_name_with_counting_graphs", SV, "REFUSE", unk, ucls)
            add("C", row, "unknown_name_with_counting_result", SV, "REFUSE", unk, ucls)
            add("C", row, "unknown_name_with_counting_scheme", SV, "REFUSE", unk, ucls)
            sub = by_route(lambda r: T["T-EXACT"] if r in KEYWORD else (T["T-NAME-S"] if r in ("R2", "R3")
                                                                         else text(T, "T-UNKNOWN-E", "min_support")), SV)
            scls = by_route(lambda r: "InterchangeError" if r in ("R2", "R3") else "TypeError", SV)
            add("B", row, "text_subclass_name", SV, "REFUSE", sub, scls)
        elif kind == "SPELL":
            name = row["field"]
            same, other, accepted = SPELLS[name]
            for v in ("same", "str_subclass_lying") + (("full_spelling",) if name == "tie_rule" else ()):
                add("A", row, v, SV, "ACCEPT")
            add("B", row, "other_known", SV, "REFUSE", text(T, "T-RUN-SET", name), route_cls)
            add("B", row, "unknown_text", SV, "REFUSE",
                T["T-SPELL"].replace("{field}", name).replace("{shown}", "'bogus'").replace("{accepted}", accepted),
                route_cls)
            for v in ("int", "none", "bytes"):
                add("B", row, v, SV, "REFUSE",
                    by_route(lambda r: T["T-SPELL"].replace("{field}", name).replace("{shown}", SHOWN[v]).replace(
                        "{accepted}", accepted) if GROUP_OF[r] == "FAC_S" else text(T, "T-SPELL-T", name), SV),
                    by_route(lambda r: "InterchangeError" if GROUP_OF[r] == "FAC_S" else "TypeError", SV))
        elif kind == "SCHEME":
            for v in ("absent", "none", "raw_lists", "raw_tuples", "raw_with_token_definition"):
                add("A", row, v, SV, "ACCEPT")
            # the token is derived first; the engine's rule refuses 'raw' with other attributes (see the contract header),
            # in Python, with no compiled call (rc23: the expectation is zero calls)
            add("B", row, "differs_from_run", SV, "REFUSE", T["T-SCH-RAW"],
                by_route(lambda r: "InterchangeError" if GROUP_OF[r] == "FAC_S" else "sgpminer.Error", SV))
            for v in SCHEME_NOT_DICT:
                add("C", row, v, SV, "REFUSE", T["T-SCH-DICT"], "TypeError")
            for v, code, cls in (("key_str_subclass", "T-SCH-KEYS", "TypeError"), ("key_int", "T-SCH-KEYS", "TypeError"),
                                 ("key_unknown", "T-SCH-KEY", "TypeError"), ("missing_name", "T-SCH-NEED", "KeyError"),
                                 ("missing_vertex_attributes", "T-SCH-NEED", "KeyError"),
                                 ("name_str_subclass", "T-SCH-NAME", "TypeError"), ("name_bytes", "T-SCH-NAME", "TypeError"),
                                 ("name_none", "T-SCH-NAME", "TypeError"), ("name_bad_chars", "T-SCH-OK", None),
                                 ("vertex_attributes_empty", "T-SCH-EMPT", None)):
                add("B", row, v, SV, "REFUSE", T[code], cls if cls else route_cls)
            for key in ("vertex_attributes", "edge_attributes"):
                for v in SCHEME_ATTR_BAD:
                    add("C" if "counting" in v else "B", row, key + ":" + v, SV, "REFUSE",
                        text(T, "T-SCH-ATTR", key), "TypeError")
        elif kind == "PROVSET":
            for v in ("absent", "none", "text_map"):
                add("A", row, v, SV, "ACCEPT")
            for v in ("value_int", "name_int", "value_str_subclass", "name_str_subclass"):
                add("B", row, v, SV, "REFUSE", T["T-PROVSET"], "TypeError")
            for v in ("dict_subclass_counting", "mapping_proxy", "list_of_pairs"):
                add("C", row, v, SV, "REFUSE", T["T-PROVSET"], "TypeError")
            add("B", row, "nul_name", SV, "REFUSE", T["T-PROV-NUL"], route_cls)
        elif kind == "OIDS":
            for v in ("absent", "none", "empty"):
                add("A", row, v, SV, "ACCEPT")
            for v in ("str_subclass", "int", "bytes"):
                add("B", row, v, SV, "REFUSE", T["T-OIDS"], "TypeError")
            add("B", row, "differs", SV, "REFUSE", text(T, "T-RUN-SET", "object_id_scheme"), route_cls)
        elif kind == "IDDIG":
            for v in ("valid", "absent"):
                add("A", row, v, SV, "ACCEPT")
            for v in ("malformed", "uppercase", "not_text", "too_short"):
                add("B", row, v, SV, "REFUSE", T["T-BAD-ID"], route_cls)
            add("B", row, "other_digest", SV, "REFUSE", T["T-NOT-RUN"], route_cls)
        elif kind == "IDTOK":
            add("A", row, "valid", SV, "ACCEPT", baseline="loaded")
            add("A", row, "absent_on_mined", SV, "ACCEPT")
            for v in ("missing", "not_text"):
                add("B", row, v, SV, "REFUSE", T["T-BAD-ID"], route_cls, baseline="loaded")
            add("B", row, "not_text_on_mined", SV, "REFUSE", T["T-BAD-ID"], route_cls)
            # a token that is not of a token's form ('xx') is not a valid identity (identity validity, E2/E3)
            add("B", row, "other_text", SV, "REFUSE", T["T-BAD-ID"], route_cls, baseline="loaded")
        elif kind == "IDSTORED":
            for v in ("valid", "ids_tuple"):
                add("A", row, v, SV, "ACCEPT", baseline="loaded")
            for v in ("ids_missing", "method_missing", "method_unknown", "method_not_text", "ids_not_seq",
                      "ids_item_not_text", "ids_and_method_on_mined_method_unknown"):
                add("B", row, v, SV, "REFUSE", T["T-BAD-ID"], route_cls,
                    baseline="sources" if v.endswith("_on_mined_method_unknown") else "loaded")
            add("B", row, "ids_changed", SV, "REFUSE", T["T-NOT-RUN"], route_cls, baseline="loaded")
            # identity validity (E2/E3): ids of the wrong number, and an adapter method over fallback-form ids naming
            # another scheme than the run's, are not a valid identity
            add("B", row, "ids_short", SV, "REFUSE", T["T-BAD-ID"], route_cls, baseline="loaded")
            add("B", row, "method_adapter_other", SV, "REFUSE", T["T-BAD-ID"], route_cls, baseline="loaded")
        elif kind == "RUNCFG":
            add("A", row, "effective_config_absent", SV, "ACCEPT")
            for name in RUN_NAMES:
                add("B", row, "missing:" + name, SV, "REFUSE", text(T, "T-RUN-UNK", name), route_cls)
            for v, name in (("unreadable:tie_rule", "tie_rule"), ("unreadable:max_graph_size", "max_graph_size"),
                            ("unreadable:min_support", "min_support"), ("unreadable:label_scheme", "label_scheme"),
                            ("unreadable:object_id_scheme", "object_id_scheme")):
                add("B", row, v, SV, "REFUSE", text(T, "T-RUN-UNK", name), route_cls)
            add("B", row, "differs:min_support", SV, "REFUSE", text(T, "T-RUN-SET", "min_support"), route_cls)
        elif kind == "OSRC":
            add("A", row, "valid", SV, "ACCEPT", baseline="loaded")
            for v in ("changed", "not_list", "item_not_list"):
                add("B", row, v, SV, "REFUSE", T["T-NOT-SAV"], route_cls, baseline="loaded",
                    note="calls=label_scheme_token+canonical_serialization+fca_concept_incidence")
        elif kind == "OID":
            OR = SV + ("L2",)
            for v in ("same", "str_subclass_lying"):
                add("A", row, v, OR, "ACCEPT", baseline="adapter")
            for v in ("bytes", "int", "none", "lone_surrogate"):
                add("B", row, v, OR, "REFUSE", text(T, "T-TEXT", "object_id"), route_cls, baseline="adapter")
            add("B", row, "some_graphs_only", SV, "REFUSE", T["T-OID-ALL"], route_cls, baseline="adapter")
            add("B", row, "scheme_empty", SV, "REFUSE", T["T-OID-SCH"], route_cls, baseline="adapter")
        elif kind == "FILE":
            add("A", row, "valid", ("L2",), "ACCEPT")
            add("B", row, "corrupted", ("L2",), "REFUSE", T["T-FILE"], "sgpminer.Error")
        elif kind == "ORDER":
            add("A", row, "valid_inputs_in_order", SV, "ACCEPT")
            add("C", row, "bad_scheme_then_counting_graphs", SV, "REFUSE", text(T, "T-SCH-ATTR", "vertex_attributes"),
                "TypeError")
            add("C", row, "bad_graph_then_counting_result", SV, "REFUSE", T["T-BOOL-END"], route_cls)
            add("B", row, "bad_provenance_value_with_loaded_identity", SV, "REFUSE", T["T-PROV"], route_cls,
                baseline="loaded")
            add("B", row, "bad_measurement_with_wrong_digest", SV, "REFUSE", T["T-NUM"], route_cls)
            add("B", row, "unknown_spelling_with_wrong_digest", SV, "REFUSE",
                T["T-SPELL"].replace("{field}", "tie_rule").replace("{shown}", "'bogus'").replace(
                    "{accepted}", SPELLS["tie_rule"][2]), route_cls)
            add("B", row, "bad_object_id_scheme_with_wrong_digest", SV, "REFUSE", text(T, "T-RUN-SET", "object_id_scheme"),
                route_cls)
        else:
            raise SystemExit("unknown kind " + kind)
    # Option C (X3) and the mined-route embedding text, on every save route.
    opt = {"id": "OPT", "field": "option C", "locator": "graphs[0].vertex_labels[@hostvertex]"}
    for g in ("FAC_S", "FAC_E", "SR", "FS"):
        cls = ERRCLASS[g]
        if g == "FS":
            for v, base in (("loaded_result_label_changed", "loaded"), ("mined_result_label_changed", "sources"),
                            ("loaded_result_edge_changed", "loaded"), ("mined_result_edge_changed", "sources")):
                add("B", opt, v, g, "REFUSE", T["T-NOT-RUN"], cls, base)
        else:
            add("B", opt, "loaded_result_label_changed", g, "REFUSE", T["T-NOT-SAV"], cls, "loaded")
            add("B", opt, "mined_result_label_changed", g, "REFUSE",
                "an occurrence does not map the pattern's labels and edges onto its graph", cls)
            add("B", opt, "loaded_result_edge_changed", g, "REFUSE", T["T-NOT-SAV"], cls, "loaded")
            add("B", opt, "mined_result_edge_changed", g, "REFUSE",
                "an occurrence does not map the pattern's labels and edges onto its graph", cls)
    # D: every accepted case written by R1, R4, R7 is loaded by L1 and L2; R8's by L3 (real engine; heavy stage).
    accepted = [c for c in cases if c[6] == "ACCEPT"]
    for c in accepted:
        if c[1] in ("G5", "L1"):
            continue
        if c[5] in ("R1", "R4", "R7"):
            for loader in ("L1", "L2"):
                cases.append(["D", c[1], c[2], c[3], c[4], c[5] + ">" + loader, "ACCEPT", "", "", c[9], "load"])
        elif c[5] == "R8":
            cases.append(["D", c[1], c[2], c[3], c[4], "R8>L3", "ACCEPT", "", "", c[9], "load"])
    # F2: front-end equivalence R1~R4 (same expectation on both).
    seen = set()
    for c in list(cases):
        if c[0] in ("A", "B", "C") and c[5] == "R1":
            key = (c[1], c[4], c[9])
            twin = [d for d in cases if d[0] == c[0] and d[1] == c[1] and d[4] == c[4] and d[9] == c[9] and d[5] == "R4"
                    and d[6] == c[6] and d[8] == c[8]]
            if key not in seen and twin:
                seen.add(key)
                cases.append(["F2", c[1], c[2], c[3], c[4], "R1~R4", c[6], "", c[8], c[9], "front-end equivalence"])
    # F3: cross-route consistency over EVERY route the (row, variant, baseline) applies to: each route meets its own
    # A/B/C expectation, and every accepting route builds the same SaveRequest content (scientific fields, graphs, settings,
    # scheme, token source, object-id method).
    groups_of = collections.OrderedDict()
    for c in cases:
        if c[0] in ("A", "B", "C"):
            groups_of.setdefault((c[1], c[4], c[9]), []).append(c)
    for (fid, variant, base), cs in groups_of.items():
        routes = [c[5] for c in cs]
        if len(routes) < 2:
            continue
        expect = "ACCEPT" if all(c[6] == "ACCEPT" for c in cs) else ("REFUSE" if all(c[6] == "REFUSE" for c in cs)
                                                                      else "MIXED")
        cases.append(["F3", fid, cs[0][2], cs[0][3], variant, "~".join(routes), expect, "", "", base,
                      "cross-route consistency"])
    # E: validated = serialized (request identity spies), G: controls.
    for route in ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"):
        for variant in ("baseline", "tuples_everywhere", "subclasses_everywhere", "dict_rows", "loaded_result",
                        "shared_extents"):
            cases.append(["E", "E", "snapshot identity", "-", variant, route, "ACCEPT", "", "", "sources", "spy"])
        if route in ("R1", "R2", "R3", "R4", "R5", "R6"):
            cases.append(["E", "E", "snapshot identity", "-", "mappings_everywhere", route, "ACCEPT", "", "", "sources",
                          "spy"])
        cases.append(["G", "G", "control", "-", "positive_baseline", route, "ACCEPT", "", "", "sources", "control"])
        cases.append(["G", "G", "control", "-", "mismatch_extent_member_changed", route, "CHANGED_OR_REFUSED", "", "",
                      "sources", "control"])
    return cases
# ---- GENERATOR END ----


_read_contract = read_contract


def read_contract(path=CONTRACT):
    return _read_contract(path)


def generate(path=CONTRACT):
    """Every case of the matrix, in the frozen order."""
    return [CASE("%05d" % i, *c) for i, c in enumerate(generate_cases(path), 1)]


# ------------------------------------------------------------------------------------------------ representations
class Counter:
    """Counts every call of a represented object's own iteration or lookup methods (must stay 0)."""
    def __init__(self):
        self.calls = 0


def _counting(base, counter, lie=None):
    """rc25 (E-rc25-28): an HONEST subclass of `base`. The earlier version overrode iteration and lookups to count them
    and to give other contents (a lying object); such objects are out of scope and their outcome is not compared, so
    the representation is now an honest subclass, read by its stored items (E-rc25-01(a)); the counter stays 0."""
    return type("Counting" + base.__name__.capitalize(), (base,), {})


class LyingInt(int):
    def __int__(self):
        return int.__int__(self) + 7

    def __index__(self):
        return int.__int__(self) + 7

    def __repr__(self):
        return "7"

    __str__ = __repr__


class LyingStr(str):
    def __str__(self):
        return "zz"

    def encode(self, *a, **k):
        return b"zz"

    def __eq__(self, other):
        return False

    def __ne__(self, other):
        return True

    __hash__ = str.__hash__


def seq_kind(kind, v, counter):
    """The representation `kind` of the list v."""
    v = list(v)
    if kind == "list":
        return list(v)
    if kind == "tuple":
        return tuple(v)
    if kind == "list_subclass_lying_iter":
        return _counting(list, counter, lie=["lie"])(v)
    if kind == "tuple_subclass_lying_iter":
        return _counting(tuple, counter, lie=["lie"])(v)
    if kind == "range":
        return range(len(v))
    if kind == "deque_counting":
        import collections as c
        return _counting(c.deque, counter)(v)
    if kind == "generator_counting":
        def gen():
            counter.calls += 1
            for x in v:
                counter.calls += 1
                yield x
        return gen()
    if kind == "iterator_counting":
        class It:
            def __iter__(self):
                counter.calls += 1
                return self

            def __next__(self):
                counter.calls += 1
                raise StopIteration
        return It()
    if kind == "set_counting":
        return _counting(set, counter)(range(len(v)))
    if kind == "frozenset_counting":
        return _counting(frozenset, counter)(range(len(v)))
    if kind == "dict_counting":
        return _counting(dict, counter)({i: x for i, x in enumerate(v)})
    if kind == "dict_keys":
        return {i: None for i in range(len(v))}.keys()
    if kind == "str_counting":
        return _counting(str, counter)("ab")
    if kind == "bytes":
        return b"ab"
    if kind == "mapping_counting":
        return counting_mapping(counter, {i: x for i, x in enumerate(v)})
    if kind == "custom_iterable_counting":
        class Custom:
            def __iter__(self):
                counter.calls += 1
                return iter(v)
        return Custom()
    raise ValueError(kind)


def map_kind(kind, d, counter):
    """The representation `kind` of the dict d."""
    d = dict(d)
    if kind == "dict":
        return dict(d)
    if kind == "dict_subclass_lying":
        return _counting(dict, counter)(d)
    if kind == "mapping_registered":
        return types.MappingProxyType(dict(d))
    if kind == "protocol_mapping":
        class Protocol:                                # not a registered Mapping: __getitem__ and items()
            def __init__(self, data):
                self._d = data

            def __getitem__(self, k):
                return self._d[k]

            def items(self):
                return list(self._d.items())

            def keys(self):
                return list(self._d.keys())
        return Protocol(d)
    if kind == "protocol_keys_only":
        class KeysOnly:                                # __getitem__ and keys() only; an extra name that must never be looked up
            def __init__(self, data):
                self._d = data

            def __getitem__(self, k):
                if k == "unused_extension":
                    raise AssertionError("a name that no field has was looked up")
                return self._d[k]

            def keys(self):
                return list(self._d.keys()) + ["unused_extension"]
        return KeysOnly(d)
    if kind == "items_dynamic":
        class Dynamic:                                 # `items` computed on each lookup: the first lookup's callable is used
            def __init__(self, data):
                self._d, self.lookups = data, 0

            def __getattr__(self, name):
                if name != "items":
                    raise AttributeError(name)
                self.lookups += 1
                if self.lookups > 1:
                    raise AssertionError("`items` was looked up twice")
                return lambda: list(self._d.items())
        return Dynamic(d)
    if kind == "items_object":
        class Items:                                   # items() only
            def __init__(self, data):
                self._d = data

            def items(self):
                return list(self._d.items())
        return Items(d)
    if kind == "list_of_pairs":
        return list(d.items())
    if kind == "list_holding_mapping_counting":
        return [counting_mapping(counter, d)]
    if kind in ("generator_counting", "custom_iterable_counting"):
        return seq_kind(kind, list(d.items()), counter)
    if kind == "str":
        return "x"
    raise ValueError(kind)


def counting_mapping(counter, data):
    """A registered mapping whose every method that could read it is counted (must stay 0)."""
    import collections.abc as abc

    class CountingMapping(abc.Mapping):
        def __init__(self, d):
            self._d = d

        def __getitem__(self, k):
            counter.calls += 1
            return self._d[k]

        def __iter__(self):
            counter.calls += 1
            return iter(self._d)

        def __len__(self):
            counter.calls += 1
            return len(self._d)

        def items(self):
            counter.calls += 1
            return list(self._d.items())

        def keys(self):
            counter.calls += 1
            return list(self._d.keys())
    return CountingMapping(dict(data))


class LyingFloat(float):
    def __float__(self):
        return float.__float__(self) + 7.0


def w_value(kind, v):
    return {"same": v, "int_subclass_lying": LyingInt(v), "true": True, "false": False, "neg1": -1, "big": 1 << 64,
            "float": float(v), "text": str(v), "none": None}[kind]


def x_value(kind, v):
    return {"same": v, "str_subclass_lying": LyingStr(v), "bytes": v.encode("utf-8"), "int": 7, "none": None,
            "lone_surrogate": "\ud800"}[kind]


# ------------------------------------------------------------------------------------------------ case inputs
def fixture():
    with open(FIXTURE, encoding="utf-8") as fh:
        return json.load(fh)


_STEP = re.compile(r"\.?([A-Za-z_]+)|\[(@?[A-Za-z0-9_]+)\]")


def _steps(locator, at):
    out = []
    for name, index in _STEP.findall(locator):
        if name:
            out.append(name)
        else:
            out.append(at[index[1:]] if index.startswith("@") else int(index))
    return out


def _get(root, steps):
    for s in steps:
        root = root[s]
    return root


def _set(root, steps, value):
    _get(root, steps[:-1])[steps[-1]] = value


def build(case, fx=None):
    """(result, graphs, settings, counter, info) for a case: deep copies of the fixture with the case's change applied."""
    fx = fx or fixture()
    base = fx[case.baseline if case.baseline in ("sources", "nosources") else "sources"]
    result = copy.deepcopy(base["loaded"] if case.baseline == "loaded" or case.variant.startswith("loaded_result_")
                           else base["mined"])
    graphs = copy.deepcopy(base["graphs"])
    if case.baseline == "attributed":
        graphs = attributed_graphs(graphs)
        del result["record"]["input_graphs_sha256"]
    settings = copy.deepcopy(fx["settings"])
    if case.baseline == "attributed":                 # attributed graphs are saved with adapter object IDs (O1)
        settings["object_id_scheme"] = "s"
        result["record"]["effective_config"]["object_id_scheme"] = "s"      # the run's scheme (compared, D3(d))
    if case.baseline == "adapter":                    # labelled graphs with adapter object IDs, the run's scheme 's'
        for i, g in enumerate(graphs):
            g["object_id"] = "o%d" % i
        settings["object_id_scheme"] = "s"
        del result["record"]["input_graphs_sha256"]
        result["record"]["effective_config"]["object_id_scheme"] = "s"
    gp, row = base["gp"], base["row"]
    pair = result["graph_patterns"][gp]["occurrences"][row]
    at = {"gp": gp, "row": row, "hostvertex": pair[1][0]}
    counter = Counter()
    root = {"result": result, "graphs": graphs, "config": settings}
    fid, v = case.field_id, case.variant
    srcs = graphs[pair[0]].get("vertex_sources", [])
    good_sources = [srcs[x] for x in pair[1]] if srcs else []

    def dict_row(hv=None, hs=None):
        return {"graph": pair[0], "host_vertex": list(pair[1]) if hv is None else hv,
                "host_source": list(good_sources) if hs is None else hs}
    occs_steps = ["result", "graph_patterns", gp, "occurrences"]
    row_steps = occs_steps + [row]
    if fid in ("C6", "C6e"):
        settings["object_universe"] = [0, 1]
    if fid == "R15":
        result["record"]["object_universe"] = list(range(result["record"]["objects"]))
    if fid in ("R7s", "R7sx"):
        d = result["graph_patterns"][gp]
        d["vertex_sources"] = ["s%d" % i for i in range(len(d["vertex_labels"]))]
    if fid == "C3" and case.locator == "config.collect_occurrences":
        settings.pop("occurrences", None)
    if fid in NEWER_ROWS and case.prop in ("A", "B", "C", "F2", "F3", "D"):
        result, graphs, settings = _newer_row_variant(fid, v, result, graphs, settings, counter, fx, base)
        info = dict(at, gp=gp, row=row, good_sources=good_sources, corrupt=(fid == "L1" and v == "corrupted"))
        return result, graphs, settings, counter, info
    if case.prop in ("A", "B", "C", "F2", "F3", "D"):
        if fid == "OPT" and v.endswith("_edge_changed"):
            d = result["graph_patterns"][gp]
            occ = d["occurrences"][row]
            pair_e = occ if type(occ) is list else [occ["graph"], occ["host_vertex"]]
            a, b = pair_e[1][d["edges"][0][0]], pair_e[1][d["edges"][0][1]]
            for e in graphs[pair_e[0]]["edges"]:
                if {e[0], e[1]} == {a, b}:
                    e[2] = e[2] + "_changed"
        elif fid == "OPT":
            labels = graphs[pair[0]]["vertex_labels"]
            labels[at["hostvertex"]] = labels[at["hostvertex"]] + "_changed"
        elif fid == "G5":
            _attr_variant(v, graphs, counter)
        elif fid == "C3b":
            settings.update({"both_true": dict(occurrences=True, collect_occurrences=True),
                             "both_false": dict(occurrences=False, collect_occurrences=False),
                             "both_truthy_equal": dict(occurrences="yes", collect_occurrences=1),
                             "both_differ": dict(occurrences=True, collect_occurrences=False)}[v])
        elif fid == "R12":
            _dictrow(v, root, occs_steps, row_steps, dict_row, good_sources, counter)
        elif fid == "R12s":
            _set(root, row_steps, dict_row())
            _set(root, row_steps + ["host_source"], seq_kind(v, good_sources, counter))
        elif fid == "R10":
            _set(root, row_steps, _row_kind(v, pair, dict_row, counter))
        else:
            steps = _steps(case.locator, at)
            try:
                old = _get(root, steps)
            except KeyError:                          # a setting that the baseline leaves out
                old = None
            kind = {"G1": "S", "G3": "S", "G4": "S", "G6": "S", "G6e": "S", "R2": "S", "R3": "S", "R5": "S", "R5a": "S",
                    "R6": "S", "R7": "S", "R7d": "S", "R7e": "S", "R8": "S", "R9": "S", "R11": "S", "R15": "S",
                    "C6": "S", "R7s": "S"}.get(fid)
            if kind == "S":
                new = seq_kind(v, old, counter)
            elif fid in ("G2", "R1", "R2p", "R6p", "R13", "R16p", "R16d", "R18"):
                new = map_kind(v, old, counter)
            elif fid in ("G3x", "G4x", "G6l", "R6i", "R6c", "R7x", "R7l", "R7sx"):
                new = x_value(v, old)
            elif fid.startswith("C2"):
                name = case.locator.split(".", 1)[1]
                old = {"objects": 2, "max_graph_size": -1}.get(name, old) if old is None else old
                new = {"true": True, "false": False}.get(v)
                if new is None:
                    new = {"int_subclass_lying": LyingInt(old), "float": float(old), "text": str(old)}[v]
                steps = ["config", name]
            elif fid == "C6e":
                if v == "repeated":
                    steps, new = ["config", "object_universe"], [1, 1]
                else:
                    new = {"true": True, "false": False}.get(v)
                    if new is None:
                        new = w_value(v, 0)
            elif fid == "R16pv":
                new = x_value(v, "sgp-tool")
            elif fid in ("R16dv", "R17w"):
                new = {"float": 1.5, "int": 2, "float_subclass": LyingFloat(1.5), "text": "1.5", "none": None,
                       "bytes": b"1.5"}[v]
            elif fid in ("R17v",):
                new = x_value(v, old)
            elif fid == "C3":
                new = {"true": True, "one": 1, "truthy_text": "yes"}.get(v) if v != "truth_raises" else TruthRaises()
                steps = ["config", case.locator.split(".", 1)[1]]
            else:
                new = w_value(v, old)
            if steps == ["result"]:
                result = new
            elif steps == ["graphs"]:
                graphs = new
            else:
                _set(root, steps, new)
    elif case.prop in ("E", "G"):
        result, graphs = _whole_variant(v, result, graphs, base, fx, counter, dict_row, gp, row)
    if fid == "C3" and v == "truth_raises":
        settings[case.locator.split(".", 1)[1]] = TruthRaises()
    info = dict(at, gp=gp, row=row, good_sources=good_sources, corrupt=False)
    return result, graphs, settings, counter, info


class TruthRaises:
    """A setting value whose truth cannot be read."""
    def __bool__(self):
        raise ValueError("the truth of this value cannot be read")


NEWER_ROWS = frozenset(("C1c", "C1n", "C4s", "C4t", "C5", "C7p", "C7o", "R17d", "R17t", "R19", "R18r", "R20", "G7", "L1",
                       "ORD"))
RAW = {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}


def _newer_row_variant(fid, v, result, graphs, settings, counter, fx, base):
    """The inputs of a case of a row of the newer kinds: (result, graphs, settings)."""
    import collections as c
    record = result["record"]
    eff = record.get("effective_config", {})
    if fid == "C1c":
        d = dict(settings)
        settings = {"dict": lambda: d, "ordered_dict_counting": lambda: _counting(c.OrderedDict, counter)(d),
                    "dict_subclass_counting": lambda: _counting(dict, counter)(d),
                    "mapping_counting": lambda: counting_mapping(counter, d),
                    "mapping_proxy": lambda: types.MappingProxyType(d), "list_of_pairs": lambda: list(d.items()),
                    "none": lambda: None}[v]()
    elif fid == "C1n":
        if v != "known_names" and v != "text_subclass_name":
            settings["min_suport"] = 1
        if v == "unknown_name_with_counting_graphs":
            graphs = seq_kind("generator_counting", graphs, counter)
        elif v == "unknown_name_with_counting_result":
            result = counting_mapping(counter, result)
        elif v == "unknown_name_with_counting_scheme":
            settings["label_scheme"] = _counting(dict, counter)(RAW)
        elif v == "text_subclass_name":
            settings[LyingStr("min_support")] = settings.pop("min_support")
    elif fid in ("C4s", "C4t"):
        name = "support_universe" if fid == "C4s" else "tie_rule"
        same = "scientific" if fid == "C4s" else "fail"
        settings[name] = {"same": same, "str_subclass_lying": LyingStr(same), "full_spelling": "fail-closed",
                          "other_known": "all" if fid == "C4s" else "evict", "unknown_text": "bogus", "int": 5,
                          "none": None, "bytes": b"x"}[v]
    elif fid == "C5":
        settings["label_scheme"] = _scheme_variant(v, counter, eff)
        if settings["label_scheme"] is _ABSENT_SCHEME:
            del settings["label_scheme"]
    elif fid == "C7p":
        value = {"absent": _ABSENT_SCHEME, "none": None, "text_map": {"tool": "x"}, "value_int": {"tool": 5},
                 "name_int": {1: "x"}, "value_str_subclass": {"tool": LyingStr("x")},
                 "name_str_subclass": {LyingStr("tool"): "x"},
                 "dict_subclass_counting": _counting(dict, counter)({"tool": "x"}),
                 "mapping_proxy": types.MappingProxyType({"tool": "x"}), "list_of_pairs": [("tool", "x")],
                 "nul_name": {"a\x00b": "x"}}[v]
        if value is not _ABSENT_SCHEME:
            settings["provenance"] = value
    elif fid == "C7o":
        value = {"absent": _ABSENT_SCHEME, "none": None, "empty": "", "str_subclass": LyingStr(""), "int": 5,
                 "bytes": b"", "differs": "mol"}[v]
        if value is not _ABSENT_SCHEME:
            settings["object_id_scheme"] = value
    elif fid == "R17d":
        d = record["input_graphs_sha256"]
        if v == "absent":
            del record["input_graphs_sha256"]
        elif v != "valid":
            record["input_graphs_sha256"] = {"malformed": "xyz", "uppercase": d.upper(), "not_text": 5,
                                             "too_short": d[:-1], "other_digest": "0" * 64}[v]
    elif fid == "R17t":
        if v in ("absent_on_mined",):
            del record["label_scheme_token"]
        elif v == "missing":
            del record["label_scheme_token"]
        elif v in ("not_text", "not_text_on_mined"):
            record["label_scheme_token"] = 5
        elif v == "other_text":
            record["label_scheme_token"] = "xx"
    elif fid == "R19":
        if v == "ids_and_method_on_mined_method_unknown":
            result["object_stable_ids"] = list(base["loaded"]["object_stable_ids"])
            result["object_id_method"] = "fallback:v9"
        elif v == "ids_tuple":
            result["object_stable_ids"] = tuple(result["object_stable_ids"])
        elif v == "ids_missing":
            del result["object_stable_ids"]
        elif v == "method_missing":
            del result["object_id_method"]
        elif v == "method_unknown":
            result["object_id_method"] = "fallback:v9"
        elif v == "method_not_text":
            result["object_id_method"] = 5
        elif v == "ids_not_seq":
            result["object_stable_ids"] = 5
        elif v == "ids_item_not_text":
            result["object_stable_ids"][0] = 5
        elif v == "ids_changed":
            result["object_stable_ids"][0] = result["object_stable_ids"][0][:-1] + "0"
        elif v == "ids_short":
            result["object_stable_ids"] = result["object_stable_ids"][:-1]
        elif v == "method_adapter_other":
            result["object_id_method"] = "adapter:mol"
    elif fid == "R18r":
        if v == "effective_config_absent":
            del record["effective_config"]
        else:
            what, name = v.split(":", 1)
            if what == "missing":
                del eff[name]
            elif what == "unreadable":
                eff[name] = {"tie_rule": 5, "max_graph_size": "abc", "min_support": "1", "label_scheme": 5,
                             "object_id_scheme": 5}[name]
            elif what == "differs":
                eff[name] = 2
    elif fid == "R20":
        d = result["graph_patterns"][base["gp"]]
        if v == "changed":
            d["occurrence_sources"][0][0] = "zz"
        elif v == "not_list":
            d["occurrence_sources"] = 5
        elif v == "item_not_list":
            d["occurrence_sources"] = [5]
    elif fid == "G7":
        if v in ("str_subclass_lying", "bytes", "int", "none", "lone_surrogate"):
            graphs[0]["object_id"] = x_value(v, "o0")
        elif v == "some_graphs_only":
            del graphs[1]["object_id"]
        elif v == "scheme_empty":
            settings["object_id_scheme"] = ""
            record["effective_config"]["object_id_scheme"] = ""
    elif fid == "ORD":
        if v == "bad_scheme_then_counting_graphs":
            settings["label_scheme"] = dict(RAW, vertex_attributes=_counting(c.deque, counter)(["label"]))
            graphs = seq_kind("generator_counting", graphs, counter)
        elif v == "bad_graph_then_counting_result":
            graphs[0]["edges"][0][0] = True
            result = counting_mapping(counter, result)
        elif v == "bad_provenance_value_with_loaded_identity":
            record["provenance"] = dict(record.get("provenance", {}), tool=5)
        elif v == "bad_measurement_with_wrong_digest":
            record["wall_seconds"] = "x"
            record["input_graphs_sha256"] = "0" * 64
        elif v == "unknown_spelling_with_wrong_digest":
            settings["tie_rule"] = "bogus"
            record["input_graphs_sha256"] = "0" * 64
        elif v == "bad_object_id_scheme_with_wrong_digest":
            settings["object_id_scheme"] = "mol"
            record["input_graphs_sha256"] = "0" * 64
    return result, graphs, settings


_ABSENT_SCHEME = object()


def _scheme_variant(v, counter, eff):
    import collections as c
    raw = dict(RAW, vertex_attributes=list(RAW["vertex_attributes"]), edge_attributes=list(RAW["edge_attributes"]))
    if ":" in v:
        key, kind = v.split(":", 1)
        value = {"deque_counting": lambda: _counting(c.deque, counter)(["label"]),
                 "generator_counting": lambda: seq_kind("generator_counting", ["label"], counter),
                 "list_subclass_counting": lambda: _counting(list, counter)(["label"]),
                 "tuple_subclass_counting": lambda: _counting(tuple, counter)(("label",)),
                 "set_counting": lambda: _counting(set, counter)({"label"}), "text": lambda: "label",
                 "item_str_subclass": lambda: [LyingStr("label")], "item_bytes": lambda: [b"label"]}[kind]()
        return dict(raw, **{key: value})
    return {"absent": lambda: _ABSENT_SCHEME, "none": lambda: None, "raw_lists": lambda: raw,
            "raw_tuples": lambda: dict(raw, vertex_attributes=("label",), edge_attributes=("label",)),
            "raw_with_token_definition": lambda: copy.deepcopy(eff["label_scheme"]),
            "differs_from_run": lambda: dict(raw, vertex_attributes=["label", "charge"]),
            "ordered_dict": lambda: c.OrderedDict(raw), "dict_subclass_counting": lambda: _counting(dict, counter)(raw),
            "mapping_counting": lambda: counting_mapping(counter, raw), "list_of_pairs": lambda: list(raw.items()),
            "text": lambda: "raw", "key_str_subclass": lambda: {LyingStr("name"): "raw",
                                                                "vertex_attributes": ["label"],
                                                                "edge_attributes": ["label"]},
            "key_int": lambda: dict(raw, **{}) | {1: 2}, "key_unknown": lambda: dict(raw, tokens=1),
            "missing_name": lambda: {k: x for k, x in raw.items() if k != "name"},
            "missing_vertex_attributes": lambda: {k: x for k, x in raw.items() if k != "vertex_attributes"},
            "name_str_subclass": lambda: dict(raw, name=LyingStr("raw")), "name_bytes": lambda: dict(raw, name=b"raw"),
            "name_none": lambda: dict(raw, name=None), "name_bad_chars": lambda: dict(raw, name="a b"),
            "vertex_attributes_empty": lambda: dict(raw, vertex_attributes=[])}[v]()


def attributed_graphs(graphs):
    """The labelled baseline graphs as attributed graphs (one 'label' attribute per vertex and per edge)."""
    out = []
    for i, g in enumerate(graphs):
        a = {"vertex_attributes": [{"label": x} for x in g["vertex_labels"]],
             "edges": [[e[0], e[1], {"label": e[2]}] for e in g.get("edges", [])], "object_id": "o%d" % i}
        if "vertex_sources" in g:
            a["vertex_sources"] = list(g["vertex_sources"])
        out.append(a)
    return out


def _attr_variant(v, graphs, counter):
    g = graphs[0]
    if v == "attr_ok":
        return
    if v == "attr_value_int":
        g["vertex_attributes"][0]["label"] = 5
    elif v == "attr_key_int":
        g["vertex_attributes"][0][7] = "x"
    elif v == "attr_edge_label_text":
        g["edges"][0][2] = "e"
    elif v == "attr_edge_value_int":
        g["edges"][0][2] = {"label": 5}
    elif v == "attr_row_list_holding_mapping_counting":
        g["vertex_attributes"][0] = [counting_mapping(counter, {"label": "C"})]
    else:
        raise ValueError(v)


def _row_kind(v, pair, dict_row, counter):
    g, hv = pair[0], list(pair[1])
    return {"pair_list": lambda: [g, list(hv)], "pair_tuple": lambda: (g, tuple(hv)),
            "pair_list_subclass": lambda: _counting(list, counter, lie=["lie"])([g, list(hv)]),
            "pair_tuple_subclass": lambda: _counting(tuple, counter, lie=["lie"])((g, list(hv))),
            "dict_row": lambda: dict_row(), "dict_row_subclass": lambda: _counting(dict, counter)(dict_row()),
            "dict_row_mapping": lambda: types.MappingProxyType(dict_row()), "pair_of_3": lambda: [g, list(hv), 0],
            "deque_counting": lambda: seq_kind("deque_counting", [g, hv], counter),
            "generator_counting": lambda: seq_kind("generator_counting", [g, hv], counter),
            "set_counting": lambda: seq_kind("set_counting", [g, 0], counter), "str": lambda: "ab",
            "int": lambda: 5}[v]()


def _dictrow(v, root, occs_steps, row_steps, dict_row, good, counter):
    hv = list(_get(root, row_steps)[1])
    if v in ("ok_lists", "ok_no_sources_empty"):
        new = dict_row()
    elif v == "ok_host_vertex_tuple":
        new = dict_row(hv=tuple(hv))
    elif v == "ok_host_source_tuple":
        new = dict_row(hs=tuple(good))
    elif v == "ok_host_vertex_tuple_subclass":
        new = dict_row(hv=_counting(tuple, counter, lie=[9])(hv))
    elif v == "ok_host_source_list_subclass":
        new = dict_row(hs=_counting(list, counter, lie=["lie"])(good))
    elif v in ("ok_occurrences_tuple", "ok_all_tuples"):
        new = dict_row(hv=tuple(hv), hs=tuple(good)) if v == "ok_all_tuples" else dict_row()
        occs = list(_get(root, occs_steps))
        occs[row_steps[-1]] = new
        _set(root, occs_steps, tuple(occs))
        return
    elif v == "ok_no_sources_empty_tuple":
        new = dict_row(hs=())
    elif v == "src_wrong_values":
        new = dict_row(hs=[good[0] + "_other"] + good[1:])
    elif v == "src_wrong_count":
        new = dict_row(hs=good[:-1])
    elif v == "src_empty_but_graph_has_sources":
        new = dict_row(hs=[])
    elif v == "src_given_but_graph_has_none":
        new = dict_row(hs=["s%d" % i for i in range(len(hv))])
    elif v == "src_order_swapped":
        new = dict_row(hs=list(reversed(good)))
    elif v == "keys_missing_host_source":
        new = dict_row()
        del new["host_source"]
    elif v == "keys_extra":
        new = dict(dict_row(), extra=1)
    elif v == "keys_extra_nontext":
        new = dict(dict_row())
        new[7] = 1
    elif v == "host_source_generator_counting":
        new = dict_row(hs=seq_kind("generator_counting", good, counter))
    elif v == "host_source_set_counting":
        new = dict_row(hs=seq_kind("set_counting", good, counter))
    elif v == "host_source_item_bytes":
        new = dict_row(hs=[good[0].encode()] + good[1:])
    elif v == "host_vertex_deque_counting":
        new = dict_row(hv=seq_kind("deque_counting", hv, counter))
    elif v == "graph_true":
        new = dict(dict_row(), graph=True)
    elif v == "host_vertex_item_false":
        new = dict_row(hv=[False] + hv[1:])
    elif v == "graph_out_of_range":
        new = dict(dict_row(), graph=99)
    elif v == "host_vertex_out_of_range":
        new = dict_row(hv=[99] + hv[1:])
    else:
        raise ValueError(v)
    _set(root, row_steps, new)


def _whole_variant(v, result, graphs, base, fx, counter, dict_row, gp, row):
    """The E and G inputs: the whole result (and graphs) in one representation."""
    def tuples(x):
        if isinstance(x, dict):
            return {k: tuples(y) for k, y in x.items()}
        if isinstance(x, list):
            return tuple(tuples(y) for y in x)
        return x

    def subclasses(x):
        if isinstance(x, dict):
            return _counting(dict, counter)({k: subclasses(y) for k, y in x.items()})
        if isinstance(x, list):
            return _counting(list, counter, lie=["lie"])([subclasses(y) for y in x])
        return x

    def mappings(x, depth=0):
        if isinstance(x, dict):
            return types.MappingProxyType({k: mappings(y, depth + 1) for k, y in x.items()})
        if isinstance(x, list):
            return [mappings(y, depth + 1) for y in x]
        return x
    if v in ("baseline", "positive_baseline"):
        return result, graphs
    if v == "tuples_everywhere":
        r = tuples(result)
        r = dict(r)
        r["record"] = dict(r["record"])
        r["record"]["effective_config"] = copy.deepcopy(base["mined"]["record"]["effective_config"])
        return r, tuple(tuples(g) for g in graphs)
    if v == "subclasses_everywhere":
        return subclasses(result), _counting(list, counter, lie=["lie"])([subclasses(g) for g in graphs])
    if v == "mappings_everywhere":
        return mappings(result), [types.MappingProxyType(dict(g)) for g in graphs]
    if v == "dict_rows":
        for d in result["graph_patterns"]:
            new = []
            for g, hv in d["occurrences"]:
                srcs = graphs[g].get("vertex_sources", [])
                new.append({"graph": g, "host_vertex": list(hv), "host_source": [srcs[x] for x in hv] if srcs else []})
            d["occurrences"] = new
        return result, graphs
    if v == "loaded_result":
        return copy.deepcopy(base["loaded"]), graphs
    if v == "shared_extents":                         # one exact tuple shared by two patterns; one list by two graph patterns
        shared = tuple(result["patterns"][0]["extent"])
        result["patterns"][1]["extent"] = shared
        result["patterns"][0]["extent"] = shared
        result["arcs"] = []                           # equal extents: no arc can join them (E-rc25-42)
        return result, graphs
    if v == "mismatch_extent_member_changed":
        ext = result["patterns"][1]["extent"]                 # [0] -> [1]: another valid member
        ext[0] = 1 - ext[0]
        return result, graphs
    raise ValueError(v)


def canon(x):
    """A canonical plain form for comparisons: tuples as lists, dict keys sorted, ranges as lists."""
    if isinstance(x, dict) or isinstance(x, types.MappingProxyType):
        return {k: canon(x[k]) for k in sorted(x, key=str)}
    if isinstance(x, (list, tuple, range)):
        return [canon(y) for y in x]
    return x


WRITTEN = ("patterns", "arcs", "graph_patterns")
WRITTEN_RECORD = ("objects", "input_graphs", "object_universe", "provenance", "diagnostics", "wall_seconds",
                  "engine_version", "final_threshold")


def written(r):
    """The written fields of a checked copy (patterns: extent and delta; graph patterns without occurrence_sources)."""
    out = {}
    for k in WRITTEN:
        if k in r:
            out[k] = canon(r[k])
    for p in out.get("patterns", []):
        for k in list(p):
            if k not in ("extent", "delta"):
                del p[k]
    for d in out.get("graph_patterns", []):
        d.pop("occurrence_sources", None)
    rec = r.get("record", {})
    out["record"] = {k: canon(rec[k]) for k in WRITTEN_RECORD if k in rec}
    if out["record"].get("object_universe") == []:
        del out["record"]["object_universe"]
    return out
