# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""rc25 Fix 1, item 4: check sites that the Step 5 replay did not reach, each reached here through a PUBLIC route.
No compiled engine is loaded (the package's own Python code with the stand-in `_sgpminer`, test_python_boundary).

- The loader's number rules (sgpminer/_loadsplit.py): a number written with an exponent (`1e0`) reaches the parser's
  float hook and is refused; a run of 20 digits is held to 2^64 - 1 before it is parsed. Each file differs from a valid
  file in that one number only, with its content hash made correct, so the number is the only fault.
- The exclusive copy fallback (sgpminer/_publish.py): where a hard link cannot be made, the verified staged file is
  copied to a NEW file and read once more; a copy that does not verify is removed and the save refused.
(The label resolution `_rules.label_from` is reached through sgpminer.mine in test_rebind_checks, and the durability
class through save_result_streaming in test_rc25_streaming_publication F13.)"""
import errno
import hashlib
import os
import re
import sys
import unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import streaming_interchange as si  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
import test_writer_run_checks as WR  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

VALID = os.path.join(HERE, "data", "interchange_1x", "first3_default_streaming.json")
FIRST_ARC = b'"arcs":[[0,1],'


def edited(number):
    """The valid file with its first arc's second member written as `number` (bytes) and a correct content hash."""
    with open(VALID, "rb") as fh:
        data = fh.read()
    assert data.count(FIRST_ARC) == 1
    data = data.replace(FIRST_ARC, b'"arcs":[[0,' + number + b"],")
    head = re.match(rb'\{"content_sha256":"[0-9a-f]{64}",', data)
    body = b"{" + data[head.end():]
    return b'{"content_sha256":"' + hashlib.sha256(body).hexdigest().encode() + b'",' + data[head.end():]


class LoaderNumbers(_iso.Base):
    def split(self):
        import importlib
        return importlib.import_module(self.s.__name__ + "._loadsplit")      # the loader module the package uses

    def load(self, data):
        path = os.path.join(self._tmp, "r.json")
        with open(path, "wb") as fh:
            fh.write(data)
        return self.s.load_result(path)

    def test_the_edit_method_keeps_a_valid_file_valid(self):
        with open(VALID, "rb") as fh:
            self.assertEqual(edited(b"1"), fh.read())                  # the same number: the same bytes
        self.assertTrue(self.load(edited(b"1"))["arcs"])

    def test_a_number_with_an_exponent_is_refused(self):
        for number in (b"1e0", b"0e1", b"2e3"):
            with self.subTest(number=number), mock.patch.object(self.split(), "_no_value",
                                                                wraps=self.split()._no_value) as hook:
                with self.assertRaises(self.s.Error):
                    self.load(edited(number))
                self.assertTrue(hook.called, "the float hook was not reached")

    def test_a_run_of_twenty_digits_is_held_to_the_64_bit_range(self):
        over = str(1 << 64).encode()                                   # 20 digits, one more than 2^64 - 1
        top = str((1 << 64) - 1).encode()                              # 20 digits, the largest whole number written
        for number, scan_ok in ((over, False), (top, True)):
            with self.subTest(number=number), mock.patch.object(self.split(), "_uint_run_ok",
                                                                wraps=self.split()._uint_run_ok) as rule:
                with self.assertRaises(self.s.Error):                  # 2^64 - 1 is no arc of a 3-pattern result
                    self.load(edited(number))
                self.assertTrue(rule.called)
                self.assertEqual(rule.call_args_list[0].args[0], number)
                self.assertIs(self.split()._uint_run_ok(number), scan_ok)


class CopyFallback(WR.Saving):
    def save(self, name, exclusive):
        path = os.path.join(self.tmp, name)
        with mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            si.save_result_streaming(WR.result(1), WR.GRAPHS, path, label_scheme=WR.RAW, exclusive=exclusive,
                                     **WR.settings())
        with open(path, "rb") as fh:
            return fh.read()

    def no_link(self):
        def link(*a, **k):
            raise OSError(errno.EPERM, "Operation not permitted")
        return mock.patch.object(self.s._publish.os, "link", link)

    def test_an_exclusive_save_without_hard_links_is_copied(self):
        for name in ("c.json", "c.json.gz"):
            with self.subTest(name=name):
                copy = self.s._publish._copy_exclusive
                with self.no_link(), mock.patch.object(self.s._publish, "_copy_exclusive", wraps=copy) as fallback:
                    data = self.save(name, exclusive=True)
                self.assertTrue(fallback.called)
                self.assertEqual(data, self.save("plain_" + name, exclusive=False))
                self.assertEqual(sorted(n for n in os.listdir(self.tmp) if ".partial-" in n or n.startswith(".sgp-")), [])

    def test_a_copy_that_does_not_verify_is_removed_and_refused(self):
        real = self.s._publish.verify_stored
        seen = []

        def verify(fd, expected, *a):                                  # Pass J: (gz, keep_raw)
            seen.append(fd)
            if len(seen) == 2:                                         # the second pass: the published copy
                raise self.s._publish._Bad()
            return real(fd, expected, *a)
        remove = self.s._publish._remove_own
        with self.no_link(), mock.patch.object(self.s._publish, "verify_stored", verify), \
                mock.patch.object(self.s._publish, "_remove_own", wraps=remove) as removed:
            with self.assertRaises(si.InterchangeError):
                self.save("m.json", exclusive=True)
        self.assertEqual(len(seen), 2)
        self.assertTrue(removed.called)
        self.assertEqual(os.listdir(self.tmp), [], "the copy or a staged file was left")


if __name__ == "__main__":
    unittest.main()
