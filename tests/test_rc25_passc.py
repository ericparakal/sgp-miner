# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Removal pass C (duplication audit): observations of single implementations that no other test
observes directly (the controls of pass C found them unobserved). Stand-in engine only; no compiled engine is loaded."""
import hashlib, os, sys, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as _iso  # noqa: E402
import cli  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()


class ExtentRecord(unittest.TestCase):
    """D9: the command's one derivation of a pattern's extent record (patterns.json): the identifiers in extent order, and
    the SHA-256 of their sorted compact JSON list."""

    def test_the_extent_digest_is_of_the_sorted_identifiers(self):
        r = cli._extent_record(["g0", "g1", "g2"], [2, 0])
        self.assertEqual(r["extent"], ["g2", "g0"])
        self.assertEqual(r["extent_size"], 2)
        self.assertEqual(r["extent_sha256"], hashlib.sha256(b'["g0","g2"]').hexdigest())


class StoredItems(_iso.Base):
    """D8: the one reader of a list or tuple (or a subclass) by its stored items: none of the caller's methods runs."""

    def test_a_subclass_is_read_by_its_stored_items(self):
        class L(list):
            def __iter__(self):
                return iter(["not stored"])

        class T(tuple):
            def __iter__(self):
                return iter(["not stored"])
        self.assertEqual(self.s._stored(L([1, 2])), [1, 2])
        self.assertEqual(self.s._stored(T((3,))), [3])
        self.assertIsNone(self.s._stored({1: 2}))


class Spellings(_iso.Base):
    """R19: the memory-saving writer and the command read a setting's spelling by the package's one table (RULES)."""

    def test_every_spelling_of_the_table_is_accepted_and_others_refused(self):
        import streaming_interchange as si
        with mock.patch.dict(sys.modules, {"sgpminer": self.s}):
            for name, table in self.s._r.SPELLINGS.items():
                for given, canonical in table.items():
                    self.assertEqual(si._canonical(name, given), canonical)
                with self.assertRaises(si.InterchangeError):
                    si._canonical(name, "not-a-spelling")


class UniverseSkipMode(_iso.Base):
    """D5: an object universe snapshot is checked by RULES' R08 in the skip mode: True and False refused, every whole
    member below the graph count (also beside a value the binding decides), repeats only in a universe of whole
    numbers; the values the binding decides are left to it (sgpminer.Error; wording not compared)."""

    def test_the_skip_mode(self):
        snap = self.s._snap_universe
        for bad in ([0, 5, "a"], [0, True], [0, 0], [0, 7], range(0, 5)):
            with self.subTest(universe=bad), self.assertRaises(self.s.Error):
                snap(bad, 3, "m")
        for left in ([0, 0, "a"], [1.5], [0, "a"], [], range(0), [2, 0, 1], range(3)):
            with self.subTest(universe=left):
                self.assertEqual(list(snap(left, 3, "m")), list(left))


if __name__ == "__main__":
    unittest.main()
