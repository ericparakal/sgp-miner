# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks (no compiled engine is loaded: the package's own Python code runs with a stand-in `_sgpminer`, as in
test_writer_mapping_checks).

- A result or record that is not a dict, whose items() (or keys()) does not give pairs, is refused with the writer's
  fixed "must each be a dict or a mapping" error, before the snapshot is built from it, before the run check and before
  any file is made; items given as pairs (tuples or lists) give the same bytes as before; the caller's own exception
  is kept.
- The refusal helper of test_writer_mapping_checks fails when a refusal comes after a staging file was made (even if it is
  removed again).
- Documents: the writer's text is passed on in chunks of about 1 MiB (no claim that it is never held), and the
  population identity is sensitive only to changes of its ordered representation (with the documented examples)."""
import collections, collections.abc, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
import test_python_boundary as _iso  # noqa: E402
import test_writer_run_checks as WR  # noqa: E402
import test_writer_mapping_checks as WM  # noqa: E402
si = WR.si
setUpModule, tearDownModule = _iso.module_isolation()

result, settings, NOT_RUN = WR.result, WR.settings, WR.NOT_RUN
NOT_A_MAPPING = WM.NOT_A_MAPPING


class Wrapper:
    """A read-only wrapper whose type has __getitem__ and items(); items() gives what `make` makes of the dict."""

    def __init__(self, d, make):
        self._d = dict(d)
        self._make = make

    def __getitem__(self, k):
        return self._d[k]

    def items(self):
        return self._make(self._d)


class KeysWrapper:
    """A wrapper whose type has __getitem__ and keys(); keys() gives what `make` makes of the dict."""

    def __init__(self, d, make):
        self._d = dict(d)
        self._make = make

    def __getitem__(self, k):
        return self._d[k]

    def keys(self):
        return self._make(self._d)


class Registered(collections.abc.Mapping):
    """A registered mapping whose items() returns the dict itself."""

    def __init__(self, d):
        self._d = dict(d)

    def __getitem__(self, k):
        return self._d[k]

    def __iter__(self):
        return iter(self._d)

    def __len__(self):
        return len(self._d)

    def items(self):
        return self._d


Pair = collections.namedtuple("Pair", "name value")


class MalformedItems(WM.Refusing):
    """items that are not pairs give the fixed refusal in both positions."""

    BAD = {"the dict itself": lambda d: d, "its keys": lambda d: list(d), "three entries": lambda d: [(k, v, 0) for k, v in d.items()],
           "one entry": lambda d: [(k,) for k in d], "two-character text": lambda d: ["ab" for _ in d],
           "not iterable": lambda d: 5, "None": lambda d: None}

    def place(self, mined, where, make):
        if where == "record":
            mined["record"] = make(mined["record"])
            return mined
        return make(mined)

    def test_items_that_are_not_pairs_are_refused(self):
        for name, bad in self.BAD.items():
            for where in ("result", "record"):
                with self.subTest(items=name, where=where):
                    self.refused_with(self.place(result(1), where, lambda d: Wrapper(d, bad)), si.InterchangeError, NOT_A_MAPPING)

    def test_a_registered_mapping_whose_items_are_not_pairs_is_refused(self):
        for where in ("result", "record"):
            with self.subTest(where=where):
                self.refused_with(self.place(result(1), where, Registered), si.InterchangeError, NOT_A_MAPPING)

    def test_keys_that_are_not_iterable_are_refused(self):
        for where in ("result", "record"):
            with self.subTest(where=where):
                self.refused_with(self.place(result(1), where, lambda d: KeysWrapper(d, lambda x: 5)), si.InterchangeError,
                                  NOT_A_MAPPING)

    def test_refused_before_the_snapshot_is_built_and_before_the_run_check(self):
        """A result or record that is not read as a mapping is refused while the save request is read: nothing is built
        from its items and the run check (the request's rechecks) never runs."""
        checked, copied = [], []
        real_rs_check, real_kept = self.s._rs_rechecks, self.s._kept      # rc25: the RULES reader's two

        def rs_check(*a, **k):
            checked.append(1)
            return real_rs_check(*a, **k)

        def kept(*a, **k):
            copied.append(1)
            return real_kept(*a, **k)
        for where in ("result", "record"):
            with self.subTest(where=where), mock.patch.object(self.s, "_rs_rechecks", rs_check), \
                    mock.patch.object(self.s, "_kept", kept):
                del checked[:], copied[:]
                mined = self.place(result(2), where, lambda d: Wrapper(d, lambda x: x))     # also other settings
                self.refused_with(mined, si.InterchangeError, NOT_A_MAPPING)
                self.assertEqual(checked, [], "the run check ran first")
                if where == "result":
                    self.assertEqual(copied, [], "a copy was made from the items first")

    def test_pairs_give_the_same_bytes(self):
        reference = self.reference()
        forms = {"tuples": lambda d: list(d.items()), "lists": lambda d: [[k, v] for k, v in d.items()],
                 "a generator": lambda d: ((k, v) for k, v in d.items()), "named tuples": lambda d: [Pair(k, v) for k, v in d.items()],
                 "a view": lambda d: d.items()}
        for name, make in forms.items():
            for where in ("result", "record"):
                with self.subTest(items=name, where=where):
                    self.assertEqual(self.save(self.place(result(1), where, lambda d: Wrapper(d, make))), reference)
                    os.unlink(os.path.join(self.tmp, "r.json"))
        for where in ("result", "record"):
            with self.subTest(keys=True, where=where):
                self.assertEqual(self.save(self.place(result(1), where, lambda d: KeysWrapper(d, lambda x: list(x)))), reference)
                os.unlink(os.path.join(self.tmp, "r.json"))

    def test_the_callers_own_error_is_kept(self):
        def broken(d):
            raise KeyError("x")
        for where in ("result", "record"):
            with self.subTest(where=where):
                self.refused_with(self.place(result(1), where, lambda d: Wrapper(d, broken)), KeyError, "'x'")


class RefusalWatch(WM.Refusing):
    """the refusal helper sees a staging file made during the call, even if it is removed again."""

    def test_a_refusal_after_staging_is_seen(self):
        def late(m):
            folder = os.open(self.tmp, os.O_RDONLY | os.O_DIRECTORY)
            try:
                fd, p = self.s._publish.stage(folder, "r.json.partial-", 8)
                os.close(fd)
                os.unlink(p, dir_fd=folder)
            finally:
                os.close(folder)
            raise si.InterchangeError("late")
        with mock.patch.object(si, "_streaming_request", lambda *a, **k: late(a[0])):
            with self.assertRaises(AssertionError) as cm:
                self.refused_with(result(1), si.InterchangeError, "late")
        self.assertIn("a staging file was made during the call", str(cm.exception))
        self.assertEqual(os.listdir(self.tmp), [])

    def test_a_file_created_by_os_open_is_seen(self):
        def late(m):
            fd = si.os.open(os.path.join(self.tmp, "x"), os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fd)
            os.unlink(os.path.join(self.tmp, "x"))
            raise si.InterchangeError("late")
        with mock.patch.object(si, "_streaming_request", lambda *a, **k: late(a[0])):
            with self.assertRaises(AssertionError) as cm:
                self.refused_with(result(1), si.InterchangeError, "late")
        self.assertIn("a staging file was made during the call", str(cm.exception))

    def test_an_ordinary_refusal_passes(self):
        mined = result(1)
        mined["record"]["provenance"]["meta"] = 5
        self.refused_with(mined, si.InterchangeError, WM.PROVENANCE_VALUE)


class Docs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(PKG, *parts), encoding="utf-8") as fh:
            return " ".join(fh.read().split())

    FILES = (("README.md",), ("VERSION.md",), ("docs", "RAM_OPTIMIZATION.md"), ("lib", "result_writer.py"),
             ("lib", "streaming_interchange.py"))
    CLAIMS = ("document is never held", "never held whole", "straight into the gzip stream", "never holds the document text", "no document in memory",
              "does not build the document in memory", "without building it in memory")

    def test_memory_text(self):
        for parts in self.FILES:
            with self.subTest(file="/".join(parts)):
                text = self.read(*parts)
                for claim in self.CLAIMS:
                    self.assertNotIn(claim, text, "claim present")
                self.assertIn("about 1 MiB", text)
        for parts in (("docs", "RAM_OPTIMIZATION.md"), ("lib", "streaming_interchange.py")):
            with self.subTest(file="/".join(parts)):
                text = self.read(*parts)
                self.assertIn("collected in a buffer and passed on, joined, when the buffer reaches about 1 MiB", text)
                self.assertIn("A single piece can be larger than that, and a document whose text is smaller than about 1 MiB "
                              "is held whole at that step", text)

    def test_population_identity_wording(self):
        import graph_input
        doc = " ".join(graph_input.population_identity.__doc__.split())
        manual = self.read("docs", "MANUAL.md")
        for text in (doc, manual):
            self.assertIn("sensitive only to changes that alter this ordered representation", text)
            self.assertIn("alters it in general, but not always", text)
            self.assertIn("Equal identities therefore show equal ordered representations, not the same graph order or vertex "
                          "numbering", text)
        self.assertNotIn("and so do the same graphs in another order or with other vertex numbering", doc)
        self.assertNotIn("So the same graphs in another order or with other vertex numbering also get a different identity",
                         manual)

    def test_the_documented_examples(self):
        import graph_input
        pid = lambda graphs: graph_input.population_identity({"graphs": graphs})
        a = {"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]], "object_id": "a"}
        b = {"vertex_labels": ["A", "B"], "edges": [[0, 1, "e"]], "object_id": "b"}
        c = {"vertex_labels": ["A", "C"], "edges": [[0, 1, "e"]]}
        self.assertEqual(pid([a, b]), pid([b, a]))                                        # same labels and edges swapped
        star = {"vertex_labels": ["C", "L", "L"], "edges": [[0, 1, "e"], [0, 2, "e"]]}
        self.assertEqual(pid([star]), pid([{"vertex_labels": ["C", "L", "L"], "edges": [[0, 2, "e"], [0, 1, "e"]]}]))
        self.assertNotEqual(pid([a, c]), pid([c, a]))                                     # the representation changes
        self.assertNotEqual(pid([a]), pid([{"vertex_labels": ["A", "B"], "edges": [[1, 0, "e"]]}]))   # endpoints reversed


if __name__ == "__main__":
    unittest.main()
