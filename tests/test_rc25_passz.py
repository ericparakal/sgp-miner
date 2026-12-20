# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Corrections of saves, publication reports, one rule per decision, and the runtime check. Stand-in engine only (no
compiled engine is loaded; the runtime check runs in a child process on a copy of a small standard-library extension).

- Every save refuses, with adapter object IDs, an object_id_scheme that contains a NUL character, before anything is
  written (both loaders refuse such a file); an ordinary scheme reaches the writer as before.
- The last-resort exclusive copy: a failure while it is filled or synced is reported, with what the name holds
  afterwards, as a copy that does not verify (the same OSError as before, with that report in a note and in published
  and left); the command's interchange export
  states that report instead of the general staging sentence.
- Publication reports: an entry in a moved private folder is named by the folder's current path; the destination by
  its absolute path (the caller's spelling in parentheses where it differs); cleanup warnings after a publication come
  after the folder sync (also under warnings-as-errors); a private folder that cannot be removed after a publication is
  reported; `restored` is None when the name was absent at both observations; the command reports a name it could not
  observe as unknown.
- One rule per decision: the scalar and grouped arc checks use one
  predicate (_rules.cover_fault); the arc rule's own cases (unequal-size incomparable extents, distinct equal extents,
  a transitive strict arc, each branch), the concept-set error text, and an invalid arc without intents; the snapshot
  delta rule on Miner.intents and for an empty extent, with its text.
