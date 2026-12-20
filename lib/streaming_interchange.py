# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""A memory-saving serializer for mining results.

Writes the interchange document that `sgpminer.save_result` writes, but without building a
JSON tree of it first. The engine's serializer holds a JSON node for every element of every
extent, then takes two full canonical-text copies of the tree and a deflate bound on top;
on runs with large extents that, rather than the mining, sets peak memory. Here the pattern
extents and the arcs are generated lazily, one element at a time. The document and its text come from the engine
package's one document builder and one canonical text writer (sgpminer._result_document, sgpminer._jchunks). The text is
produced in pieces that are collected in a buffer and passed on, joined, when the buffer reaches about 1 MiB:
to SHA-256 in the first pass, and to zlib (or, for a plain .json file, to the file) in the
second. A single piece can be larger than that, and a document whose text is smaller than about
1 MiB is held whole at that step. The graph-pattern documents, with their
occurrence lists, are built as one list before they are written (memory in proportion to the
graph patterns and their occurrences). A save also first reads its inputs once into one private save
request (sgpminer._read_save): its copy of the result grows with the result (a new tuple or exact dict for every
list or dict of the result, holding references to the shared numbers and text) and is held during
both passes. The writer's memory is therefore not constant; see docs/RAM_OPTIMIZATION.md.

The engine's serializer is the authority. This one is meant to match it byte for byte. The
package's equivalence suite checks that for: two sets of mining settings, both object
identity schemes, raw and non-raw label schemes, non-ASCII labels, empty and
single-graph populations, and a 20,000-graph case. The native tests also compare explicit
object universes, in plain and .gz files (tests/test_native_more.py). The mining engine is not touched.

Publication: a library save writes to a staged file without a name, which is fsynced, read back and exchanged
with the name through a temporary name inside the save's private 0700 folder (the folder the engine's writer
uses), so a failure leaves either the previous file or none. The command (exclusive=True)
publishes only under a NEW name: by a hard link, or where links are not supported, by creating
the name exclusively and copying into it; on that copy route a failure while the copy is written
or synced removes the partly written copy (only while the name still refers to it), but a crash
can leave it. After any failure the staging is removed (E-rc25-23; a named staged file, only where the system
cannot make an unnamed one, sits inside the save's private 0700 folder, never beside the output name, which is not
touched) (docs/OUTPUTS.md).

MAINTENANCE NOTES (each was a real defect that reached the document rather than raising; each is pinned by a test;
treat any further "small" divergence from the engine the same way)

1.  Configuration defaults belong to the ENGINE: a save resolves them once, in the save request (sgpminer._read_save),
    from sgpminer._DEFAULTS, so they cannot drift. Two values differ from that table (found by probing the engine's
    serializer, tests/probe_all_keys.py): object_id_scheme defaults to "" (the table's None is rejected by the binding),
    and `objects` of 0 is the engine's sentinel for "all supplied objects", resolved against the graphs given.
2.  Length prefixes in object identifiers are BYTE counts (fca.cpp: std::string::size()), not Python character
    counts; they differ for any non-ASCII label, object identifier or scheme name, in both identifier forms (the
    SGPO1F. fallback and the SGPO1A. adapter).
3.  The label scheme token and definition come from the scheme PASSED IN, not from the mining record, because that
    is where the engine takes them from; the save request derives them once, through sgpminer.label_scheme_token.

The compiled engine is NOT modified by this file: a caller uses `save_result_streaming(...)` instead of
`sgpminer.save_result(...)`, and the engine's own C++ serializer stays available and unchanged.

TWO PASSES
----------
`content_sha256` sorts first among the top-level keys, so the hash of the document without it must be known before
the document with it can be written: pass 1 generates the canonical text in chunks and feeds SHA-256; pass 2
generates it again with content_sha256 in place and feeds zlib (or the file). The pattern extents and the arcs are
emitted from generators, so `scientific.patterns` never exists as a JSON tree.

EXACTNESS
---------
The format is specified in the engine's own source and is reproducible:

  * canonical_json.hpp: UTF-8, no BOM, no insignificant whitespace, exactly one
    trailing newline; object keys sorted BYTE-WISE at every level; only
    non-negative integers as numbers (signed and real values are carried as
    strings); booleans true/false; no null; strings escape only '"', '\\' and
    U+0000..U+001F, with short forms for \\n \\t \\r and others as \\u00xx lowercase.
    The escaper iterates BYTES, so UTF-8 sequences >= 0x20 pass through unchanged.
  * interchange.cpp: deterministic gzip - MTIME 0, no name or comment, OS 255,
    level 9, memLevel 8, default strategy. Python's zlib reproduces the engine's
    deflate stream byte-for-byte; only the header's OS byte differs (Python writes
    0x03), and it is patched to 0xff at its fixed offset.

