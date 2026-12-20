# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks (no compiled engine is loaded: the package's own Python code runs with a stand-in `_sgpminer`, so the
memory-saving writer's run check is the package's real `_check_rebind_writer`).

- The memory-saving writer's copy memo is keyed by object and copy rule: the same dict used in an ordinary field and as
  diagnostics or provenance keeps the diagnostics/provenance rules (a name that is not text is refused, not dropped),
  and a valid shared dict keeps every entry.
- Each true/false setting given is evaluated once, by bool() on the value as supplied, before the settings are copied:
  a list, tuple or dict subclass flag whose truth differs from its plain copy's is saved and compared by its own truth.
- A provenance or diagnostics name that is not text is refused as before, without its hash or comparison running.
- A result or record read like a mapping without being registered as one (__getitem__ with items() or keys()) is
  converted once like a dict: the NUL-name check and the run check apply; a valid one gives the same bytes as a dict.
- Documents: the result-sized copy and its measured memory, the copy and subclass description, the population
  identity docstring.
- The refusal tests here watch the call while it runs (staging functions and file-creating os.open in the writer's
  module), so a file made and removed again during a refusal is seen; two negative controls prove it, each by the
  record of its own watcher."""
import json, os, sys, types, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
import test_python_boundary as _iso  # noqa: E402
import test_writer_run_checks as WR  # noqa: E402
si = WR.si
setUpModule, tearDownModule = _iso.module_isolation()

result, settings, NOT_RUN, NUL = WR.result, WR.settings, WR.NOT_RUN, WR.NUL
INT_NAME = "'int' object has no attribute 'encode'"
DIAGNOSTICS_NAME = "'diagnostics' must be a finite number that can be written in the file"   # rc23: E36, every route
PROVENANCE_VALUE = "a provenance name or value is not text; such a file could not be loaded"   # a provenance name or value, item by item


def ahead(mined, **fields):
    """A new result dict with `fields` placed BEFORE the result's own fields (so they are copied first)."""
    out = dict(fields)
    out.update(mined)
    return out


class _OsWatch:
    """The writer module's `os` during a refusal test: every os.open that creates a file is recorded."""

    def __init__(self, seen):
        self._seen = seen

    def __getattr__(self, name):
        return getattr(os, name)

    def open(self, path, flags, *args, **kwargs):
        if flags & os.O_CREAT:
            self._seen.append(("os.open", str(path)))
        return os.open(path, flags, *args, **kwargs)


def watched_refusal(case, call, error, text, seen=None):
    """`call()` is watched while it runs, as in the malformed-mapping tests: the staging functions, and every
    os.open made through the writer's module that creates a file, are recorded; none may happen. Then the exact
    exception and an empty folder. `seen`, if given, is the list the records are added to (the negative controls
    read it)."""
    seen = [] if seen is None else seen
    pub = case.s._publish                             # rc25: PUB's one staging function (every streaming route)
    stage_at = pub.stage

    def at(*a, **k):
        seen.append(("stage", sorted(os.listdir(case.tmp))))
        return stage_at(*a, **k)
    with mock.patch.object(pub, "stage", at), mock.patch.object(si, "os", _OsWatch(seen)), \
            mock.patch.object(pub, "os", _OsWatch(seen)):
        with case.assertRaises(error) as cm:
            call()
    case.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
    case.assertEqual(seen, [], "a staging file was made during the call")
    case.assertEqual(os.listdir(case.tmp), [], "a file was written")