- The private staging folder is used only if the folder held is the one made (this user's, 0700, empty); another
  entry at its name is neither used nor removed.
- enumerate_frequent refuses max_graph_size 0 and below -1 before the engine (a new mining request).
- tests/check_engine_runtime.py compares --expect before anything is loaded and loads from a sealed copy of the bytes
  it hashed (never the file by its path).

Numbers outside 1..1000 are built here by arithmetic."""
import copy
import errno
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import warnings
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as PB  # noqa: E402
import test_rc25_publish as TP  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402
import test_rc25_passw as PW  # noqa: E402
import test_new_output_folder as OUT  # noqa: E402
import test_save_contract_matrix as SM  # noqa: E402
import save_contract_matrix_support as M  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()

P = TP.P
ONE = 1
Z = ONE - ONE
NUL = chr(Z)
RUNTIME_CHECK = os.path.join(HERE, "check_engine_runtime.py")


# ---- a NUL character in the adapter scheme: refused by every save ----
class NulSchemeSaves(unittest.TestCase):
    ROUTES = ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8")

    @classmethod
    def setUpClass(cls):
        SM.setUpModule()
        cls.env, cls.fx = SM._SAVED["env"], M.fixture()

    @classmethod
    def tearDownClass(cls):
        SM.tearDownModule()

    def inputs(self, scheme):
        b = self.fx["sources"]
        r, g, s = copy.deepcopy(b["mined"]), copy.deepcopy(b["graphs"]), copy.deepcopy(self.fx["settings"])
        for i, x in enumerate(g):
            x["object_id"] = "o%d" % i
        del r["record"]["input_graphs_sha256"]
        s["object_id_scheme"] = scheme
        r["record"]["effective_config"]["object_id_scheme"] = scheme
        return r, g, s

    def run_route(self, route, scheme):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.env.e.CALLS.clear()
        r, g, s = self.inputs(scheme)
        try:
            SM.run_route(self.env, route, r, g, s, folder, False)
        except self.env.e.Reached:
            return "reached", None, folder
        except Exception as error:               # noqa: BLE001 (the class is compared)
            return "refused", error, folder
        return "returned", None, folder

    def test_a_nul_in_the_adapter_scheme_is_refused_before_anything_is_written(self):
        import streaming_interchange as si
        for route in self.ROUTES:
            with self.subTest(route=route):
                outcome, error, folder = self.run_route(route, "a" + NUL + "b")
                self.assertEqual(outcome, "refused", "the save reached its writer")
                want = self.env.S.InterchangeError if route in ("R1", "R2", "R3") else self.env.sg.Error
                self.assertIs(type(error), want)
                self.assertEqual(str(error), self.env.sg._r.NUL_METHOD)
                self.assertNotIn(type(error), (si.InterchangeError,) if want is not si.InterchangeError else ())
                self.assertEqual(os.listdir(folder), [], "something was written")
                self.assertFalse([c for c in self.env.e.CALLS if c[Z] in ("save_result", "fca_save_concept_set")])

    def test_an_ordinary_adapter_scheme_reaches_the_writer(self):
        for route in self.ROUTES:
            with self.subTest(route=route):
                self.assertEqual(self.run_route(route, "s")[Z], "reached")


# ---- the last-resort copy: fill or sync failures ----
class CopyFailure(TP.Base):
    def save(self, name, display):
        with P.Publication(self.dfd, name, writer=P.STREAMING, exclusive=True, fail=TP.RouteError,
                           unconfirmed=TP.RouteDurability, display=display) as pub:
            data = TP.document()
            view = memoryview(data)
            while view:
                view = view[os.write(pub.fd, view):]
            return pub.commit(hashlib.sha256(data).hexdigest())

    def failing(self, op, unlink_fails=False):
        """No link (so the copy is made); `op` ('write' or 'fsync') fails inside the copy; optionally its removal too."""
        real_copy, real_unlink = P._copy_exclusive, os.unlink

        def copy_(src_fd, dfd, name):
            def fail(*a, **k):
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
            with mock.patch.object(P.os, op, fail):
                return real_copy(src_fd, dfd, name)

        def unlink(path, *a, **k):
            if unlink_fails and path == "t.json":
                raise OSError(errno.EIO, "injected unlink failure")
            return real_unlink(path, *a, **k)
        link = mock.patch.object(P.os, "link", side_effect=OSError(errno.EPERM, "links not supported"))
        return [link, mock.patch.object(P, "_copy_exclusive", copy_), mock.patch.object(P.os, "unlink", unlink)]

    def run_failing(self, op, unlink_fails, display):
        patches = self.failing(op, unlink_fails)
        for p in patches:
            p.start()
        try:
            with self.assertRaises(OSError) as cm:              # the same OSError as before, report attached
                self.save("t.json", display)
        finally:
            for p in reversed(patches):
                p.stop()
        return cm.exception

    def test_a_failed_fill_or_sync_with_an_unremovable_copy_is_reported_by_its_absolute_path(self):
        target = os.path.join(self.out, "t.json")
        for op in ("write", "fsync"):
            with self.subTest(op=op):
                e = self.run_failing(op, True, target)
                self.assertEqual(e.__notes__, [P.COPY_LEFT.format(target)])
                self.assertEqual((e.published, e.left), (None, target))
                self.assertEqual(e.errno, errno.ENOSPC)
                self.assertTrue(os.path.lexists(target))
                os.unlink(target)

    def test_a_failed_fill_or_sync_whose_copy_was_removed_is_reported(self):
        for op in ("write", "fsync"):
            with self.subTest(op=op):
                e = self.run_failing(op, False, os.path.join(self.out, "t.json"))
                self.assertEqual(e.__notes__, [P.COPY_MISMATCH])
                self.assertEqual((e.published, e.left), (False, None))
                self.assertEqual(e.errno, errno.ENOSPC)
                self.assertEqual(self.entries(), [])

    def test_a_relative_caller_path_is_reported_as_an_absolute_path(self):
        target = os.path.join(self.out, "t.json")
        e = self.run_failing("write", True, "t.json")
        self.assertEqual(e.__notes__, [P.COPY_LEFT.format("%s (given as t.json)" % target)])
        self.assertEqual(e.left, target)
        os.unlink(target)


class CommandCopyReport(OUT.Base):
    def test_the_interchange_export_states_the_publications_own_report(self):
        report = P.COPY_LEFT.format("/the/output/mining_result.json.gz")
        error = OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))       # as the copy fallback raises it
        error.published, error.left = None, "/the/output/mining_result.json.gz"
        error.add_note(report)
        with mock.patch.object(OUT.cli.result_writer, "_write_result", side_effect=error):
            code, out, err = self.run_command(*OUT.EXPORTS)
        reason = "the output files could not be completed (OSError); %s; %s" % (error, report)
        self.assertEqual((code, err), (1, OUT.STOPPED % reason))
        self.assertEqual(self.record()["failure_reason"], reason)
        self.assertNotIn("a staging entry of mining_result.json.gz may remain", err)


# ---- publication reports ----
class Reports(TP.Base):
    def publication(self, exclusive=False):
        return P.Publication(self.dfd, "t.json", writer=P.STREAMING, exclusive=exclusive, fail=TP.RouteError,
                             unconfirmed=TP.RouteDurability, display=os.path.join(self.out, "t.json"))

    def write(self, pub):
        data = TP.document()
        view = memoryview(data)
        while view:
            view = view[os.write(pub.fd, view):]
        return hashlib.sha256(data).hexdigest()

    def test_an_entry_in_a_moved_private_folder_is_named_by_the_folders_current_path(self):
        pub = self.publication()
        pub.private()
        try:
            os.rename(os.path.join(self.out, pub.folder), os.path.join(self.root, "moved"))
            self.assertEqual(P._where(pub, "x"), os.path.join(self.root, "moved", "x"))
        finally:
            os.close(pub.sfd)
            os.rmdir(os.path.join(self.root, "moved"))

    def test_cleanup_warnings_come_after_the_folder_sync_also_as_errors(self):
        with open(os.path.join(self.out, "t.json"), "wb") as fh:
            fh.write(b"previous")
        folder = os.fstat(self.dfd)
        events, real_fsync, real_unlink, real_rename, seen = [], os.fsync, os.unlink, P._renameat2, []

        def fsync(fd):
            st = os.fstat(fd)
            if (st.st_dev, st.st_ino) == (folder.st_dev, folder.st_ino):
                events.append("folder synced")
            return real_fsync(fd)

        def rename(src_dfd, src, dfd, name, flags):
            seen.append((src_dfd, src))
            return real_rename(src_dfd, src, dfd, name, flags)

        def unlink(path, *a, **k):
            if seen and path == seen[Z][1] and k.get("dir_fd") == seen[Z][Z]:
                raise OSError(errno.EIO, os.strerror(errno.EIO), path)
            return real_unlink(path, *a, **k)
        with mock.patch.object(P.os, "fsync", fsync), mock.patch.object(P, "_renameat2", rename), \
                mock.patch.object(P.os, "unlink", unlink), warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            with self.assertRaises(RuntimeWarning) as cm:
                with self.publication() as pub:
                    pub.commit(self.write(pub))
        self.assertEqual(events, ["folder synced"], "the folder was not synced before the warning")
        self.assertTrue(str(cm.exception).startswith(os.path.join(self.out, "t.json") + " was published;"))
        self.assertEqual(TP.read(os.path.join(self.out, "t.json")), TP.document())
        for n in os.listdir(self.out):
            if n.startswith(".sgp-stage-"):
                shutil.rmtree(os.path.join(self.out, n))

    def test_a_private_folder_that_cannot_be_removed_after_publication_is_reported(self):
        real_rmdir = os.rmdir

        def rmdir(path, *a, **k):
            if str(path).startswith(".sgp-stage-"):
                raise OSError(errno.EBUSY, os.strerror(errno.EBUSY), path)
            return real_rmdir(path, *a, **k)
        with mock.patch.object(P.os, "rmdir", rmdir), warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with self.publication() as pub:
                pub.commit(self.write(pub))
        texts = [str(w.message) for w in caught if issubclass(w.category, RuntimeWarning)]
        kept = [n for n in os.listdir(self.out) if n.startswith(".sgp-stage-")]
        self.assertEqual(len(kept), 1)
        self.assertEqual(texts, [P.LEFT_AFTER.format(os.path.join(self.out, "t.json"), os.path.join(self.out, kept[Z], ""),
                                                     "the private folder could not be removed: " +
                                                     os.strerror(errno.EBUSY))])
        self.assertEqual(TP.read(os.path.join(self.out, "t.json")), TP.document())
        os.rmdir(os.path.join(self.out, kept[Z]))

    def test_restored_is_unknown_when_the_name_was_absent_at_both_observations(self):
        def rename(*a):
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT))
        with mock.patch.object(P, "_renameat2", rename), self.assertRaises(P.ReplaceInterfered) as cm:
            with self.publication() as pub:
                pub.commit(self.write(pub))
        self.assertIsNone(cm.exception.restored)
        self.assertIs(cm.exception.published, False)
        self.assertFalse(os.path.lexists(os.path.join(self.out, "t.json")))
        for n in os.listdir(self.out):
            shutil.rmtree(os.path.join(self.out, n))



class PrivateFolderIdentity(TP.Base):
    """The private staging folder is used only when the folder held is the one made (a folder, empty, this user's);
    a mode the filesystem reports but does not keep is no reason to refuse; open errors are raised as themselves."""

    def save(self):
        with P.Publication(self.dfd, "t.json", writer=P.STREAMING, exclusive=False, fail=TP.RouteError,
                           unconfirmed=TP.RouteDurability, display=os.path.join(self.out, "t.json")) as pub:
            data = TP.document()
            view = memoryview(data)
            while view:
                view = view[os.write(pub.fd, view):]
            pub.commit(hashlib.sha256(data).hexdigest())

    def previous(self):
        with open(os.path.join(self.out, "t.json"), "wb") as fh:
            fh.write(b"previous")

    def private_fstat(self, change):
        """os.fstat with `change(stat_list)` applied to the result for the save's private folder only."""
        real = os.fstat

        def fstat(fd):
            st = real(fd)
            try:
                where = os.readlink("/proc/self/fd/%d" % fd)
            except OSError:
                return st
            if os.path.basename(where).startswith(".sgp-stage-"):
                fields = list(st)
                change(fields)
                return os.stat_result(fields)
            return st
        return mock.patch.object(P.os, "fstat", fstat)

    def test_a_non_empty_folder_put_at_the_private_name_is_never_used_or_removed(self):
        real_mkdir, seen = os.mkdir, []

        def mkdir(path, mode=0o777, *a, **k):
            real_mkdir(path, mode, *a, **k)
            if str(path).startswith(".sgp-stage-") and not seen:   # another program's own folder takes the name
                other = os.path.join(self.root, "other")
                real_mkdir(other, 0o755)
                with open(os.path.join(other, "theirs"), "wb") as fh:
                    fh.write(b"theirs")
                os.rename(other, os.path.join(self.out, path))
                seen.append(path)
        self.previous()
        with mock.patch.object(P.os, "mkdir", mkdir), self.assertRaises(OSError) as cm:
            self.save()
        self.assertNotIsInstance(cm.exception, FileExistsError)
        self.assertEqual(str(cm.exception), P.PRIVATE_NOT_OURS)
        self.assertEqual(TP.read(os.path.join(self.out, seen[Z], "theirs")), b"theirs", "the other folder was changed")
        self.assertEqual(TP.read(os.path.join(self.out, "t.json")), b"previous")
        shutil.rmtree(os.path.join(self.out, seen[Z]))

    def test_a_folder_of_another_owner_is_refused(self):
        self.previous()

        def foreign(f):
            f[4] = os.geteuid() + 1                          # st_uid: neither this user nor the held folder's owner
        with self.private_fstat(foreign), self.assertRaises(OSError) as cm:
            self.save()
        self.assertEqual(str(cm.exception), P.PRIVATE_NOT_OURS)
        self.assertEqual(TP.read(os.path.join(self.out, "t.json")), b"previous")
        for n in os.listdir(self.out):                       # the save's own (empty) folder, left unproven
            if n.startswith(".sgp-stage-"):
                os.rmdir(os.path.join(self.out, n))

    def test_a_filesystem_that_reports_another_mode_saves_as_before(self):
        for mode in (0o777, 0o755):
            with self.subTest(mode=oct(mode)):
                self.previous()

                def reported(f, mode=mode):
                    f[Z] = stat.S_IFDIR | mode                # st_mode as drvfs, FAT or exFAT report it
                with self.private_fstat(reported):
                    self.save()
                self.assertEqual(TP.read(os.path.join(self.out, "t.json")), TP.document())
                self.assertEqual(sorted(os.listdir(self.out)), ["t.json"])

    def test_an_open_error_is_raised_as_itself(self):
        real_open = os.open

        def open_(path, flags, *a, **k):
            if str(path).startswith(".sgp-stage-"):
                raise OSError(errno.EMFILE, os.strerror(errno.EMFILE))
            return real_open(path, flags, *a, **k)
        self.previous()
        with mock.patch.object(P.os, "open", open_), self.assertRaises(OSError) as cm:
            self.save()
        self.assertEqual(cm.exception.errno, errno.EMFILE)
        self.assertEqual(TP.read(os.path.join(self.out, "t.json")), b"previous")
        for n in os.listdir(self.out):
            if n.startswith(".sgp-stage-"):
                os.rmdir(os.path.join(self.out, n))


class CommandUnobservedName(PB.Base):
    def test_a_name_in_a_folder_that_could_not_be_opened_is_unknown_not_absent(self):
        import cli
        path = os.path.join(os.getcwd(), "missing", "patterns.json")
        with mock.patch.dict(sys.modules, {"sgpminer": self.s}), self.assertRaises(cli._NotPublished) as cm:
            cli._dump(path, {"a": 1})
        report = cm.exception.report
        self.assertNotIn("nothing was published", report)
        self.assertIn("could not be checked after the failure", report)
        self.assertFalse(os.path.lexists(os.path.join(os.getcwd(), "missing")))


# ---- one rule per decision ----
class OneRule(PB.Base):
    def test_both_arc_branches_decide_by_the_one_predicate(self):
        r = self.s._r
        cases = {"one by one": ([[Z, 1]] + [[Z]] * 8, [1] * 9, [(Z, 1)]),     # fewer arcs than n/8
                 "grouped": ([[Z, 1], [Z]], [1, 1], [(Z, 1)])}
        for branch, (extents, deltas, arcs) in cases.items():
            with self.subTest(branch=branch):
                r.strict_covers(extents, deltas, arcs)                          # valid: accepted
                with mock.patch.object(r, "cover_fault", lambda *a: "changed rule"), \
                        self.assertRaises(r.Refusal) as cm:
                    r.strict_covers(extents, deltas, arcs)
                self.assertIn("changed rule", str(cm.exception))


ARC_CASES = {   # (extents, deltas, arcs, refused reason or None)
    "incomparable extents of unequal size": ([[Z, 1, 2], [3, 4]], [1, 1], [(Z, 1)], "NOT_A_COVER"),
    "distinct equal extents": ([[Z, 1], [Z, 1]], [1, 1], [(Z, 1)], "NOT_A_COVER"),
    "a transitive strict arc": ([[Z, 1, 2], [Z, 1], [Z]], [1, 1, 1], [(Z, 1), (1, 2), (Z, 2)], None),
    "delta above the bound": ([[Z, 1, 2], [Z, 1]], [2, 1], [(Z, 1)], "DELTA_ABOVE_COVER"),
    "delta at the bound": ([[Z, 1, 2], [Z]], [2, 1], [(Z, 1)], None),
}


class ArcRule(PB.Base):
    def branches(self, extents, deltas, arcs):
        """The same arcs judged by each branch: grouped as given, and one by one with idle patterns added (n > 8 m)."""
        pad = 8 * len(arcs) + 1
        return {"grouped": (extents, deltas, arcs),
                "one by one": (extents + [[]] * pad, deltas + [Z] * pad, arcs)}

    def test_the_arc_rule_cases_on_each_branch(self):
        r = self.s._r
        for what, (extents, deltas, arcs, why) in ARC_CASES.items():
            for branch, args in self.branches(extents, deltas, arcs).items():
                with self.subTest(case=what, branch=branch):
                    if why is None:
                        r.strict_covers(*args)
                    else:
                        with self.assertRaises(r.Refusal) as cm:
                            r.strict_covers(*args)
                        self.assertIn(getattr(r, why), str(cm.exception))


class ConceptArcs(PB.Base):
    """fca.load's arc rule (the concept-set file fixture and stand-in loader of test_rc25_passw; no test inherited)."""
    def setUp(self):
        super().setUp()
        self.e.FAITHFUL["fca_load_concept_set"] = lambda p: PW.W.fca_load_concept_set(p, self.e.Error)

    def write(self, doc):
        PW.FL.derive_ids(doc)
        with open("c.json", "wb") as fh:
            fh.write(PW.FL.finish(doc, ids=False))
        return "c.json"

    def no_intents(self, concepts, arcs):
        doc = PW.concept_doc(concepts, arcs)
        doc["scientific"]["has_intents"] = False
        return doc

    def test_the_concept_set_arc_refusal_has_its_fixed_text(self):
        from sgpminer import _load
        for what, (concepts, arcs) in PW.ARC_FAULTS.items():
            with self.subTest(fault=what):
                with self.assertRaises(self.s.Error) as cm:
                    self.s.fca.load(self.write(PW.concept_doc(concepts, arcs)))
                self.assertEqual(str(cm.exception), _load.CONCEPT_MSG)

    def test_an_invalid_arc_without_intents_is_refused(self):
        from sgpminer import _load
        plain = ((((Z, 1), 1, (), ()), ((Z,), 1, (), ())))
        self.assertEqual(len(self.s.fca.load(self.write(self.no_intents(plain, ((Z, 1),)))).concepts), 2)
        with self.assertRaises(self.s.Error) as cm:
            self.s.fca.load(self.write(self.no_intents(plain, ((1, Z),))))
        self.assertEqual(str(cm.exception), _load.CONCEPT_MSG)


class SnapshotDelta(PB.Base):
    def routes(self):
        return (("compute_intents", lambda x: self.s.compute_intents(DV.graphs(), x, **DV.SETTINGS)),
                ("Miner.intents", lambda x: self.s.Miner(**DV.SETTINGS).intents(DV.graphs(), x)),
                ("fca.build", lambda x: self.s.fca.build(DV.graphs(), x, **DV.SETTINGS)))

    def test_an_impossible_delta_is_refused_with_its_text_on_every_snapshot_route(self):
        for extent, delta in (([Z, 1], 3), ([], 1)):
            for name, call in self.routes():
                with self.subTest(route=name, extent=extent):
                    calls = len(self.e.CALLS)
                    with self.assertRaises(self.s.Error) as cm:
                        call(PW.result(((extent, delta),), ()))
                    self.assertEqual(str(cm.exception), self.s._r.IMPOSSIBLE_DELTA)
                    self.assertFalse([c for c in self.e.CALLS[calls:] if c[Z] in ("fca_build", "compute_intents")])

    def test_a_delta_at_the_extent_size_reaches_the_engine_on_the_intent_routes(self):
        for extent, delta in (([Z, 1], 2), ([], Z)):
            for name, call in self.routes()[:2]:
                with self.subTest(route=name, extent=extent):
                    calls = len(self.e.CALLS)
                    call(PW.result(((extent, delta),), ()))
                    self.assertTrue([c for c in self.e.CALLS[calls:] if c[Z] == "compute_intents"])



class FrequentGraphSize(PB.Base):
    """enumerate_frequent is a new mining request: max_graph_size 0 and below -1 refused before the engine."""

    def frequent(self, value):
        calls = len(self.e.CALLS)
        self.s.enumerate_frequent(DV.graphs(), None, None, min_support=ONE, max_graph_size=value)
        return [c for c in self.e.CALLS[calls:] if c[Z] == "enumerate_frequent"]

    def test_zero_and_values_below_minus_one_are_refused_before_the_engine(self):
        for value in (Z, Z - 2, Z - 1000, -(ONE << 63)):
            with self.subTest(value=value):
                calls = len(self.e.CALLS)
                with self.assertRaises(ValueError) as cm:
                    self.frequent(value)
                self.assertEqual(str(cm.exception), self.s._r.GRAPH_SIZE_LIMIT)
                self.assertFalse([c for c in self.e.CALLS[calls:] if c[Z] == "enumerate_frequent"])

    def test_the_refusals_have_mines_classes_and_texts(self):
        for value in (False, -(ONE << 63) - ONE, Z, Z - 2):
            with self.subTest(value=value):
                with self.assertRaises(Exception) as mined:
                    self.s.mine(DV.graphs(), min_support=ONE, max_graph_size=value)
                calls = len(self.e.CALLS)
                with self.assertRaises(Exception) as frequent:
                    self.frequent(value)
                self.assertIs(type(frequent.exception), type(mined.exception))
                self.assertEqual(str(frequent.exception), str(mined.exception))
                self.assertFalse([c for c in self.e.CALLS[calls:] if c[Z] == "enumerate_frequent"])

    def test_minus_one_and_positive_values_reach_the_engine(self):
        for value in (Z - 1, 1, 1000):
            with self.subTest(value=value):
                self.assertEqual(len(self.frequent(value)), 1)

# ---- the runtime check ----
PROBE = r'''import json, runpy, sys
sys.argv = sys.argv[1:]
code = 0
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as stop:
    code = stop.code
with open("/proc/self/maps") as fh:
    maps = sorted({" ".join(l.split(None, 5)[3:5]) + " " + l.split(None, 5)[5].strip() for l in fh
                   if len(l.split(None, 5)) == 6 and "_sgpminer" in l})
print("PROBE " + json.dumps({"modules": sorted(n for n in sys.modules if n.startswith("sgpminer")), "maps": maps}))
sys.exit(code)
'''


class RuntimeCheck(unittest.TestCase):
    def setUp(self):
        if not sys.platform.startswith("linux"):
            self.skipTest("Linux only: /proc/self/maps and /proc/self/fd")
        spec = importlib.util.find_spec("_bisect")
        origin = getattr(spec, "origin", None)
        if not origin or not origin.endswith(tuple(importlib.machinery.EXTENSION_SUFFIXES)):
            self.skipTest("no standard-library extension file in this Python")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = folder.name
        self.engine_dir = os.path.join(self.tmp, "engine")
        pkg = os.path.join(self.engine_dir, "sgpminer")
        os.makedirs(pkg)
        src = os.path.join(os.path.dirname(HERE), "engine", "prebuilt", "sgpminer")
        for name in os.listdir(src):
            if name.endswith(".py"):
                shutil.copyfile(os.path.join(src, name), os.path.join(pkg, name))
        self.engine = os.path.join(pkg, "_sgpminer" + importlib.machinery.EXTENSION_SUFFIXES[Z])
        shutil.copyfile(origin, self.engine)       # a stand-in file: it maps, then fails to initialise as the engine

    def run_check(self, *args):
        env = {"PATH": "/usr/bin:/bin", "HOME": self.tmp, "TMPDIR": self.tmp, "LC_ALL": "C.UTF-8"}
        r = subprocess.run([sys.executable, "-I", "-B", "-c", PROBE, RUNTIME_CHECK, self.engine_dir] + list(args),
                           capture_output=True, text=True, env=env, cwd=self.tmp, timeout=60)
        lines = r.stdout.splitlines()
        self.assertTrue(lines and lines[-1].startswith("PROBE "), r.stdout[-500:] + r.stderr[-500:])
        return r, lines[:-1], json.loads(lines[-1][6:])

    def test_another_expected_digest_loads_nothing(self):
        r, lines, found = self.run_check("--expect", "f" * 64)
        self.assertEqual((r.returncode, lines[-1]), (1, "RESULT: FAILED"))
        self.assertIn("expected sha256: DIFFERENT", lines)
        self.assertEqual(lines[-2], "FAILED: the engine file's SHA-256 is not the expected one; nothing was loaded; the "
                                    "fixed run was not started")
        self.assertFalse([l for l in lines if l.startswith("IMPORT FAILED")], "a load was attempted")
        self.assertEqual(found, {"modules": [], "maps": []})

    def test_the_engine_is_loaded_from_a_sealed_copy_of_the_bytes_hashed(self):
        with open(self.engine, "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
        st = os.stat(self.engine)
        r, lines, found = self.run_check("--expect", digest)
        self.assertIn("engine sha256: " + digest, lines)
        self.assertIn("expected sha256: matched", lines)
        self.assertTrue(found["maps"], "nothing was mapped: the control did not load")
        by_path = "%02x:%02x %d" % (os.major(st.st_dev), os.minor(st.st_dev), st.st_ino)
        self.assertFalse([m for m in found["maps"] if m.startswith(by_path + " ")], "the file was loaded by its path")
        self.assertTrue(all(m.split(" ", 2)[2].startswith("/memfd:_sgpminer") for m in found["maps"]), found["maps"])


if __name__ == "__main__":
    unittest.main()
