# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Where a mining result gets written, and by which serializer.

The RAM edition writes results with the memory-saving serializer in `streaming_interchange.py`: it builds no JSON
tree of the document and passes the text on in chunks of about 1 MiB (its memory still grows with the result; see
docs/RAM_OPTIMIZATION.md). It is byte-equivalent to the engine's own `sgpminer.save_result` for every case in
`tests/test_ram_equivalence.py` (explicit object universes: `tests/test_native_more.py`). The engine's serializer
builds the whole document in memory first (a JSON node per extent element, two full canonical-text copies and a
deflate bound), which dominates peak memory on runs with large extents.

`SGP_MINER_SERIALIZER` selects explicitly:

    streaming   the memory-saving serializer (the default for this edition)
    engine      the engine's own save_result (its C++ writer checks the write, flush and close, and records the
                occurrence setting given to the save)

`engine` is available for library saves and for the command's exports, except that where the command holds its
output folder open by a descriptor, the engine's writer needs that folder to be reachable through `/proc/self/fd`
(Linux); where it is not, the command refuses that export and writes nothing by name. Use it if a result must be
produced by the engine's serializer and nothing else, or if the streaming serializer fails for a reason of its own.
Both serializers check `support_universe` and `tie_rule`.
"""
import functools
import inspect
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

SELECTED = os.environ.get("SGP_MINER_SERIALIZER", "streaming").strip().lower()
if SELECTED not in ("streaming", "engine"):
    raise SystemExit("SGP_MINER_SERIALIZER must be 'streaming' or 'engine', not %r"
                     % SELECTED)


def _exact_names(f, error=TypeError):
    """Refuses a name given in the call that is not exactly a str, before any name is looked up or anything is read
    (lib's one copy of the rule; `error`: the route's class, InterchangeError on the memory-saving writer)."""
    @functools.wraps(f)
    def outer(*args, **kwargs):
        for name in kwargs:
            if type(name) is not str:
                raise error("a setting or argument name is not an ordinary text string")
        return f(*args, **kwargs)
    outer.__signature__ = inspect.signature(f)
    return outer


@_exact_names
def _save_result(sgpminer, result, graphs, path, **config):
    """PRIVATE (rc25, E-rc25-32; v1.5's public `write_result`): write `result` to `path`; returns the name of the
    serializer that wrote it. The public library route is sgp_miner_api.save_result (unchanged)."""
    return _write_result(sgpminer, result, graphs, path, config)[0]


def _write_result(sgpminer, result, graphs, path, config, exclusive=False, dir_fd=None):
    """PRIVATE to the command. As `_save_result`, but returns (writer, SHA-256 of the bytes written, number of bytes
    written); both are None for the engine. `config` must be an exact dict (else TypeError, before any of it is read).
    exclusive=True (the command): `path` must be a new name, never replaced or followed (FileExistsError); the engine
    writes into a private folder beside it. dir_fd (the command's held output folder): the file is made and published
    relative to it, by the last part of `path`; the engine writes through its private folder's descriptor (Linux
    /proc/self/fd) and, where that is unavailable, the export is refused (OSError), never written through the output
    pathname. Every route builds ONE save request through the RULES reader (sgpminer._read_save). Before publication the
    staged file is read once in bounded memory (rc25, E-rc25-24; no per-save prediction, E-rc25-25). The writer is
    chosen explicitly, never by size. After any failure or refusal the staged file and the engine's private folder are
    removed (E-rc25-23)."""
    if type(config) is not dict:                      # checked before any of it is read
        raise TypeError(sgpminer._SETTINGS_NOT_DICT)
    from streaming_interchange import _save_streaming, _streaming_request
    # A library save (no held folder): the path's parent is opened at step 0 of the request and held in `hold` (and in
    # the request) until the save ends; it is closed here on every path.
    hold = [] if dir_fd is None else None
    try:
        if SELECTED == "engine":
            # Every check (the supported-input contract, the run check, the record rules) is made while the request is
            # built, before any folder is made and before the compiled writer; only the request is written, through the
            # one compiled-save function (staged, checked by the one stored-file pass, then published; rc25 E-rc25-24).
            req = _engine_prepare(sgpminer, result, graphs, config, path, hold)
            held = dir_fd if exclusive else None      # exclusive: a new name only, never replaced or followed
            if held is not None and not sgpminer._through_proc(held):        # checked before anything is made
                raise OSError(_HELD_UNAVAILABLE)
            sgpminer._native_save(req, exclusive, held, _HELD_UNAVAILABLE if held is not None else
                                  sgpminer._publish.STAGE_UNAVAILABLE)
            return "engine", None, None
        req = _streaming_request(result, graphs, config, path=path, hold=hold)
        size = []
        digest = _save_streaming(req, exclusive, size.append, dir_fd)
    finally:
        sgpminer._publish.release_parent(hold)
    return "streaming", digest, (size[0] if len(size) == 1 else None)


def _engine_prepare(sgpminer, result, graphs, config, path, hold=None):
    """The engine-writer route's boundary, with the inputs the memory-saving writer accepts (docs/MANUAL.md, "Supported
    input types"): the engine package's one RULES reader (_read_save) with mappings (a result or record that is a mapping, or is
    read like one, is read once; provenance and diagnostics may be any object with items()). Refusals are
    sgpminer.Error, with the texts of the other save routes. Returns the request the compiled writer writes."""
    from streaming_interchange import _NOT_A_MAPPING
    route = sgpminer._Route(fail=sgpminer.Error, mappings=True, top=_NOT_A_MAPPING,
                            attributed=sgpminer._ATTRIBUTED_RESULT, compared=sgpminer._SAVE_SETTINGS)
    return sgpminer._read_save(route, result, graphs, config, path=path, hold=hold)


_HELD_UNAVAILABLE = "the engine's writer cannot write inside the held output folder on this system; nothing was written"
