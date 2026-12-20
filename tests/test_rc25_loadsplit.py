# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Unit tests of the L-A element splitter, LOADER L1-L3 (engine/source/python/sgpminer/_loadsplit.py; STEP3
architecture §2.3, §2.9). No compiled engine is loaded: the module is standard-library only and is loaded by file path.
Temporary files go to TMPDIR (run_tests.py makes a private one).

- the content digest agrees with v1.5's canonical digest, byte for byte, on the saved results and the concept set in
  tests/data (and on documents whose content_sha256 is not the first key, or the only key); the events rebuild the
  whole document exactly;
- the canonical-grammar acceptance agrees with v1.5's whole-text rule on targeted spellings and on seeded mutations;
- truncated, oversize and over-deep inputs are refused (over-deep with a small depth limit; no 65-level input is made);
- .json and .json.gz give the same events; any piece size gives the same events and digest;
- interning shares one int per value and never changes a value's type;
- memory: splitting a synthetic file 4x larger does not raise the traced peak (tracemalloc), and a kept result costs
  about one 8-byte slot per extent member with interning."""
import gzip
import hashlib
import importlib.util
import io
import json
import os
import random
import re
import sys
import tempfile
import tracemalloc
import unittest

sys.dont_write_bytecode = True      # the package directory stays exactly as shipped

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "engine", "source", "python", "sgpminer", "_loadsplit.py")
_spec = importlib.util.spec_from_file_location("sgp_loadsplit_under_test", SRC)
L = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(L)

DATA = os.path.join(HERE, "data")
RESULTS = os.path.join(DATA, "interchange_1x")
CONCEPT_SET = os.path.join(DATA, "fca_valid_concept_set_F1.json.gz")


# ---- v1.5's rule, the reference: copied verbatim from rc24 v1.5 engine/source/python/sgpminer/fca.py (_check_depth,
# _cstr, _canon, _pairs, _no_value, _need) and the first block of __init__.py _check_result_bytes (decode, depth,
# parse, text == _canon(j) + "\n", the digest over _canon(rest) + "\n"). Only names are prefixed.
_U64 = 1 << 64


class _RefRefuse(Exception):
    pass


class _RefLimit(Exception):
    pass


_REF_STRUCTURE = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"|[\[\]{}]', re.S)


def _ref_check_depth(text, limit=64):
    depth = 0
    for m in _REF_STRUCTURE.finditer(text):
        ch = text[m.start()]
        if ch == "[" or ch == "{":
            depth += 1
            if depth > limit:
                raise _RefLimit("the input file is nested too deeply")
        elif ch == "]" or ch == "}":
            depth -= 1


def _ref_cstr(s):
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"' or ch == '\\':
            out.append('\\' + ch)
        elif ch == '\n':
            out.append('\\n')
        elif ch == '\t':
            out.append('\\t')
        elif ch == '\r':
            out.append('\\r')
        elif o < 0x20:
            out.append('\\u%04x' % o)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _ref_canon(v):
    t = type(v)
    if t is dict:
        return "{" + ",".join(_ref_cstr(k) + ":" + _ref_canon(v[k]) for k in sorted(v, key=lambda k: k.encode("utf-8"))) + "}"
    if t is list:
        return "[" + ",".join(_ref_canon(x) for x in v) + "]"
    if t is str:
        return _ref_cstr(v)
    if t is bool:
        return "true" if v else "false"
    if t is int and 0 <= v < _U64:
        return str(v)
    raise _RefRefuse


def _ref_pairs(items):
    d = {}
    for k, val in items:
        if k in d:
            raise _RefRefuse
        d[k] = val
    return d


def _ref_no_value(_):
    raise _RefRefuse


def _ref_need(ok):
    if not ok:
        raise _RefRefuse


def ref_digest(data):
    """v1.5: the stored digest's reference, sha256((_canon(rest) + "\\n").encode()), after the canonical check."""
    text = data.decode("utf-8")
    _ref_check_depth(text)
    j = json.loads(text, object_pairs_hook=_ref_pairs, parse_float=_ref_no_value, parse_constant=_ref_no_value)
    _ref_need(type(j) is dict and text == _ref_canon(j) + "\n")
    stored = j.get("content_sha256")
    _ref_need(type(stored) is str)
    rest = {k: v for k, v in j.items() if k != "content_sha256"}
    return stored, hashlib.sha256((_ref_canon(rest) + "\n").encode("utf-8")).hexdigest()


