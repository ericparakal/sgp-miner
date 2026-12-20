# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Platform orchestration utilities (not FCA semantics).

Running the miner independently over declared object groups (e.g. classes) is an orchestration convenience. The groups
are recorded as provenance; interpreting them (e.g. class-aware scoring) belongs to the research layer.
"""
import numbers as _numbers

from . import Error as _Error, _DEFAULTS, _check_min_support, _checked_mine_inputs, _exact_names, _refuse_empty_selection, \
    _snap_dict, _snap_list, mine as _mine

_NOT_A_GRAPH = "a group member is not a position of the graphs"
_NOT_WHOLE = "a group member is not a whole number"


def _check_selection_types(cfg):
    """The group-independent part of the checks of `objects` and `object_universe` (their types, and a negative `objects`),
    with mine()'s texts, before the graphs or any group is read, also when there are no groups. The positions themselves
    depend on the group and are checked for each group before any group is mined."""
    objects = cfg.get("objects", 0)
    if type(objects) is not int:
        raise TypeError("'objects' must be an ordinary whole number")
    if objects < 0:
        raise ValueError("'objects' must be 0 or more")
    universe = cfg.get("object_universe")
    if universe is None:
        return
    if type(universe) is range:
        return
    if type(universe) is not list and type(universe) is not tuple:
        raise TypeError("'object_universe' must be an ordinary list, tuple or range")
    for at in universe:
        if type(at) is not int:
            raise TypeError("'object_universe' must hold ordinary whole numbers")


@_exact_names
def mine_by_group(graphs, groups, **config):
    """Mine each declared group separately.

    groups: {group_name: [object indices into graphs]}. Returns {group_name: {"indices": [...], "result": mine() result}}.
    Each run's provenance records the group name and its size; group membership order follows the given index list.
    Every member must be a position of the graphs (0 to n-1); the settings are checked before the graphs or any group is
    read, every group is checked before any group is mined, and each group is mined from the copy that was checked. A
    list or tuple of graphs (or a subclass of one) is read by its stored items. An object_universe given as an empty list,
    tuple or range is refused before the graphs or any group is read, also when there are no groups.
    """
    for key, value in config.items():                                   # before anything is converted
        if type(key) is str and key == "min_support":
            _check_min_support(value)
    unknown = set(config) - set(_DEFAULTS)
    if unknown:
        raise TypeError(f"unknown configuration keys: {sorted(unknown)}")
    given = config.get("provenance")                                    # read once, before any group: a dict by its
    if given is not None and not issubclass(type(given), dict):
        raise TypeError("'provenance' must be a dict or None")
    base = _snap_dict(given, "", text_subclass_keys=False) if issubclass(type(given), dict) else dict(given or {})   # stored items
    cfg = {k: v for k, v in config.items() if k != "provenance"}
    cfg.setdefault("objects", 0)
    _refuse_empty_selection(cfg)                                        # an explicitly empty selection, before any read
    # the settings that do not depend on a group (objects and object_universe do), before the graphs or a group is read
    _checked_mine_inputs([], {k: v for k, v in dict(cfg, provenance=base).items() if k not in ("objects", "object_universe")})
    _check_selection_types(cfg)                                         # objects and object_universe, before any read
    graphs = _snap_list(graphs, "graphs must be a sequence of dicts")
    n = len(graphs)
    plan = []
    pairs = list(dict.items(groups)) if issubclass(type(groups), dict) else list(groups.items())   # read once; a dict by
    for name, indices in pairs:                                                                      # its stored items
        idx = []
        kind = type(indices)
        members = list(list.__iter__(indices)) if issubclass(kind, list) else \
            list(tuple.__iter__(indices)) if issubclass(kind, tuple) else indices                  # stored items, as above
        for i in members:
            if type(i) is float and not i.is_integer():                 # int() would cut it silently
                raise _Error(_NOT_WHOLE)
            w = int(i)                                                  # converted as before
            if isinstance(i, _numbers.Number) and w != i:               # nor any other number that is not whole
                raise _Error(_NOT_WHOLE)
            if not 0 <= w < n:                                          # a negative position would count from the end
                raise _Error(_NOT_A_GRAPH)
            idx.append(w)
        prov = dict(base)
        prov.update({"sgpminer.group": str(name), "sgpminer.group_size": str(len(idx))})
        plan.append((name, idx, prov))
    checked = []
    for name, idx, prov in plan:                                        # every group is checked before any is mined
        checked.append((name, idx) + _checked_mine_inputs([graphs[i] for i in idx], dict(cfg, provenance=prov)))
    out = {}
    for name, idx, group_graphs, group_cfg in checked:                  # only the checked copies reach the engine
        out[name] = {"indices": idx, "result": _mine(group_graphs, **group_cfg)}
    return out