The engine is the oracle twice over: its own artifacts are compared byte-for-byte,
and `sgpminer.load_result` re-serializes on read and refuses a file whose bytes are
not in canonical form.
"""
import hashlib
import os
import zlib

_GZIP_OS_OFFSET = 9
_GZIP_OS_UNKNOWN = 0xFF

# NOT EXPOSED BY THE ENGINE'S PYTHON API. `fca::kGraphContractVersion` is a C++
# constant and there is no binding for it, so this writer carries it as a pinned
# value rather than reading it from the engine at run time. That is a real
# limitation and it is reported, not hidden. The protection is that it appears in
# every document as `semantic_versions.graph_contract`, so if it were ever wrong
# EVERY byte-identity case in run_verification.sh would fail loudly rather than
# silently producing a wrong artifact. "GC1" is the only graph contract of this engine:
# save_result_streaming accepts no other value (build_document, which is not a save, writes the text it is given).
GRAPH_CONTRACT = "GC1"


class InterchangeError(Exception):
    """A refusal before anything was published."""


# --------------------------------------------------------------------------- the text
_SECOND_PASS = ("the result read differently on the writer's second pass (use lists, not one-pass iterators); "
                "nothing was written")


class _SecondPass:
    """Checks, as it is written, that the second pass gives the document the first pass hashed. The second pass's text
    is the first pass's with the content_sha256 member added; keys are ordered byte-wise, so that member comes first: the
    text must start with it, and '{' followed by the rest must hash to the first pass's digest."""

    __slots__ = ("head", "want", "seen", "h")

    def __init__(self, content):
        self.head = b'{"content_sha256":"' + content.encode("ascii") + b'",'
        self.want = content
        self.seen = b""
        self.h = hashlib.sha256(b"{")

    def feed(self, piece):
        if len(self.seen) < len(self.head):
            take = len(self.head) - len(self.seen)
            self.seen += piece[:take]
            piece = piece[take:]
        self.h.update(piece)

    def same(self):
        return self.seen == self.head and self.h.hexdigest() == self.want


def _run(build, sink):
    """One pass: the canonical text of build()'s document with its one trailing newline, handed to `sink` in chunks
    (the engine package's one canonical text writer, sgpminer._jchunks)."""
    import sgpminer
    for chunk in sgpminer._jchunks(build()):
        sink(chunk)


def esc(s):
    """A canonical JSON string, as bytes (str, or bytes escaped byte-wise): the engine package's one escaper,
    sgpminer._jstr (canonical_json.hpp's WriteString, iterating `unsigned char c : s`)."""
    import sgpminer
    return sgpminer._jstr(s)


class Lazy:
    """An array whose items are produced on demand, never held as a list.

    `make` is called fresh on every pass, so the same document can be emitted twice
    without retaining anything between passes.
    """

    __slots__ = ("make",)

    def __init__(self, make):
        self.make = make


