# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Three corrections: the private folder's owner, the integer settings converted once, and the recorded final
threshold of a concept set. Stand-in engine only (no compiled engine is loaded).

- The private staging folder (v3.7: the ownership probe removed): a folder reported as this user's (st_uid equal to the
  effective user ID) is used; a folder of any other owner, also one reported as the destination folder's owner's, is
  refused with PRIVATE_NOT_OURS, and nothing is made or removed in it; no '.sgp-owner-probe-' name is ever made.
- max_graph_size (enumerate_frequent) and max_pattern_number (mine, Miner): the value is converted once to the plain
  int the binding would read (an int subclass by its stored value, an __index__ type by one call), that int is checked
  and exactly that int reaches the engine; True, False and a NumPy bool are refused as True/False; floats, text and
  other types are left to the binding as before; a max_graph_size beyond the 64-bit range is refused by the range rule.
- fca.build and fca.save record the result's final threshold in the provenance ('sgpminer.final_threshold'); a given
  entry of that name is accepted only with that value; fca.load refuses a malformed, duplicated or inconsistent entry;
  to_json shows the recorded value, or null (not recorded) for a set without one; a built set's view and the same set's
  view after saving and loading are byte-identical.

Numbers outside 1..1000 are built here by arithmetic."""
import copy
import errno
import json
import numbers
import os
import shutil
import stat
import sys
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as PB  # noqa: E402
import test_rc25_publish as TP  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402
import test_fca_load_checks as FL  # noqa: E402
import standin_engine_writer as W  # noqa: E402
_setUpModule, _tearDownModule = PB.module_isolation()
BOUND_S = 120                                          # every test of this module: at most this many seconds


def _over(signum, frame):
    raise TimeoutError("the test did not end within %d s" % BOUND_S)


def setUpModule():
    _setUpModule()


def tearDownModule():
    _tearDownModule()


class Bounded:
    """Mixin: each test runs under a SIGALRM bound (a blocked call becomes a TimeoutError, not a hang)."""
    def setUp(self):
        import signal
        self._old_alarm = signal.signal(signal.SIGALRM, _over)
        signal.alarm(BOUND_S)
        super().setUp()

    def tearDown(self):
        import signal
        try:
            super().tearDown()
        finally:
            signal.alarm(Z)
            signal.signal(signal.SIGALRM, self._old_alarm)

P = TP.P
ONE = 1
Z = ONE - ONE
KEY = "sgpminer.final_threshold"
PROBE = ".sgp-owner-probe-"


# ---- the private folder's owner (v3.7: the saver's folder only; no probe) ----
class FolderOwner(Bounded, TP.Base):
    """private() through a reported owner (os.fstat changed for chosen folders only, or os.geteuid changed): only a
    folder owned by the saving user is used; any other owner, also the destination folder's, is refused with
    PRIVATE_NOT_OURS, nothing is made or removed in that folder, and no '.sgp-owner-probe-' name is ever made."""

    def reported(self, folder_uid=None, dest_uid=None):
        """os.fstat with st_uid replaced for the save's private folder and the destination folder."""
        real, out = os.fstat, os.path.realpath(self.out)

        def fstat(fd):
            st = real(fd)
            try:
                where = os.readlink("/proc/self/fd/%d" % fd)
            except OSError:
                return st
            uid = folder_uid if os.path.basename(where).startswith(".sgp-stage-") else dest_uid if where == out else None
            if uid is None:
                return st
            fields = list(st)
            fields[4] = uid
            return os.stat_result(fields)
        return mock.patch.object(P.os, "fstat", fstat)

    def opens(self):
        """os.open recording every name with the old probe's prefix that it is asked to open or make."""
        real, seen = os.open, []

        def open_(path, flags, mode=0o777, *a, **k):
            if os.path.basename(str(path)).startswith(PROBE):
                seen.append(str(path))
            return real(path, flags, mode, *a, **k)
        return mock.patch.object(P.os, "open", open_), seen

    def private(self):
        pub = P.Publication(self.dfd, "t.json", writer=P.COMPILED, exclusive=False, **TP.Base.ARGS)
        pub.private()
        return pub

    def stage_folders(self):
        return [n for n in os.listdir(self.out) if n.startswith(".sgp-stage-")]

    def no_probe_name(self):
        for f in self.stage_folders():
            self.assertFalse([n for n in os.listdir(os.path.join(self.out, f)) if n.startswith(PROBE)], "a probe was made")
        self.assertFalse([n for n in os.listdir(self.out) if n.startswith(PROBE)], "a probe was made")

    def tidy(self):
        for f in self.stage_folders():
            os.rmdir(os.path.join(self.out, f))

    def refused(self, **reported):
        """private() refused with exactly PRIVATE_NOT_OURS; its (empty) folder is left, unchanged; no probe."""
        p_open, seen = self.opens()
        with p_open, self.reported(**reported), self.assertRaises(OSError) as cm:
            self.private()
        self.assertNotIsInstance(cm.exception, FileExistsError)
        self.assertEqual(str(cm.exception), P.PRIVATE_NOT_OURS)
        self.assertEqual(seen, [], "a probe was made")
        folders = self.stage_folders()
        self.assertEqual(len(folders), ONE, "the refused folder was removed")
        self.assertEqual(os.listdir(os.path.join(self.out, folders[Z])), [], "something was made in the refused folder")
        self.no_probe_name()
        self.tidy()

    def test_a_folder_of_this_user_is_used_without_a_probe(self):
        p_open, seen = self.opens()
        with p_open:
            pub = self.private()
        self.assertEqual(seen, [], "a probe was made")
        self.assertIsNotNone(pub.sfd)
        self.no_probe_name()
        os.close(pub.sfd)
        self.tidy()

    def test_another_owner_that_is_not_the_destinations_is_refused_without_a_probe(self):
        self.refused(folder_uid=os.geteuid() + ONE)

    def test_a_folder_reported_as_the_destination_owners_is_refused(self):
        owner = os.geteuid() + ONE                     # v3.6 accepted this after a probe; v3.2 accepted it outright
        self.refused(folder_uid=owner, dest_uid=owner)

    def test_the_owner_is_compared_with_the_effective_user(self):
        other = os.geteuid() + ONE                     # every entry really is this user's; the saver is reported as another
        p_open, seen = self.opens()
        with p_open, mock.patch.object(P.os, "geteuid", lambda: other), self.assertRaises(OSError) as cm:
            self.private()
        self.assertEqual(str(cm.exception), P.PRIVATE_NOT_OURS)
        self.assertEqual(seen, [])
        self.assertEqual(len(self.stage_folders()), ONE)
        self.no_probe_name()
        self.tidy()

    def test_a_refused_folder_keeps_everything(self):
        owner = os.geteuid() + ONE
        real_mkdir, put = os.mkdir, []

        def mkdir(path, *a, **k):                      # another entry is put in the new folder as soon as it is made
            real_mkdir(path, *a, **k)
            if str(path).startswith(".sgp-stage-") and not put:
                where = os.path.join(self.out, str(path))
                with open(os.path.join(where, "theirs"), "wb") as fh:
                    fh.write(b"theirs")
                put.append(os.stat(where))
        p_open, seen = self.opens()
        with p_open, mock.patch.object(P.os, "mkdir", mkdir), self.reported(folder_uid=owner, dest_uid=owner), \
                self.assertRaises(OSError) as cm:
            self.private()
        self.assertEqual(str(cm.exception), P.PRIVATE_NOT_OURS)
        self.assertEqual(seen, [])
        folder = os.path.join(self.out, self.stage_folders()[Z])
        self.assertEqual(os.listdir(folder), ["theirs"], "the refused folder was changed")
        self.assertEqual(TP.read(os.path.join(folder, "theirs")), b"theirs")
        after = os.stat(folder)
        self.assertEqual((after.st_ino, after.st_mtime_ns, after.st_nlink),
                         (put[Z].st_ino, put[Z].st_mtime_ns, put[Z].st_nlink), "an entry was made or removed in it")
        os.unlink(os.path.join(folder, "theirs"))
        self.tidy()

    @mock.patch.object(os, "O_TMPFILE", Z)
    def test_a_save_in_a_folder_reported_as_the_destination_owners_is_refused(self):
        owner = os.geteuid() + ONE
        with open(os.path.join(self.out, "t.json"), "wb") as fh:
            fh.write(b"previous")
        with self.reported(folder_uid=owner, dest_uid=owner), self.assertRaises(OSError) as cm:
            PrivateSave.save(self)
        self.assertEqual(str(cm.exception), P.PRIVATE_NOT_OURS)
        self.assertEqual(TP.read(os.path.join(self.out, "t.json")), b"previous")
        self.no_probe_name()
        for f in self.stage_folders():
            self.assertEqual(os.listdir(os.path.join(self.out, f)), [])
        self.tidy()
        self.assertEqual(sorted(os.listdir(self.out)), ["t.json"])

    @mock.patch.object(os, "O_TMPFILE", Z)
    def test_a_save_in_this_users_folder_publishes(self):
        p_open, seen = self.opens()
        with p_open:
            self.assertIsNone(PrivateSave.save(self))
        self.assertEqual(seen, [])
        self.assertEqual(TP.read(os.path.join(self.out, "t.json")), TP.document())
        self.assertEqual(sorted(os.listdir(self.out)), ["t.json"])

    def test_the_probe_is_gone(self):
        self.assertFalse(hasattr(P, "_forced") or hasattr(P, "_PROBE_PREFIX") or hasattr(P, "PROBE_LEFT")
                         or hasattr(P, "PROBE_NOT_MADE"), "the ownership probe is still in the product")


