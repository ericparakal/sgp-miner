# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Size and nesting limits in sgpminer.fca.load and sgpminer.load_result. No engine is loaded: a stand-in `_sgpminer`
records calls (the stand-ins and valid files of test_fca_load_checks and test_load_result_checks are reused).

Only small files are made here. The 2 GiB default is tested by patching the default to a small value; the
SGP_MINER_MAX_INPUT_BYTES variable is tested with small values. Deep nesting uses at most a few thousand levels.
"""
import gzip, hashlib, importlib, os, shutil, stat, sys, tempfile, unittest
from unittest import mock

import test_fca_load_checks as F
import test_load_result_checks as R
import test_python_boundary as _iso  # noqa: E402  (stand-in isolation: the sgpminer modules are put back afterwards)
setUpModule, tearDownModule = _iso.module_isolation()

TOO_LARGE = "the input file is larger than the allowed size"
TOO_DEEP = "the input file is nested too deeply"
BAD_LIMIT = "SGP_MINER_MAX_INPUT_BYTES must be a positive whole number"
VAR = "SGP_MINER_MAX_INPUT_BYTES"
BAD_VALUES = ("", "0", "00", "-1", "+5", " 5", "5 ", "1.5", "1e9", "0x10", "abc", "٣", "5\n", "9" * 5000)


class Counted:
    """Wraps an open file; records the size asked for by each read."""
    def __init__(self, h, reads):
        self.h, self.reads = h, reads

    def read(self, n=-1):
        self.reads.append(n)
        return self.h.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.h.close()

    def __getattr__(self, name):
        return getattr(self.h, name)


def nested(depth):
    """A JSON list nested exactly `depth` levels deep."""
    return "[" * depth + "]" * depth


class Base(unittest.TestCase):
    route = None                                     # "fca" or "result"

    def setUp(self):
        F.engine_not_loaded()
        mod = F if self.route == "fca" else R
        self.s, self.e, self.pkgdir = mod.load_package()
        self.fca = self.s.fca
        self.lim = importlib.import_module("sgpminer._loadsplit")
        self.d = tempfile.mkdtemp()
        self.tmp = tempfile.mkdtemp()
        env = {k: v for k, v in os.environ.items() if k != VAR}
        env["TMPDIR"] = self.tmp
        self.env = mock.patch.dict(os.environ, env, clear=True)
        self.env.start()
        tempfile.tempdir = None

    def tearDown(self):
        self.env.stop()
        tempfile.tempdir = None
        F.engine_not_loaded()
        sys.path.remove(self.pkgdir)
        shutil.rmtree(self.pkgdir)
        shutil.rmtree(self.d)
        shutil.rmtree(self.tmp)

    def valid(self):
        return F.finish(F.valid_doc()) if self.route == "fca" else R.finish(R.valid_doc())

    def write(self, raw, name):
        p = os.path.join(self.d, name)
        with open(p, "wb") as f:
            f.write(raw)
        return p

    def call(self, p):
        return self.fca.load(p) if self.route == "fca" else self.s.load_result(p)

    def refused(self, p, msg):
        del self.e.CALLS[:]
        with self.assertRaises(self.s.Error) as cm:
            self.call(p)
        self.assertIs(type(cm.exception), self.s.Error)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertIsNone(cm.exception.__cause__)
        self.assertTrue(cm.exception.__suppress_context__)
        self.assertEqual([c for c in self.e.CALLS if c[0] != "canonical_serialization"], [])   # no compiled loader
        self.assertEqual(os.listdir(self.tmp), [])          # no private copy was made

    def accepted(self, p, raw):
        del self.e.CALLS[:]
        self.call(p)
        if self.route == "fca":                            # fca.load: the checked bytes reach the engine's loader
            self.assertEqual(len(self.e.CALLS), 1)
            self.assertEqual(self.e.CALLS[0][2], raw)      # the same bytes reach the engine (its one private copy)
        else:                                              # load_result (L-A): no compiled loader call
            self.assertEqual([c[0] for c in self.e.CALLS if c[0] != "canonical_serialization"], [])
        self.assertEqual(os.listdir(self.tmp), [])


class Limits:
    """The same tests for both routes."""

    # ---- valid files pass through unchanged -----------------------------------------------------------------
    def test_valid_plain_and_gzip_files_pass_with_default_limits(self):
        raw = self.valid()
        self.accepted(self.write(raw, "v.json"), raw)
        gz = gzip.compress(raw, mtime=0)
        self.accepted(self.write(gz, "v.json.gz"), gz)

    def test_default_limit_is_two_gib(self):
        self.assertEqual(self.lim.max_input_bytes(), 2 ** 31)           # rc25: the one limit of both loaders (LOADER)
        self.assertEqual(self.lim.MAX_INPUT_BYTES, 2 ** 31)
        self.assertEqual(self.lim.MAX_DEPTH, 64)

    # ---- size of the file -------------------------------------------------------------------------------------
    def test_default_limit_just_at_and_just_above_the_file_size(self):
        raw = self.valid()
        p = self.write(raw, "v.json")
        with mock.patch.object(self.lim, "MAX_INPUT_BYTES", len(raw)):
            self.accepted(p, raw)
        with mock.patch.object(self.lim, "MAX_INPUT_BYTES", len(raw) - 1):
            self.refused(p, TOO_LARGE)

    def test_variable_limit_just_at_and_just_above_the_file_size(self):
        raw = self.valid()
        p = self.write(raw, "v.json")
        os.environ[VAR] = str(len(raw))
        self.accepted(p, raw)
        os.environ[VAR] = str(len(raw) - 1)
        self.refused(p, TOO_LARGE)

    def test_variable_raises_the_default(self):
        raw = self.valid()
        p = self.write(raw, "v.json")
        with mock.patch.object(self.lim, "MAX_INPUT_BYTES", 10):
            self.refused(p, TOO_LARGE)
            os.environ[VAR] = "0000" + str(len(raw))          # leading zeros are still a whole number
            self.accepted(p, raw)
            os.environ[VAR] = "9" * 40
            self.accepted(p, raw)

    def test_compressed_file_size_is_limited_too(self):
        gz = gzip.compress(self.valid(), mtime=0)
        p = self.write(gz, "v.json.gz")
        os.environ[VAR] = str(len(gz) - 1)
        self.refused(p, TOO_LARGE)

    def test_message_has_no_path_or_number(self):
        raw = self.valid()
        p = self.write(raw, "secret-name-123.json")
        os.environ[VAR] = "7"
        with self.assertRaises(self.s.Error) as cm:
            self.call(p)
        self.assertNotIn("secret", str(cm.exception))
        self.assertFalse(any(ch.isdigit() for ch in str(cm.exception)))

    # ---- size of the decompressed text ------------------------------------------------------------------------
    def test_decompressed_text_just_at_and_just_above_the_limit(self):
        raw = self.valid()
        gz = gzip.compress(raw, mtime=0)
        self.assertLess(len(gz), len(raw) - 1)
        p = self.write(gz, "v.json.gz")
        os.environ[VAR] = str(len(raw))
        self.accepted(p, gz)
        os.environ[VAR] = str(len(raw) - 1)
        self.refused(p, TOO_LARGE)

    def test_decompression_stops_early(self):
        import zlib
        gz = gzip.compress(b'{"x":"' + b"0" * (4 << 20), mtime=0)  # 4 MB of text in a few kB (rc25: a valid prefix, so the
        # streaming loader reads on until the limit; a text invalid from its first byte is refused even earlier)
        p = self.write(gz, "bomb.json.gz")
        made = [0]
        real = zlib.decompressobj

        class Spy:
            def __init__(self, *a, **k):
                self.d = real(*a, **k)

            def decompress(self, data, max_length=0):
                out = self.d.decompress(data, max_length)
                made[0] += len(out)
                return out

            def flush(self, *a):
                out = self.d.flush(*a)
                made[0] += len(out)
                return out

            def __getattr__(self, name):
                return getattr(self.d, name)
        limit = len(gz) + 1000                                  # the file passes; its text does not
        os.environ[VAR] = str(limit)
        with mock.patch.object(self.lim, "PIECE", 512), mock.patch("zlib.decompressobj", Spy):
            self.refused(p, TOO_LARGE)
        self.assertGreater(made[0], limit)
        self.assertEqual(made[0], limit + 1)                    # never more than one byte past the limit

    def test_file_read_stops_early_when_its_size_is_not_known(self):
        raw = self.valid()
        p = self.write(raw * 4, "v.json")
        real_fstat = os.fstat
        reads = []

        def fake_fstat(fd):
            st = list(real_fstat(fd))
            st[0] = stat.S_IFIFO | 0o600
            return os.stat_result(st)
        os.environ[VAR] = str(len(raw))
        real_open = open

        def spy_open(f, *a, **k):
            h = real_open(f, *a, **k)
            return Counted(h, reads) if os.path.realpath(str(f)) == os.path.realpath(p) else h
        with mock.patch("os.fstat", fake_fstat), mock.patch("builtins.open", spy_open):
            self.refused(p, TOO_LARGE)
        self.assertTrue(reads and all(0 < n <= len(raw) + 1 for n in reads))
        self.assertLessEqual(sum(reads), len(raw) + 1)

    def test_regular_file_over_the_limit_is_refused_before_reading(self):
        raw = self.valid()
        p = self.write(raw, "v.json")
        reads = []
        real_open = open

        def spy_open(f, *a, **k):
            h = real_open(f, *a, **k)
            return Counted(h, reads) if os.path.realpath(str(f)) == os.path.realpath(p) else h
        os.environ[VAR] = "5"
        with mock.patch("builtins.open", spy_open):
            self.refused(p, TOO_LARGE)
        self.assertEqual(reads, [])

    # ---- the variable -----------------------------------------------------------------------------------------
    def test_bad_variable_values_are_refused_with_fixed_text(self):
        p = self.write(self.valid(), "v.json")
        for bad in BAD_VALUES:
            with self.subTest(bad=bad[:12]):
                os.environ[VAR] = bad
                self.refused(p, BAD_LIMIT)

    def test_bad_variable_is_refused_before_the_file_is_opened(self):
        os.environ[VAR] = "-1"
        self.refused(os.path.join(self.d, "missing.json"), BAD_LIMIT)

    # ---- nesting ----------------------------------------------------------------------------------------------
    def test_depth_64_is_parsed_and_65_is_refused_before_parsing(self):
        # rc25 (L3, _loadsplit.Splitter): the document is scanned as it is read, the top-level object counted, and each
        # member's value is parsed by json.loads only after its scan stayed within the limit (the key is parsed first)
        import json
        p64 = self.write(('{"d":' + nested(63) + "}\n").encode(), "d64.json")     # 64 levels with the top-level object
        p65 = self.write(('{"d":' + nested(64) + "}\n").encode(), "d65.json")     # 65 levels
        seen = []
        real = json.loads
        with mock.patch("json.loads", lambda t, **k: seen.append(t) or real(t, **k)):
            self.refused(p64, F.MSG if self.route == "fca" else R.MSG)   # parsed, then refused as invalid content
            self.assertEqual(seen, ['"d"', nested(63)])
            del seen[:]
            self.refused(p65, TOO_DEEP)
            self.assertEqual(seen, ['"d"'])                               # 65 never reached the parser

    def test_objects_and_lists_count_together_and_strings_are_skipped(self):
        mixed = "".join('{"a":[' for _ in range(33)) + "1" + "]}" * 33              # depth 66
        self.refused(self.write((mixed + "\n").encode(), "m.json"), TOO_DEEP)
        quoted = '["' + "[" * 100 + '\\"' + "{" * 100 + '"]'                        # depth 1; brackets in a string
        self.refused(self.write((quoted + "\n").encode(), "q.json"), F.MSG if self.route == "fca" else R.MSG)

    def test_deep_gzip_text_is_refused(self):
        self.refused(self.write(gzip.compress((nested(3000) + "\n").encode(), mtime=0), "d.json.gz"), TOO_DEEP)

    def test_brackets_inside_strings_of_a_valid_file_are_accepted(self):
        def tweak(d):
            d["provenance"]["k"] = "[" * 200 + '\\"{' * 100
        doc = (F if self.route == "fca" else R).valid_doc()
        tweak(doc)
        raw = (F if self.route == "fca" else R).finish(doc)
        try:
            self.accepted(self.write(raw, "s.json"), raw)
        except self.s.Error as e:
            self.fail("a valid file was refused: " + str(e))


class FcaLoadLimits(Limits, Base):
    route = "fca"


class LoadResultLimits(Limits, Base):
    route = "result"


class DepthScan(unittest.TestCase):
    """The nesting limit of the loaders' scanner (rc25: _loadsplit.Splitter with MAX_DEPTH, R61; it replaced
    fca._check_depth and fca._Limit): lists and objects counted together over the whole document, the top-level object
    included; text in strings skipped; a loop, not recursion; a refusal of its own class (LimitRefusal)."""
    def setUp(self):
        F.engine_not_loaded()
        self.s, self.e, self.pkgdir = F.load_package()
        self.lim = importlib.import_module("sgpminer._loadsplit")

    def tearDown(self):
        F.engine_not_loaded()
        sys.path.remove(self.pkgdir)
        shutil.rmtree(self.pkgdir)

    def scan(self, *values):
        """Every event of a canonical document whose members 'd0', 'd1', ... hold `values` (its depth: 1 + a value's)."""
        rest = ",".join('"d%d":%s' % (i, v) for i, v in enumerate(values)).encode() + b"}\n"
        head = b'{"content_sha256":"' + hashlib.sha256(b"{" + rest).hexdigest().encode() + b'",'
        return list(self.lim.Splitter([head + rest], 1 << 30))

    def test_scan_limits(self):
        self.scan(nested(63))                                # 64 levels with the top-level object
        self.scan('"' + "[" * 1000 + '"')
        self.scan(nested(63), nested(63))
        with self.assertRaises(self.lim.LimitRefusal) as cm:
            self.scan(nested(64))                            # 65 levels
        self.assertTrue(cm.exception.args)  # wording not compared (RD v1.0 §0.2)

    def test_scan_uses_no_recursion(self):
        self.scan("[]")                                      # the patterns are compiled before the limit is lowered
        old = sys.getrecursionlimit()
        sys.setrecursionlimit(200)
        try:
            with self.assertRaises(self.lim.LimitRefusal):
                self.scan(nested(3000))
            self.scan("[" + "[1]," * 3000 + "[]]")
        finally:
            sys.setrecursionlimit(old)

    def test_limit_is_not_a_value_error(self):
        self.assertFalse(issubclass(self.lim.LimitRefusal, (ValueError, self.lim.InvalidFile)))


if __name__ == "__main__":
    unittest.main()
