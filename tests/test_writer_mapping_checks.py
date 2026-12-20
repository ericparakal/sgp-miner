# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks (no compiled engine is loaded: the package's own Python code runs with a stand-in `_sgpminer`, so the
memory-saving writer's run check is the package's real `_check_rebind_writer`).

- A provenance value that is not text is refused before any file is made (the package's load_result refuses such a
  file); text values, also of a text subclass, are written as before; a name that is not text keeps its own refusal.
- A result or record that the writer could not read as a mapping (for example a wrapper whose type has only
  `__getitem__`) is refused before any file is made; every accepted form gives the same bytes as before.
- Refusing a provenance or diagnostics name that is not text runs no attribute hook of the name's metaclass.
- Documents: the writer's memory grows with the result (no constant-memory claim; the graph-pattern documents are
  built as a list), the mapping-lookup limit, the writer's refusals, and the population identity's ordered
  representation."""
import json, os, sys, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
import test_python_boundary as _iso  # noqa: E402
import test_writer_run_checks as WR  # noqa: E402
import test_writer_copy_checks as WC  # noqa: E402
si = WR.si
setUpModule, tearDownModule = _iso.module_isolation()

result, settings, NOT_RUN, NUL = WR.result, WR.settings, WR.NOT_RUN, WR.NUL
PROVENANCE_VALUE = "a provenance name or value is not text; such a file could not be loaded"   # a provenance name or value, item by item
NOT_A_MAPPING = "the result and its record must each be a dict or a mapping; nothing was written"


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


class Refusing(WR.Saving):
    def refused_with(self, mined, error, text, **kw):
        """the call is watched while it runs: the staging functions, and every os.open made through
        the writer's module that creates a file, are recorded (with the folder's entries at that moment); none may
        happen. Then the exact exception and an empty folder."""
        seen = []
        pub = self.s._publish                         # rc25: PUB's one staging function (every streaming route)
        stage_at = pub.stage

        def at(*a, **k):
            seen.append(("stage", sorted(os.listdir(self.tmp))))
            return stage_at(*a, **k)
        with mock.patch.object(pub, "stage", at), mock.patch.object(si, "os", _OsWatch(seen)), \
                mock.patch.object(pub, "os", _OsWatch(seen)):
            with self.assertRaises(error) as cm:
                self.save(mined, **kw)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(seen, [], "a staging file was made during the call")
        self.assertEqual(os.listdir(self.tmp), [], "a file was written")

    def reference(self):
        data = self.save(result(1))
        os.unlink(os.path.join(self.tmp, "r.json"))
        return data


class Text(str):
    pass


class ProvenanceValues(Refusing):
    """save and load agree on provenance values."""

    def test_a_value_that_is_not_text_is_refused(self):
        for value in (5, 1.5, True, None, {"a": "b"}, ["x"], (1, 2), b"x"):
            with self.subTest(value=value):
                mined = result(1)
                mined["record"]["provenance"]["meta"] = value
                self.refused_with(mined, si.InterchangeError, PROVENANCE_VALUE)

    def test_a_value_in_a_read_only_provenance_is_refused(self):
        mined = result(1)
        mined["record"]["provenance"] = types.MappingProxyType({"tool": "t", "note": 5})
        self.refused_with(mined, si.InterchangeError, PROVENANCE_VALUE)

    def test_text_values_are_written_as_before(self):
        reference = self.reference()
        for prov in ({"tool": "t", "note": Text("n")}, types.MappingProxyType({"tool": "t", "note": "n"})):
            with self.subTest(kind=type(prov).__name__):
                mined = result(1)
                mined["record"]["provenance"] = prov
                self.assertEqual(self.save(mined), reference)
                os.unlink(os.path.join(self.tmp, "r.json"))
        self.assertEqual(json.loads(reference)["provenance"], {"tool": "t", "note": "n"})

    def test_a_name_that_is_not_text_keeps_its_refusal(self):
        mined = result(1)
        mined["record"]["provenance"] = {"tool": {"a": "b"}, 7: 5}
        self.refused_with(mined, si.InterchangeError, PROVENANCE_VALUE)        # the first fault in stored order

    def test_a_nul_name_is_refused_first(self):
        mined = result(1)
        mined["record"]["provenance"] = {"a\x00b": 5}
        self.refused_with(mined, si.InterchangeError, NUL)

    def test_provenance_values_are_checked_before_the_run_settings(self):
        """The record rules (a provenance value that is not text) come before the comparisons with the run."""
        mined = result(2)
        mined["record"]["provenance"]["meta"] = 5
        self.refused_with(mined, si.InterchangeError, PROVENANCE_VALUE)


class GetItemOnly:
    """A read-only wrapper whose type has only __getitem__; `items` is set on the object."""

    def __init__(self, d):
        self._d = dict(d)
        self.items = self._d.items

    def __getitem__(self, k):
        return self._d[k]


class Forwarding:
    """A read-only wrapper that forwards other attributes (items, keys, get) to its dict by __getattr__."""

    def __init__(self, d):
        self._d = dict(d)

    def __getitem__(self, k):
        return self._d[k]

    def __getattr__(self, name):
        return getattr(self._d, name)


class Unconverted(Refusing):
    """a result or record that is not read as a mapping is refused, never written unchecked."""

    def test_a_subscription_only_record_is_refused(self):
        for kind in (GetItemOnly, Forwarding):
            for where in ("record", "result"):
                for case in ("valid", "other settings", "NUL name"):
                    with self.subTest(kind=kind.__name__, where=where, case=case):
                        mined = result(2 if case == "other settings" else 1)
                        if case == "NUL name":
                            mined["record"]["provenance"] = {"a\x00b": "x"}
                        if where == "record":
                            mined["record"] = kind(mined["record"])
                        else:
                            mined = kind(mined)
                        self.refused_with(mined, si.InterchangeError, NOT_A_MAPPING)

    def test_other_values_are_refused(self):
        for value in (None, [], "r", 5):
            with self.subTest(value=value):
                self.refused_with(value, si.InterchangeError, NOT_A_MAPPING)
                mined = result(1)
                mined["record"] = value
                self.refused_with(mined, si.InterchangeError, NOT_A_MAPPING)

    def test_a_configuration_refusal_comes_first(self):
        with self.assertRaises(si.InterchangeError) as cm:
            self.save(GetItemOnly(result(1)), config=dict(settings(), support_universe="nonsense"))
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(os.listdir(self.tmp), [])

    def test_a_result_without_a_record_is_refused_as_missing(self):
        mined = result(1)
        del mined["record"]
        # rc24 (E47): the record is a part the writer always reads; without it the save is refused at the contract walk
        # (step 7), before the selection comparison (rc23: T-RUN-SET with a given selection, a raw KeyError without)
        need = "a result part is missing: 'record' (see docs/MANUAL.md, 'Supported input types')"
        config = {k: v for k, v in WR.settings().items() if k != "object_universe"}
        for cfg in (None, config):
            with self.assertRaises(si.InterchangeError) as cm:
                self.save(mined, config=cfg)
            self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
            self.assertEqual(os.listdir(self.tmp), [])
        self.assertEqual(os.listdir(self.tmp), [])

    def test_every_accepted_form_gives_the_same_bytes(self):
        reference = self.reference()

        class D(dict):
            pass
        forms = {"dict subclass": lambda m: D(m), "read-only mapping": types.MappingProxyType,
                 "items() on the type": lambda m: WC.ItemsOnly(m, []), "keys() on the type": lambda m: WC.KeysOnly(m, [])}
        for name, make in forms.items():
            for where in ("record", "result"):
                with self.subTest(form=name, where=where):
                    mined = result(1)
                    mined["record"] = make(mined["record"])
                    if where == "result":
                        mined = make(mined)
                    self.assertEqual(self.save(mined), reference)
                    os.unlink(os.path.join(self.tmp, "r.json"))


class Docs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(PKG, *parts), encoding="utf-8") as fh:
            return " ".join(fh.read().split())

    FILES = (("README.md",), ("VERSION.md",), ("docs", "MANUAL.md"), ("docs", "RAM_OPTIMIZATION.md"), ("docs", "OUTPUTS.md"),
             ("lib", "result_writer.py"), ("lib", "streaming_interchange.py"))

    def test_memory_guidance(self):
        for parts in self.FILES:
            with self.subTest(file="/".join(parts)):
                text = self.read(*parts)
                self.assertNotIn("constant-memory", text, "constant-memory claim present")
                for old in ("per-graph pattern occurrences — are emitted lazily", "per-graph occurrences -- are emitted lazily"):
                    self.assertNotIn(old, text, "lazy-occurrence claim present")
        self.assertIn("builds the graph-pattern documents, with their occurrence lists, as one list before writing them",
                      self.read("docs", "MANUAL.md"))
        self.assertIn("The graph-pattern documents, with their occurrence lists, are built as one list before they are written",
                      self.read("docs", "RAM_OPTIMIZATION.md"))
        self.assertIn("The writer's memory is therefore not constant", self.read("lib", "streaming_interchange.py"))

    def test_mapping_limit_stated(self):
        self.assertIn("A provenance or diagnostics mapping that is not a dict is read by one call of its own `items()`, so "
                      "that mapping's own lookups run first", self.read("docs", "MANUAL.md"))

    def test_writer_refusals_documented(self):
        manual = self.read("docs", "MANUAL.md")
        self.assertIn(PROVENANCE_VALUE, manual)
        self.assertIn(NOT_A_MAPPING, manual)

    def test_population_identity_docstring(self):
        import graph_input
        doc = " ".join(graph_input.population_identity.__doc__.split())
        for phrase in ("The hash is taken over an ordered representation: the graphs in their given order",
                       "its vertex labels in vertex order (so its vertex numbering)",
                       "Object identifiers and other metadata are not part of it",
                       "Equal identities therefore show equal ordered representations, not the same graph order or vertex numbering",
                       "(docs/MANUAL.md §8, the population identity entry)"):
            self.assertIn(phrase, doc)
        self.assertNotIn("§12", doc)
        self.assertIn("It is computed from an ordered representation", self.read("docs", "MANUAL.md"))


if __name__ == "__main__":
    unittest.main()