class PrivateSave:
    @staticmethod
    def save(case):
        import hashlib
        with P.Publication(case.dfd, "t.json", writer=P.STREAMING, exclusive=False, fail=TP.RouteError,
                           unconfirmed=TP.RouteDurability, display=os.path.join(case.out, "t.json")) as pub:
            data = TP.document()
            view = memoryview(data)
            while view:
                view = view[os.write(pub.fd, view):]
            pub.commit(hashlib.sha256(data).hexdigest())


# ---- the integer settings: converted once, checked, and exactly that int passed ----
class Stored(int):
    """An int subclass whose __int__ and __index__ disagree with its stored value."""
    def __int__(self):
        return 5

    def __index__(self):
        return 5


class Indexed:
    """A non-int type with __index__ that is not a numbers.Integral (left to the binding); counts its calls."""
    calls = Z

    def __init__(self, value):
        self.value = value

    def __index__(self):
        Indexed.calls += ONE
        return self.value


def numpy_like(name, base=Indexed):
    """A type named as a NumPy scalar type (module 'numpy'), without importing NumPy."""
    return type(name, (base,), {"__module__": "numpy", "__bool__": lambda self: bool(self.value)})


class NoIndex:
    def __init__(self, value):
        self.value = value


NP_INT64 = numpy_like("int64")
numbers.Integral.register(NP_INT64)                    # as NumPy registers its integer types


