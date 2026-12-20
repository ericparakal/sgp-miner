# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""LOADER L1-L3: the element splitter of the result loader L-A (rc25).

L1 bounded read (no-wait open, fstat size check, 1 MiB pieces, R58/R59/L15); L1b .gz decompression in 1 MiB steps,
one member and no trailing bytes (R60); L2 the content hash over the loaders' domain ('{' plus the text after the
content_sha256 member), fed from the stream and compared at the end; L3 the canonical-grammar scanner (P-2, R61, R62).

Events in document order: ("open", path, "{"|"["), ("member", path, value), ("item", path, value) for one element of a
split array, ("close", path, "}"|"]"). The last event, ("close", (), "}"), comes only after every end check has passed.

L3b is made lexically: only canonical tokens are scanned (canonical strings; outside strings only []{}:, digits and
the letters of true/false; a digit run of 20 or more only below 2**64), and each value is parsed by json.loads with
hooks refusing floats, NaN/Infinity and keys not strictly increasing; together this is text == canon(parse(text))."""
import hashlib
import json
import os
import re
import stat
import zlib

MAX_INPUT_BYTES = 1 << 31                    # 2 GiB, the default; SGP_MINER_MAX_INPUT_BYTES can change it
MAX_DEPTH = 64                               # lists and objects counted together (R61)
PIECE = 1 << 20                              # read and decompression step
LIMIT_VARIABLE = "SGP_MINER_MAX_INPUT_BYTES"
TOO_LARGE = "the input file is larger than the allowed size"
TOO_DEEP = "the input file is nested too deeply"
BAD_LIMIT = "SGP_MINER_MAX_INPUT_BYTES must be a positive whole number"
INVALID = "the file is not a valid canonical SGP-Miner document"

# The arrays read one element at a time, and the elements whose 'extent' is interned (L4i).
RESULT_SPLIT = (("scientific", "patterns"), ("scientific", "arcs"), ("scientific", "graph_patterns"))
RESULT_INTERN = (("scientific", "patterns"), ("scientific", "graph_patterns"))
CONCEPT_SPLIT = (("scientific", "concepts"), ("scientific", "patterns"), ("scientific", "sgp_arcs"))
INTERN_CAP = 1 << 20                          # distinct values kept in the intern table; later new values are not shared


class LoadRefusal(Exception):
    """A refusal of the input; its only argument is a fixed message."""


class LimitRefusal(LoadRefusal):
    """TOO_LARGE, TOO_DEEP or BAD_LIMIT."""


class InvalidFile(LoadRefusal):
    """Not a valid canonical document."""


class _Bad(Exception):
    pass


def _invalid():
    return InvalidFile(INVALID)


def max_input_bytes():
    """The size limit in bytes: 2 GiB, or SGP_MINER_MAX_INPUT_BYTES if it is set (ASCII digits only, above 0)."""
    text = os.environ.get(LIMIT_VARIABLE)
    if text is None:
        return MAX_INPUT_BYTES
    try:
        value = int(text) if text.isascii() and text.isdigit() else 0
    except ValueError:                        # too many digits to read
        value = 0
    if value <= 0:
        raise LimitRefusal(BAD_LIMIT)
    return value


def open_limited(path, limit):
    """L1: open without waiting, refuse a regular file over `limit` before reading, then read blocking."""
    f = open(path, "rb", opener=lambda name, flags: os.open(name, flags | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)))
    try:
        st = os.fstat(f.fileno())
        if stat.S_ISREG(st.st_mode) and st.st_size > limit:
            raise LimitRefusal(TOO_LARGE)
        os.set_blocking(f.fileno(), True)
    except BaseException:
        f.close()
        raise
    return f


def text_pieces(stream, gz, limit):
    """L1/L1b: the text of the stream in pieces of at most PIECE bytes; raw and text sizes both held to `limit`."""
    total = 0

    def read():
        nonlocal total
        piece = stream.read(min(PIECE, limit + 1 - total))
        total += len(piece)
        if total > limit:
            raise LimitRefusal(TOO_LARGE)
        return piece

    yield from gunzip(iter(read, b""), limit) if gz else iter(read, b"")


def gunzip(pieces, limit):
    """L1b, THE gzip decompressor (the loaders and PUB's stored-file pass): the text of ONE gzip member read from the
    iterator of raw `pieces`, in steps of at most PIECE bytes, its size held to `limit`; a second member, trailing bytes
    or a member that does not end is invalid."""
    d = zlib.decompressobj(wbits=31)
    out_total = 0
    data = b""
    raw_done = False
    try:
        while True:
            if not data and not raw_done:
                data = next(pieces, b"")
                raw_done = not data
            out = d.decompress(data, min(PIECE, limit + 1 - out_total))
            data = d.unconsumed_tail
            if out:
                out_total += len(out)
                if out_total > limit:
                    raise LimitRefusal(TOO_LARGE)
                yield out
            if d.eof:
                if d.unused_data or data or next(pieces, b""):
                    raise _invalid()                  # a second member or trailing bytes
                return
            if raw_done and not out and not data:
                raise _invalid()                      # the member does not end: truncated
    except zlib.error:
        raise _invalid() from None


def _pairs(items):
    """object_pairs_hook: keys strictly increasing (code-point order = UTF-8 byte order; unique)."""
    d = {}
    last = None
    for k, v in items:
        if last is not None and k <= last:
            raise _Bad
        d[k] = v
        last = k
    return d


def _no_value(_):
    raise _Bad


# A canonical string: no raw control character; escapes \" \\ \n \t \r, and \u00XX (lower case) for other controls.
_CSTR_SRC = rb'"[^"\\\x00-\x1f]*(?:\\(?:["\\nrt]|u00(?:0[0-8bcef]|1[0-9a-f]))[^"\\\x00-\x1f]*)*"'
_CSTR = re.compile(_CSTR_SRC)
_ANY_STR = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*"', re.S)          # any complete JSON-like string
# Groups: 1 opening, 2 closing, 3 a quote not starting a canonical string, 4 a run of 20+ digits, 5 a disallowed byte.
_TOK = re.compile(_CSTR_SRC + rb'|([\[{])|([\]}])|(")|(?<![0-9])([0-9]{20,})|([^\[\]{}:,"0-9aeflrstu])')
_SCALAR = re.compile(rb"[0-9aeflrstu]*")
_DIGITS = frozenset(b"0123456789")
_U64_MAX = b"18446744073709551615"
_INT_ONLY = {int}


def _uint_run_ok(run):
    return len(run) == 20 and bytes(run) <= _U64_MAX


class Splitter:
    """The events of one document. `pieces`: text pieces (bytes); `limit`: text size limit; `split`: arrays read one
    element at a time; `intern`: split paths whose elements' integer 'extent' is interned. After a complete iteration:
    content_sha256 (stored) and digest (computed; equal)."""

    def __init__(self, pieces, limit, max_depth=MAX_DEPTH, split=RESULT_SPLIT, intern=RESULT_INTERN):
        self._source = iter(pieces)
        self._limit = limit
        self._max_depth = max_depth
        self._split = frozenset(tuple(p) for p in split)
        self._containers = frozenset(p[:i] for p in self._split for i in range(1, len(p)))
        self._intern = frozenset(tuple(p) for p in intern)
        self._table = {}
        self._buf = bytearray()
        self._pos = 0
        self._hold = None            # a top-level member's start, kept unhashed until its key is known
        self._hashed = 0             # buf[:_hashed] has been fed to the hash (or deliberately skipped)
        self._eof = False
        self._depth = 0
        self._sha = hashlib.sha256()
        self._text_bytes = 0
        self.content_sha256 = None
        self.digest = None

    def _feed_to(self, end):
        if end > self._hashed:
            with memoryview(self._buf) as mv, mv[self._hashed:end] as part:
                self._sha.update(part)
            self._hashed = end

    def _fill(self, want=1):
        """Drop what is consumed (hashing it first), then append at least `want` new bytes; returns the count added."""
        cut = self._pos if self._hold is None else min(self._pos, self._hold)
        if cut:
            self._feed_to(cut)
            del self._buf[:cut]
            self._pos -= cut
            self._hashed -= cut
            if self._hold is not None:
                self._hold -= cut
        added = 0
        while added < want and not self._eof:
            piece = next(self._source, b"")
            if not piece:
                self._eof = True
                break
            self._text_bytes += len(piece)
            if self._text_bytes > self._limit:
                raise LimitRefusal(TOO_LARGE)
            self._buf += piece
            added += len(piece)
        return added

    def _byte(self):
        while self._pos >= len(self._buf):
            if not self._fill():
                raise _invalid()
        return self._buf[self._pos]

    def _enter(self):
        self._depth += 1
        if self._depth > self._max_depth:
            raise LimitRefusal(TOO_DEEP)

    # ---- the end of the value at self._pos (pos is not moved, so the value stays in the buffer) ----
    def _string_end(self):
        while True:
            m = _CSTR.match(self._buf, self._pos)
            if m:
                return m.end()
            if _ANY_STR.match(self._buf, self._pos) or self._eof:
                raise _invalid()                      # complete but not canonical, or never closed
            self._fill(max(1, len(self._buf) - self._pos))

    def _scalar_end(self):
        while True:
            e = _SCALAR.match(self._buf, self._pos).end()
            if e < len(self._buf) or self._eof:
                if e == self._pos:
                    raise _invalid()
                if e - self._pos >= 20 and self._buf[self._pos] in _DIGITS and \
                        not _uint_run_ok(self._buf[self._pos:e]):
                    raise _invalid()                  # json would read it; the canonical form has no such number
                return e
            self._fill(max(1, len(self._buf) - self._pos))

    def _container_end(self):
        depth = 0
        rel = 0                                       # where to resume scanning, relative to the value's start
        limit = self._max_depth - self._depth
        while True:
            buf = self._buf
            n = len(buf)
            resume = None
            want = 1
            for m in _TOK.finditer(buf, self._pos + rel):
                g = m.lastindex
                if g is None:                         # a canonical string
                    continue
                if g == 1:
                    depth += 1
                    if depth > limit:
                        raise LimitRefusal(TOO_DEEP)
                elif g == 2:
                    depth -= 1
                    if depth == 0:
                        return m.end()
                elif g == 3:                          # a quote that does not start a canonical string
                    if _ANY_STR.match(buf, m.start()) or self._eof:
                        raise _invalid()
                    resume = m.start()
                    want = max(1, n - self._pos)
                    break
                elif g == 4:                          # 20 or more digits
                    if m.end() == n and not self._eof:
                        resume = m.start()
                        break
                    if not _uint_run_ok(m.group(4)):
                        raise _invalid()
                else:
                    raise _invalid()
            if self._eof:
                raise _invalid()                      # the value does not end
            if resume is None:                        # all scanned: resume before a digit run cut by the buffer's end
                resume = n
                lo = self._pos + rel
                while resume > lo and buf[resume - 1] in _DIGITS:
                    resume -= 1
            rel = resume - self._pos
            self._fill(want)

    def _value(self, path):
        b = self._byte()
        if b == 0x7B or b == 0x5B:
            e = self._container_end()
        elif b == 0x22:
            e = self._string_end()
        else:
            e = self._scalar_end()
        try:
            text = self._buf[self._pos:e].decode("utf-8")               # strict
            value = json.loads(text, object_pairs_hook=_pairs, parse_float=_no_value, parse_constant=_no_value)
        except (ValueError, _Bad):
            raise _invalid() from None
        del text
        self._pos = e
        if path in self._intern and type(value) is dict:
            ext = value.get("extent")
            if type(ext) is list and ext and set(map(type, ext)) == _INT_ONLY:
                table = self._table
                ext[:] = map(table.setdefault if len(table) < INTERN_CAP else table.get, ext, ext)
                value["extent"] = ext[:]                                 # exact length, shared ints
        return value

    def _key(self):
        if self._byte() != 0x22:
            raise _invalid()
        e = self._string_end()
        try:
            key = json.loads(self._buf[self._pos:e].decode("utf-8"))
        except ValueError:
            raise _invalid() from None
        self._pos = e
        return key

    def __iter__(self):
        if self._byte() != 0x7B:
            raise _invalid()
        self._pos += 1
        self._enter()
        yield ("open", (), "{")
        yield from self._object((), True)
        if self._byte() != 0x0A:
            raise _invalid()
        self._pos += 1
        if self._pos < len(self._buf) or self._fill():
            raise _invalid()                          # text after the newline
        self._feed_to(self._pos)
        self.digest = self._sha.hexdigest()
        if type(self.content_sha256) is not str or self.digest != self.content_sha256:
            raise _invalid()
        yield ("close", (), "}")

    def _object(self, path, top):
        first = True
        last = None
        while True:
            if top:
                self._hold = self._pos
            b = self._byte()
            if b == 0x7D:
                self._pos += 1
                break
            if not first:
                if b != 0x2C:
                    raise _invalid()
                self._pos += 1
            key = self._key()
            if last is not None and key <= last:
                raise _invalid()
            last = key
            if self._byte() != 0x3A:
                raise _invalid()
            self._pos += 1
            sub = path + (key,)
            if top and key == "content_sha256":       # outside the loaders' domain: not hashed
                self._feed_to(self._hold)             # the member's start (moved with the buffer)
                value = self._value(sub)
                self.content_sha256 = value
                if first and self._byte() == 0x2C:
                    self._hashed = self._pos + 1      # the comma after a first member goes with it
                else:
                    self._hashed = self._pos
                self._hold = None
                yield ("member", sub, value)
            else:
                self._hold = None
                b = self._byte()
                if b == 0x7B and sub in self._containers:
                    self._pos += 1
                    self._enter()
                    yield ("open", sub, "{")
                    yield from self._object(sub, False)
                    self._depth -= 1
                    yield ("close", sub, "}")
                elif b == 0x5B and sub in self._split:
                    yield from self._array(sub)
                else:
                    yield ("member", sub, self._value(sub))
            first = False
        self._hold = None

    def _array(self, path):
        self._pos += 1
        self._enter()
        yield ("open", path, "[")
        if self._byte() == 0x5D:
            self._pos += 1
        else:
            while True:
                yield ("item", path, self._value(path))
                b = self._byte()
                self._pos += 1
                if b == 0x5D:
                    break
                if b != 0x2C:
                    raise _invalid()
        self._depth -= 1
        yield ("close", path, "]")


def split_stream(stream, gz, limit, **options):
    """A Splitter over a binary stream (raw bytes; gz: one gzip member)."""
    return Splitter(text_pieces(stream, gz, limit), limit, **options)


_SELF_HEAD = re.compile(rb'\{"content_sha256":"([0-9a-f]{64})",')
_SELF_HEAD_LEN = 85                          # len('{"content_sha256":"') + 64 + len('",')


def content_check(pieces):
    """PUB's SELF-mode hook (L2 only, ARCH 2.8 and E-rc25-24): True only if the text in `pieces` begins with its
    content_sha256 member and that value equals the SHA-256 of the loaders' domain ('{' plus the text after that
    member). All pieces are consumed (one read). No grammar scan (L3): serialization is verified by qualification
    (E-rc25-25); a stored byte that differs from the writer's changes the hash."""
    head = bytearray()
    sha = hashlib.sha256(b"{")
    try:
        for piece in pieces:
            if len(head) < _SELF_HEAD_LEN:           # the head is kept (85 bytes); the rest is hashed in place
                cut = _SELF_HEAD_LEN - len(head)
                head += piece[:cut]
                with memoryview(piece) as rest:
                    sha.update(rest[cut:])
            else:
                sha.update(piece)
    except LoadRefusal:                       # the decompressor: not one complete member, or trailing bytes
        return False
    m = _SELF_HEAD.fullmatch(head)
    return m is not None and m.group(1).decode("ascii") == sha.hexdigest()