def ref_accepts(data):
    try:
        stored, digest = ref_digest(data)
    except (_RefRefuse, _RefLimit, ValueError, UnicodeDecodeError, RecursionError):
        return False
    return stored == digest
# ---- end of the reference


BIG = 1 << 40


def split_bytes(data, piece=None, limit=BIG, **options):
    """Events and splitter for in-memory text, in pieces of `piece` bytes (default: whole)."""
    pieces = [data] if piece is None else [data[i:i + piece] for i in range(0, len(data), piece)]
    s = L.Splitter(iter(pieces), limit, **options)
    return list(s), s


def accepts(data, **options):
    try:
        split_bytes(data, **options)
    except L.LoadRefusal:
        return False
    return True


def rebuild(events):
    stack, root = [], None
    for kind, path, x in events:
        if kind == "open":
            c = {} if x == "{" else []
            if stack:
                stack[-1][path[-1]] = c
            else:
                root = c
            stack.append(c)
        elif kind == "close":
            stack.pop()
        elif kind == "member":
            stack[-1][path[-1]] = x
        else:
            stack[-1].append(x)
    return root


def certify(body):
    """A document whose content_sha256 is first: '{"content_sha256":"H",' + body, H = sha256('{' + body)."""
    h = hashlib.sha256(b"{" + body).hexdigest().encode()
    return b'{"content_sha256":"' + h + b'",' + body


def body_of(data):
    head = len(b'{"content_sha256":"') + 64 + 2
    assert data[:19] == b'{"content_sha256":"' and data[head - 2:head] == b'",'
    return data[head:]


def fixture_files():
    names = sorted(n for n in os.listdir(RESULTS) if n.endswith(".json") or n.endswith(".json.gz"))
    names = [n for n in names if n != "MANIFEST.json"]
    return [os.path.join(RESULTS, n) for n in names] + [CONCEPT_SET]


def text_of(path):
    with open(path, "rb") as f:
        raw = f.read()
    return gzip.decompress(raw) if path.endswith(".gz") else raw


def options_for(path):
    if path == CONCEPT_SET:
        return dict(split=L.CONCEPT_SPLIT, intern=())                  # the concept loader's options (_load)
    return {}


def split_file(path, limit=None, **options):
    """Open `path` with L1 (the limit variable when no limit is given), gzip by its name; the splitter's events."""
    if limit is None:
        limit = L.max_input_bytes()
    with L.open_limited(path, limit) as f:
        yield from L.split_stream(f, len(path) > 3 and path.endswith(".gz"), limit, **options)   # R52 on text paths


class TempDir(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="loadsplit-")

    def tearDown(self):
        for n in os.listdir(self.tmp):
            os.unlink(os.path.join(self.tmp, n))
        os.rmdir(self.tmp)

    def write(self, name, data):
        p = os.path.join(self.tmp, name)
        with open(p, "wb") as f:
            f.write(data)
        return p


class DigestAgreement(unittest.TestCase):
    def test_fixtures_digest_equals_v15_and_stored(self):
        files = fixture_files()
        self.assertGreaterEqual(len(files), 40)
        for path in files:
            with self.subTest(path=os.path.basename(path)):
                events = list(split_file(path, **options_for(path)))
                data = text_of(path)
                stored, digest = ref_digest(data)
                self.assertEqual(stored, digest)                            # the fixture is valid under v1.5
                s = L.Splitter(iter([data]), BIG, **options_for(path))
                list(s)
                self.assertEqual(s.digest, digest)
                self.assertEqual(s.content_sha256, stored)
                self.assertEqual(rebuild(events), json.loads(data))         # exactly the document's information
                self.assertEqual(events[-1], ("close", (), "}"))

    def test_concept_set_elements_split(self):
        events = list(split_file(CONCEPT_SET, **options_for(CONCEPT_SET)))
        items = [p for k, p, _ in events if k == "item"]
        self.assertIn(("scientific", "concepts"), items)

    def test_content_member_not_first_or_alone(self):
        for doc in ({"a": [1, 2], "content_sha256": None, "z": {"k": "v\n\u0001\u00e9"}},
                    {"a": 1, "content_sha256": None},
                    {"content_sha256": None},
                    {"content_sha256": None, "scientific": {"patterns": []}}):
            rest = {k: v for k, v in doc.items() if k != "content_sha256"}
            doc["content_sha256"] = hashlib.sha256((_ref_canon(rest) + "\n").encode()).hexdigest()
            data = (_ref_canon(doc) + "\n").encode()
            with self.subTest(doc=data[:40]):
                self.assertTrue(ref_accepts(data))
                _, s = split_bytes(data)
                self.assertEqual(s.digest, doc["content_sha256"])

    def test_wrong_or_missing_digest_refused(self):
        data = text_of(fixture_files()[0])
        bad = data[:19] + (b"0" if data[19:20] != b"0" else b"1") + data[20:]
        self.assertFalse(accepts(bad))
        self.assertFalse(accepts(b'{"a":1}\n'))
        self.assertFalse(accepts(b'{"content_sha256":1,"a":1}\n'))