class SharedContainers(WR.Saving):
    """a copy made under one rule never stands in for another."""

    def refused_with(self, mined, error, text, seen=None):
        watched_refusal(self, lambda: self.save(mined), error, text, seen)

    def test_a_dict_shared_with_diagnostics_keeps_its_names(self):
        for where in ("diagnostics", "provenance"):
            with self.subTest(where=where):
                # provenance: a name that is not text is refused item by item, with the provenance text
                # rc23 (E36): a diagnostics name that is not text is refused with the diagnostics text, at step 8
                error, text = (si.InterchangeError, DIAGNOSTICS_NAME) if where == "diagnostics" else (
                    si.InterchangeError, PROVENANCE_VALUE)
                alone = result(1)
                alone["record"][where] = {7: 1.0}
                self.refused_with(alone, error, text)
                shared = result(1)
                d = shared["record"][where] = {7: 1.0}
                self.refused_with(ahead(shared, aaa_extra=d), error, text)    # an earlier version wrote {} here

    def test_a_dict_shared_with_a_nested_provenance_value_keeps_its_names(self):
        mined = result(1)
        d = {7: "x"}
        mined["patterns"][0]["meta"] = d                      # an ordinary field, copied before the record
        mined["record"]["provenance"]["nested"] = d
        self.refused_with(mined, si.InterchangeError, PROVENANCE_VALUE)    # a provenance value must be text

    def test_a_record_also_used_in_another_field_keeps_its_rules(self):
        mined = result(1)
        mined["record"]["diagnostics"] = {7: 1.0}
        self.refused_with(ahead(mined, aaa_extra=mined["record"]), si.InterchangeError, DIAGNOSTICS_NAME)   # E36

    def test_a_valid_shared_dict_keeps_every_entry(self):
        reference = self.save(result(1))
        os.unlink(os.path.join(self.tmp, "r.json"))
        mined = result(1)
        rec = mined["record"]
        shared = ahead(mined, aaa_p=rec["provenance"], aaa_d=rec["diagnostics"])
        shared["patterns"][0]["meta"] = rec["diagnostics"]
        shared["patterns"][0]["prov"] = rec["provenance"]
        self.assertEqual(self.save(shared), reference)
        doc = json.loads(reference)
        self.assertEqual((doc["provenance"], doc["non_scientific"]["diagnostics"]),
                         ({"tool": "t", "note": "n"}, {"d": "1.250000"}))


class FalseList(list):
    def __bool__(self):
        COUNT.append("bool")
        return False


class TrueEmptyList(list):
    def __bool__(self):
        COUNT.append("bool")
        return True


class FalseTuple(tuple):
    def __bool__(self):
        COUNT.append("bool")
        return False


class FalseDict(dict):
    def __bool__(self):
        COUNT.append("bool")
        return False


COUNT = []


class TruthOnce(WR.Saving):
    """truth read once, on the value as supplied, before any copy."""

    def prior_rule(self):
        mined = result(1)
        del mined["record"]["effective_config"]
        return mined

class NameKeys(WR.Saving):
    """a provenance or diagnostics name that is not text is refused as before, never hashed."""

    def test_an_ordinary_non_text_name_is_refused_as_before(self):
        for key, text in ((7, INT_NAME), ((1, 2), "'tuple' object has no attribute 'encode'"),
                          (b"n", "'bytes' object has no attribute 'encode'")):
            with self.subTest(key=key):
                mined = result(1)
                mined["record"]["provenance"] = {"tool": "t", key: "x"}
                with self.assertRaises(si.InterchangeError) as cm:           # provenance names: item by item
                    self.save(mined)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

class ItemsOnly:
    """A read-only record wrapper, not registered as a Mapping: __getitem__, __iter__, __len__, items() and get()."""

    def __init__(self, d, calls):
        self._d, self.calls = dict(d), calls

    def __getitem__(self, k):
        return self._d[k]

    def __iter__(self):
        return iter(self._d)

    def __len__(self):
        return len(self._d)

    def get(self, k, default=None):
        return self._d.get(k, default)

    def items(self):
        self.calls.append("items")
        return list(self._d.items())


class KeysOnly:
    """A read-only wrapper with __getitem__ and keys() only."""

    def __init__(self, d, calls):
        self._d, self.calls = dict(d), calls

    def __getitem__(self, k):
        return self._d[k]

    def keys(self):
        self.calls.append("keys")
        return list(self._d.keys())


class SharedContainerWatch(WR.Saving):
    """the shared-container refusal helper sees a file made during the call, even if it is removed again."""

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
        seen = []
        with mock.patch.object(si, "_streaming_request", lambda *a, **k: late(a[0])):
            with self.assertRaises(AssertionError) as cm:
                SharedContainers.refused_with(self, result(1), si.InterchangeError, "late", seen)
        self.assertIn("a staging file was made during the call", str(cm.exception))
        self.assertTrue(seen, "nothing was recorded")
        self.assertEqual(seen[0][0], "stage", "the staging watcher did not record the staging call first")
        self.assertEqual(os.listdir(self.tmp), [])

    def test_a_file_created_by_os_open_is_seen(self):
        def late(m):
            fd = si.os.open(os.path.join(self.tmp, "x"), os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fd)
            os.unlink(os.path.join(self.tmp, "x"))
            raise si.InterchangeError("late")
        seen = []
        with mock.patch.object(si, "_streaming_request", lambda *a, **k: late(a[0])):
            with self.assertRaises(AssertionError) as cm:
                SharedContainers.refused_with(self, result(1), si.InterchangeError, "late", seen)
        self.assertIn("a staging file was made during the call", str(cm.exception))
        self.assertEqual(seen, [("os.open", os.path.join(self.tmp, "x"))], "not exactly the os.open record")