class IndexedFloat(float):
    def __index__(self):
        return 20


class IndexedStr(str):
    def __index__(self):
        return 20


class Stateful:
    """A numbers.Integral whose value changes with every read (counts the reads)."""
    def __init__(self):
        self.reads = Z

    def __index__(self):
        self.reads += ONE
        return 20 + self.reads


numbers.Integral.register(Stateful)
NP_BOOL = numpy_like("bool")                           # NumPy 2: numpy.bool (alias numpy.bool_)
NP_BOOL_ = numpy_like("bool_")                         # NumPy 1: numpy.bool_
NP_FLOAT64 = numpy_like("float64", NoIndex)


class IntegerSettings(Bounded, PB.Base):
    BOOL = "'{}' is True or False, not a whole number"

    def frequent(self, value):
        calls = len(self.e.CALLS)
        self.s.enumerate_frequent(DV.graphs(), None, None, min_support=ONE, max_graph_size=value)
        return [c[2]["max_graph_size"] for c in self.e.CALLS[calls:] if c[Z] == "enumerate_frequent"]

    def mined(self, value, miner=False):
        calls = len(self.e.CALLS)
        if miner:
            self.s.Miner(min_support=ONE, max_pattern_number=value).mine(DV.graphs())
        else:
            self.s.mine(DV.graphs(), min_support=ONE, max_pattern_number=value)
        return [c[2]["max_pattern_number"] for c in self.e.CALLS[calls:] if c[Z] == "mine"]

    def refused(self, call, value, error, text):
        calls = len(self.e.CALLS)
        with self.assertRaises(error) as cm:
            call(value)
        self.assertIs(type(cm.exception), error)
        self.assertEqual(str(cm.exception), text)
        self.assertFalse([c for c in self.e.CALLS[calls:] if c[Z] in ("enumerate_frequent", "mine")])

    def test_the_graph_size_is_read_by_its_stored_value_and_checked(self):
        for stored in (Z, Z - 7):
            with self.subTest(stored=stored):
                self.refused(self.frequent, Stored(stored), ValueError, self.s._r.GRAPH_SIZE_LIMIT)

    def test_the_graph_size_of_an_index_type_is_checked(self):
        for kind in (NP_INT64,):
            for value in (Z, Z - 2):
                with self.subTest(kind=kind.__name__, value=value):
                    self.refused(self.frequent, kind(value), ValueError, self.s._r.GRAPH_SIZE_LIMIT)

    def test_exactly_the_checked_plain_int_reaches_the_engine(self):
        for value, want in ((Stored(7), 7), (NP_INT64(5), 5), (NP_INT64(1000), 1000), (Z - 1, Z - 1),
                            ((ONE << 63) - ONE, (ONE << 63) - ONE)):
            with self.subTest(value=repr(value)):
                got = self.frequent(value)
                self.assertEqual(len(got), ONE)
                self.assertIs(type(got[Z]), int)
                self.assertEqual(got[Z], want)

    def test_index_is_called_once(self):
        Indexed.calls = Z
        self.frequent(NP_INT64(5))
        self.assertEqual(Indexed.calls, ONE)
        Indexed.calls = Z
        self.mined(NP_INT64(5))
        self.assertEqual(Indexed.calls, ONE)

    def test_true_false_and_numpy_bools_are_refused(self):
        for value in (True, False, NP_BOOL(ONE), NP_BOOL(Z), NP_BOOL_(ONE)):
            with self.subTest(value=repr(value)):
                self.refused(self.frequent, value, TypeError, self.BOOL.format("max_graph_size"))
        for value in (True, NP_BOOL(ONE), NP_BOOL_(ONE)):                # (no false value as a pattern cap)
            for miner in (False, True):
                with self.subTest(value=repr(value), miner=miner):
                    self.refused(lambda v, m=miner: self.mined(v, m), value, TypeError,
                                 self.BOOL.format("max_pattern_number"))

    def test_a_graph_size_beyond_the_64_bit_range_is_refused_by_the_range_rule(self):
        for value in (ONE << 63, (ONE << 64) + 3, NP_INT64(ONE << 63), -(ONE << 63) - ONE):
            with self.subTest(value=repr(value)):
                with self.assertRaises(ValueError) as cm:
                    self.frequent(value)
                self.assertEqual(str(cm.exception), "'max_graph_size' must be from %d to %d"
                                 % (-(ONE << 63), (ONE << 63) - ONE))

    def test_other_types_are_left_to_the_binding_as_before(self):
        for value in (1.5, "5", NP_FLOAT64(5), NoIndex(5), Indexed(5), IndexedFloat(1.5), IndexedStr("5")):
            with self.subTest(value=repr(value)):
                Indexed.calls = Z
                for got in (self.frequent(value), self.mined(value)):
                    self.assertEqual(len(got), ONE)
                    self.assertIs(got[Z], value)        # the original object, as v3.2 passed it (the binding decides)
                self.assertEqual(Indexed.calls, Z, "__index__ was called")

    def test_grouped_mining_reads_the_cap_once_and_uses_it_for_every_group(self):
        cap = Stateful()
        calls = len(self.e.CALLS)
        self.s.orchestration.mine_by_group(DV.graphs(), {"a": [Z], "b": [ONE]}, min_support=ONE, max_pattern_number=cap)
        caps = [c[2]["max_pattern_number"] for c in self.e.CALLS[calls:] if c[Z] == "mine"]
        self.assertEqual(cap.reads, ONE)
        self.assertEqual(caps, [21, 21])
        self.assertTrue(all(type(x) is int for x in caps))

    def test_the_pattern_cap_is_read_by_its_stored_value_and_passed_as_that_int(self):
        for value, want in ((Stored(7), 7), (NP_INT64(5), 5), (NP_INT64(1000), 1000)):
            for miner in (False, True):
                with self.subTest(value=repr(value), miner=miner):
                    got = self.mined(value, miner)
                    self.assertEqual(len(got), ONE)
                    self.assertIs(type(got[Z]), int)
                    self.assertEqual(got[Z], want)

    def test_a_pattern_cap_outside_the_engine_range_is_refused(self):
        text = "'max_pattern_number' must be from %d to %d" % (Z, (ONE << 64) - ONE)
        for value in (Stored((ONE << 64) + 3), Stored(Z - 7), NP_INT64(ONE << 64), NP_INT64(Z - 7)):
            for miner in (False, True):
                with self.subTest(value=int.__int__(value) if isinstance(value, int) else value.value, miner=miner):
                    self.refused(lambda v, m=miner: self.mined(v, m), value, ValueError, text)

    def test_other_settings_are_unchanged(self):
        calls = len(self.e.CALLS)
        self.s.mine(DV.graphs(), min_support=Stored(3), delta_threshold=2, max_graph_size=Stored(4))
        k = [c[2] for c in self.e.CALLS[calls:] if c[Z] == "mine"][Z]
        self.assertEqual((k["min_support"], k["max_graph_size"]), (5, 5))   # int(): unchanged (not these settings)