class CanonicalGrammar(unittest.TestCase):
    BODY = b'"kind":"mining-result","scientific":{"arcs":[[0,1]],"patterns":[{"delta":1,"extent":[0,1,300]}]},"z":"x"}\n'

    def check(self, body, expected):
        data = certify(body)
        self.assertEqual(ref_accepts(data), expected, body)
        self.assertEqual(accepts(data), expected, body)

    def test_valid_base(self):
        self.check(self.BODY, True)

    def test_targeted_spellings(self):
        cases = [
            (b'"q":"\\"\\\\\\n\\t\\r\\u0001\\u001f\\u000b\x7f\xc3\xa9"}\n', True),
            (b'"q":"\\/"}\n', False), (b'"q":"\\u0041"}\n', False), (b'"q":"\\u001F"}\n', False),
            (b'"q":"\\u000a"}\n', False), (b'"q":"\\b"}\n', False), (b'"q":"\\ud800"}\n', False),
            (b'"q":"\x01"}\n', False), (b'"q":"\xff"}\n', False), (b'"q":"\xed\xa0\x80"}\n', False),
            (b'"q":1.0}\n', False), (b'"q":1e2}\n', False), (b'"q":-1}\n', False), (b'"q":-0}\n', False),
            (b'"q":01}\n', False), (b'"q":null}\n', False), (b'"q":NaN}\n', False), (b'"q":Infinity}\n', False),
            (b'"q":18446744073709551615}\n', True), (b'"q":18446744073709551616}\n', False),
            (b'"q":[18446744073709551615,0]}\n', True), (b'"q":[184467440737095516150]}\n', False),
            (b'"q":[99999999999999999999]}\n', False), (b'"q":{"x":true,"y":false}}\n', True),
            (b'"q":{"y":1,"x":2}}\n', False), (b'"q":{"x":1,"x":1}}\n', False), (b'"r":1,"q":2}\n', False),
            (b'"q":1,"q":1}\n', False), (b'"q": 1}\n', False), (b'"q":[1,2,]}\n', False), (b'"q":[1 ,2]}\n', False),
            (b'"q":1}', False), (b'"q":1}\n\n', False), (b'"q":1}\r\n', False), (b'"q":1}\nx', False),
            (b'"q":tru}\n', False), (b'"q":[true,false]}\n', True), (b'"\xc3\xa9":1,"\xe2\x82\xac":2}\n', True),
            (b'"\xe2\x82\xac":1,"\xc3\xa9":2}\n', False), (b'"scientific":{"patterns":[1,"x",[2],{}]}}\n', True),
            (b'"scientific":{"patterns":[]},"universe":{}}\n', True), (b'"scientific":[]}\n', True),
            (b'"scientific":{"patterns":{"a":1}}}\n', True), (b'"scientific":{"patterns":[,]}}\n', False),
        ]
        for body, expected in cases:
            with self.subTest(body=body):
                self.check(body, expected)

    def test_seeded_mutations_agree_with_v15(self):
        rng = random.Random(20261208)
        alphabet = b' \t\n"\\/,:[]{}0123456789-.eE+tfnulrsaxu\x00\x01\x7f\xc3\xa9\xff'
        base = body_of(text_of(os.path.join(RESULTS, "all_default_engine.json")))
        agree = accepted = 0
        for _ in range(1500):
            body = bytearray(base)
            for _ in range(rng.choice((1, 1, 2))):
                i = rng.randrange(len(body) - 2)
                op = rng.randrange(3)
                if op == 0:
                    body[i] = rng.choice(alphabet)
                elif op == 1:
                    body.insert(i, rng.choice(alphabet))
                else:
                    del body[i]
            data = certify(bytes(body))
            ref = ref_accepts(data)
            self.assertEqual(accepts(data), ref, bytes(body))
            agree += 1
            accepted += ref
        self.assertEqual(agree, 1500)
        self.assertGreater(accepted, 10)                  # some mutations stay canonical (e.g. a digit changed)