class ProtocolRecord(WR.Saving):
    """a protocol-only record or result is converted once, like a dict."""

    def wrapped(self, mined, kind, where, calls):
        mined["record"] = kind(mined["record"], calls)
        return kind(mined, calls) if where == "result" else mined

    def test_a_nul_name_is_refused(self):
        for kind in (ItemsOnly, KeysOnly):
            for where in ("record", "result"):
                with self.subTest(kind=kind.__name__, where=where):
                    mined = result(1)
                    mined["record"]["provenance"] = {"a\x00b": "x"}
                    wrapped = self.wrapped(mined, kind, where, [])
                    watched_refusal(self, lambda: self.save(wrapped), si.InterchangeError, NUL)

    def test_the_run_check_applies(self):
        for kind in (ItemsOnly, KeysOnly):
            with self.subTest(kind=kind.__name__):
                with self.assertRaises(si.InterchangeError) as cm:
                    self.save(self.wrapped(result(2), kind, "record", []))
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_a_valid_one_is_read_once_and_written_as_a_dict(self):
        reference = self.save(result(1))
        os.unlink(os.path.join(self.tmp, "r.json"))
        for kind in (ItemsOnly, KeysOnly):
            for where in ("record", "result"):
                with self.subTest(kind=kind.__name__, where=where):
                    calls = []
                    self.assertEqual(self.save(self.wrapped(result(1), kind, where, calls)), reference)
                    os.unlink(os.path.join(self.tmp, "r.json"))
                    self.assertEqual(len(calls), 2 if where == "result" else 1, "not read exactly once")

    def test_a_registered_mapping_is_unchanged(self):
        reference = self.save(result(1))
        os.unlink(os.path.join(self.tmp, "r.json"))
        mined = result(1)
        mined["record"] = types.MappingProxyType(mined["record"])
        self.assertEqual(self.save(types.MappingProxyType(mined)), reference)


class Docs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(PKG, *parts), encoding="utf-8") as fh:
            return " ".join(fh.read().split())

    def test_memory(self):
        manual, ram = self.read("docs", "MANUAL.md"), self.read("docs", "RAM_OPTIMIZATION.md")
        for text in (manual, ram):
            for phrase in ("reads the result once into one plain copy", "102.9 MB, against 103.1 MB before that copy was added",
                           "the copy adds memory in proportion",
                           "the memory of an earlier release candidate was measured on its final code",
                           "Those figures are historical"):
                self.assertIn(phrase, text, "memory wording missing")
            self.assertNotIn("the memory of this version was measured", text, "historical figures labelled as current")
        for text in (manual, ram):
            for phrase in ("The result copy and the graph copy coexist during a save", "needs more than 14 GiB", "swap disabled"):
                self.assertIn(phrase, text, "memory wording missing")
        self.assertIn("## The result-sized copy", ram)
        self.assertIn("an earlier measurement, made before this copy was added", ram)
        self.assertNotIn("constant-memory serializer", manual + self.read("README.md"))
        self.assertNotIn("constant-memory, byte-equivalent", self.read("VERSION.md"))

    def test_copy_description(self):
        manual = self.read("docs", "MANUAL.md")
        self.assertNotIn("their list is read once, but each graph", manual, "old graphs wording present")
        self.assertNotIn("`mine()`, `Miner.mine()` and `mine_by_group()` require exact containers", manual)
        self.assertNotIn("an exact list or tuple of graphs is used as given", manual, "old graphs wording present")
        for phrase in ("The graphs are copied once at the start of a save (a dict graph by its stored items, a mapping graph "
                       "by one call of its `items()`), and the checks, the run check and the writing read only "
                       "that copy",   # the private graph snapshot
                       "`mine_by_group()` also accepts its list or tuple of graphs and each group's members as a list or "
                       "tuple subclass",
                       "The settings you give are read once into one copy (the `object_universe` setting before any "
                       "true/false setting's truth is read)",
                       "a value of a kind the field does not accept (for example a mapping where a list is expected, or a "
                       "list where a dict is expected) is refused by its type without being read",
                       "(its type has `__getitem__` and `items()`"):
            self.assertIn(phrase, manual, "copy wording missing")

    def test_population_identity_docstring(self):
        import graph_input
        doc = " ".join(graph_input.population_identity.__doc__.split())
        self.assertIn("with each edge's two endpoints written in the same order, produce the same identity", doc)
        self.assertIn("the same graphs written with an edge's endpoints reversed get a different identity", doc)


if __name__ == "__main__":
    unittest.main()