# ---- the recorded final threshold of a concept set ----
def esc(text):
    return text.replace("\\", "\\\\").replace('"', '\\"')


def engine_view(data, doc, final):
    """The engine's JSON view (fca.cpp ToJson, an independent copy) of the concept set `data` whose file is `doc`,
    with the run record's final threshold `final` (the engine's loader leaves 0)."""
    prov = doc["provenance"]
    out = ['{"FcaLayer":"SGP-Miner FCA F2","UniverseDeclaration":"', esc(data["universe_declaration"]),
           '","ObjectIdMethod":"', esc(data["object_id_method"]), '","ObjectUniverseId":"', data["object_universe_id"],
           '","EngineVersion":"', esc(doc["engine_version"]), '","Objects":', str(doc["universe"]["objects"]),
           ',"FinalThreshold":', str(final), ',"Provenance":{',
           ",".join('"%s":"%s"' % (esc(k), esc(prov[k])) for k in sorted(prov)), '},"Concepts":[']
    for i, c in enumerate(data["concepts"]):
        out.append('%s\n {"Index":%d,"Support":%d,"Delta":%d,"ExtentId":"%s","DescriptionId":"%s","InstanceId":"%s",'
                   '"Extent":[%s],"Description":[%s],"IntentSize":%d}'
                   % ("," if i else "", i, len(c["extent"]), c["delta"], c["extent_id"], c["description_id"],
                      c["instance_id"], ",".join(map(str, c["extent"])),
                      ",".join('"%s"' % data["patterns"][j]["id"] for j in c["description"]), len(c["intent"])))
    out.append('],\n"SgpArcs":[' + ",".join("[%d,%d]" % tuple(a) for a in data["sgp_arcs"]) + '],\n"Patterns":['
               + ",".join('"%s"' % p["id"] for p in data["patterns"]) + ']}\n')
    return "".join(out)