class Refusals(TempDir):
    def test_truncated_json_and_gz(self):
        data = text_of(os.path.join(RESULTS, "all_default_engine.json"))
        for cut in (0, 1, 50, len(data) // 2, len(data) - 2, len(data) - 1):
            with self.subTest(cut=cut):
                p = self.write("t.json", data[:cut])
                with self.assertRaises(L.InvalidFile):
                    list(split_file(p))
        gz = gzip.compress(data)
        for cut in (10, len(gz) // 2, len(gz) - 1):
            with self.subTest(gzcut=cut):
                p = self.write("t.json.gz", gz[:cut])
                with self.assertRaises(L.InvalidFile):
                    list(split_file(p))

    def test_gz_second_member_or_trailing_bytes(self):
        data = text_of(os.path.join(RESULTS, "all_default_engine.json"))
        for raw in (gzip.compress(data) + gzip.compress(b""), gzip.compress(data) + b"\x00", data):
            p = self.write("t.json.gz", raw)
            with self.assertRaises(L.InvalidFile):
                list(split_file(p))
        p = self.write("ok.json.gz", gzip.compress(data))
        self.assertEqual(list(split_file(p))[-1], ("close", (), "}"))

    def test_oversize_file_text_and_limit_variable(self):
        data = text_of(os.path.join(RESULTS, "all_default_engine.json"))
        p = self.write("t.json", data)
        with self.assertRaises(L.LimitRefusal) as c:
            list(split_file(p, limit=len(data) - 1))
        self.assertEqual(c.exception.args[0], L.TOO_LARGE)
        self.assertEqual(list(split_file(p, limit=len(data)))[-1][0], "close")
        padded = certify(b'"q":"' + b"x" * 200000 + b'"}\n')                # compresses far below its text size
        g = self.write("t.json.gz", gzip.compress(padded))
        self.assertLess(os.path.getsize(g), 10000)
        with self.assertRaises(L.LimitRefusal) as c:
            list(split_file(g, limit=100000))
        self.assertEqual(c.exception.args[0], L.TOO_LARGE)
        self.assertEqual(list(split_file(g, limit=len(padded)))[-1][0], "close")
        with self.assertRaises(L.LimitRefusal):
            split_bytes(padded, piece=4096, limit=len(padded) - 1)
        old = os.environ.get(L.LIMIT_VARIABLE)
        try:
            for bad in ("", "0", "-1", "1e3", " 5", "\u0661"):
                os.environ[L.LIMIT_VARIABLE] = bad
                with self.assertRaises(L.LimitRefusal):
                    L.max_input_bytes()
            os.environ[L.LIMIT_VARIABLE] = str(len(data) - 1)
            with self.assertRaises(L.LimitRefusal):
                list(split_file(p))
        finally:
            if old is None:
                os.environ.pop(L.LIMIT_VARIABLE, None)
            else:
                os.environ[L.LIMIT_VARIABLE] = old

    def test_raw_bytes_are_held_to_the_limit(self):
        """L1: the raw byte count is held to the limit where no file size is checked (a stream): text <= limit < raw."""
        text = random.Random(7).randbytes(500)
        raw = gzip.compress(text, mtime=0)
        self.assertLess(len(text), len(raw))
        with self.assertRaises(L.LimitRefusal) as c:
            b"".join(L.text_pieces(io.BytesIO(raw), True, len(text)))
        self.assertEqual(c.exception.args[0], L.TOO_LARGE)
        self.assertEqual(b"".join(L.text_pieces(io.BytesIO(raw), True, len(raw))), text)

    def test_over_deep_refused_with_small_limit(self):
        self.assertEqual(L.MAX_DEPTH, 64)
        # depth counted as v1.5 does: the top-level object is level 1. No 65-level input is made here.
        for depth_limit in (3, 4, 6):
            inner = b"[" * (depth_limit - 1) + b"1" + b"]" * (depth_limit - 1)
            ok = certify(b'"q":' + inner + b'}\n')
            deep = certify(b'"q":[' + inner + b']}\n')
            sci_ok = certify(b'"scientific":{"patterns":[' + b"[" * (depth_limit - 3) + b"1"
                             + b"]" * (depth_limit - 3) + b']}}\n')
            sci_deep = certify(b'"scientific":{"patterns":[' + b"[" * (depth_limit - 2) + b"1"
                               + b"]" * (depth_limit - 2) + b']}}\n')
            with self.subTest(limit=depth_limit):
                self.assertTrue(accepts(ok, max_depth=depth_limit))
                self.assertTrue(accepts(sci_ok, max_depth=depth_limit))
                for d in (deep, sci_deep):
                    with self.assertRaises(L.LimitRefusal) as c:
                        split_bytes(d, max_depth=depth_limit)
                    self.assertEqual(c.exception.args[0], L.TOO_DEEP)
                    with self.assertRaises(L.LimitRefusal):
                        split_bytes(d, piece=1, max_depth=depth_limit)
        with self.assertRaises(L.LimitRefusal):                              # brackets inside strings do not count
            split_bytes(certify(b'"q":[[["[[[[[["]]]}\n'), max_depth=3)
        self.assertTrue(accepts(certify(b'"q":[["[[[[[["]]}\n'), max_depth=3))

    def test_content_check_hook(self):
        data = text_of(os.path.join(RESULTS, "all_default_engine.json"))
        self.assertTrue(L.content_check(iter([data[:100], data[100:]])))          # Pass J: L1-L2 only, no limit
        self.assertFalse(L.content_check(iter([data[:-3] + b"]}\n"])))
        self.assertFalse(L.content_check(iter([data[:-1]])))


class SameElements(unittest.TestCase):
    def test_gz_and_json_same_events(self):
        pairs = 0
        for path in fixture_files():
            if path.endswith(".json") and os.path.exists(path + ".gz"):
                with self.subTest(path=os.path.basename(path)):
                    self.assertEqual(list(split_file(path)), list(split_file(path + ".gz")))
                    pairs += 1
        self.assertGreaterEqual(pairs, 10)

    def test_every_piece_size_same_events(self):
        data = text_of(os.path.join(RESULTS, "all_three_settings_engine.json"))
        whole, s0 = split_bytes(data)
        for piece in (1, 2, 3, 7, 64, 1000):
            with self.subTest(piece=piece):
                events, s = split_bytes(data, piece=piece)
                self.assertEqual(events, whole)
                self.assertEqual(s.digest, s0.digest)
        big = certify(b'"q":[18446744073709551615,"\\u0001\xc3\xa9",12345678901234567890],'
                      b'"scientific":{"patterns":[{"extent":[18446744073709551615]}]}}\n')
        bad = certify(b'"q":[184467440737095516150]}\n')
        for piece in (1, 2, 5, 11):
            self.assertEqual(split_bytes(big, piece=piece)[0], split_bytes(big)[0])
            with self.assertRaises(L.InvalidFile):
                split_bytes(bad, piece=piece)

    def test_events_in_document_order(self):
        events = list(split_file(os.path.join(RESULTS, "all_default_engine.json")))
        top = [p[0] for k, p, _ in events if len(p) == 1 and k in ("member", "open")]
        self.assertEqual(top, sorted(top))
        self.assertLess(top.index("scientific"), top.index("universe"))
        self.assertIn(("open", ("scientific", "patterns"), "["), events)
        self.assertEqual(sum(1 for k, p, _ in events if k == "item" and p == ("scientific", "patterns")),
                         len(json.loads(text_of(os.path.join(RESULTS, "all_default_engine.json")))["scientific"]["patterns"]))


class Interning(unittest.TestCase):
    def test_shared_ints_and_types_kept(self):
        body = (b'"scientific":{"graph_patterns":[{"extent":[1000,70000]}],"patterns":[{"delta":1,"extent":[1000,70000]},'
                b'{"delta":2,"extent":[70000,1000,5]},{"delta":3,"extent":[true,1000]},{"delta":4,"extent":["1000"]}]}}\n')
        events, _ = split_bytes(certify(body))
        pats = [x for k, p, x in events if k == "item" and p == ("scientific", "patterns")]
        gp = [x for k, p, x in events if k == "item" and p == ("scientific", "graph_patterns")][0]
        self.assertIs(pats[0]["extent"][0], pats[1]["extent"][1])
        self.assertIs(pats[0]["extent"][1], pats[1]["extent"][0])
        self.assertIs(gp["extent"][0], pats[0]["extent"][0])
        self.assertIs(type(pats[2]["extent"][0]), bool)                     # never turned into 1
        self.assertEqual(pats[2]["extent"], [True, 1000])
        self.assertEqual(pats[3]["extent"], ["1000"])
        events2, _ = split_bytes(certify(body), intern=())
        self.assertEqual(rebuild(events2), rebuild(events))
        self.assertIsNot(rebuild(events2)["scientific"]["patterns"][0]["extent"][0],
                         rebuild(events2)["scientific"]["patterns"][1]["extent"][1])


def write_synthetic(path, patterns, members=100, gz=False):
    """A canonical self-certified result-like document with `patterns` patterns of `members` members (values 300 and
    up, above CPython's cached small ints), written in pieces; never held whole."""
    def body():
        yield b'"kind":"mining-result","scientific":{"arcs":[],"final_threshold":1,"graph_patterns":[],"patterns":['
        for i in range(patterns):
            lo = 300 + i % 50
            yield (b"," if i else b"") + b'{"delta":1,"extent":[' + b",".join(b"%d" % x for x in range(lo, lo + members)) + b"]}"
        yield b']},"universe":{"input_graph_count":500}}\n'
    h = hashlib.sha256(b"{")
    for piece in body():
        h.update(piece)
    f = gzip.open(path, "wb", compresslevel=1) if gz else open(path, "wb")
    with f:
        f.write(b'{"content_sha256":"' + h.hexdigest().encode() + b'",')
        for piece in body():
            f.write(piece)


class Memory(TempDir):
    def peak_of_split(self, path):
        tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            n = 0
            for kind, _, _ in split_file(path):
                n += kind == "item"
            return tracemalloc.get_traced_memory()[1], n
        finally:
            tracemalloc.stop()

    def test_bounded_growth_streaming(self):
        old = L.PIECE
        L.PIECE = 1 << 16                     # 64 KiB pieces, so the bound is visible on a small, fast file
        try:
            for gz in (False, True):
                name = "s.json.gz" if gz else "s.json"
                small, big = os.path.join(self.tmp, "small-" + name), os.path.join(self.tmp, "big-" + name)
                write_synthetic(small, 1000, gz=gz)
                write_synthetic(big, 4000, gz=gz)
                text_big = len(text_of(big))
                peak_small, n_small = self.peak_of_split(small)
                peak_big, n_big = self.peak_of_split(big)
                with self.subTest(gz=gz):
                    self.assertEqual((n_small, n_big), (1000, 4000))
                    self.assertGreater(text_big, 1_500_000)
                    self.assertLess(peak_big, 1 << 20)                              # well under the 1.5+ MB text
                    self.assertLess(peak_big, peak_small + (128 << 10))             # 4x the file, no growth
                print("\nloadsplit memory (gz=%s): text %d B; traced peak %d B (1,000 patterns) vs %d B (4,000)"
                      % (gz, text_big, peak_small, peak_big), file=sys.stderr)
        finally:
            L.PIECE = old

    def test_kept_result_about_one_slot_per_member(self):
        path = os.path.join(self.tmp, "keep.json")
        write_synthetic(path, 2000, members=200)          # 400,000 members
        per_member = {}
        for label, intern in (("interned", L.RESULT_INTERN), ("plain", ())):
            tracemalloc.start()
            try:
                kept = [x for k, p, x in split_file(path, intern=intern) if k == "item"]
                per_member[label] = tracemalloc.get_traced_memory()[0] / 400000
            finally:
                tracemalloc.stop()
            self.assertEqual(len(kept), 2000)
            del kept
        print("\nloadsplit kept result: %.1f B/member interned, %.1f B/member without" %
              (per_member["interned"], per_member["plain"]), file=sys.stderr)
        self.assertLess(per_member["interned"], 12)       # 8-byte slot + per-pattern dict and list, amortised
        self.assertGreater(per_member["plain"], 30)       # each member its own int object


if __name__ == "__main__":
    unittest.main()