def emit(v):
    """Yield the canonical bytes of one value: the engine package's one canonical text writer (sgpminer._jemit), with
    this module's class. An integer outside 0 to 2**64 - 1 is refused before any byte of it is yielded (E-rc25-11).
    Subclasses of int, str, dict, list and tuple are written as that type; this module's Lazy and the package's lazy
    array (which build_document's documents carry since rc25, E-rc25-35(b)) are arrays produced on demand."""
    import sgpminer
    yield from sgpminer._jemit(v, InterchangeError, (Lazy, sgpminer._JLazy), exact=False)


# --------------------------------------------------------------------------- the document
def _engine_defaults():
    """The engine package's OWN default configuration, read at call time.

    Imported rather than transcribed so these values cannot drift from the engine.
    sgpminer.Miner.__init__ resolves its configuration the same way ({**_DEFAULTS, **config}); effective_config
    applies that same resolution (a save resolves it in its save request).
    """
    try:
        import sgpminer
    except Exception as exc:
        raise InterchangeError(
            "the sgpminer package must be importable so that the engine's own default "
            "configuration can be applied to a partial config: %s" % exc)
    d = getattr(sgpminer, "_DEFAULTS", None)
    if not isinstance(d, dict):
        raise InterchangeError("sgpminer._DEFAULTS is unavailable or not a mapping; "
                               "this writer will not guess engine defaults")
    return d


def _canonical(name, value):
    """The canonical name for `value`, which must be text (a str subclass by its str() text) spelt as in the engine
    package's one table of the setting `name` (RULES' R19 SPELLINGS; both spellings are accepted, the document spells
    them in full): the package's one check-and-refuse (_spelling), with this writer's class."""
    import sgpminer
    table = sgpminer._r.SPELLINGS[name]
    return table[sgpminer._spelling(name, str(value) if isinstance(value, str) else value, table,
                                    sgpminer._Route(fail=InterchangeError, streaming=True))]


def _exact_names(f):
    """result_writer's rule (one copy in lib), with this writer's class."""
    from result_writer import _exact_names as rule
    return rule(f, InterchangeError)


@_exact_names
def effective_config(cfg, object_count=None):
    """The settings for a saved file: the caller's values, and the engine package's defaults for the rest.

    A setting name that the engine package does not know is refused first, before any value is read and before any
    file is opened, so a removed or misspelled setting cannot be left out of the record without an error. The names come
    from the engine package itself (sgpminer._DEFAULTS), so there is no second list. `collect_occurrences` is the
    file's own name for `occurrences`, and is accepted too. `cfg` must be exactly a dict, and every name exactly a str. Both
    are checked before any name is looked up; subclasses are refused.
    """
    defaults = _engine_defaults()
    import sgpminer                                   # importable: _engine_defaults has imported it
    if type(cfg) is not dict:
        raise InterchangeError("the configuration must be a dictionary")
    # the package's one unknown-name rule (R06) with this writer's refusal (the save routes' _unknown_names)
    sgpminer._refuse_unknown_names(cfg, set(defaults) | {"collect_occurrences"}, _unknown_names)
    given, merged = dict(cfg), {**defaults, **cfg}   # merged: read only, for the checks before the resolution
    if type(merged["max_pattern_number"]) is bool:    # the package's bool-cap rule and text, this writer's class
        raise InterchangeError(sgpminer._CAP_NOT_BOOL)
    # Unknown values are refused by the package's one spelling table (R19).
    given["support_universe"] = _canonical("support_universe", merged["support_universe"])
    given["tie_rule"] = _canonical("tie_rule", merged["tie_rule"])
    # object_id_scheme: _DEFAULTS carries None, which the C++ binding rejects outright;
    # the original writes "".
    if merged.get("object_id_scheme") is None:
        given["object_id_scheme"] = ""
    # objects: 0 is the engine's sentinel for "all supplied objects", resolved against
    # the graphs actually handed to the writer, not supplied by a defaults table.
    if not merged.get("objects") and object_count is None:
        raise InterchangeError(
            "objects is 0 or absent, which the engine treats as 'all supplied "
            "objects'; the number of supplied graphs must be passed so it can be "
            "resolved as the original serializer resolves it")
    # the package's one settings resolution (defaults for the rest, the object count resolved), behaviour retained
    resolved, document = sgpminer._document_settings(given, None if merged.get("objects") else int(object_count))
    resolved["objects"] = document["objects"]
    return resolved