class FinalThreshold(Bounded, PB.Base):
    """fca.build, fca.save, fca.load and to_json with the faithful stand-in writer and loader; the views as the engine
    writes them (engine_view)."""

    def setUp(self):
        super().setUp()
        self.e.FAITHFUL["fca_load_concept_set"] = self.load_with_view
        self.built = []

    def load_with_view(self, path):
        with open(path, "rb") as fh:
            doc = json.loads(fh.read())
        data = W.fca_load_concept_set(path, self.e.Error)
        return dict(data, json=engine_view(data, doc, Z))

    def build_with_view(self, graphs, result, intents, **k):
        """The engine's fca_build: the concept set of the request, its view with the record's final threshold."""
        self.built.append(copy.deepcopy(result))
        W.fca_save_concept_set(graphs, result, intents, "built.json", self.e.Error, **k)
        with open("built.json", "rb") as fh:
            doc = json.loads(fh.read())
        data = W.fca_load_concept_set("built.json", self.e.Error)
        os.unlink("built.json")
        return dict(data, json=engine_view(data, doc, int(result["record"]["final_threshold"])))

    def mined(self, final=ONE, **provenance):
        """DV.mined with the final threshold `final` (1 or 2) and its pattern's delta equal to it."""
        r = DV.mined(final_threshold=final)
        r["patterns"][Z]["delta"] = final
        r["record"]["provenance"].update(provenance)
        return r

    def build(self, r, **k):
        with mock.patch.object(self.e, "fca_build", self.build_with_view):
            return self.s.fca.build(DV.graphs(), r, **dict(DV.SETTINGS, **k))

    def save(self, r, path="c.json", **k):
        self.s.fca.save(DV.graphs(), r, path, **dict(DV.SETTINGS, **k))
        with open(path, "rb") as fh:
            return json.loads(fh.read())

    def write(self, doc, name="c.json"):
        FL.derive_ids(doc)
        with open(name, "wb") as fh:
            fh.write(FL.finish(doc, ids=False))
        return name

    def test_build_and_save_record_the_final_threshold(self):
        for final in (ONE, 2):
            with self.subTest(final=final):
                self.build(self.mined(final))
                self.assertEqual(self.built[-1]["record"]["provenance"], {"tool": "t", KEY: str(final)})
                doc = self.save(self.mined(final))
                self.assertEqual(doc["provenance"], {"tool": "t", KEY: str(final)})

    def test_the_built_view_shows_the_value_and_equals_the_view_after_save_and_load(self):
        for final in (ONE, 2):
            for intents in (True, False):
                with self.subTest(final=final, intents=intents):
                    built = self.build(self.mined(final), intents=intents).to_json()
                    self.save(self.mined(final), intents=intents)
                    loaded = self.s.fca.load("c.json").to_json()
                    self.assertEqual(json.loads(built)["FinalThreshold"], final)
                    self.assertEqual(loaded.encode("utf-8"), built.encode("utf-8"))
                    raw = self.s.fca.load("c.json")._d["json"]           # the engine's loaded view said 0
                    self.assertEqual(json.loads(raw)["FinalThreshold"], Z)
                    self.assertEqual({k: v for k, v in json.loads(loaded).items() if k != "FinalThreshold"},
                                     {k: v for k, v in json.loads(raw).items() if k != "FinalThreshold"})

    def test_a_file_without_the_entry_loads_with_null(self):
        r = self.mined(2)
        W.fca_save_concept_set(DV.graphs(), r, True, "old.json", self.e.Error, **DV.SETTINGS)  # as before: no entry
        cs = self.s.fca.load("old.json")
        view = cs.to_json()
        self.assertIsNone(json.loads(view)["FinalThreshold"])
        self.assertNotIn(KEY, json.loads(view)["Provenance"])
        self.assertEqual(view.replace('"FinalThreshold":null', '"FinalThreshold":0'), cs._d["json"])

    def test_an_entry_with_the_records_value_is_kept_once(self):
        doc = self.save(self.mined(2, **{KEY: "2"}))
        self.assertEqual(doc["provenance"], {"tool": "t", KEY: "2"})
        self.build(self.mined(2, **{KEY: "2"}), provenance={KEY: "2", "tool": "t"})
        self.assertEqual(self.built[-1]["record"]["provenance"], {"tool": "t", KEY: "2"})

    def test_a_conflicting_or_malformed_given_entry_is_refused(self):
        for value in ("1", "3", "02", "+2", "2 ", "-2", "2.0", "", "x"):
            with self.subTest(value=value):
                for call in (lambda r: self.build(r), lambda r: self.save(r)):
                    calls = len(self.e.CALLS)
                    with self.assertRaises(self.s.Error) as cm:
                        call(self.mined(2, **{KEY: value}))
                    self.assertEqual(str(cm.exception), self.s.fca._RESERVED_THRESHOLD)
                    self.assertFalse([c for c in self.e.CALLS[calls:] if c[Z] in ("fca_save_concept_set",)])
                    self.assertFalse(os.path.exists("c.json"))
        with self.assertRaises(self.s.Error):                           # in the settings' provenance too
            self.build(self.mined(2), provenance={KEY: "3"})

    def test_two_keys_spelling_the_reserved_name_are_refused_before_any_copy(self):
        class Spelled(str):                            # a text type that is a separate dict key with the same text
            def __hash__(self):
                return 7

            def __eq__(self, other):
                return self is other
        for values in (("2", "3"), ("2", "2")):
            for where, call in (("record", "build"), ("record", "save"), ("settings", "build")):
                with self.subTest(values=values, where=where, call=call):
                    prov = {KEY: values[Z], Spelled(KEY): values[ONE]}
                    self.assertEqual(len(prov), 2)
                    r, k = self.mined(2), {}
                    if where == "record":
                        r["record"]["provenance"] = prov
                    else:
                        k["provenance"] = prov
                    with self.assertRaises(self.s.Error) as cm:
                        (self.build if call == "build" else self.save)(r, **k)
                    self.assertEqual(str(cm.exception), self.s.fca._RESERVED_THRESHOLD)
                    self.assertFalse(os.path.exists("c.json"))

    def doc(self, value, deltas=(ONE, ONE)):
        doc = FL.valid_doc()
        for c, d in zip(doc["scientific"]["concepts"], deltas):
            c["delta"] = d
        if value is not None:
            doc["provenance"][KEY] = value
        return doc

    def test_a_valid_entry_loads_and_shows_its_value(self):
        for value in ("0", "1"):
            with self.subTest(value=value):
                view = self.s.fca.load(self.write(self.doc(value))).to_json()
                self.assertEqual(json.loads(view)["FinalThreshold"], int(value))
                self.assertIn('"FinalThreshold":%s,' % value, view)

    def test_a_malformed_or_inconsistent_entry_is_refused(self):
        from sgpminer import _load
        big = str(ONE << 64)
        for value in ("01", "00", "-0", "+1", "1.0", " 1", "1 ", "", "one", "١", big, big + "0", "2"):
            with self.subTest(value=value):
                with self.assertRaises(self.s.Error) as cm:
                    self.s.fca.load(self.write(self.doc(value)))           # "2": above the concepts' delta 1
                self.assertEqual(str(cm.exception), _load.THRESHOLD_MSG)
        self.assertEqual(json.loads(self.s.fca.load(self.write(self.doc("1"))).to_json())["FinalThreshold"], ONE)

    def test_a_duplicated_entry_is_refused(self):
        import hashlib
        from sgpminer import _load
        doc = json.loads(FL.finish(self.doc("1")))
        doc.pop("content_sha256")
        entry = '"%s":"1"' % KEY
        body = FL.text_of(doc)
        self.assertEqual(body.count(entry), ONE)
        body = body.replace(entry, entry + "," + entry)               # the same name twice, self-hash recomputed
        with open("c.json", "w", encoding="utf-8") as fh:
            fh.write(body.replace("{", '{"content_sha256":"%s",' % hashlib.sha256(body.encode()).hexdigest(), ONE))
        with self.assertRaises(self.s.Error) as cm:
            self.s.fca.load("c.json")
        self.assertEqual(str(cm.exception), _load.CONCEPT_MSG)

    def test_the_entry_changes_no_identifier(self):
        plain = self.mined(2)
        W.fca_save_concept_set(DV.graphs(), copy.deepcopy(plain), True, "old.json", self.e.Error, **DV.SETTINGS)
        old = self.s.fca.load("old.json")
        self.save(plain)
        new = self.s.fca.load("c.json")
        self.assertEqual([(c["extent_id"], c["description_id"], c["instance_id"]) for c in new.concepts],
                         [(c["extent_id"], c["description_id"], c["instance_id"]) for c in old.concepts])
        self.assertEqual(new.object_universe_id, old.object_universe_id)

    def test_a_mining_result_file_is_unchanged(self):
        r = self.mined(2)
        self.s.save_result(copy.deepcopy(r), DV.graphs(), "m.json", **DV.SETTINGS)
        self.save(r)
        with open("m.json", "rb") as fh:
            self.assertNotIn(KEY.encode(), fh.read())
        self.assertNotIn(KEY, r["record"]["provenance"], "the caller's result was changed")

    def test_a_view_not_in_the_engines_form_is_refused(self):
        cs = self.build(self.mined(2))
        good = cs._d["json"]
        for bad in (good.replace('"Objects":2,', '"Objects": 2,'),
                    good.replace('"FinalThreshold":2', '"FinalThreshold":-2'),
                    good.replace('{"FcaLayer"', '{"Extra":1,"FcaLayer"'),
                    good.replace('"tool":"t"', '"tool":"t","a":"b"')):
            with self.subTest(view=bad[:60]):
                self.assertNotEqual(bad, good)
                cs._d["json"] = bad
                with self.assertRaises(self.s.Error) as cm:
                    cs.to_json()
                self.assertEqual(str(cm.exception), self.s.fca._JSON_VIEW_THRESHOLD)
        cs._d["json"] = good
        self.assertIs(cs.to_json(), good)



