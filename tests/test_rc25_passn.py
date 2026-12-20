# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass N: the registered differences E-rc25-37 to -41 (RD v1.7 draft; items G1, G2). Stand-in engine only.

- E-rc25-37 (T-RD37): a pattern whose delta exceeds its extent's size, and an arc from a pattern to itself, are refused
  by every result save, build_document and load_result (RULES' one delta rule and one cover rule); valid results with
  delta equal to the extent's size and arcs between different patterns are unchanged.
- E-rc25-38 (T-RD38): fca.load refuses a concept whose delta exceeds its extent's size, whose description is not within
  its intent, or whose extent, description or instance id does not follow from the stated content.
- E-rc25-39 (T-RD39): ConceptSet.to_json() never returns text that is not JSON (an unescaped identifier with a quotation
  mark or a backslash is refused, as a control character already is).
- E-rc25-40 (T-RD40): fca.full_lattice(limit=n) returns at most n extents.
- E-rc25-41 (T-RD41, F09/F10, G2): publication binds the verified descriptor: (a) the bound routes never publish
  bytes that were not verified; (b) the replacing route restores the previous state and raises ReplaceInterfered,
  truthfully, when an entry is changed during the exchange; (c) exclusive saves never overwrite; the copy is the last
  resort after an atomic no-replace rename.
Name swaps, removals and replacements are simulated in a scratch folder only."""
import errno
import gzip
import hashlib
import json
import os
import sys
import tempfile
import types
import unittest
import unittest.mock as mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as PB  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402
import test_fca_load_checks as FL  # noqa: E402
import test_rc25_publish as TP  # noqa: E402  (its bare _publish module P, Base, document(), content_check)
import standin_engine_writer as W  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()
P = TP.P


def two_patterns(delta=1, arcs=((0, 1),)):
    r = DV.mined()
    r["patterns"] = [{"extent": [0, 1], "delta": delta}, {"extent": [0], "delta": 1}]
    r["arcs"] = [list(a) for a in arcs]
    return r


# ---- E-rc25-37 ----
class ImpossibleDeltaAndSelfArc(PB.Base):
    def routes(self, result):
        out = list(DV.Rules.engine_routes(self, lambda: json.loads(json.dumps(result))))
        out.append(("R8T", lambda p: self.s.fca.save(DV.graphs(), json.loads(json.dumps(result)), p,
                                                     intents=[[0], [0]], **DV.SETTINGS)))
        return out

    def test_t_rd37_every_save_refuses_an_impossible_delta_and_a_self_arc(self):
        import streaming_interchange as si
        bad = {"delta above the extent's size": two_patterns(delta=3),
               "self-arc": two_patterns(arcs=((1, 1),))}
        for what, result in bad.items():
            for name, save in self.routes(result):
                with self.subTest(route=name, fault=what):
                    want = si.InterchangeError if name in ("R1", "SRS") else self.s.Error
                    with self.assertRaises(want):
                        save("bad_%s.json" % name)
                    self.assertEqual(os.listdir("."), [], "something was written")

    def test_t_rd37_valid_limits_are_saved_unchanged(self):
        for name, save in self.routes(two_patterns(delta=2, arcs=())):            # delta = |extent| (no arc to a
            # smaller extent: an arc to [0] would bound delta by 1, E-rc25-42)
            with self.subTest(route=name):
                save("ok_%s.json" % name)
                self.assertTrue(os.path.isfile("ok_%s.json" % name))

    def test_t_rd37_build_document_refuses_them_too(self):
        import streaming_interchange as si
        for result in (two_patterns(delta=3), two_patterns(arcs=((0, 0),))):
            with mock.patch.dict(sys.modules, {"sgpminer": self.s}), self.assertRaises(si.InterchangeError):
                si.build_document(result, DV.graphs(), dict(DV.SETTINGS), DV.RAW, "GC1")

    def test_t_rd37_load_result_refuses_them(self):
        self.s.save_result(two_patterns(), DV.graphs(), "v.json", **DV.SETTINGS)
        with open("v.json", "rb") as fh:
            doc = json.loads(fh.read())
        self.assertTrue(self.s.load_result("v.json")["patterns"])
        for what, change in (("delta", lambda d: d["scientific"]["patterns"][1].update(delta=2)),
                             ("self-arc", lambda d: d["scientific"].update(arcs=[[0, 0]]))):
            with self.subTest(fault=what):
                d = json.loads(json.dumps(doc))
                change(d)
                d.pop("content_sha256")
                with open("m.json", "wb") as fh:
                    fh.write(W._finish(d))
                with self.assertRaises(self.s.Error):
                    self.s.load_result("m.json")
                with self.assertRaises(self.s.Error):
                    self.s.load_result("m.json", DV.graphs())


# ---- E-rc25-38 ----
class ConceptSetLoad(PB.Base):
    def setUp(self):
        super().setUp()
        self.e.FAITHFUL["fca_load_concept_set"] = lambda p: W.fca_load_concept_set(p, self.e.Error)

    def write(self, doc, ids=True):
        with open("c.json", "wb") as fh:
            fh.write(FL.finish(doc, ids))
        return "c.json"

    def test_t_rd38_a_valid_concept_set_loads(self):
        cs = self.s.fca.load(self.write(FL.valid_doc()))
        self.assertEqual(len(cs.concepts), 2)
        self.assertTrue(cs.concepts[0]["extent_id"].startswith("SGPE1."))

    def test_t_rd38_contradictory_science_is_refused(self):
        def concept(**k):
            return lambda d: d["scientific"]["concepts"][1].update(**k)
        for what, change in (("delta above the extent's size", concept(delta=2)),
                             ("description outside the intent", concept(intent=[], description=[0]))):
            with self.subTest(fault=what):
                doc = FL.valid_doc()
                change(doc)
                with self.assertRaises(self.s.Error):
                    self.s.fca.load(self.write(doc))

    def test_t_rd38_identities_that_do_not_follow_from_the_content_are_refused(self):
        for key in ("extent_id", "description_id", "instance_id"):
            with self.subTest(changed=key):
                doc = FL.derive_ids(FL.valid_doc())
                c = doc["scientific"]["concepts"][0]
                c[key] = c[key][:6] + "0" * 64                    # well formed, not derived
                with self.assertRaises(self.s.Error):
                    self.s.fca.load(self.write(doc, ids=False))
        doc = FL.derive_ids(FL.valid_doc())                      # another concept's extent id
        sci = doc["scientific"]["concepts"]
        sci[0]["extent_id"] = sci[1]["extent_id"]
        with self.assertRaises(self.s.Error):
            self.s.fca.load(self.write(doc, ids=False))


# ---- E-rc25-39 ----
class JsonView(PB.Base):
    @staticmethod
    def data(eid):
        text = ('{"FcaLayer":"SGP-Miner FCA F2","UniverseDeclaration":"","ObjectIdMethod":"","ObjectUniverseId":"u",'
                '"EngineVersion":"","Objects":1,"FinalThreshold":1,"Provenance":{"sgpminer.final_threshold":"1"},'
                '"Concepts":[' + '\n {"ExtentId":"%s"}' % eid + '],\n"SgpArcs":[],\n"Patterns":[]}\n')
        return {"json": text, "concepts": [{"extent_id": eid, "description_id": "", "instance_id": ""}],
                "patterns": [], "sgp_arcs": [], "stable_poset_covers": [], "object_ids": [], "object_id_method": "",
                "object_universe_id": "u", "universe_declaration": "", "has_intents": False}

    def test_t_rd39_a_view_that_would_not_be_json_is_refused(self):
        self.assertEqual(json.loads(self.s.fca.ConceptSet(self.data("SGPE1.ab")).to_json())["Concepts"][0]["ExtentId"],
                         "SGPE1.ab")
        for eid in ('edited"id', "back\\slash"):
            with self.subTest(extent_id=eid), self.assertRaises(self.s.Error):
                self.s.fca.ConceptSet(self.data(eid)).to_json()
        d = self.data("SGPE1.ab")
        d["object_universe_id"] = 'u"'
        with self.assertRaises(self.s.Error):
            self.s.fca.ConceptSet(d).to_json()


# ---- E-rc25-40 ----
def engine_full_lattice(population, objects, limit):
    """A Python copy of the engine's FullLattice (fca.cpp): closure of the extents' intersections with the whole set,
    stopped when more than `limit` are found (incomplete), sorted by size then members; covers only when complete."""
    closed = [frozenset(range(objects))]
    seen, complete = {closed[0]}, True
    for ext in sorted({tuple(p["extent"]) for p in population}):
        t = frozenset(ext)
        for x in list(closed):
            y = x & t
            if y not in seen:
                seen.add(y)
                closed.append(y)
                if limit and len(closed) > limit:
                    complete = False
                    break
        if not complete:
            break
    closed.sort(key=lambda b: (-len(b), sorted(b)))
    covers = [] if not complete else [[i, j] for i, a in enumerate(closed) for j, b in enumerate(closed)
                                      if b < a and not any(b < c < a for c in closed)]
    return {"extents": [sorted(b) for b in closed], "lattice_covers": covers, "complete": complete}


class FullLatticeLimit(PB.Base):
    def test_t_rd40_the_limit_bounds_the_extent_count(self):
        self.e.FAITHFUL["fca_full_lattice"] = engine_full_lattice
        pop = [{"id": "p%d" % i, "vertex_labels": ["A"], "edges": [], "extent": e} for i, e in enumerate(([0], [1]))]
        whole = self.s.fca.full_lattice(pop, 2)
        self.assertEqual((len(whole["extents"]), whole["complete"]), (4, True))
        for limit in (1, 2, 3):
            with self.subTest(limit=limit):
                out = self.s.fca.full_lattice(pop, 2, limit)
                self.assertEqual(len(out["extents"]), limit)
                self.assertEqual((out["complete"], out["lattice_covers"]), (False, []))
                self.assertEqual(out["extents"], whole["extents"][:limit])
        self.assertEqual(self.s.fca.full_lattice(pop, 2, 4), whole)


# ---- E-rc25-41: publication bound to the verified descriptor ----
class Impostor:
    """Puts a file with other bytes at `name` in the folder `dfd` (a new inode moved over the entry)."""

    @staticmethod
    def put(dfd, name, data=b"impostor"):
        fd = os.open(".impostor", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=dfd)
        os.write(fd, data)
        os.close(fd)
        os.replace(".impostor", name, src_dir_fd=dfd, dst_dir_fd=dfd)


class BoundPublication(TP.Base):
    """(a) the bound routes never publish bytes that were not verified."""

    def test_t_rd41_streaming_and_compiled_stage_unnamed(self):
        def look(pub):
            names = self.entries()
            if pub.writer == P.STREAMING:
                self.assertIsNone(pub.staged)
                self.assertEqual(names, [], "a staged entry is visible in the folder")
            else:
                self.assertEqual(len(names), 1)
                entry = os.path.join(self.out, names[0], pub.staged)
                self.assertTrue(os.path.islink(entry))
                self.assertEqual(os.readlink(entry), "/proc/self/fd/%d" % pub.fd)
        for exclusive in (False, True):
            for kind in ("streaming", "compiled"):
                with self.subTest(exclusive=exclusive, writer=kind):
                    name = "%s_%s.json" % (kind, exclusive)
                    getattr(self, kind)(name, TP.document(), exclusive, before_commit=look)
                    self.assertEqual(TP.read(os.path.join(self.out, name)), TP.document())
                    self.assertEqual(self.entries(), [name])
                    os.unlink(os.path.join(self.out, name))

    def test_t_rd41_a_substituted_staging_link_never_reaches_the_published_file(self):
        for exclusive in (False, True):
            with self.subTest(exclusive=exclusive):
                name = "c_%s.json" % exclusive

                def swap(pub):                                     # the writer's entry replaced after it wrote
                    Impostor.put(pub.sfd, pub.staged)
                self.compiled(name, TP.document(), exclusive, before_commit=swap)
                self.assertEqual(TP.read(os.path.join(self.out, name)), TP.document())
                kept = [n for n in self.entries() if n.startswith(".")]   # the impostor is not this save's: kept,
                self.assertEqual(len(kept), 1)                            # with the private folder that holds it
                folder = os.path.join(self.out, kept[0])
                self.assertEqual([TP.read(os.path.join(folder, n)) for n in os.listdir(folder)], [b"impostor"])
                for n in os.listdir(folder):
                    os.unlink(os.path.join(folder, n))
                os.rmdir(folder)

    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_t_rd41_named_staging_renamed_away_publishes_the_verified_file(self):
        real = P.verify_stored

        def then_rename(fd, expected, *a):                         # the verified file renamed; an impostor at its name
            digest = real(fd, expected, *a)
            private = [n for n in os.listdir(self.out) if n.startswith(".sgp-stage-")][0]   # in the private folder
            staged = os.path.join(private, [n for n in os.listdir(os.path.join(self.out, private))
                                            if n.startswith("staged-")][0])
            os.rename(os.path.join(self.out, staged), os.path.join(self.out, "moved"))
            Impostor.put(self.dfd, staged)
            return digest
        for exclusive in (False, True):
            with self.subTest(exclusive=exclusive), mock.patch.object(P, "verify_stored", then_rename):
                name = "n_%s.json" % exclusive
                self.streaming(name, TP.document(), exclusive)
                self.assertEqual(TP.read(os.path.join(self.out, name)), TP.document())
                private = [n for n in self.entries() if n.startswith(".sgp-stage-")]   # kept with what it holds
                left = [os.path.join(p, n) for p in private for n in os.listdir(os.path.join(self.out, p))]
                self.assertEqual([TP.read(os.path.join(self.out, n)) for n in left], [b"impostor"])  # not removed
                self.assertEqual(sorted(n for n in self.entries() if n == name or not n.startswith("n_")),
                                 sorted([name, "moved"] + private))
                for n in left + ["moved"]:
                    os.unlink(os.path.join(self.out, n))
                for p in private:
                    os.rmdir(os.path.join(self.out, p))

    def test_t_rd41_a_change_through_the_descriptor_after_writing_is_still_refused(self):
        for kind in ("streaming", "compiled"):
            with self.subTest(writer=kind):
                with self.assertRaises(TP.RouteError):
                    getattr(self, kind)("x.json", TP.document(), False,
                                        before_commit=lambda pub: TP.flip("/proc/self/fd/%d" % pub.fd))
                self.assertEqual(self.entries(), [])


class ReplaceRestores(TP.Base):
    """(b) the replacing route: an entry changed during the exchange is detected, the previous state restored, and
    ReplaceInterfered raised (truthful about the restoration); nothing unverified stays published."""

    def setUp(self):
        super().setUp()
        self.target = os.path.join(self.out, "t.json")
        with open(self.target, "wb") as fh:
            fh.write(b"previous")

    def interfere(self, how):
        real, calls = P._renameat2, []

        def renameat2(src_dfd, src, dfd, name, flags):
            calls.append(flags)
            if len(calls) == 1:
                if how == "replace":
                    Impostor.put(src_dfd, src)
                elif how == "remove":
                    os.unlink(src, dir_fd=src_dfd)
            return real(src_dfd, src, dfd, name, flags)
        return mock.patch.object(P, "_renameat2", renameat2), calls

    def test_t_rd41_a_replaced_temporary_entry_is_reported_and_never_moved_back(self):
        for kind in ("streaming", "compiled"):
            with self.subTest(writer=kind):
                patch, calls = self.interfere("replace")
                with patch, self.assertRaises(P.ReplaceInterfered) as cm:
                    getattr(self, kind)("t.json", TP.document(), False)
                e = cm.exception
                self.assertEqual((e.published, e.restored), (False, False))
                self.assertEqual(calls, [P.RENAME_EXCHANGE])           # exchanged once; nothing moved back by name
                self.assertEqual(TP.read(self.target), b"impostor")    # not this save's file: reported, "do not use"
                self.assertIn(P.REPLACED_LATER, str(e))
                self.assertEqual(TP.read(e.left), b"previous")        # the previous file: kept, reported by path
                os.replace(e.left, self.target)
                os.rmdir(os.path.dirname(e.left))   # both writers: in the save's private folder, which is kept
                self.assertEqual(self.entries(), ["t.json"])

    def test_t_rd41_a_removed_temporary_entry_leaves_the_destination(self):
        for kind in ("streaming", "compiled"):
            with self.subTest(writer=kind):
                patch, _ = self.interfere("remove")
                with patch, self.assertRaises(P.ReplaceInterfered) as cm:
                    getattr(self, kind)("t.json", TP.document(), False)
                self.assertTrue(cm.exception.restored)
                self.assertEqual(TP.read(self.target), b"previous")
                self.assertEqual(self.entries(), ["t.json"])

    def test_t_rd41_a_new_name_is_never_moved_back_either(self):
        os.unlink(self.target)
        patch, calls = self.interfere("replace")
        with patch, self.assertRaises(P.ReplaceInterfered) as cm:
            self.streaming("t.json", TP.document(), False)
        self.assertEqual((cm.exception.published, cm.exception.restored, cm.exception.left), (False, False, None))
        self.assertEqual(calls, [P.RENAME_NOREPLACE])
        self.assertEqual(TP.read(self.target), b"impostor")           # reported: not this save's file
        os.unlink(self.target)

    def test_t_rd41_without_renameat2_a_mismatch_is_reported_as_not_restored(self):
        real_replace = os.replace

        def replace(src, dst, *, src_dir_fd=None, dst_dir_fd=None):
            if src_dir_fd is not None and src.startswith("bound-"):      # the temporary name in the private folder
                Impostor.put(src_dir_fd, src)
            return real_replace(src, dst, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
        with mock.patch.object(P, "_renameat2", side_effect=NotImplementedError("renameat2")), \
                mock.patch.object(P.os, "replace", replace), self.assertRaises(P.ReplaceInterfered) as cm:
            self.streaming("t.json", TP.document(), False)
        self.assertFalse(cm.exception.restored)
        self.assertIn(P.PREVIOUS_REPLACED, str(cm.exception))   # the fallback rename's report (drive-save correction)

    def test_t_rd41_an_undisturbed_replacement_publishes_and_removes_the_previous_file(self):
        for kind in ("streaming", "compiled"):
            with self.subTest(writer=kind):
                getattr(self, kind)("t.json", TP.document(), False)
                self.assertEqual(TP.read(self.target), TP.document())
                self.assertEqual(self.entries(), ["t.json"])

    def test_t_rd41_the_route_classes(self):
        PB.engine_not_loaded()
        s, _ = PB.load_package()
        import streaming_interchange as si
        self.assertTrue(issubclass(s.ReplaceInterfered, s.Error))
        self.assertTrue(issubclass(s.ReplaceInterfered, s._publish.ReplaceInterfered))
        self.assertTrue(issubclass(si.ReplaceInterfered, si.InterchangeError))
        PB.engine_not_loaded()


class RouteReplaceInterfered(PB.Base):
    def test_t_rd41_an_ordinary_save_raises_its_routes_class_and_keeps_the_previous_file(self):
        import streaming_interchange as si
        real = self.s._publish._renameat2
        for name, save in DV.Rules.engine_routes(self):
            with self.subTest(route=name):
                with open("t.json", "wb") as fh:
                    fh.write(b"previous")
                calls = []

                def renameat2(src_dfd, src, dfd, dst, flags):
                    calls.append(flags)
                    if len(calls) == 1:
                        Impostor.put(src_dfd, src)
                    return real(src_dfd, src, dfd, dst, flags)
                want = si.ReplaceInterfered if name in ("R1", "SRS") else self.s.ReplaceInterfered
                with mock.patch.object(self.s._publish, "_renameat2", renameat2), self.assertRaises(want) as cm:
                    save("t.json")
                self.assertEqual((cm.exception.published, cm.exception.restored), (False, False))
                with open("t.json", "rb") as fh:                         # nothing moved back by name
                    self.assertEqual(fh.read(), b"impostor")
                with open(cm.exception.left, "rb") as fh:                # the previous file: kept, reported by path
                    self.assertEqual(fh.read(), b"previous")
                for n in os.listdir("."):                                 # a compiled route keeps its private folder
                    if os.path.isdir(n) and not os.path.islink(n):
                        for m in os.listdir(n):
                            os.unlink(os.path.join(n, m))
                        os.rmdir(n)
                    else:
                        os.unlink(n)


class ExclusiveNeverOverwrites(TP.Base):
    """(c) an exclusive save never replaces an existing name, on every publication step."""

    def appear(self):
        real = P.verify_stored

        def then_appear(fd, expected, *a):
            digest = real(fd, expected, *a)
            with open(os.path.join(self.out, "e.json"), "wb") as fh:
                fh.write(b"OTHER")
            return digest
        return mock.patch.object(P, "verify_stored", then_appear)

    def check(self):
        self.assertEqual(TP.read(os.path.join(self.out, "e.json")), b"OTHER")
        self.assertEqual(self.entries(), ["e.json"])
        os.unlink(os.path.join(self.out, "e.json"))

    def test_t_rd41_a_name_that_appears_before_the_link_is_kept(self):
        for kind in ("streaming", "compiled"):
            with self.subTest(writer=kind), self.appear(), self.assertRaises(FileExistsError):
                getattr(self, kind)("e.json", TP.document(), True)
            self.check()

    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_t_rd41_without_links_the_no_replace_rename_is_kept_exclusive(self):
        with self.appear(), mock.patch.object(P.os, "link", side_effect=PermissionError(1, "no")), \
                self.assertRaises(FileExistsError):
            self.streaming("e.json", TP.document(), True)
        self.check()

    def test_t_rd41_the_last_resort_copy_is_exclusive(self):
        with self.appear(), mock.patch.object(P.os, "link", side_effect=PermissionError(1, "no")), \
                mock.patch.object(P, "_renameat2", side_effect=OSError(errno.EINVAL, "no")), \
                self.assertRaises(FileExistsError):
            self.streaming("e.json", TP.document(), True)
        self.check()


class CopyLastResort(TP.Base):
    """F10: where links are not supported, the named staged file is renamed with RENAME_NOREPLACE (atomic: never a
    partial file at the name); the O_EXCL copy only where that is not supported either."""

    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_t_rd41_no_replace_rename_instead_of_the_copy(self):
        copies, flags = [], []
        real = P._renameat2

        def renameat2(*a):
            flags.append(a[-1])
            return real(*a)
        with mock.patch.object(P.os, "link", side_effect=PermissionError(1, "no")), \
                mock.patch.object(P, "_copy_exclusive", side_effect=lambda *a: copies.append(a)), \
                mock.patch.object(P, "_renameat2", renameat2):
            self.streaming("r.json", TP.document(), True)
        self.assertEqual((copies, flags), ([], [P.RENAME_NOREPLACE]))
        self.assertEqual(TP.read(os.path.join(self.out, "r.json")), TP.document())
        self.assertEqual(self.entries(), ["r.json"])

    def test_t_rd41_the_copy_only_as_the_last_resort_and_nothing_left_on_its_failure(self):
        with mock.patch.object(P.os, "link", side_effect=PermissionError(1, "no")), \
                mock.patch.object(P, "_renameat2", side_effect=OSError(errno.EINVAL, "no")):
            self.streaming("c.json", TP.document(), True)
        self.assertEqual(TP.read(os.path.join(self.out, "c.json")), TP.document())
        real_fsync, synced = os.fsync, []

        def fsync(fd):
            synced.append(fd)
            if len(synced) == 2:                                    # the copy's own sync
                raise OSError(errno.ENOSPC, "No space left on device")
            return real_fsync(fd)
        with mock.patch.object(P.os, "link", side_effect=PermissionError(1, "no")), \
                mock.patch.object(P, "_renameat2", side_effect=OSError(errno.EINVAL, "no")), \
                mock.patch.object(P.os, "fsync", fsync), self.assertRaises(OSError) as cm:
            self.streaming("d.json", TP.document(), True)      # the same OSError, with the observed outcome attached
        self.assertEqual(cm.exception.errno, errno.ENOSPC)
        self.assertEqual((cm.exception.published, cm.exception.left, cm.exception.__notes__),
                         (False, None, [P.COPY_MISMATCH]))
        self.assertEqual(self.entries(), ["c.json"])


if __name__ == "__main__":
    unittest.main()