@_exact_names
def build_document(mined, graphs, cfg, label_scheme, graph_contract,
                   content_sha256=None):
    """The whole interchange document. It is not a save: the settings, the label scheme, the graphs and the result are
    read once into a request (the same boundary as a save), without the save routes' run rechecks and save-only rules,
    except one (E46): when the result stores `object_stable_ids` or `object_id_method`, the stored method must be the
    request's and the stored ids must equal the ids derived once (D7) under the given graph_contract, the same value
    the document is built with; a difference, one stored without the other, or ids that cannot be derived is refused
    with InterchangeError (RULES' NOT_RUN). An arcs iterable that is not a list or tuple is accepted and each arc is
    checked as the document is built."""
    return _document(_streaming_request(mined, graphs, cfg, label_scheme, True, graph_contract, save=False),
                     content_sha256)               # its provenance is the caller's own dict, never the request's (K11)


def _document(req, content_sha256):
    """The whole interchange document of a request: the engine package's one mining-result document
    (sgpminer._result_document; the pattern extents and the arcs left lazy), with content_sha256 when it is given. The
    result's input graph count must be the request's."""
    import sgpminer
    record = req.result["record"]
    if record["input_graphs"] != len(req.graphs):
        raise InterchangeError("SaveResult: the graphs do not match the run (input graph count)")
    doc = sgpminer._result_document(req)
    if content_sha256 is not None:
        doc["content_sha256"] = content_sha256
    return doc


def object_stable_id_fallback(graph, token, graph_contract):
    """fca.cpp:96 ObjectStableIdFallback of one graph (its vertex_labels and edges):

        "SGPOF1|contract=" + contract + "|scheme=" + len(token) + ":" + token
        + "|n=" + len(vertex_labels) + "|V:" + for each label: len+":"+label
        + "|E:" + sorted("min-max:len:label;") for each edge
      -> "SGPO1F." + sha256hex

    A public helper kept with its rc20 signature and behaviour, computed by the engine package's one derivation
    (sgpminer._rules.object_ids, fallback method; length prefixes are UTF-8 byte counts). No save route calls it."""
    import sgpminer
    g = {"vertex_labels": graph["vertex_labels"], "edges": [(e[0], e[1], e[2]) for e in graph["edges"]]}
    return sgpminer._r.object_ids([g], sgpminer._r.FALLBACK_METHOD, token, graph_contract)[0]


# --------------------------------------------------------------------------- writing
@_exact_names
def save_result_streaming(mined, graphs, path, label_scheme=None,
                          graph_contract=GRAPH_CONTRACT, *, exclusive=False, report_bytes=None, **config):
    """Write the interchange artifact without building a JSON tree of the document (the inputs are read once into the
    save request, see sgpminer._read_save; the document text is passed on in chunks of about 1 MiB, see the
    module text).

    Returns the SHA-256 of the bytes written; before publication the stored file is read once (bounded memory) and its
    raw SHA-256 must equal it, so the value is the SHA-256 of the published file (rc25, E-rc25-24/-26). For large results
    this is the route to use (the compiled writer's memory grows with the result; there is no automatic selection).
    A folder sync that fails after publication raises DurabilityUnconfirmed (an InterchangeError; the file is kept).
    Without exclusive, the bytes go to a staged file (inside the save's private 0700 folder whenever it has a
    name) which is fsynced and exchanged with the name, so a failure leaves either
    the previous file or none; the staged file is removed after a failure.

    exclusive=True (the command uses it): the file is published only as a NEW name, by a
    hard link (or, where links are not supported, by copying into a file created
    exclusively; a failure while that copy is written or synced removes it, only while the name
    still refers to it, but a crash can leave a partly written file at the name);
    an existing name raises FileExistsError and is never replaced or followed. After a
    failure the staged file is removed too (E-rc25-23).
    report_bytes: called once with the number of bytes written to the file.
    """
    # label_scheme None (or left out) is the raw scheme: the save request resolves it from its one private constant.
    # graph_contract: "GC1", the only graph contract of this engine (any other value is refused at step 3).
    import sgpminer
    hold = []                                         # the path's parent, held from step 0 (closed on every path)
    try:
        req = _streaming_request(mined, graphs, config, label_scheme, True, graph_contract, path=path, hold=hold)
        return _save_streaming(req, exclusive, report_bytes, None)
    finally:
        sgpminer._publish.release_parent(hold)