# ---- the fallback rename's confirmation (renameat2 not supported: os.replace), as on WSL drvfs ----
class FallbackRename(Bounded, TP.Base):
    """renameat2 refused with EINVAL (the fallback os.replace runs) on a simulated WSL drvfs: a renamed file cannot be
    found by its new name while any descriptor of it is open, and is found (optionally under a new inode number)
    once it is closed; or other content is at the name. Both writers; a new name and a replacement."""

    OLD = b"the previous file\n"

    def einval(self, *a, **k):
        raise OSError(errno.EINVAL, os.strerror(errno.EINVAL))

    def drvfs(self, renumber=False, other=None, gone=False, fifo=False, tamper=False):
        real_replace, real_stat, real_open, real_fstat = os.replace, os.stat, os.open, os.fstat
        moved, self.opened = {}, []

        def still_open():
            for n in os.listdir("/proc/self/fd"):
                try:
                    st = real_fstat(int(n))
                except OSError:
                    continue
                if (st.st_dev, st.st_ino) == moved.get("ident"):
                    return True
            return False

        def replace(src, dst, *, src_dir_fd=None, dst_dir_fd=None):
            st = real_stat(src, dir_fd=src_dir_fd, follow_symlinks=False)
            if tamper:                                 # the verified file's bytes changed in place after verification
                fd = real_open(src, os.O_WRONLY, dir_fd=src_dir_fd)
                os.pwrite(fd, b"X", Z)
                os.close(fd)
            real_replace(src, dst, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
            moved.update(ident=(st.st_dev, st.st_ino), dfd=dst_dir_fd, name=dst)

        def hidden(path, kw):
            if moved and str(path) == moved["name"] and kw.get("dir_fd") == moved["dfd"]:
                if gone or still_open():
                    return True
                if fifo and not moved.get("done"):     # a special entry at the name after the close
                    moved["done"] = True
                    os.mkfifo("fifo", dir_fd=moved["dfd"])    # made beside, then renamed over the name (so it
                    real_replace("fifo", path, src_dir_fd=moved["dfd"], dst_dir_fd=moved["dfd"])   # is a new inode)
                if (renumber or other is not None) and not moved.get("done"):   # the name as drvfs shows it after
                    moved["done"] = True                                       # the close: a new inode (or other
                    fd = real_open(path, os.O_RDONLY, dir_fd=moved["dfd"])     # bytes)
                    data = os.read(fd, 1 << 20) if other is None else other
                    os.close(fd)
                    fd = real_open("renumbered", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=moved["dfd"])
                    os.write(fd, data)
                    os.close(fd)
                    real_replace("renumbered", path, src_dir_fd=moved["dfd"], dst_dir_fd=moved["dfd"])
            return False

        def stat_(path, *a, **k):
            if hidden(path, k):
                raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT))
            return real_stat(path, *a, **k)

        def open_(path, flags, *a, **k):
            if not flags & os.O_CREAT and hidden(path, k):
                raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT))
            if moved and str(path) == moved["name"] and k.get("dir_fd") == moved["dfd"]:
                self.opened.append(flags)
            return real_open(path, flags, *a, **k)
        return [mock.patch.object(P, "_renameat2", self.einval), mock.patch.object(P.os, "replace", replace),
                mock.patch.object(P.os, "stat", stat_), mock.patch.object(P.os, "open", open_)]

    def save(self, writer, patches, existing):
        target = os.path.join(self.out, "t.json")
        self.tidy()                                    # a subtest starts in an empty folder (no FIFO left to open)
        if existing:
            with open(target, "wb") as fh:
                fh.write(self.OLD)
        with patches[Z], patches[ONE], patches[2], patches[3]:
            getattr(self, writer)("t.json", TP.document(), False)

    def cases(self):
        for writer in ("streaming", "compiled"):
            for existing in (False, True):
                yield writer, existing

    def tidy(self):
        for n in os.listdir(self.out):
            p = os.path.join(self.out, n)
            shutil.rmtree(p) if os.path.isdir(p) else os.unlink(p)

    def test_a_name_found_only_after_the_close_with_the_verified_bytes_is_published(self):
        for renumber in (False, True):
            for writer, existing in self.cases():
                with self.subTest(renumber=renumber, writer=writer, existing=existing):
                    self.save(writer, self.drvfs(renumber=renumber), existing)
                    self.assertEqual(TP.read(os.path.join(self.out, "t.json")), TP.document())
                    self.assertEqual(sorted(os.listdir(self.out)), ["t.json"], "something was left")
                    os.unlink(os.path.join(self.out, "t.json"))

    def test_other_content_at_the_name_is_reported_truthfully(self):
        for writer, existing in self.cases():
            with self.subTest(writer=writer, existing=existing):
                with self.assertRaises(P.ReplaceInterfered) as cm:
                    self.save(writer, self.drvfs(other=b"other bytes\n"), existing)
                text = str(cm.exception)
                self.assertIn("did not hold the verified file after the rename: its content is not the verified "
                              "file's", text)
                self.assertIn(P.PREVIOUS_REPLACED if existing else P.NO_PREVIOUS, text)
                self.assertFalse(cm.exception.published)
                self.assertEqual(TP.read(os.path.join(self.out, "t.json")), b"other bytes\n")
                self.tidy()

    def test_a_name_still_absent_after_the_close_is_reported_as_nothing_there(self):
        for writer, existing in self.cases():
            with self.subTest(writer=writer, existing=existing):
                with self.assertRaises(P.ReplaceInterfered) as cm:
                    self.save(writer, self.drvfs(gone=True), existing)
                self.assertIn("did not hold the verified file after the rename: nothing is there", str(cm.exception))
                self.assertFalse(cm.exception.published)
                self.tidy()

    def interfered(self, writer, existing, patches, *extra):
        for p in extra:
            p.start()
        try:
            with self.assertRaises(P.ReplaceInterfered) as cm:
                self.save(writer, patches, existing)
        finally:
            for p in extra:
                p.stop()
        return cm.exception

    def test_a_name_changed_during_the_read_is_not_determined(self):
        real = P._sha256

        def sha(fd):                                   # the name is replaced while the reopened file is read
            digest = real(fd)
            with open(os.path.join(self.out, "swap"), "wb") as fh:
                fh.write(TP.document())
            os.replace(os.path.join(self.out, "swap"), os.path.join(self.out, "t.json"))
            return digest
        for writer, existing in self.cases():
            with self.subTest(writer=writer, existing=existing):
                e = self.interfered(writer, existing, self.drvfs(renumber=True), mock.patch.object(P, "_sha256", sha))
                self.assertIn(P.NOT_DETERMINED, str(e))
                self.assertIsNone(e.published)
                self.tidy()

    def test_a_read_error_is_not_determined_and_no_bare_error_escapes(self):
        def broken(fd):
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        for writer, existing in self.cases():
            with self.subTest(writer=writer, existing=existing):
                e = self.interfered(writer, existing, self.drvfs(), mock.patch.object(P, "_sha256", broken))
                self.assertIn(P.NOT_DETERMINED, str(e))
                self.assertNotIn("content is not", str(e))
                self.tidy()

    def test_a_special_entry_at_the_name_is_not_opened(self):
        for writer, existing in self.cases():
            with self.subTest(writer=writer, existing=existing):
                e = self.interfered(writer, existing, self.drvfs(fifo=True))
                self.assertIn("an entry that is not a regular file is there", str(e))
                self.assertFalse([f for f in self.opened if not f & getattr(os, "O_PATH", Z)],
                                 "the name was opened for reading")
                self.tidy()

    def test_the_verification_pass_digest_is_compared(self):
        for writer, existing in self.cases():
            with self.subTest(writer=writer, existing=existing):
                e = self.interfered(writer, existing, self.drvfs(renumber=True, tamper=True))
                self.assertIn("its content is not the verified file's", str(e))
                self.assertFalse(e.published)
                self.tidy()

    def test_the_ordinary_rename_path_is_unchanged(self):
        calls = []
        real = P._same_bytes
        with mock.patch.object(P, "_same_bytes", lambda *a: calls.append(a) or real(*a)):
            for writer, existing in self.cases():
                if existing:
                    with open(os.path.join(self.out, "t.json"), "wb") as fh:
                        fh.write(self.OLD)
                getattr(self, writer)("t.json", TP.document(), False)
                self.assertEqual(TP.read(os.path.join(self.out, "t.json")), TP.document())
                self.assertEqual(sorted(os.listdir(self.out)), ["t.json"])
        self.assertEqual(calls, [], "the content check ran outside the fallback rename")


# ---- fca.build leaves the caller's result unchanged ----
class BuildKeepsTheCallersResult(Bounded, PB.Base):
    """fca.build changes only its private copies: the caller's result is unchanged afterwards, and save_result of it
    writes the same bytes as before the build (no reserved entry in a mining-result file)."""
    load_with_view, build_with_view = FinalThreshold.load_with_view, FinalThreshold.build_with_view
    mined, build = FinalThreshold.mined, FinalThreshold.build

    def setUp(self):
        super().setUp()
        self.e.FAITHFUL["fca_load_concept_set"] = self.load_with_view
        self.built = []

    def test_the_callers_result_is_unchanged_and_saves_as_before(self):
        for provenance in (True, False):
            with self.subTest(provenance=provenance):
                r = self.mined(2)
                if not provenance:
                    del r["record"]["provenance"]
                before = copy.deepcopy(r)
                self.s.save_result(copy.deepcopy(r), DV.graphs(), "before.json", **DV.SETTINGS)
                self.build(r)
                self.assertTrue(PB.same(r, before), "fca.build changed the caller's result")
                self.s.save_result(r, DV.graphs(), "after.json", **DV.SETTINGS)
                self.assertEqual(TP.read("after.json"), TP.read("before.json"))
                self.assertNotIn(KEY.encode(), TP.read("after.json"))
                os.unlink("before.json")
                os.unlink("after.json")


if __name__ == "__main__":
    unittest.main()