_NO_PATH = object()                                   # build_document: no path


def _streaming_request(mined, graphs, config, scheme=None, scheme_given=False, graph_contract=GRAPH_CONTRACT, save=True,
                       path=_NO_PATH, hold=None):
    """THE boundary of the memory-saving writer's routes: the engine package's RULES reader (_read_save) with this writer's
    error class and texts. scheme_given: the label scheme is the argument `scheme` (save_result_streaming,
    build_document); otherwise it is the settings' label_scheme (the package's routes). save=False: build_document. `path`:
    the caller's path object, converted once by the request (step 0)."""
    import sgpminer
    route = sgpminer._Route(fail=InterchangeError, mappings=True, top=_NOT_A_MAPPING, unknown=_unknown_names,
                            cap_error=InterchangeError, engine=False, streaming=True, save=save,
                            compared=sgpminer._SAVE_SETTINGS)
    return sgpminer._read_save(route, mined, graphs, config, scheme if scheme_given else sgpminer._ABSENT,
                               graph_contract, path=sgpminer._ABSENT if path is _NO_PATH else path, hold=hold)


def _save_streaming(req, exclusive, report_bytes, dir_fd):
    """save_result_streaming's work, on a save request only. The file is staged, published and its folder synced
    relative to ONE folder descriptor, by the last part of `path`, so a folder whose name is changed (or a working folder
    that is changed) after the path is converted is never written through a name: dir_fd (the command's held output
    folder), or else the path's own parent, opened once at step 0 of the request, directly after the path is converted
    and before any input is checked (req.parent_fd, from PUB's hold_parent; the kernel resolves it; the folder needs
    read permission, E41; a failure to open it is raised here, at this established step, after every input refusal),
    and held until the save ends, so the request's checks, both passes, staging and publication use that one folder;
    the save's entry point closes it. A request made without a hold opens the parent here, as before, and closes it.
    Both passes read only the request, so the second pass cannot refuse what the first accepted."""

    def build(content=None):
        return _document(req, content)

    # The path, its parent and name and the gzip rule come from the request (step 0): one conversion, one destination
    # rule (the parent as given, resolved by the kernel; no abspath), one gzip rule on the file-system bytes.
    import sgpminer
    pub_ = sgpminer._publish                  # PUB, the one publication mechanism (the engine package's own module)
    name, gz = req.target, req.gz
    own = dir_fd is None
    opened = False
    if own:                                   # a library save: the parent held from step 0 (PUB's take_parent)
        dir_fd, opened = pub_.take_parent(req)
    try:
        # ---- pass 1: the content hash, over the document WITHOUT content_sha256
        h = hashlib.sha256()
        _run(lambda: build(None), h.update)
        content = h.hexdigest()

        # ---- pass 2: the document WITH it, compressed straight to disk, through the one publication mechanism (PUB):
        # staged without a name in the held folder, else inside the save's private 0700 folder (names there: 12 hex
        # characters for the command, 8 for a library save), fsynced,
        # the stored bytes read back once (their SHA-256 must equal the digest of the bytes written), published, and
        # the folder fsynced (a failure after publication raises DurabilityUnconfirmed; the file is kept).
        with pub_.Publication(dir_fd, name, writer=pub_.STREAMING, exclusive=exclusive, fail=InterchangeError,
                              unconfirmed=DurabilityUnconfirmed, interfered=ReplaceInterfered, display=req.path,
                              digits=12 if (exclusive or not own) else 8) as pub:
            mode = _intended_mode()
            if mode is not None:
                try:
                    os.fchmod(pub.fd, mode)
                except OSError:
                    pass
            file_h = hashlib.sha256()
            second = _SecondPass(content)
            first = [True]
            size = [0]
            with os.fdopen(pub.fd, "wb", closefd=False) as fh:     # the descriptor stays PUB's

                def emit(data):
                    _emit_bytes(fh, file_h, data, first)
                    size[0] += len(data)
                if gz:
                    co = zlib.compressobj(9, zlib.DEFLATED, 15 + 16, 8,
                                          zlib.Z_DEFAULT_STRATEGY)

                    def write(piece):
                        second.feed(piece)
                        d = co.compress(piece)
                        if d:
                            emit(d)
                    _run(lambda: build(content), write)
                    tail = co.flush()
                    if tail:
                        emit(tail)
                else:
                    def plain(piece):
                        second.feed(piece)
                        emit(piece)
                    _run(lambda: build(content), plain)
            if not second.same():             # nothing is published from a second pass that differs from the first
                raise InterchangeError(_SECOND_PASS)
            stored = pub.commit(file_h.hexdigest())
    finally:
        if opened:
            os.close(dir_fd)
    if report_bytes is not None:
        report_bytes(size[0])
    return stored


class DurabilityUnconfirmed(InterchangeError):
    """Published, but the folder fsync that makes the new name durable failed; the file is kept (E-rc25-23).
    Attributes: path, published (True); message and attributes are set by PUB (sgpminer._publish.finish)."""


class ReplaceInterfered(InterchangeError):
    """An ordinary (replacing) save found its name changed by another process during its one rename (E-rc25-41). The
    rename is never undone and nothing is moved back; the message states what is at the name and at the temporary
    name. Attributes: path, published (True if the name refers to the verified file; None: not observed), restored
    (None: not observed), left; message and attributes are set by PUB (sgpminer._publish)."""


_NOT_A_MAPPING = "the result and its record must each be a dict or a mapping; nothing was written"


def _unknown_names(names):
    """effective_config's refusal of setting names that the engine package does not know, given before any value is read."""
    if any(type(name) is not str for name in names):
        return InterchangeError("unknown configuration keys: a name that is not text")
    return InterchangeError("unknown configuration keys: %s" % ", ".join(sorted(repr(k) for k in names)))


def _emit_bytes(fh, h, data, first):
    """Write compressed bytes, patching the gzip OS field on the very first chunk.

    zlib writes OS=0x03 (Unix) in the header it generates; the engine calls
    deflateSetHeader with os=255, so byte 9 must be 0xff for the file to be
    byte-identical to the engine's. It is a fixed offset in the 10-byte header.
    """
    if first[0]:
        first[0] = False
        if len(data) > _GZIP_OS_OFFSET and data[0] == 0x1F and data[1] == 0x8B:
            b = bytearray(data)
            b[_GZIP_OS_OFFSET] = _GZIP_OS_UNKNOWN
            data = bytes(b)
    h.update(data)
    fh.write(data)


def _intended_mode():
    try:
        with open("/proc/self/status", "rb") as fh:
            for line in fh:
                if line.startswith(b"Umask:"):
                    return 0o666 & ~int(line.split()[1], 8)
    except (OSError, ValueError, IndexError):
        pass
    return None
